"""Compare a rendered Story version with its clean parent, frame by frame. Run with the renderer fork's Python (OpenCV + numpy):
``python frame_probe.py PARENT.mp4 CHILD.mp4 t1 t2 ...`` -> JSON list, one record per time:
  {t, mean_diff (0..255), changed (fraction of pixels in solid areas whose luma moved by more than 24), bbox (x,y,w,h of the changed pixels, normalised, or null),
   changed_in_face (fraction of the changed pixels inside a face box found in the PARENT frame), faces}
Measurement only; nothing is written."""
import json
import sys


def _frame(cap, idx):
    import cv2
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, img = cap.read()
    return img if ok else None


def main(parent: str, child: str, times: list[float]) -> list[dict]:
    import cv2
    import numpy as np
    cp, cc = cv2.VideoCapture(parent), cv2.VideoCapture(child)
    fps = cp.get(cv2.CAP_PROP_FPS) or 30.0
    cas = [cv2.CascadeClassifier(cv2.data.haarcascades + n) for n in ("haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml")]
    out = []
    for t in times:
        idx = int(round(t * fps))
        a, b = _frame(cp, idx), _frame(cc, idx)
        if a is None or b is None:
            out.append({"t": t, "error": "frame unreadable"})
            continue
        h, w = a.shape[:2]
        b = cv2.resize(b, (w, h)) if b.shape[:2] != (h, w) else b
        ga, gb = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
        d = cv2.absdiff(ga, gb)
        mask = (d > 24).astype(np.uint8)
        # re-encoding and tracking drift change thin edges everywhere; an edit is a SOLID area. Opening removes the thin lines and keeps blocks (chips, cards, whole-picture changes, zooms).
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8)).astype(bool)
        n = int(mask.sum())
        bbox = None
        if n:
            ys, xs = np.where(mask)
            bbox = {"x": round(float(xs.min()) / w, 4), "y": round(float(ys.min()) / h, 4), "w": round(float(xs.max() - xs.min() + 1) / w, 4), "h": round(float(ys.max() - ys.min() + 1) / h, 4)}
        eq = cv2.equalizeHist(ga)
        faces = []
        for c in cas:
            found = c.detectMultiScale(eq, scaleFactor=1.1, minNeighbors=5, minSize=(int(w * 0.12), int(w * 0.12)))
            if len(found):
                faces = [{"x": round(float(x) / w, 4), "y": round(float(y) / h, 4), "w": round(float(fw) / w, 4), "h": round(float(fh) / h, 4)} for x, y, fw, fh in found]
                break
        faces = [f for f in faces if f["w"] >= 0.18]
        in_face = 0
        for f in faces:
            x0, y0, x1, y1 = int(f["x"] * w), int(f["y"] * h), int((f["x"] + f["w"]) * w), int((f["y"] + f["h"]) * h)
            in_face += int(mask[y0:y1, x0:x1].sum())
        out.append({"t": t, "mean_diff": round(float(d.mean()), 3), "changed": round(n / float(w * h), 5), "bbox": bbox,
                    "changed_in_face": round(in_face / n, 4) if n else 0.0, "faces": faces})
    return out


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2], [float(x) for x in sys.argv[3:]])))
