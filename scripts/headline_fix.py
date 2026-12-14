"""Headline placement check and layout proposal for rendered clips (run in the Clipsmith venv).

    C:/dev/clipsmith/.venv/Scripts/python.exe scripts/headline_fix.py --cards <run>/cards.json --spec <campaign.json> \
        --yaml <preset.yaml> --out <run>/headline_layout.json

For each clip: sample the final MP4 every 0.25 s while the headline is on screen, detect faces, measure the headline in a
ladder of layouts through libass, and ask clipcore.headline_place for a fixed position clear of faces, captions, the
watermark, the disclosure and the platform UI zones. Writes {file: {status, layout, ...}}; the layout is what the renderer
takes as a moment's ``headline_layout`` (fork patch 8). Calculated geometry is NOT proof: re-render and run visual_check.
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
sys.path.insert(0, str(ROOT / "scripts"))
import visual_check as VC  # noqa: E402  (sets up the Clipsmith import path and environment)
import yaml  # noqa: E402
from clipper import captions as CAP  # noqa: E402
from clipper import faces as F  # noqa: E402

from clipcore import headline_place as HP  # noqa: E402
from clipcore import visual_qa as V  # noqa: E402

W, H, FPS = VC.W, VC.H, VC.FPS
# (name, font_size, max_chars_per_line, box_padding): largest typography first; the last is a single compact line.
LADDER = [("default", None, None, None), ("two_line_52", 52, 24, 18), ("two_line_46", 46, 28, 14), ("one_line_42", 42, 40, 12),
          ("one_line_38", 38, 44, 10)]


def measure_variant(header: str, hcfg: dict, text: str, seconds: float, size, chars, pad, y: float, tmp: Path) -> tuple[int, int, int, int] | None:
    cfg = dict(hcfg)
    if chars:
        cfg["max_chars_per_line"] = chars
    if pad:
        cfg["box_padding"] = pad
    style, event = CAP.headline_ass(text, seconds, 30.0, cfg, font_size=size or hcfg.get("font_size", 60), position_y=y, play_h=H)
    head = [ln for ln in header.splitlines() if not ln.startswith("Style: Headline")]
    k = next(i for i, ln in enumerate(head) if ln.startswith("Format:") and "Fontname" in ln)
    head.insert(k + 1, style.rstrip("\n"))
    (tmp / "v.ass").write_text("\n".join(head) + "\n" + event, encoding="utf-8")
    n = int(min(seconds, 30.0) / 2 * FPS)
    imgs = VC.frames_at(["-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r={FPS}:d=5"], "subtitles=v.ass,", [n], tmp, gray=True)
    if not imgs:
        return None
    ys, xs = np.nonzero(imgs[0] > 40)
    if not len(xs):
        return None
    p = int(pad or hcfg.get("box_padding", 18))
    x0, y0 = max(0, xs.min() - p), max(0, ys.min() - p)      # same outline allowance as visual_check.measure
    return (int(x0), int(y0), int(min(W, xs.max() + p + 1) - x0), int(min(H, ys.max() + p + 1) - y0))


def analyse(card: dict, spec: dict, hcfg: dict, dcfg: dict, det) -> dict:
    header, events, styles = VC.parse_ass(Path(card["ass"]))
    head_ev = next((e for e in events if e["style"] == "Headline"), None)
    if head_ev is None:
        return {"status": "no_headline"}
    seconds = head_ev["end"]
    times = [round(0.25 + 0.25 * i, 2) for i in range(int(seconds / 0.25) - 1)]
    frames = VC.frames_at(["-i", card["path"]], "", [int(t * FPS) for t in times], ROOT, gray=False)
    import cv2
    faces = []
    for fr in frames:
        small = cv2.resize(fr, (W // 2, H // 2))
        faces += [tuple(int(v * 2) for v in d["box"]) for d in det(small) if d["score"] >= 0.6]
    zones = V.ui_zones(spec, W, H)
    blockers = [r for rects in zones.values() for r in rects] + [tuple(card["watermark_box"])]
    res = VC.measure(card, spec, det)
    disc = [m["box"] for m in res["_measured"] if m["kind"] == "disclosure" and m["box"]]
    caps = [m for m in res["_measured"] if m["kind"] == "caption" and m["box"] and m["t"] <= seconds + 0.3]
    blockers += disc
    band = HP.caption_band([m["box"] for m in caps], caps[0]["line_h"] if caps else 80)
    if band:
        blockers.append(band)
    default_y = float(hcfg.get("position_y", 0.167))
    text = head_ev["text"]
    variants = []
    with tempfile.TemporaryDirectory() as td:
        for name, size, chars, pad in LADDER:
            box = measure_variant(header, hcfg, text, seconds, size, chars, pad, default_y, Path(td))
            if box:
                lay = {"font_size": size or hcfg.get("font_size", 60), "max_chars_per_line": chars or hcfg.get("max_chars_per_line", 22),
                       "box_padding": pad or hcfg.get("box_padding", 18)}
                variants.append({"name": name, "box": box, "layout": lay})
    out = HP.choose(variants, faces, blockers, W, H, default_top=variants[0]["box"][1])
    if out["status"] in ("ok", "unchanged"):
        v = next(x for x in variants if x["name"] == out["variant"])
        out["layout"] = {**v["layout"], "position_y": round(default_y + out["shift_px"] / H, 4)}
    out.update({"headline": text, "seconds": seconds, "faces_sampled": len(faces), "default_box": variants[0]["box"] if variants else None,
                "blockers": {"watermark": card["watermark_box"], "disclosure": disc[:1], "caption_band": band, "ui_zones": zones}})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--yaml", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cards = json.loads(Path(a.cards).read_text(encoding="utf-8"))
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    y = yaml.safe_load(Path(a.yaml).read_text(encoding="utf-8"))
    det = F.get_detector()
    result = {}
    for c in cards:
        r = analyse(c, spec, y.get("headline") or {}, y.get("disclosure") or {}, det)
        result[c["file"]] = r
        print(f"{c['file']}: {r['status']} {r.get('variant', '')} shift={r.get('shift_px')} layout={r.get('layout')} tried={r.get('tried')}", flush=True)
    Path(a.out).write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
