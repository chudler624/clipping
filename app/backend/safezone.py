"""Where a figure chip may sit, decided from MEASURED face boxes in the clip's own frames.

Found on a real render: a chip at a fixed spot covered the speaker's mouth. So a chip's position is now chosen against faces measured in the clean version over the
whole time the chip is on screen, kept between the headline band and the captions, and dropped (with the reason on the plan) when no clear position exists.
Pure geometry here; ``face_boxes`` is the only part that runs a program (the renderer fork's OpenCV, found in the engine adapter's face_probe)."""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

CANVAS_W, CANVAS_H = 1080, 1920
BAND_BOTTOM, CAPTION_TOP = 0.24, 0.60          # the headline band ends about here; burned-in captions and the account tag start about here
MARGIN = 0.03
MIN_FACE_W = 0.18                              # smaller detections are false positives (a lamp, a shirt button), not a speaker
MIN_FACE_SHARE = 0.6                           # a face must be found in at least this share of the sampled frames, or it is not a measurement
GRID_X = (0.5, 0.88, 0.12, 0.84, 0.16, 0.86, 0.14, 0.8, 0.2, 0.7, 0.3)      # centre positions to try, legacy middle first
GRID_Y = (0.575, 0.40, 0.30, 0.48, 0.34)
TIERS = ((1.0, True), (1.0, False), (0.6, False))                              # (scale, keep the label): full chip, figure only, compact figure only


def chip_rect(figure: str, label: str, cx: float, cy: float, scale: float = 1.0) -> dict:
    """Top-left rectangle (normalised) a stat chip will occupy, deliberately a little generous. Mirrors the renderer's one-line pill."""
    fig_px = 0.10 * scale * CANVAS_W
    fig_w = len(figure) * 0.62 * fig_px
    w_px = fig_w + 44 * scale
    if label:
        room = 0.88 * CANVAS_W - fig_w - 0.5 * fig_px
        lab_px = max(0.032 * scale * CANVAS_W, min(0.045 * scale * CANVAS_W, room / (0.52 * max(1, len(label)))))
        w_px += 0.5 * lab_px + len(label) * 0.52 * lab_px
    w_px = min(w_px, 0.96 * CANVAS_W)
    h_px = 1.2 * fig_px + 44 * scale
    w, h = w_px / CANVAS_W, h_px / CANVAS_H
    return {"x": cx - w / 2, "y": cy - h / 2, "w": w, "h": h}


def expand(face: dict) -> dict:
    """The head, not just the detected face box (eyebrows to chin): hair above, ears at the sides. Calibrated on a real P03 frame, where the hair starts about 0.11 of the height above the box."""
    return {"x": face["x"] - 0.08 * face["w"], "y": face["y"] - 0.45 * face["h"], "w": face["w"] * 1.16, "h": face["h"] * 1.45}


def intersects(a: dict, b: dict) -> bool:
    return a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]


def overlaps_face(rect: dict, faces: list[dict]) -> bool:
    return any(intersects(rect, expand(f)) for f in faces if f["w"] >= MIN_FACE_W)


def _inside(r: dict) -> bool:
    return r["x"] >= MARGIN and r["x"] + r["w"] <= 1 - MARGIN and r["y"] >= BAND_BOTTOM and r["y"] + r["h"] <= CAPTION_TOP


def choose_zone(samples: list[dict], figure: str, label: str) -> dict | None:
    """The first position (legacy middle first, then the sides; full chip, then figure only, then a compact one) where the chip clears every measured head in every sampled frame, or None."""
    found = [s for s in samples if any(f["w"] >= MIN_FACE_W for f in s.get("faces", []))]
    if not samples or len(found) < MIN_FACE_SHARE * len(samples):
        return None
    faces = [f for s in found for f in s["faces"] if f["w"] >= MIN_FACE_W]
    for scale, with_label in TIERS:
        if with_label and not label:
            continue
        for cy in GRID_Y:
            for cx in GRID_X:
                if not 0.1 <= cx <= 0.9 or not 0.05 <= cy <= 0.95:
                    continue
                r = chip_rect(figure, label if with_label else "", cx, cy, scale)
                if _inside(r) and not overlaps_face(r, faces):
                    return {"position_x": cx, "position_y": cy, "scale": scale, "label_kept": with_label, "clear_of_face": True, "frames_checked": len(samples), "frames_with_face": len(found),
                            "rect": {k: round(v, 3) for k, v in r.items()}, "method": "OpenCV Haar face boxes measured in the clean version's own frames"}
    return None


def sample_times(start: float, end: float, n: int = 5, margin: float = 0.2) -> list[float]:
    a, b = max(0.0, start - margin), end + margin
    return [round(a + (b - a) * i / max(1, n - 1), 3) for i in range(n)]


def face_boxes(mp4: Path, times: list[float], fork_python: Path | None = None) -> list[dict]:
    """Faces (normalised boxes) in the video's frames at the given times: [{t, faces:[{x,y,w,h}]}]. Raises RuntimeError when the face finder cannot run."""
    from engine_adapter.profiles import CLIPSMITH_ROOT
    py = fork_python or CLIPSMITH_ROOT / ".venv" / "Scripts" / "python.exe"
    probe = Path(__file__).resolve().parents[1] / "engine_adapter" / "face_probe.py"
    if not py.is_file():
        raise RuntimeError("the face finder (the renderer fork's Python with OpenCV) is not available")
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for i, t in enumerate(times):
            p = Path(d) / f"f{i:02d}.png"
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(mp4), "-frames:v", "1", "-vf", "scale=540:-2", str(p)], capture_output=True)
            if r.returncode or not p.is_file():
                raise RuntimeError(f"could not read a frame at {t:.2f} s")
            paths.append(str(p))
        r = subprocess.run([str(py), str(probe), *paths], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("the face finder failed: " + r.stderr[-300:])
        res = json.loads(r.stdout)
    return [{"t": t, "faces": x["faces"]} for t, x in zip(times, res)]


def place_chip(mp4: Path, start: float, end: float, figure: str, label: str, boxes=face_boxes) -> tuple[dict | None, str | None]:
    """(zone, None) or (None, why not). ``boxes`` is injectable for tests."""
    try:
        samples = boxes(mp4, sample_times(start, end))
    except RuntimeError as e:
        return None, f"no safe position could be verified: {e}"
    z = choose_zone(samples, figure, label)
    if z is None:
        return None, "no position for the chip is clear of the speaker's head in every sampled frame (or the face could not be located), so it is left out"
    return {**z, "samples": samples}, None
