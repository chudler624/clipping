"""verify-version: independently re-measure a rendered MP4 and classify the results. Read-only on the engine folder; writes one JSON file."""
from __future__ import annotations
import contextlib, json, re, subprocess, sys, time
from pathlib import Path
from . import CONTRACT
from .checks import build_checks
from .profiles import PROFILES, PROJECT_ROOT, get_profile
from .render import load_engine, sha256_file


def ffprobe(mp4: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4)], capture_output=True, text=True, timeout=60)
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), {})
    num, _, den = (v.get("avg_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else None
    return {"width": v.get("width"), "height": v.get("height"), "fps": round(fps, 3) if fps else None, "vcodec": v.get("codec_name"),
            "acodec": a.get("codec_name"), "duration_s": round(float(d.get("format", {}).get("duration", 0)), 3)}


def _first_cue(srt: Path) -> str | None:
    if not srt or not srt.exists():
        return None
    blocks = re.split(r"\r?\n\r?\n", srt.read_text(encoding="utf-8", errors="replace").strip())
    if not blocks:
        return None
    lines = blocks[0].splitlines()
    return " ".join(lines[2:]) if len(lines) >= 3 else None


def verify_version(req: dict, emit) -> dict:
    t0 = time.perf_counter()
    prof = get_profile(req["profile"])
    mp4, ed, exp = req["mp4"], req["engine_dir"], req["expected"]
    out_file = req["out_file"]
    out_file.parent.mkdir(parents=True, exist_ok=True)
    emit({"event": "stage", "stage": "measure", "percent": 10})
    with contextlib.redirect_stdout(sys.stderr):
        wmb = exp.get("watermark")
        mods, spec, aliases, words, sents, rules3 = load_engine(req["profile"], out_file.parent / "runtime-spec.json", wmb)
        from clipcore import campaign as C, deliverable as D
        card = json.loads((ed / "cards.json").read_text(encoding="utf-8"))[0]
        probe = ffprobe(mp4)
        gate = D.check(mp4, expected_s=float(card["duration_render_s"]), spec=D.export_spec({**spec, "duration_s": [0, 1e9]}))
        emit({"event": "stage", "stage": "watermark", "percent": 40})
        if wmb and wmb.get("treatment") == "none":
            # a version rendered without a watermark: prove nothing was drawn. The export copied the video stream; its hash must equal the renderer's own output's
            from .render import video_md5
            pres = {"ok": None, "applicable": False, "treatment": "none", "present_frames": 0, "frames": 0, "video_md5_final": video_md5(mp4),
                    "video_md5_engine_render": (card.get("watermark_presence") or {}).get("video_md5_engine_render")}
        else:
            wm = C.watermark_path(spec, "instagram", PROJECT_ROOT)
            pres = C.watermark_presence(mp4, wm, tuple(card["watermark_box"]))
        emit({"event": "stage", "stage": "loudness", "percent": 70})
        loud = mods["ER"].loudness(mp4)
    vis_all = json.loads((ed / "visual.json").read_text(encoding="utf-8")) if (ed / "visual.json").exists() else {}
    vis = next(iter(vis_all.values()), {"problems": [], "watermark_in_ui_zone": []})
    ass = Path(card.get("ass", ""))
    ass_text = ass.read_text(encoding="utf-8", errors="replace") if ass.exists() else ""
    srt_p = Path(card["srt"]) if card.get("srt") else None
    srt_text = re.sub(r"^\d+\s*$|^\d\d:\d\d:\d\d[,.]\d+ --> .*$", " ", srt_p.read_text(encoding="utf-8", errors="replace"), flags=re.M) if srt_p and srt_p.exists() else None
    moments = json.loads((ed / "ep" / "moments_final.json").read_text(encoding="utf-8"))[0]
    text = " ".join(sents[k]["text"] for k in range(exp["start_k"], exp["end_k"] + 1)) if "start_k" in exp else ""
    hp = mods["E"].ground(exp["headline"], text, aliases) if exp.get("headline") and text else []
    m = {"probe": probe, "gate": {"ok": gate["ok"], "problems": gate["problems"]},
         "watermark": {"ok": pres.get("ok"), "present_frames": pres.get("present_frames"), "frames": pres.get("frames"), "applicable": pres.get("applicable", True),
                       "treatment": pres.get("treatment", "mark"), "video_md5_final": pres.get("video_md5_final"), "video_md5_engine_render": pres.get("video_md5_engine_render")},
         "loudness": loud, "visual": vis, "clipsmith_qa": card.get("clipsmith_qa", {"ok": False, "problems": ["missing"]}),
         "headline_problems": hp, "ass_text": ass_text, "srt_text": srt_text, "first_cue": _first_cue(Path(card["srt"])) if card.get("srt") else None,
         "moments": {"start": float(moments["start"]), "end": float(moments["end"])}}
    res = build_checks(m, exp, req.get("prefs") or {})
    result = {"contract": CONTRACT, "status": "verified", "request_id": req["request_id"], "mp4": str(mp4), "sha256": sha256_file(mp4),
              "verified_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "wall_s": round(time.perf_counter() - t0, 1),
              "method": "ffprobe + clipcore.deliverable.check + watermark_presence + ebur128 re-measured on this file; visual layout read from the engine's visual_check of this file",
              **res}
    out_file.write_text(json.dumps(result, indent=1), encoding="utf-8")
    emit({"event": "stage", "stage": "done", "percent": 100})
    return result
