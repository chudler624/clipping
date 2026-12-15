"""Find faces in still images. Run with the renderer fork's Python (it has OpenCV): ``python face_probe.py img1.png img2.png`` -> JSON list of boxes per image,
normalised to the image (x, y, w, h in 0..1). Measurement only; nothing is written."""
import json
import sys


def main(paths: list[str]) -> list[dict]:
    import cv2
    out = []
    cas = [cv2.CascadeClassifier(cv2.data.haarcascades + n) for n in ("haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml")]
    for p in paths:
        img = cv2.imread(p)
        if img is None:
            out.append({"path": p, "error": "unreadable", "faces": []})
            continue
        h, w = img.shape[:2]
        gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        found = []
        for c in cas:
            found = c.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(int(w * 0.12), int(w * 0.12)))
            if len(found):
                break
        out.append({"path": p, "faces": [{"x": round(float(x) / w, 4), "y": round(float(y) / h, 4), "w": round(float(fw) / w, 4), "h": round(float(fh) / h, 4)} for x, y, fw, fh in found]})
    return out


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1:])))
