"""Frame sheet: frames of a video at given times (or evenly spaced), labelled, in one PNG.
    python -m creative.sheet VIDEO OUT.png [--n 8 | --t 0.5 2 10 ...] [--w 270]
"""
from __future__ import annotations

import argparse
import subprocess
import sys

import cv2
import numpy as np

from creative.refscan import frame_at, probe


def sheet(video: str, out: str, times: list[float] | None = None, n: int = 8, w: int = 270, cols: int = 8) -> list[float]:
    dur = probe(video)["duration_s"]
    if not times:
        times = [round(0.3 + i * (dur - 0.6) / (n - 1), 2) for i in range(n)]
    tiles = []
    for t in times:
        img = cv2.resize(frame_at(video, t, w), (w, int(w * 16 / 9)))
        cv2.rectangle(img, (0, 0), (w, 20), (0, 0, 0), -1)
        cv2.putText(img, f"{t:.2f}s", (4, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
        tiles.append(img)
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(out, np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]))
    return times


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("out")
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--t", type=float, nargs="*")
    ap.add_argument("--w", type=int, default=270)
    ap.add_argument("--cols", type=int, default=8)
    a = ap.parse_args()
    print(sheet(a.video, a.out, a.t, a.n, a.w, a.cols))
    sys.exit(0)
