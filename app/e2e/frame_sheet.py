"""Contact sheet: rows = videos, columns = times (s). Frames are scaled to 270 px wide. usage: frame_sheet.py out.png "t1,t2,..." label=path label=path ...
Uses ffmpeg only (no image library). A picture for a person to look at; nothing is measured here."""
import subprocess, sys, tempfile
from pathlib import Path
out, times, *items = sys.argv[1:]
ts = [float(x) for x in times.split(",")]
rows = []
with tempfile.TemporaryDirectory() as d:
    for r, it in enumerate(items):
        label, path = it.split("=", 1)
        cells = []
        for c, t in enumerate(ts):
            p = Path(d) / f"r{r}c{c}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf", f"scale=270:-2,drawtext=text='{label} {t:g}s':x=6:y=h-22:fontcolor=white:box=1:boxcolor=black@0.6:fontsize=16", str(p)], check=True)
            cells.append(str(p))
        row = Path(d) / f"row{r}.png"
        args = ["ffmpeg", "-v", "error", "-y"]
        for p in cells:
            args += ["-i", p]
        subprocess.run([*args, "-filter_complex", f"hstack=inputs={len(cells)}", str(row)], check=True)
        rows.append(str(row))
    args = ["ffmpeg", "-v", "error", "-y"]
    for p in rows:
        args += ["-i", p]
    subprocess.run([*args, "-filter_complex", f"vstack=inputs={len(rows)}" if len(rows) > 1 else "null", out], check=True)
print(out)
