"""Is there a music bed in the four official reference edits? Observation, not assumption: compare the noise floor in
the quietest 0.3 s windows of each example with the same measure on the source podcast audio (room tone only)."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def pcm(path, ss=None, t=None):
    cmd = ["ffmpeg", "-v", "error"] + (["-ss", str(ss), "-t", str(t)] if ss is not None else []) + [
        "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, dtype=np.float32)


def floor_db(x, win=4800):
    n = len(x) // win
    r = np.sqrt((x[: n * win].reshape(n, win) ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(r)
    q = np.sort(db)
    return {"quietest_5pct_db": round(float(q[: max(1, n // 20)].mean()), 1), "median_db": round(float(np.median(db)), 1),
            "windows": n}


def flatness(x, win=4800):
    """Spectral flatness of the quietest windows: music is tonal (low flatness), room tone is noise-like (high)."""
    n = len(x) // win
    seg = x[: n * win].reshape(n, win)
    en = (seg ** 2).mean(axis=1)
    idx = np.argsort(en)[: max(1, n // 20)]
    out = []
    for i in idx:
        sp = np.abs(np.fft.rfft(seg[i] * np.hanning(win))) + 1e-12
        out.append(float(np.exp(np.log(sp).mean()) / sp.mean()))
    return round(float(np.mean(out)), 3)


res = {}
for f in sorted((ROOT / "campaigns/higgsfield-20vc/examples").glob("*.mp4")):
    x = pcm(f)
    res[f.name] = {**floor_db(x), "flatness_quiet": flatness(x)}
# the source: three 10-minute slices as the room-tone reference
src = ROOT / "campaigns/higgsfield-20vc/source/higgsfield-mashrabov-4k.mp4"
for name, ss in (("source 1000-1600 s", 1000), ("source 2600-3200 s", 2600), ("source 3500-4100 s", 3500)):
    x = pcm(src, ss, 600)
    res[name] = {**floor_db(x), "flatness_quiet": flatness(x)}
# our own v2.1 output for comparison (dialogue only, loudness-normalised the same way)
mine = sorted((ROOT / "runs/engine-v2/REVIEW/A-same-five").glob("0*.mp4"))[0]
res["our clip " + mine.name[:20]] = {**floor_db(pcm(mine)), "flatness_quiet": flatness(pcm(mine))}
print(json.dumps(res, indent=1))
Path(ROOT / "runs/bench-creative-v1/music_probe.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
