"""Index the shots of ONE window of an authorised source video: cut points, whether a person is on screen, and a short excerpt of every shot that shows no person (usable as B-roll).
Run with the renderer fork's Python (it has OpenCV):  python shot_index.py SRC START END OUTDIR [--scene 0.30]   ->  JSON on stdout.

Measurement and file extraction only: nothing is judged here. A shot with a face is never offered as B-roll (it may be a person speaking). Excerpts are written under OUTDIR
with their sha256, so a later render can be reproduced exactly from this cache."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

MIN_SHOT = 0.8
MAX_EXCERPT = 4.5
FACE_MIN_W = 0.05


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cuts(src: str, start: float, end: float, scene: float) -> list[float]:
    r = subprocess.run(["ffmpeg", "-v", "info", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", src, "-an", "-vf", f"scale=320:-2,select='gt(scene,{scene})',showinfo", "-f", "null", "-"],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("scene detection failed: " + r.stderr[-300:])
    return sorted({round(float(m) , 3) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)})


def faces_in(img_path: Path) -> list[dict]:
    import cv2
    img = cv2.imread(str(img_path))
    if img is None:
        return []
    h, w = img.shape[:2]
    gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    out = []
    for name in ("haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml", "haarcascade_profileface.xml"):
        c = cv2.CascadeClassifier(cv2.data.haarcascades + name)
        for x, y, fw, fh in c.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(int(w * FACE_MIN_W), int(w * FACE_MIN_W))):
            out.append({"x": round(float(x) / w, 3), "y": round(float(y) / h, 3), "w": round(float(fw) / w, 3), "h": round(float(fh) / h, 3)})
    return out


def main(src: str, start: float, end: float, outdir: str, scene: float = 0.30) -> dict:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    edges = [0.0] + [c for c in cuts(src, start, end, scene) if MIN_SHOT < c < end - start - 0.2] + [end - start]
    # merge shots shorter than MIN_SHOT into their neighbour
    segs: list[list[float]] = []
    for a, b in zip(edges, edges[1:]):
        if segs and b - a < MIN_SHOT:
            segs[-1][1] = b
        else:
            segs.append([a, b])
    shots = []
    for i, (a, b) in enumerate(segs):
        mid = start + (a + b) / 2
        frame = out / f"shot{i:02d}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{mid:.3f}", "-i", src, "-frames:v", "1", "-vf", "scale=640:-2", str(frame)], capture_output=True)
        fs = faces_in(frame) if frame.is_file() else []
        row = {"index": i, "t0": round(start + a, 3), "t1": round(start + b, 3), "frame": str(frame), "faces": fs, "person_visible": bool(fs)}
        if not fs and b - a >= MIN_SHOT:
            d = min(MAX_EXCERPT, b - a - 0.2)
            ex = out / f"excerpt{i:02d}.mp4"
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start + a + 0.1:.3f}", "-t", f"{d:.3f}", "-i", src, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                                "-pix_fmt", "yuv420p", "-vf", "scale='min(1080,iw)':-2", str(ex)], capture_output=True, text=True)
            if r.returncode == 0 and ex.is_file():
                row.update(excerpt=str(ex), excerpt_sha256=sha256(ex), excerpt_s=round(d, 3), excerpt_src_start=round(start + a + 0.1, 3))
        shots.append(row)
    return {"source": src, "window": [start, end], "scene_threshold": scene, "shots": shots, "shots_without_a_person": sum(1 for s in shots if "excerpt" in s)}


if __name__ == "__main__":
    a = sys.argv[1:]
    scene = 0.30
    if "--scene" in a:
        i = a.index("--scene"); scene = float(a[i + 1]); del a[i:i + 2]
    print(json.dumps(main(a[0], float(a[1]), float(a[2]), a[3], scene)))
