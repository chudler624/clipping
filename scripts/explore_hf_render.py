"""Exploratory Higgsfield production renders: campaign config + thin watermark layer (clipcore.campaign).
Stage 'render' : workdir, caption glossary fixes, moments with original hooks, Clipsmith render (campaign config).
Stage 'finish' : watermark overlay, deterministic verification, publication metadata, review folder.
Reads only the plan and the selection result. The 23 campaign moments are never opened here.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clipcore import e1_batch as B  # noqa: E402
from clipcore import e1_run as E  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EP = "hf20vc"
CAMPAIGN_YAML = ROOT / "config" / "clipsmith" / "campaign-higgsfield.yaml"


def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def merge_split_tokens(words: list[dict]) -> list[dict]:
    """The ASR splits '$10,000', 'R&D', '30-day', '40%', 'state-of-the-art' into separate caption words (shown as '$10 ,000',
    'R &D', '30 -day'). Join a word that starts with ',<digit>', '-' or '&' onto the previous word; timing spans both."""
    out: list[dict] = []
    for w in words:
        t = w["word"].strip()
        if out and re.match(r"^(,\d|-|&|%)", t):
            prev = out[-1]
            out[-1] = {**prev, "word": prev["word"].rstrip() + t, "end": w["end"]}
        else:
            out.append(w)
    return out


def apply_fixes(words: list[dict], fixes: list[dict]) -> list[dict]:
    """Replace token sequences (caption glossary: product/company names the ASR misspelled). Timing is kept: the
    replacement tokens share the span of the tokens they replace."""
    log = []
    i = 0
    out = []
    while i < len(words):
        hit = None
        for f in fixes:
            m = f["match"]
            if [norm(w["word"]) for w in words[i:i + len(m)]] == [norm(x) for x in m]:
                hit = f
                break
        if not hit:
            out.append(words[i])
            i += 1
            continue
        span = words[i:i + len(hit["match"])]
        t0, t1 = span[0]["start"], span[-1]["end"]
        rep = hit["replace"]
        step = (t1 - t0) / len(rep)
        trail = re.search(r"[^\w\s]+$", span[-1]["word"].strip())
        trail = trail.group(0) if trail else ""
        for k, r in enumerate(rep):
            if k == len(rep) - 1 and trail and not re.search(r"[^\w\s]$", r):
                r = r + trail  # keep the sentence punctuation after a replaced name
            out.append({**span[0], "word": r, "start": round(t0 + k * step, 3), "end": round(t0 + (k + 1) * step, 3)})
        log.append({"at_s": round(t0, 2), "from": " ".join(w["word"].strip() for w in span), "to": " ".join(rep)})
        i += len(hit["match"])
    apply_fixes.log = log
    return out


def stage_render(root: Path, plan: dict) -> None:
    cfg = E.E1Config(root=root, sources={}, arms=["D"], k=5)
    prod = root / EP / "production"
    work = B.make_arm_workdir(cfg.prepared(EP), prod / "ep")
    tr = json.loads((work / "transcript.json").read_text(encoding="utf-8"))
    log = []
    for seg in tr["segments"]:
        seg["words"] = merge_split_tokens(apply_fixes(seg["words"], plan["caption_fixes"]))
        log += apply_fixes.log
    (work / "transcript.json").write_text(json.dumps(tr), encoding="utf-8")
    (prod / "caption_fixes_applied.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    moments = [{"start": c["start"], "end": c["end"], "title": c["hook"], "headline": c["hook"]} for c in plan["clips"]]
    (work / "moments.json").write_text(json.dumps(moments, indent=1), encoding="utf-8")
    yaml_text = CAMPAIGN_YAML.read_text(encoding="utf-8")
    kw = ", ".join(json.dumps(k) for k in plan["caption_keywords"])
    yaml_text = yaml_text.replace("keywords: []", f"keywords: [{kw}]")
    (prod / "clipper.yaml").write_text(yaml_text, encoding="utf-8")
    E._unload_loaded()
    t0 = time.perf_counter()
    with ResourceMonitor(2.0, default_sampler) as mon:
        E._clipper(cfg, ["render", "ep", "--moments", "ep/moments.json"], prod)
    (prod / "render_timing.json").write_text(json.dumps({"wall_s": round(time.perf_counter() - t0, 1),
                                                        "resources": mon.summary()}, indent=1), encoding="utf-8")
    print("rendered in", round(time.perf_counter() - t0, 1), "s; caption fixes:", len(log), flush=True)


# ------------------------------------------------------------------ finish stage
import difflib  # noqa: E402
import subprocess  # noqa: E402

from clipcore import campaign as C  # noqa: E402

SPEC = C.load_spec(ROOT / "config" / "campaigns" / "higgsfield-20vc.json")
WM = C.watermark_path(SPEC, "instagram", ROOT)


def loudness(path: Path) -> dict:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    g = lambda pat: (re.search(pat, tail) or [None, None])[1]  # noqa: E731
    return {"integrated_lufs": float(g(r"I:\s+(-?[\d.]+) LUFS") or "nan"), "true_peak_dbtp": float(g(r"Peak:\s+(-?[\d.]+) dBFS") or "nan")}


def face_boxes(path: Path, step_s: float = 1.0) -> list[dict]:
    """Haar frontal-face boxes (full-frame coordinates) every ``step_s``; informational (Haar can miss or hallucinate)."""
    import cv2
    det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    out = []
    t = 0.2
    while t * fps < n - 1:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, fr = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(cv2.resize(fr, (540, 960)), cv2.COLOR_BGR2GRAY)
        faces = det.detectMultiScale(g, 1.1, 6, minSize=(60, 60))
        out.append({"t": round(t, 1), "faces": [[int(x * 2), int(y * 2), int(w * 2), int(h * 2)] for x, y, w, h in faces]})
        t += step_s
    cap.release()
    return out


def asr_check(clip: Path, caption_words: list[str]) -> dict:
    """Independent second transcription of the FINAL audio (large-v3-turbo + glossary prompt) vs the caption words."""
    sys.path.insert(0, str(ROOT))
    from tools import clipper as CL
    CL.prepare_environment()
    from faster_whisper import WhisperModel
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout  # decoded here: this venv's PyAV is too old for faster-whisper's own decoder
    audio = np.frombuffer(raw, dtype=np.float32)
    if "model" not in asr_check.__dict__:
        asr_check.model = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
    prompt = "Higgsfield, 20VC, Harry Stebbings, Alex Mashrabov, OpenAI, Anthropic, Cursor, AppLovin, agentic, Nvidia, Google, R&D, SaaS."
    segs, _ = asr_check.model.transcribe(audio, language="en", beam_size=5, initial_prompt=prompt, condition_on_previous_text=False)
    heard = " ".join(s.text.strip() for s in segs)
    a = [norm(w) for w in caption_words if norm(w)]
    b = [norm(w) for w in heard.split() if norm(w)]
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    diffs = [{"caption": " ".join(a[i1:i2]), "asr": " ".join(b[j1:j2])} for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"]
    return {"word_agreement": round(sm.ratio(), 3), "caption_words": len(a), "asr_words": len(b), "differences": diffs, "asr_text": heard}


def contact_sheet(clip: Path, out: Path, dur: float) -> None:
    times = [0.4, 1.5, 3.2, dur * 0.35, dur * 0.7, dur - 1.0, dur - 0.1]
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for t in times:
        cmd += ["-ss", f"{t:.2f}", "-i", str(clip)]
    fg = "".join(f"[{i}:v]scale=270:-1[s{i}];" for i in range(len(times))) + "".join(f"[s{i}]" for i in range(len(times))) + f"hstack={len(times)}"
    subprocess.run(cmd + ["-filter_complex", fg, "-frames:v", "1", str(out)], check=True)


def stage_finish(root: Path, plan: dict) -> None:
    prod = root / EP / "production"
    clips_dir = prod / "ep" / "clips"
    rendered = sorted(clips_dir.glob("*.mp4"))
    if len(rendered) != len(plan["clips"]):
        raise SystemExit(f"expected {len(plan['clips'])} rendered clips, found {len(rendered)}")
    final = prod / "final"
    final.mkdir(exist_ok=True)
    tr = json.loads((prod / "ep" / "transcript.json").read_text(encoding="utf-8"))
    words = [w for s in tr["segments"] for w in s["words"]]
    report = []
    for c, src in zip(plan["clips"], rendered):
        n = c["n"]
        slug = re.sub(r"[^a-z0-9]+", "-", c["hook"].lower()).strip("-")[:40]
        dst = final / f"{n:02d}_{slug}.mp4"
        t0 = time.perf_counter()
        box = C.apply_watermark(src, dst, WM, SPEC)
        info = C.probe(dst)
        wmres = C.watermark_presence(dst, WM, box, step_s=0.5)
        faces = face_boxes(dst)
        W, H = info["w"], info["h"]
        hook_zone = (0, int(0.10 * H), W, int(0.24 * H) - int(0.10 * H))
        face_hits = [f["t"] for f in faces if any(C.overlap(tuple(b), box) for b in f["faces"])]
        hook_hits = [f["t"] for f in faces if f["t"] <= 3.5 and any(C.overlap(tuple(b), hook_zone) for b in f["faces"])]
        cw = [w["word"].strip() for w in words if c["start"] - 0.05 <= w["start"] < c["end"]]
        asr = asr_check(dst, cw)
        contact_sheet(dst, final / f"{n:02d}_contact.png", info["duration"])
        ig = C.build_caption(SPEC, "instagram", c["ig_text"])
        yt_title, yt_desc = C.build_youtube(SPEC, c["yt_title"], c["yt_text"])
        report.append({"n": n, "file": str(dst), "pick_id": c["pick_id"], "source_start_s": c["start"], "source_end_s": c["end"],
                       "model_window": [c["model_start"], c["model_end"]], "boundary_note": c["boundary_note"],
                       "duration_s": round(info["duration"], 2), "size": f"{W}x{H}", "has_audio": info["has_audio"],
                       "duration_problems": C.check_duration(SPEC, info["duration"]),
                       "watermark": wmres, "watermark_in_corner": C.in_corner(*box, W, H),
                       "face_overlaps_watermark_at_s": face_hits, "face_in_hook_zone_at_s": hook_hits,
                       "faces_detected_samples": sum(1 for f in faces if f["faces"]), "face_samples": len(faces),
                       "loudness": loudness(dst), "caption_check": {"instagram": C.check_caption(SPEC, "instagram", ig),
                       "youtube_desc": C.check_caption(SPEC, "youtube", yt_desc)}, "asr_check": asr,
                       "hook": c["hook"], "instagram_caption": ig, "youtube_title": yt_title, "youtube_description": yt_desc,
                       "finish_s": round(time.perf_counter() - t0, 1)})
        print("finished", dst.name, flush=True)
    (prod / "verification.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--stage", choices=["render", "finish"], required=True)
    a = ap.parse_args(argv)
    root = a.root.resolve()
    plan = json.loads((root / EP / "production_plan.json").read_text(encoding="utf-8"))
    if a.stage == "render":
        stage_render(root, plan)
    else:
        stage_finish(root, plan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
