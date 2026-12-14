"""Measure the headline, the face and the head room in the ACTUAL exported frames (run in the Clipsmith venv).

    C:/dev/clipsmith/.venv/Scripts/python.exe scripts/frame_check.py --files a.mp4 b.mp4 --reserve 0.26 --headline-s 3.5 --out frames.json [--sheets DIR]

Samples: 0 s, 0.5 s, 1 s, 2 s, every 0.5 s through the headline's display time, then every 3 s. In each frame:
  * the headline box = the bounding box of the headline colour (#E11D48) in the upper 40% of the frame;
  * face boxes (YuNet); head = the face box extended upward by 0.25 of its height (the fork's own HAIR_FRAC; the detector box starts at the hairline) (forehead + hair estimate);
  * headline_face_overlap = headline box intersects a face box or the head estimate;
  * head_top_px / headroom: the head estimate's top edge measured from the frame top; headroom_below_band_px = head top - band height.
Contact sheets (frames with the measured boxes drawn) are written for a human to look at; the assistant also looks at them.
"""
from __future__ import annotations
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, "C:/dev/clipsmith")
from tools import clipper as CL  # noqa: E402
CL.prepare_environment()
sys.path.insert(0, "C:/dev/clipsmith/scripts")
import cv2  # noqa: E402
from clipper import faces as F  # noqa: E402

W, H = 1080, 1920
HEAD_EXT = 0.25
BOX = np.array([225, 29, 72])        # headline box colour #E11D48 (RGB)


def duration(p: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
    return float(r.stdout.strip())


def frame_at(p: str, t: float) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", p, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(H, W, 3)


def headline_box(fr: np.ndarray):
    top = fr[: int(H * 0.40)].astype(int)
    m = (np.abs(top[:, :, ::-1] - BOX).sum(axis=2) < 40)
    ys, xs = np.where(m)
    if len(xs) < 400:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max() - xs.min()), int(ys.max() - ys.min())]


def inter(a, b) -> bool:
    return min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > 0 and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="+", required=True)
    ap.add_argument("--reserve", type=float, default=0.0)
    ap.add_argument("--headline-s", type=float, default=3.5)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheets", default="")
    a = ap.parse_args()
    det = F.get_detector()
    band = int(round(H * a.reserve))
    res = {}
    for p in a.files:
        dur = duration(p)
        ts = sorted({0.0, 0.5, 1.0, 2.0, *[round(0.5 * k, 2) for k in range(0, int(a.headline_s / 0.5) + 1)], *[round(x, 2) for x in np.arange(3.0, dur - 0.1, 3.0)]})
        ts = [t for t in ts if t < dur - 0.05]
        rows, drawn = [], []
        for t in ts:
            fr = frame_at(p, t)
            hb = headline_box(fr) if t <= a.headline_s - 0.15 else None
            dets = [d for d in det(cv2.resize(fr, (W // 2, H // 2))) if d["score"] >= 0.6]
            faces = [[int(v * 2) for v in d["box"]] for d in dets]
            big = max(faces, key=lambda b: b[2] * b[3]) if faces else None
            head = [big[0], int(big[1] - HEAD_EXT * big[3]), big[2], int(big[3] * (1 + HEAD_EXT))] if big else None
            overlap = bool(hb and any(inter(hb, f) or inter(hb, [f[0], int(f[1] - HEAD_EXT * f[3]), f[2], int(f[3] * (1 + HEAD_EXT))]) for f in faces))
            rows.append({"t": t, "headline_box": hb, "face": big, "head_top_px": head[1] if head else None,
                         "headroom_below_band_px": (head[1] - band) if head else None, "face_h_share": round(big[3] / H, 3) if big else None,
                         "headline_face_overlap": overlap,
                         "headline_to_head_gap_px": (head[1] - (hb[1] + hb[3])) if (head and hb) else None})
            if a.sheets and t in (0.0, 0.5, 1.0, 2.0, 3.0):
                im = fr.copy()
                if hb: cv2.rectangle(im, (hb[0], hb[1]), (hb[0] + hb[2], hb[1] + hb[3]), (0, 255, 0), 3)
                if big: cv2.rectangle(im, (big[0], big[1]), (big[0] + big[2], big[1] + big[3]), (255, 0, 0), 3)
                if head: cv2.rectangle(im, (head[0], head[1]), (head[0] + head[2], head[1] + head[3]), (0, 200, 255), 3)
                if band: cv2.line(im, (0, band), (W, band), (255, 255, 255), 2)
                drawn.append(cv2.resize(im, (270, 480)))
        if a.sheets and drawn:
            Path(a.sheets).mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(Path(a.sheets) / (Path(p).parent.parent.name + "_frames.png")), np.hstack(drawn))
        seen = [r for r in rows if r["face"]]
        hl = [r for r in rows if r["headline_box"]]
        res[p] = {"samples": len(rows), "headline_samples": len(hl), "face_samples": len(seen),
                  "headline_face_overlap_any": any(r["headline_face_overlap"] for r in rows),
                  "min_headroom_below_band_px": min((r["headroom_below_band_px"] for r in seen), default=None),
                  "min_head_top_px": min((r["head_top_px"] for r in seen), default=None),
                  "min_headline_to_head_gap_px": min((r["headline_to_head_gap_px"] for r in rows if r["headline_to_head_gap_px"] is not None), default=None), "band_px": band,
                  "max_face_h_share": max((r["face_h_share"] for r in seen), default=None),
                  "headline_visible_at_0": bool(rows and rows[0]["headline_box"]), "rows": rows}
        print(Path(p).parent.parent.name, "overlap:", res[p]["headline_face_overlap_any"], "min headroom px:", res[p]["min_headroom_below_band_px"],
              "headline samples:", len(hl), flush=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
