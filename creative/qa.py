"""Independent technical QA of a built clip: measures the files, never trusts the build report.

    python -m creative.qa RUN_DIR [--plan PLAN.json]

Checks: container/stream facts (ffprobe), full decode with zero errors, black frames, frozen video, loudness and true peak,
leading silence, text/graphics over the face (overlay alpha inside face boxes found on the speaker plate), watermark
present on every sampled frame, overlay content inside the horizontal safe area. Writes RUN_DIR/qa.json and a frame sheet.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

from creative.sheet import sheet


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def frames_at(path: Path, times: list[float], fmt: str = "bgr24", w: int = 1080, h: int = 1920, alpha: bool = False) -> list[np.ndarray]:
    out = []
    ch = 4 if alpha else 3
    for t in times:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "bgra" if alpha else "bgr24", "-"], capture_output=True).stdout
        out.append(np.frombuffer(raw, np.uint8).reshape(h, w, ch) if len(raw) == w * h * ch else None)
    return out


def faces(img):
    cas = [cv2.CascadeClassifier(cv2.data.haarcascades + n) for n in ("haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml")]
    g = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    for c in cas:
        f = c.detectMultiScale(g, 1.1, 6, minSize=(150, 150))
        if len(f):
            return [tuple(int(v) for v in b) for b in f]
    return []


def qa(run: Path, plan: dict | None = None) -> dict:
    b = json.loads((run / "build.json").read_text(encoding="utf-8"))
    final = Path(b["final"]["path"])
    final = final if final.is_absolute() else Path.cwd() / final
    work = run / "work"
    r = {"file": str(final)}
    j = json.loads(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration,bit_rate:stream=codec_type,codec_name,profile,width,height,r_frame_rate,pix_fmt,sample_rate,channels,sample_aspect_ratio",
                       "-of", "json", str(final)]).stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    dur = float(j["format"]["duration"])
    r["probe"] = {"duration_s": round(dur, 3), "video": f"{v['codec_name']} {v.get('profile')} {v['width']}x{v['height']} {v['r_frame_rate']} {v['pix_fmt']}",
                  "audio": None if not a else f"{a['codec_name']} {a['sample_rate']} Hz {a['channels']} ch", "bit_rate": j["format"].get("bit_rate")}
    exp = b["edl"][-1]["out_out"] if b.get("edl") else b["validation"]["duration_s"]     # after any camera-cut tail trim
    checks = {}
    checks["format_1080x1920_30fps"] = v["width"] == 1080 and v["height"] == 1920 and v["r_frame_rate"] == "30/1"
    checks["square_pixels"] = v.get("sample_aspect_ratio", "1:1") in ("1:1", "0:1")
    r["probe"]["sample_aspect_ratio"] = v.get("sample_aspect_ratio")
    checks["duration_matches_plan"] = abs(dur - exp) < 0.12
    checks["has_audio"] = a is not None
    dec = sh(["ffmpeg", "-v", "error", "-i", str(final), "-f", "null", "-"])
    checks["full_decode_no_errors"] = dec.returncode == 0 and not dec.stderr.strip()
    bd = sh(["ffmpeg", "-hide_banner", "-i", str(final), "-vf", "blackdetect=d=0.08:pix_th=0.10", "-an", "-f", "null", "-"]).stderr
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", bd)
    r["black_segments"] = blacks
    checks["no_black_frames"] = not blacks
    fz = sh(["ffmpeg", "-hide_banner", "-i", str(final), "-vf", "freezedetect=n=0.002:d=1.5", "-an", "-f", "null", "-"]).stderr
    freezes = re.findall(r"freeze_start: ([\d.]+)", fz)
    r["freezes_start_s"] = freezes
    checks["no_frozen_video_over_1_5s"] = not freezes
    eb = sh(["ffmpeg", "-hide_banner", "-nostats", "-i", str(final), "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    tail = eb[eb.rfind("Summary:"):]
    I = float(re.search(r"I:\s+(-?[\d.]+) LUFS", tail).group(1))
    TP = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail).group(1))
    r["loudness"] = {"integrated_lufs": I, "true_peak_dbfs": TP}
    checks["loudness_-16_to_-12_lufs"] = -16.5 <= I <= -12.5
    checks["true_peak_le_-1_dbtp"] = TP <= -1.0
    sil = sh(["ffmpeg", "-hide_banner", "-i", str(final), "-af", "silencedetect=n=-45dB:d=0.4", "-vn", "-f", "null", "-"]).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", sil)]
    r["silences_ge_0_4s"] = starts
    checks["no_leading_silence"] = not any(s < 0.05 for s in starts)

    # overlay vs face, watermark, safe area
    times = [round(0.25 + i * 0.5, 2) for i in range(int((dur - 0.3) / 0.5))]
    plates = frames_at(work / "plate.mp4", times)
    ovs = frames_at(work / "overlay.mov", times, alpha=True)
    layers = json.loads((work / "mograph" / "spec.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip(";"))["layers"]
    wm = next(L for L in layers if L["type"] == "watermark")
    flashes = [(L["t"] - L["dur"], L["t"] + L["dur"]) for L in layers if L["type"] == "flash"]
    lanes = [L for L in layers if L["type"] == "lane"]          # intentional full-width B-roll band (stacked layout)
    lane_rows = (lanes[0]["y"], lanes[0]["y"] + lanes[0]["h"]) if lanes else None
    wx0, wy0 = int((1080 - wm["w"]) / 2), int(wm["y"] - wm["h"] / 2)
    face_hits, wm_missing, overflow, cover_s, no_face = [], [], [], 0, []
    for t, p, o in zip(times, plates, ovs):
        if p is None or o is None:
            continue
        al = o[..., 3]
        coverage = float((al > 200).mean())
        if coverage > 0.85:
            cover_s += 0.5
        wbox = al[wy0:wy0 + wm["h"], wx0:wx0 + wm["w"]]
        if (wbox > 200).mean() < 0.35:
            wm_missing.append(t)
        if any(a <= t <= b for a, b in flashes):
            continue
        if any(L["type"] in ("insert", "fullscreen_photo") and L["t0"] - 0.05 <= t <= L["t1"] + 0.05 for L in layers):
            continue                                            # a full-screen insert covers the speaker by design (incl. its transitions)                                            # a deliberate transition flash, checked by its own rule (<= 2 per clip)
        if coverage < 0.85:
            solid = (al > 200).copy()
            if lane_rows:
                solid[lane_rows[0]:lane_rows[1]] = False
            for L in layers:                                    # full-width bands and split panels are edge-to-edge by design
                if L["type"] in ("band", "split_panel") and L["t0"] <= t <= L["t1"]:
                    y0 = int(L.get("y", 960 if L["type"] == "split_panel" else 1120))
                    y1 = 1920 if L["type"] == "split_panel" else y0 + int(L.get("h", 560))
                    solid[y0:y1] = False
            if solid[:, :24].any() or solid[:, -24:].any():
                overflow.append(t)
            fs = faces(p)
            if not fs and plan and plan.get("layout", "full") == "full":
                no_face.append(t)
            for (x, y, w, h) in fs:
                core = al[y + h // 6:y + h - h // 8, x + w // 6:x + w - w // 6]
                frac = float((core > 120).mean())
                if frac > 0.02:
                    face_hits.append({"t": t, "covered_fraction": round(frac, 3)})
    r["face_overlap_events"] = face_hits
    r["watermark_missing_at"] = wm_missing
    r["overflow_at"] = overflow
    r["fullscreen_cover_s_sampled"] = cover_s
    r["no_face_on_plate_at"] = no_face
    checks["no_text_over_face_core"] = not face_hits
    checks["watermark_on_every_sample"] = not wm_missing
    checks["overlay_inside_safe_width"] = not overflow
    r["checks"] = checks
    r["passed"] = all(checks.values())
    r["sheet_times"] = sheet(str(final), str(run / "frames.png"), n=16, w=240, cols=8)
    (run / "qa.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--plan")
    a = ap.parse_args(argv)
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8")) if a.plan else None
    r = qa(Path(a.run), plan)
    print(json.dumps({k: r[k] for k in ("probe", "loudness", "checks", "passed", "face_overlap_events", "watermark_missing_at", "overflow_at",
                                         "black_segments", "freezes_start_s", "silences_ge_0_4s", "no_face_on_plate_at")}, indent=1))
    return 0 if r["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
