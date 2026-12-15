"""Manual-range visual drafts: a clip cut from an authorised source by a range the OWNER (or the person operating the app) chose, with a fresh on-screen text hook.

The automatic pipeline finds moments in SPEECH (transcript -> candidates -> model). Footage with no speech (a silent product film, a music video) gives it nothing to work with, so this is
a separate, clearly labelled path: the range is a manual choice and is recorded as one ("manual_range"), never presented as automatic discovery.

Rendering is plain FFmpeg: seek to the range, burn ONE caption (the hook) with libass, keep the source's own pixels and audio otherwise. Nothing else is composited: there is no overlay input,
no watermark, no logo. Verification re-measures the finished file (probe, decode gate, loudness) and proves "nothing else was added" with a per-frame PSNR comparison against the source after the
hook has gone. Nothing here approves, posts or submits anything."""
from __future__ import annotations
import hashlib, json, re, shutil, subprocess, textwrap
from pathlib import Path
from sqlalchemy import select
from . import models as M, watermark as WM
from .services import audit, canon, new_id, sha256_file

PROFILE = "manual-range"
HOOK_MAX_CHARS = 70
MIN_PSNR_DB = 36.0                                  # after the hook has gone, every frame must match the source this closely


class DraftError(Exception):
    def __init__(self, code: str, message: str, **detail):
        super().__init__(message)
        self.code, self.message, self.detail = code, message, detail


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(cwd) if cwd else None)


def probe(path: Path) -> dict:
    r = _run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], timeout=60)
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), {})
    num, _, den = (v.get("avg_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else None
    return {"width": v.get("width"), "height": v.get("height"), "fps": round(fps, 3) if fps else None, "vcodec": v.get("codec_name"), "acodec": a.get("codec_name"),
            "audio_channels": a.get("channels"), "audio_rate": a.get("sample_rate"), "duration_s": round(float(d.get("format", {}).get("duration", 0)), 3), "streams": len(d.get("streams", []))}


def wrap_hook(text: str, width: int = 24) -> str:
    lines = textwrap.wrap(text, width=width, break_long_words=False)[:3]
    return "\\N".join(x.replace("{", "(").replace("}", ")").replace("\\", "") for x in lines)


def ass_text(hook: str, hook_end_s: float, *, font_size: int = 70, margin_v: int = 290) -> str:
    """One caption, bottom-centre inside the platform-safe lower area, fading in at 0 s and out at ``hook_end_s``. The hook is data: braces and backslashes are stripped so it cannot inject ASS commands."""
    def ts(t: float) -> str:
        return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"
    return ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n"
            "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            f"Style: Hook,Arial,{font_size},&H00FFFFFF,&H000000FF,&H00202020,&H80000000,1,0,0,0,100,100,0,0,1,5,2,2,90,90,{margin_v},1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
            f"Dialogue: 0,{ts(0.0)},{ts(hook_end_s)},Hook,,0,0,0,,{{\\fad(120,300)}}{wrap_hook(hook)}\n")


def clean_inputs(source: M.Source, start_s, end_s, hook: str, hook_end_s) -> dict:
    if not source.authorized:
        raise DraftError("not_authorized", "This source is not confirmed as authorised footage, so no draft can be made from it.")
    if not Path(source.path).is_file():
        raise DraftError("source_missing", "The registered source file is no longer at its path.")
    dur = float(source.duration_s or 0)
    for n, v in (("start", start_s), ("end", end_s), ("hook end", hook_end_s)):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise DraftError("bad_range", f"{n} must be a number of seconds.")
    if not (0 <= start_s < end_s <= dur + 0.05):
        raise DraftError("bad_range", f"The range must lie inside the source (0 to {dur:.1f} s) and end after it starts.")
    h = re.sub(r"[\x00-\x1f\x7f]", " ", hook or "").strip()
    if not (3 <= len(h) <= HOOK_MAX_CHARS):
        raise DraftError("bad_hook", f"The hook must be 3 to {HOOK_MAX_CHARS} characters of plain text.")
    if not (0.5 <= hook_end_s <= 6) or hook_end_s >= end_s - start_s:
        raise DraftError("bad_hook", "The hook must stay on screen between 0.5 and 6 seconds and end before the clip does.")
    return {"start_s": float(start_s), "end_s": min(float(end_s), dur), "hook": h, "hook_end_s": float(hook_end_s)}


# ---------------------------------------------------------------------------------------------------------------------------- render + verify
def render(source_path: Path, out_dir: Path, start_s: float, end_s: float, hook: str, hook_end_s: float) -> dict:
    out_dir.mkdir(parents=True, exist_ok=False)
    (out_dir / "hook.ass").write_text(ass_text(hook, hook_end_s), encoding="utf-8")
    dst = out_dir / "clip.mp4"
    whole = start_s <= 0.01
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{start_s:.3f}", "-t", f"{end_s - start_s:.3f}", "-i", str(source_path), "-map", "0:v:0", "-map", "0:a:0?",
           "-vf", "subtitles=hook.ass,format=yuv420p", "-r", "30", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
           *(["-c:a", "copy"] if whole and probe(source_path)["acodec"] == "aac" and abs((end_s - start_s) - probe(source_path)["duration_s"]) < 0.1 else ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]),
           "-map_chapters", "-1", "-map_metadata", "-1", "-dn", "-sn", "-movflags", "+faststart", "clip.mp4"]
    r = _run(cmd, cwd=out_dir)
    if r.returncode or not dst.is_file():
        raise DraftError("render_failed", "FFmpeg could not render the draft: " + (r.stderr or "")[-400:])
    return {"cmd": [c for c in cmd], "filtergraph": cmd[cmd.index("-vf") + 1], "mp4": str(dst)}


def psnr_per_frame(out_mp4: Path, source: Path, start_s: float, dur: float, work: Path) -> list[float]:
    stats = work / "psnr.txt"
    r = _run(["ffmpeg", "-v", "error", "-i", str(out_mp4), "-ss", f"{start_s:.3f}", "-t", f"{dur:.3f}", "-i", str(source), "-lavfi",
              "[0:v]settb=AVTB,setpts=PTS-STARTPTS,fps=30[a];[1:v]settb=AVTB,setpts=PTS-STARTPTS,fps=30[b];[a][b]psnr=stats_file=psnr.txt", "-f", "null", "-"], cwd=work)
    if r.returncode or not stats.is_file():
        raise DraftError("verify_failed", "Frame comparison failed: " + (r.stderr or "")[-300:])
    vals = []
    for ln in stats.read_text().splitlines():
        m = re.search(r"psnr_avg:(inf|[\d.]+)", ln)
        if m:
            vals.append(99.0 if m.group(1) == "inf" else float(m.group(1)))
    return vals


def loudness(path: Path) -> dict:
    r = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"], timeout=300)
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    return {"lufs": float(i[-1]) if i else None, "true_peak_dbtp": float(tp[-1]) if tp else None}


def verify(source: Path, out_dir: Path, rendered: dict, start_s: float, end_s: float, hook_end_s: float, *, disclosure_chosen: bool) -> dict:
    """Independent re-measurement of the finished file. Returns {checks, summary, measurements}; every claim is measured on this file, nothing is inferred."""
    from clipcore import deliverable as D
    mp4 = Path(rendered["mp4"])
    p = probe(mp4)
    expected = end_s - start_s
    gate = D.check(mp4, expected_s=expected, spec=D.export_spec({"export": {"width": 1080, "height": 1920, "fps": 30}, "duration_s": [0, 1e9]}))
    ps = psnr_per_frame(mp4, source, start_s, expected, out_dir)
    hook_frames = int(hook_end_s * 30) + 3
    after = ps[hook_frames:]
    during = ps[: max(1, int(hook_end_s * 30) - 3)]
    nothing_added = bool(after) and min(after) >= MIN_PSNR_DB
    hook_visible = bool(during) and min(during) < MIN_PSNR_DB and sum(1 for x in during if x < MIN_PSNR_DB) >= max(1, len(during) // 2)
    loud = loudness(mp4)
    fmt = []
    if (p["width"], p["height"]) != (1080, 1920): fmt.append(f"size {p['width']}x{p['height']} (expected 1080x1920)")
    if p["vcodec"] != "h264": fmt.append(f"video codec {p['vcodec']}")
    if not p["acodec"]: fmt.append("no audio track")
    if p["fps"] is None or not (29.0 <= p["fps"] <= 31.0): fmt.append(f"frame rate {p['fps']}")

    def c(cid, title, sev, status, detail, ev=None):
        return {"id": cid, "title": title, "severity": sev, "status": status, "detail": detail, "evidence": ev or {}}
    checks = [
        c("media.format", "Vertical 1080x1920, H.264 with audio", "mandatory", "fail" if fmt else "pass", "; ".join(fmt) or "1080x1920, H.264, audio present, about 30 fps", {"probe": p}),
        c("file.gate", "Final-file gate (container, timestamps, decode)", "mandatory", "pass" if gate.get("ok") else "fail", "passed" if gate.get("ok") else "; ".join(f"{x.get('check')}: {x.get('problem')}" for x in gate.get("problems", []))[:400], {"problems": gate.get("problems", [])}),
        c("duration.matches", "File duration matches the chosen range", "mandatory", "pass" if abs(p["duration_s"] - expected) <= 0.35 else "fail", f"file {p['duration_s']:.2f} s, range {expected:.2f} s", {"file_s": p["duration_s"], "range_s": expected}),
        c("watermark.present", "Watermark treatment of this file", "advisory", "not_applicable" if nothing_added else "warn",
          (f"No watermark was added. Rendering used one caption only (no overlay input); every frame after the hook matches the source at {min(after):.1f} dB or better (PSNR), so nothing else was drawn. "
           "Branding that is part of the source footage is a separate matter." if nothing_added else "Could not prove that nothing but the hook was added to the video."),
          {"applicable": False, "treatment": "none", "psnr_min_after_hook_db": min(after) if after else None, "frames_compared_after_hook": len(after), "threshold_db": MIN_PSNR_DB, "filtergraph": rendered["filtergraph"]}),
        c("text.hook_window", "A fresh text hook is on screen in the first 2 seconds", "advisory", "pass" if hook_visible and hook_end_s >= 1.0 else "fail",
          f"Frames in the first {hook_end_s:g} s differ from the source where the hook is drawn (lowest PSNR {min(during):.1f} dB); the hook ends at {hook_end_s:g} s." if hook_visible else "The hook was not detected in the opening frames.",
          {"hook_end_s": hook_end_s, "psnr_min_during_hook_db": min(during) if during else None}),
        c("audio.loudness", "Loudness near -14 LUFS, true peak at or below -1 dBTP", "advisory", "pass" if (loud["lufs"] is not None and -16 <= loud["lufs"] <= -12 and (loud["true_peak_dbtp"] or -99) <= -1.0) else "warn",
          f"{loud['lufs']} LUFS, {loud['true_peak_dbtp']} dBTP (the source's own audio, not remixed)", loud),
        c("source.range", "Moment chosen by hand, not found by automatic discovery", "advisory", "warn",
          "The automatic pipeline finds moments in speech and this footage has none, so the range was chosen manually. Judge whether it works as a clip."),
        c("disclosure.overlay", "Paid-promotion disclosure overlay in the first seconds", "advisory", "warn" if not disclosure_chosen else "unchecked",
          "No disclosure wording is chosen for this campaign, so none was drawn (the app does not invent one). Choose the wording; a new version is rendered with it." if not disclosure_chosen else "Not part of a manual-range draft yet: add the chosen wording before posting."),
    ]
    mand = [x for x in checks if x["severity"] == "mandatory" and x["status"] == "fail"]
    return {"checks": checks, "summary": {"mandatory_failed": len(mand), "approvable": not mand}, "probe": p,
            "measurements": {"psnr_frames": len(ps), "psnr_min_after_hook_db": min(after) if after else None, "psnr_min_during_hook_db": min(during) if during else None, "loudness": loud}}


# ---------------------------------------------------------------------------------------------------------------------------- queue + register
def queue(session, settings, campaign_id: str, source_id: str, start_s, end_s, hook: str, hook_end_s=2.6, label: str = "") -> dict:
    src = session.get(M.Source, source_id)
    if not session.get(M.Campaign, campaign_id) or not src or src.campaign_id != campaign_id:
        raise DraftError("not_found", "No such campaign or source.")
    inp = clean_inputs(src, start_s, end_s, hook, hook_end_s)
    from .services import enqueue_job
    vid = new_id("ver")
    key = f"visual:{source_id}:{inp['start_s']:.2f}:{inp['end_s']:.2f}:{hashlib.sha1(inp['hook'].encode()).hexdigest()[:8]}"
    j = enqueue_job(session, kind="visual_draft", resource="cpu", key=key, subject=("source", source_id), priority=10, max_attempts=1,
                    payload={"campaign_id": campaign_id, "source_id": source_id, "version_id": vid, **inp, "label": (label or "")[:80]})
    audit(session, "visual_draft.queued", "source", source_id, {"job_id": j.id, **inp})
    return {"job_id": j.id, "version_id": vid, **inp, "method": "manual range"}


def run_job(session_factory, settings, p: dict, emit=lambda *a, **k: None) -> dict:
    """Render, verify and register one draft. Called by the worker. Returns the registered ids."""
    from .db import session_scope
    from .services import register_version, record_checks
    with session_scope(session_factory) as s:
        src = s.get(M.Source, p["source_id"])
        inp = clean_inputs(src, p["start_s"], p["end_s"], p["hook"], p["hook_end_s"])
        src_path, src_sha = Path(src.path), src.sha256
        camp = s.get(M.Campaign, p["campaign_id"])
        from . import disclosure as D
        chosen = bool(D.current_choice(s, camp.id).get("text"))
    if sha256_file(src_path) != src_sha:
        raise DraftError("source_changed", "The source file no longer matches the hash recorded when it was registered, so nothing was rendered.")
    out_dir = settings.versions_dir / p["version_id"]
    rendered = render(src_path, out_dir, inp["start_s"], inp["end_s"], inp["hook"], inp["hook_end_s"])
    ver = verify(src_path, out_dir, rendered, inp["start_s"], inp["end_s"], inp["hook_end_s"], disclosure_chosen=chosen)
    mp4 = Path(rendered["mp4"])
    sha = sha256_file(mp4)
    (out_dir / "verification.json").write_text(json.dumps({"source_sha256": src_sha, "output_sha256": sha, **ver, "render": rendered}, indent=1), encoding="utf-8")
    with session_scope(session_factory) as s:
        from .production import next_code
        clip = M.Clip(id=new_id("clp"), campaign_id=p["campaign_id"], source_id=p["source_id"], code=next_code(s, p["campaign_id"]), role="main",
                      note=f"Manual range draft ({inp['start_s']:g}-{inp['end_s']:g} s of the source). The range was chosen by hand: automatic discovery found no speech to work from.")
        s.add(clip); s.flush()
        spec = {"start_k": 0, "end_k": 0, "payoff_k": None, "headline": inp["hook"], "emphasis": [], "watermark": {"treatment": "none"}, "disclosure": {"overlay_text": None},
                "manual_range": {"start_s": inp["start_s"], "end_s": inp["end_s"], "hook_end_s": inp["hook_end_s"], "method": "manual", "source_sha256": src_sha}}
        v = register_version(s, clip_id=clip.id, version_id=p["version_id"], kind="import", parent_version_id=None, spec=spec, preset="manual-hook", profile=PROFILE, mp4_path=str(mp4), engine_dir=str(out_dir),
                             sha256=sha, nbytes=mp4.stat().st_size, duration_s=ver["probe"]["duration_s"], source_start=inp["start_s"], source_end=inp["end_s"],
                             meta={"method": "manual_range", "manual_range": spec["manual_range"], "render": {"filtergraph": rendered["filtergraph"], "ffmpeg": "libx264 crf 17"}, "probe": ver["probe"],
                                   "measurements": ver["measurements"], "watermark": {"treatment": "none"}, "change_note": "Manual-range draft with a text hook; not found by automatic discovery."})
        record_checks(s, v.id, ver["checks"], sha256=sha)
        audit(s, "visual_draft.registered", "version", v.id, {"clip": clip.id, "sha256": sha, "source_sha256": src_sha})
        return {"clip_id": clip.id, "code": clip.code, "version_id": v.id, "sha256": sha, "summary": ver["summary"]}
