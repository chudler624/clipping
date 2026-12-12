"""Print JSON {fps, seek_target_s, seek_landed_s} as OpenCV sees a video. Run with Clipsmith's venv python."""
import json
import sys

import cv2

path, target = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 100.0
cap = cv2.VideoCapture(path)
fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
dur_hint = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps if fps else 0
cap.set(cv2.CAP_PROP_POS_MSEC, target * 1000)
ok, _ = cap.read()
print(json.dumps({"fps": fps, "seek_target_s": target, "seek_landed_s": cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 if ok else None}))
