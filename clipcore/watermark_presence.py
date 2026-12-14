"""Watermark presence for any campaign watermark (not only a lime banner).

The watermark's SOLID pixels (alpha >= 0.5; faint anti-aliased edges are ignored) must look like the watermark in the exported frame at the
watermark box. A pixel with alpha a shows a*wm + (1-a)*background, and the background is unknown, so the test is an interval per channel:
[a*wm - TOL, a*wm + (1-a)*255 + TOL]. Sampled every ``step_s`` seconds including the first and last frame. A caption, headline or graphic over the watermark lowers
the match. Deterministic; says nothing about legibility of the watermark text, which stays a human judgement.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

PROBE_W = 160
ALPHA_MIN = 128
TOL = 24                 # per-channel slack for scaling and video compression
NEED = 0.82              # calibrated on the Serhant exports: own watermark 0.855-0.903, other platform's 0.73-0.80, no watermark 0.13-0.18


def _raw(cmd: list[str]) -> bytes:
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-300:].decode(errors='replace')}")
    return r.stdout


def opaque_indices(rgba: bytes, n: int) -> list[int]:
    return [i for i in range(n) if rgba[i * 4 + 3] >= ALPHA_MIN]


def match_ratio(wm_rgba: bytes, frame_rgb: bytes, idx: list[int]) -> float:
    """Share of the watermark's solid pixels whose frame colour lies in the range the watermark can produce (same pixel grid)."""
    if not idx:
        return 0.0
    hit = 0
    for i in idx:
        a = wm_rgba[i * 4 + 3] / 255.0
        ok = True
        for c in range(3):
            lo = a * wm_rgba[i * 4 + c] - TOL
            hi = a * wm_rgba[i * 4 + c] + (1 - a) * 255 + TOL
            if not lo <= frame_rgb[i * 3 + c] <= hi:
                ok = False
                break
        hit += ok
    return hit / len(idx)


def _duration(video: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], capture_output=True, text=True)
    return float(r.stdout.strip())


def watermark_presence(video: Path, wm_png: Path, box: tuple, step_s: float = 0.5) -> dict:
    x, y, w, h = box
    ph = max(2, round(PROBE_W * h / w))
    wm = _raw(["ffmpeg", "-v", "error", "-i", str(wm_png), "-vf", f"scale={PROBE_W}:{ph}:flags=area,format=rgba", "-frames:v", "1", "-f", "rawvideo", "-"])
    idx = opaque_indices(wm, PROBE_W * ph)
    if not idx:
        raise RuntimeError("watermark file has no solid pixels to look for")
    crop = f"crop={w}:{h}:{x}:{y},scale={PROBE_W}:{ph}:flags=area,format=rgb24"
    frames_raw = _raw(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps=1/{step_s},{crop}", "-f", "rawvideo", "-"])
    last_raw = _raw(["ffmpeg", "-v", "error", "-sseof", "-0.15", "-i", str(video), "-vf", crop, "-update", "1", "-frames:v", "1", "-f", "rawvideo", "-"])
    size = PROBE_W * ph * 3
    frames = [(round(i * step_s, 2), frames_raw[i * size:(i + 1) * size]) for i in range(len(frames_raw) // size)]
    if len(last_raw) >= size:
        frames.append((round(_duration(video), 2), last_raw[-size:]))
    ratios, missing = [], []
    for t, f in frames:
        r = match_ratio(wm, f, idx)
        ratios.append(r)
        if r < NEED:
            missing.append(t)
    return {"frames": len(frames), "present_frames": len(frames) - len(missing), "missing_at_s": missing,
            "min_ratio": round(min(ratios), 3) if ratios else None, "box": list(box), "ok": bool(frames) and not missing,
            "method": f"solid watermark pixels (alpha>={ALPHA_MIN}/255) inside the colour range the watermark can produce over any background (+/-{TOL}), >= {NEED:.0%} of them, every {step_s}s + last frame"}
