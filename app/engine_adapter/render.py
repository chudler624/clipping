"""render-version: render one new clip version through the existing engine, into a fresh folder, in this (single-use) process.

Runs the same code path as scripts/serhant_prod_render.py:render_one (Clipsmith fork render -> watermark export -> file gate -> loudness ->
visual check). Engine modules rebind module globals, so this only ever runs as its own subprocess. Nothing outside ``out_dir`` is written:
the engine's runtime-spec file, which the production script writes into runs/v33, is redirected into ``out_dir/inputs``.
"""
from __future__ import annotations
import contextlib, hashlib, json, shutil, subprocess, sys, threading, time
from pathlib import Path
from . import CONTRACT, cut, story as SE, style as ST
from .profiles import PROFILES, PROJECT_ROOT, CLIPSMITH_ROOT, get_profile


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_head(repo: Path) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def load_engine(profile_id: str, runtime_spec_path: Path):
    """Import the engine scripts and bind them to the profile, in memory. Returns (modules, spec, aliases, words, sents, rules3)."""
    prof = get_profile(profile_id)
    sys.path[:0] = [str(PROJECT_ROOT), str(PROJECT_ROOT / "scripts")]
    import serhant_run as SR
    bind_profile(SR, prof)
    import serhant_prod_render as PR
    import serhant_diag_render as DR
    import engine_run as ER
    import engine_v3 as V3
    from clipcore import editorial as E
    SR.RUNTIME_SPEC = runtime_spec_path               # the production script writes this into runs/v33/serhant; keep it inside the version folder
    SR.bind()
    spec, aliases, words, sents, legacy, rules3 = SR.setup()
    spec["watermark"]["y_center_frac"] = prof["wm_y_center"]
    return dict(SR=SR, PR=PR, DR=DR, ER=ER, V3=V3, E=E), spec, aliases, words, sents, rules3


def bind_profile(SR, prof: dict) -> None:
    """Point the (frozen, unedited) pipeline module at a production profile, in memory only. The Serhant profile needs nothing: the module's own constants are already its inputs."""
    if not prof.get("dynamic"):
        return
    SR.EP_ID, SR.CAMPAIGN_KEY, SR.SOURCE, SR.SPEC_PATH = prof["episode_id"], prof["campaign_key"], prof["source_video"], prof["campaign_spec"]
    SR.PREPARED, SR.ASR_VARIANTS = prof["prepared"], prof.get("glossary") or {}
    SR.PLAN_BOUNDS = tuple(prof.get("plan_bounds") or SR.PLAN_BOUNDS)
    SR.NOTES, SR.BRIEF = prof.get("notes") or SR.NOTES, prof.get("brief") or SR.BRIEF
    if prof.get("out_root"):
        SR.OUT = Path(prof["out_root"])


def sentences_payload(profile_id: str, scratch: Path) -> dict:
    mods, spec, aliases, words, sents, rules3 = load_engine(profile_id, scratch / "runtime-spec.json")
    return {"profile": profile_id, "campaign_key": get_profile(profile_id)["campaign_key"], "aliases": aliases,
            "sentences": [{"k": k, "start": s["start"], "end": s["end"], "speaker": s["speaker"], "text": s["text"]} for k, s in enumerate(sents)]}


def render_version(req: dict, emit) -> dict:
    """``req`` is a validated request (see contract.validate_render_request). ``emit(dict)`` receives progress events."""
    t0 = time.perf_counter()
    prof = get_profile(req["profile"])
    out_dir: Path = req["out_dir"]
    out_dir.mkdir(parents=True, exist_ok=False)          # a version folder is written once
    (out_dir / "inputs").mkdir()
    (out_dir / "inputs" / "request.json").write_text(json.dumps({**req, "out_dir": str(out_dir)}, indent=1, default=str), encoding="utf-8")
    stage = "setup"
    emit({"event": "stage", "stage": "setup", "percent": 0})
    try:
        with contextlib.redirect_stdout(sys.stderr):      # engine code prints; stdout is reserved for JSON events
            mods, spec, aliases, words, sents, rules3 = load_engine(req["profile"], out_dir / "inputs" / "serhant-run-spec.json")
            s = req["spec"]
            try:
                plan = cut.plan_from_range(sents, s["start_k"], s["end_k"], s.get("payoff_k"), s.get("trim_start_s", 0.0), s.get("trim_end_s", 0.0))
            except cut.CutError as e:
                raise AdapterFailure("range_invalid", str(e), stage)
            text = " ".join(sents[k]["text"] for k in range(s["start_k"], s["end_k"] + 1))
            problems = mods["E"].ground(s["headline"], text, aliases)
            if problems:
                raise AdapterFailure("headline_not_grounded", "; ".join(problems)[:300], stage)
            plan["start_reason"] = plan["end_reason"] = f"app revision {req['request_id']}"
            dec = mods["DR"].decision_of({"plan": plan, "headline": s["headline"], "emphasis": s["emphasis"], "candidate_id": 0,
                                          "render_key": "v"}, sents, aliases, rules3)
            story = s.get("story") or None
            if story and story.get("cutaways"):
                bad = SE.verify_cutaways(story)
                if bad:
                    raise AdapterFailure("story_cutaway_files", "; ".join(bad), "render")
            engine_story = SE.to_engine(story) if story else None
            if engine_story:
                dec["story"] = engine_story                   # picked up by scripts/engine_run.render and passed to the fork (patch 11)
            preset_path = prof["presets"][req["preset"]]
            applied_style = {}
            if s.get("style"):
                try:
                    text, applied_style = ST.apply_style(preset_path.read_text(encoding="utf-8"), s["style"])
                except ST.StyleError as e:
                    raise AdapterFailure("style_unavailable", str(e), stage)
                preset_path = out_dir / "inputs" / "preset.yaml"
                preset_path.write_text(text, encoding="utf-8")
            mods["PR"].PRESET = preset_path
            render_aliases = dict(aliases)                    # caption word corrections reuse the engine's own glossary step: wrong spelling -> right spelling, timing kept
            for fx in s.get("caption_fixes") or []:
                render_aliases[fx["to"]] = [*render_aliases.get(fx["to"], []), fx["from"]]
            stage = "render"
            emit({"event": "stage", "stage": "render", "percent": 5, "plan": {k: plan[k] for k in ("start", "end", "duration", "first_line", "last_line")}})
            stop = threading.Event()
            poller = threading.Thread(target=_poll_progress, args=(out_dir / "engine" / "render" / "v" / "ep" / "progress.json", emit, stop), daemon=True)
            poller.start()
            try:
                card = mods["PR"].render_one("v", dec, words, render_aliases, spec, sents, out_dir / "engine", force=False)
            finally:
                stop.set()
                poller.join(timeout=3)
    except AdapterFailure:
        raise
    except Exception as e:
        raise AdapterFailure("engine_error", f"{type(e).__name__}: {str(e)[-600:]}", stage) from e
    stage = "register"
    emit({"event": "stage", "stage": "finalize", "percent": 95})
    src_mp4 = Path(card["path"])
    if not src_mp4.exists():
        raise AdapterFailure("no_output", f"the engine reported success but {src_mp4} does not exist", stage)
    if engine_story and not SE.story_reached_renderer(out_dir / "engine" / "render" / "v" / "ep" / "moments_final.json", engine_story):
        raise AdapterFailure("story_not_applied", "the renderer did not receive the Story Edit, so the file would be the plain clip; nothing was registered", "render")
    dst = out_dir / "clip.mp4"
    story_report = None
    if story and story.get("audio"):
        stage = "story_audio"
        emit({"event": "stage", "stage": "story_audio", "percent": 96})
        try:
            audio_meas = SE.mix(src_mp4, dst, story["audio"], float(card["duration_render_s"]))
        except SE.StoryError as e:
            raise AdapterFailure(e.code, e.message, stage)
        if audio_meas["video_md5_before"] != audio_meas["video_md5_after"]:
            raise AdapterFailure("story_audio_video_changed", "the audio step changed the video stream, which it must only copy", stage)
    else:
        audio_meas = None
        shutil.copyfile(src_mp4, dst)
    if story:
        ass_files = sorted((out_dir / "engine" / "render" / "v" / "ep" / "work").glob("*.story.ass"))
        story_report = {"requested": {k: story.get(k) for k in ("zooms", "graphics", "cutaways")}, "audio_requested": bool(story.get("audio")), "audio_measurement": audio_meas,
                        "renderer_story_ass": _rel(out_dir, ass_files[0]) if ass_files else None, "renderer_story_ass_sha256": sha256_file(ass_files[0]) if ass_files else None,
                        "music_used": [{k: story["audio"]["music"][k] for k in ("asset_id", "title", "sha256", "rights_state")}] if story.get("audio") and story["audio"].get("music") else [],
                        "sfx_used": [{k: e[k] for k in ("asset_id", "title", "sha256", "t", "db")} for e in (story.get("audio") or {}).get("sfx", [])]}
    erd = out_dir / "engine" / "render" / "v"
    preset = preset_path
    result = {
        "contract": CONTRACT, "status": "rendered", "request_id": req["request_id"], "profile": req["profile"],
        "mp4": "clip.mp4", "sha256": sha256_file(dst), "bytes": dst.stat().st_size, "duration_s": card["duration_render_s"],
        "plan": {k: plan[k] for k in ("start", "end", "duration", "start_k", "end_k", "payoff_k", "first_line", "last_line", "payoff_line", "trim_start_s", "trim_end_s", "speech_clipped")},
        "applied_style": applied_style, "caption_fixes": s.get("caption_fixes") or [],
        "headline": s["headline"], "emphasis": s["emphasis"], "preset": req["preset"], "preset_sha256": sha256_file(preset),
        "engine": {"project_head": _git_head(PROJECT_ROOT), "fork_head": _git_head(CLIPSMITH_ROOT)},
        "engine_dir": "engine/render/v",
        "artifacts": {"cards": "engine/render/v/cards.json", "visual": "engine/render/v/visual.json",
                      "moments": "engine/render/v/ep/moments_final.json", "effective_preset": "engine/render/v/clipper.effective.yaml",
                      "srt": _rel(out_dir, card.get("srt")), "ass": _rel(out_dir, card.get("ass"))},
        "wall_s": round(time.perf_counter() - t0, 1),
    }
    if story_report:
        result["story_edit"] = story_report
    (out_dir / "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    emit({"event": "stage", "stage": "done", "percent": 100})
    return result


def _rel(root: Path, p) -> str | None:
    if not p:
        return None
    try:
        return str(Path(p).resolve().relative_to(root.resolve())).replace("\\", "/")
    except ValueError:
        return None


def _poll_progress(path: Path, emit, stop: threading.Event) -> None:
    last = None
    while not stop.wait(1.0):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        key = (d.get("stage"), d.get("percent"))
        if key != last:
            last = key
            emit({"event": "engine_progress", "stage": d.get("stage"), "percent": d.get("percent")})


class AdapterFailure(Exception):
    def __init__(self, code: str, message: str, stage: str):
        super().__init__(f"{code}: {message}")
        self.code, self.message, self.stage = code, message, stage
