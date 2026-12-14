"""Verify the actual exported opening and ending of rendered clips (run in the Clipsmith venv).

    C:/dev/clipsmith/.venv/Scripts/python.exe scripts/export_check.py --cards a/cards.json [b/cards.json ...] --out report.json

Re-transcribes the first 6 s and last 7 s of each MP4 (faster-whisper large-v3-turbo, word timestamps, local), detects faces in
the first and last frames, and runs clipcore.export_verify against the plan recorded in the card.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, "C:/dev/clipsmith")
from tools import clipper as CL  # noqa: E402

CL.prepare_environment()
sys.path.insert(0, "C:/dev/clipsmith/scripts")
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from clipper import faces as F  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

from clipcore import export_verify as X  # noqa: E402

HEAD_S, TAIL_S = 6.0, 7.0


def duration(p: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
    return float(r.stdout.strip())


def frame_at(p: str, t: float):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", p, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(1920, 1080, 3) if len(r.stdout) == 1920 * 1080 * 3 else None


def has_face(det, fr) -> bool:
    if fr is None:
        return False
    return any(d["score"] >= 0.6 for d in det(cv2.resize(fr, (540, 960))))


def asr(model, p: str, t0: float, t1: float) -> list[dict]:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", p, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                       capture_output=True, check=True)
    audio = np.frombuffer(r.stdout, np.float32)      # decoded here: the venv's PyAV cannot open files for faster-whisper
    segs, _ = model.transcribe(audio, word_timestamps=True, language="en", beam_size=5, condition_on_previous_text=False)
    return [{"word": w.word.strip(), "start": round(t0 + w.start, 3), "end": round(t0 + w.end, 3)} for s in segs for w in s.words]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    model = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
    det = F.get_detector()
    result = {}
    for cp in a.cards:
        for c in json.loads(Path(cp).read_text(encoding="utf-8")):
            p = c["path"]
            d = duration(p)
            head = [w for w in asr(model, p, 0.0, min(HEAD_S, d)) if w["start"] < HEAD_S]
            tail = asr(model, p, max(0.0, d - TAIL_S), d)
            first_t = next((round(0.1 * i, 1) for i in range(0, 21) if has_face(det, frame_at(p, 0.1 * i))), None)
            f0 = has_face(det, frame_at(p, 0.0))
            fl = has_face(det, frame_at(p, max(0.0, d - 0.1)))
            res = X.check_edges(tail, head, d, tail[-1]["end"] if tail else 0.0, c["first_spoken_line"], c["last_line"], f0, fl)
            res.update({"duration_s": round(d, 2), "first_face_at_s": first_t, "head_words": head[:14], "tail_words": tail[-14:]})
            result[p] = res
            print(f"{Path(p).name}: ok={res['ok']} {[x['check'] for x in res['problems']]} first_face_at={first_t} | opens '{res['spoken_opening']}' | ends '{res['spoken_ending']}'", flush=True)
    Path(a.out).write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
