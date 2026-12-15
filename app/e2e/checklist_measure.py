"""Casey's visual checklist, measured on frames of an actual export (opening and edit transitions). Faces come from the renderer fork's OpenCV finder; the headline box is found by its colour.
Eye line and head top are ESTIMATES from the face box (eyes at ~38% down the box; hair ~45% of the box height above it), so they are labelled INFERRED. Nothing is changed.
    python e2e/checklist_measure.py out.json label=path ... --times 0.3,1.5,...  (run with app/.venv python; the face finder is launched in the fork's python)"""
import json, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import safezone as SZ
FORK = Path("C:/dev/clipsmith/.venv/Scripts/python.exe")
out = sys.argv[1]; args = sys.argv[2:]
times = [float(x) for x in args[args.index("--times") + 1].split(",")]; items = [a for a in args if "=" in a and not a.startswith("--")]
PIX = r'''
import cv2, json, sys
res = []
for p in sys.argv[1:]:
    im = cv2.imread(p); h, w = im.shape[:2]
    b, g, r = im[:, :, 0].astype(int), im[:, :, 1].astype(int), im[:, :, 2].astype(int)
    m = (r > 200) & (g < 70) & (b < 110)
    m[int(0.35 * h):, :] = False          # the headline lives in the top band; the red account icon lower down is not it
    ys, xs = m.nonzero()
    res.append({"headline_box": None if len(ys) < 800 else {"y0": float(ys.min() / h), "y1": float(ys.max() / h), "x0": float(xs.min() / w), "x1": float(xs.max() / w)}})
print(json.dumps(res))
'''
rows = {}
for it in items:
    label, path = it.split("=", 1)
    boxes = SZ.face_boxes(Path(path), times, FORK)
    with tempfile.TemporaryDirectory() as d:
        fr = []
        for i, t in enumerate(times):
            p = Path(d) / f"f{i}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf", "scale=540:-2", str(p)], check=True, capture_output=True)
            fr.append(str(p))
        pix = json.loads(subprocess.run([str(FORK), "-c", PIX, *fr], capture_output=True, text=True, check=True).stdout)
    out_rows = []
    for t, bx, px in zip(times, boxes, pix):
        faces = [f for f in bx["faces"] if f["w"] >= SZ.MIN_FACE_W]
        f = max(faces, key=lambda f: f["w"] * f["h"]) if faces else None
        row = {"t": t, "face": f, "headline_box": px["headline_box"]}
        if f:
            row.update(eye_line=round(f["y"] + 0.38 * f["h"], 3), head_top=round(f["y"] - 0.45 * f["h"], 3), chin=round(f["y"] + f["h"], 3))
            if px["headline_box"]:
                row["head_gap_below_headline_px"] = round((row["head_top"] - px["headline_box"]["y1"]) * 1920)
        out_rows.append(row)
    rows[label] = out_rows
Path(out).write_text(json.dumps(rows, indent=1))
for label, rs in rows.items():
    print(label)
    for r in rs:
        print(f"  t={r['t']:<5} eye_line={r.get('eye_line')} head_top={r.get('head_top')} chin={r.get('chin')} headline_y1={(r['headline_box'] or {}).get('y1') and round(r['headline_box']['y1'], 3)} head_gap_px={r.get('head_gap_below_headline_px')}")
