"""Measure what was actually rendered, then judge it with clipcore.visual_qa (run in the Clipsmith venv).

    C:/dev/clipsmith/.venv/Scripts/python.exe scripts/visual_check.py --cards <run>/cards.json --spec <campaign.json> \
        --out <run>/visual.json

For every caption / headline / disclosure event in a clip's .ass: render that style alone through libass on a black
canvas at the event's midpoint and take the pixel box of the text (plus its outline). Detect faces (YuNet) in the final
MP4 at the same moments. Check overflow, line count, watermark and face collisions, platform UI zones. Also writes a
contact sheet per clip with the measured boxes drawn, for a human (or me) to look at.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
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

from clipcore import visual_qa as V  # noqa: E402

W, H, FPS = 1080, 1920, 30
KIND = {"Cap": "caption", "Headline": "headline", "Disclosure": "disclosure"}


def ts(s: str) -> float:
    h, m, x = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(x)


def parse_ass(path: Path) -> tuple[str, list[dict], dict]:
    text = path.read_text(encoding="utf-8")
    head, _, body = text.partition("[Events]")
    events, styles = [], {}
    for ln in head.splitlines():
        if ln.startswith("Style:"):
            parts = ln[6:].split(",")
            styles[parts[0].strip()] = {"size": float(parts[2]), "outline": float(parts[16])}
    for ln in body.splitlines():
        if ln.startswith("Dialogue:"):
            p = ln.split(",", 9)
            events.append({"start": ts(p[1]), "end": ts(p[2]), "style": p[3], "line": ln,
                           "text": __import__("re").sub(r"\{[^}]*\}", "", p[9]).replace("\\N", " ")})
    return head + "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n", events, styles


def frames_at(cmd_in: list[str], vf: str, frame_nos: list[int], cwd: Path, gray: bool) -> list[np.ndarray]:
    out = []
    pix, ch = ("gray", 1) if gray else ("bgr24", 3)
    for i in range(0, len(frame_nos), 50):
        chunk = frame_nos[i:i + 50]
        sel = "+".join(f"eq(n\\,{n})" for n in chunk)
        r = subprocess.run(["ffmpeg", "-v", "error", *cmd_in, "-vf", f"{vf}select='{sel}',format={pix}" if vf else
                            f"select='{sel}',format={pix}", "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
                           capture_output=True, cwd=str(cwd))
        size = W * H * ch
        buf = r.stdout
        for k in range(len(buf) // size):
            a = np.frombuffer(buf[k * size:(k + 1) * size], np.uint8)
            out.append(a.reshape(H, W) if gray else a.reshape(H, W, 3))
    return out


def measure(card: dict, spec: dict, det) -> dict:
    ass = Path(card["ass"])
    header, events, styles = parse_ass(ass)
    dur = float(card["file_gate"]["measured"].get("video_end_s") or card["duration_render_s"])
    for e in events:
        e["t"] = round(min(dur - 0.04, (e["start"] + e["end"]) / 2), 3)
        e["n"] = int(e["t"] * FPS)
    measured = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for style in sorted({e["style"] for e in events}):
            evs = [e for e in events if e["style"] == style]
            (tmp / "s.ass").write_text(header + "\n".join(e["line"] for e in evs) + "\n", encoding="utf-8")
            imgs = frames_at(["-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r={FPS}:d={dur:.3f}"], "subtitles=s.ass,",
                             sorted({e["n"] for e in evs}), tmp, gray=True)
            by_n = dict(zip(sorted({e["n"] for e in evs}), imgs))
            pad = int(styles.get(style, {}).get("outline", 0))
            for e in evs:
                img = by_n.get(e["n"])
                box = None
                if img is not None:
                    ys, xs = np.nonzero(img > 40)
                    if len(xs):
                        box = (int(max(0, xs.min() - pad)), int(max(0, ys.min() - pad)),
                               int(min(W, xs.max() + pad + 1) - max(0, xs.min() - pad)),
                               int(min(H, ys.max() + pad + 1) - max(0, ys.min() - pad)))
                measured.append({"t": e["t"], "kind": KIND.get(style, style), "box": box, "text": e["text"],
                                 "line_h": styles.get(style, {}).get("size", 80) * 1.25})
    # The headline stays up for seconds while the camera and the speaker move: check its (fixed) box at seven more moments.
    for m in [x for x in measured if x["kind"] == "headline"]:
        e = next(x for x in events if x["style"] == "Headline")
        for k in range(1, 8):
            measured.append({**m, "t": round(min(dur - 0.04, e["start"] + (e["end"] - e["start"]) * k / 8), 3)})
    times = sorted({m["t"] for m in measured})
    frames = frames_at(["-i", card["path"]], "", [int(t * FPS) for t in times], ROOT, gray=False)
    faces = {}
    for t, fr in zip(times, frames):
        small = cv2.resize(fr, (W // 2, H // 2))
        faces[t] = [tuple(int(v * 2) for v in d["box"]) for d in det(small) if d["score"] >= 0.6]
    zones = V.ui_zones(spec, W, H)
    probs = V.check_events(measured, faces, tuple(card["watermark_box"]), zones, W, H)
    drawn_head = next((e["text"] for e in events if e["style"] == "Headline"), None)
    srt = Path(card.get("srt", ""))
    clip_words = [ln for ln in srt.read_text(encoding="utf-8").splitlines()
                  if ln.strip() and not ln.strip().isdigit() and "-->" not in ln] if srt.is_file() else []
    cap_tokens = [e["text"] for e in events if e["style"] == "Cap"]
    probs += V.text_problems(card.get("headline"), drawn_head, clip_words, cap_tokens)
    return {"events": len(measured), "measured_boxes": sum(1 for m in measured if m["box"]), "problems": probs,
            "watermark_in_ui_zone": V.watermark_in_ui(tuple(card["watermark_box"]), zones),
            "faces_sampled": sum(len(v) for v in faces.values()), "frames_sampled": len(times),
            "_measured": measured, "_faces": {str(k): v for k, v in faces.items()}}


def sheet(card: dict, res: dict, spec: dict, out: Path) -> None:
    """Six frames of the final clip with measured text boxes (green), faces (blue), watermark (yellow), UI zones (red)."""
    meas = [m for m in res["_measured"] if m["box"]]
    pick = [m for m in meas if m["kind"] == "headline"][:1] + meas[len(meas) // 5::max(1, len(meas) // 5)][:5]
    seen, uniq = set(), []
    for m in sorted(pick, key=lambda m: m["t"]):
        if int(m["t"] * FPS) not in seen:
            seen.add(int(m["t"] * FPS))
            uniq.append(m)
    pick = uniq
    frames = frames_at(["-i", card["path"]], "", [int(m["t"] * FPS) for m in pick], ROOT, gray=False)
    tiles = []
    zones = V.ui_zones(spec, W, H)
    for m, fr in zip(pick, frames):
        img = fr.copy()
        for rects in zones.values():
            for x, y, w, h in rects:
                cv2.rectangle(img, (x, y), (x + w, y + h), (0, 0, 255), 2)
        x, y, w, h = card["watermark_box"]
        cv2.rectangle(img, (x, y), (x + w, y + h), (0, 255, 255), 3)
        for mm in meas:
            if mm["t"] == m["t"]:
                x, y, w, h = mm["box"]
                cv2.rectangle(img, (x, y), (x + w, y + h), (0, 255, 0), 3)
        for f in res["_faces"].get(str(m["t"]), []):
            x, y, w, h = V.face_core(f)
            cv2.rectangle(img, (x, y), (x + w, y + h), (255, 128, 0), 3)
        cv2.putText(img, f"{m['t']:.1f}s", (20, 1880), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 4)
        tiles.append(cv2.resize(img, (W // 3, H // 3)))
    if tiles:
        cv2.imwrite(str(out), np.hstack(tiles))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cards = json.loads(Path(a.cards).read_text(encoding="utf-8"))
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    det = F.get_detector()
    result = {}
    for card in cards:
        res = measure(card, spec, det)
        sp = Path(a.out).parent / "sheets" / (Path(card["file"]).stem + ".jpg")
        sp.parent.mkdir(parents=True, exist_ok=True)
        sheet(card, res, spec, sp)
        res["sheet"] = str(sp)
        result[card["file"]] = res
        kinds = {}
        for p in res["problems"]:
            kinds[p["check"]] = kinds.get(p["check"], 0) + 1
        print(f"{card['file']}: {res['measured_boxes']}/{res['events']} text events measured; problems {kinds or 'none'}; "
              f"watermark in UI zone: {res['watermark_in_ui_zone'] or 'no'}")
    Path(a.out).write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
