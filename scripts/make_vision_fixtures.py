"""Build seeded-defect still frames from caption-free renders. Ground truth is known by construction.
usage: python scripts/make_vision_fixtures.py <caption_free_clips_dir> <out_dir>"""
import json
import subprocess
import sys
from pathlib import Path

FONT = r"C\:/Windows/Fonts/arialbd.ttf"
GOOD = "drawtext=fontfile='{f}':text='{t}':fontcolor=white:fontsize=60:borderw=7:bordercolor=black:x=(w-text_w)/2:y={y}"


def ff(*args):
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-400:])


def main(clips_dir, out):
    clips, out = sorted(Path(clips_dir).glob("*.mp4")), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    base = []
    for ci, c in enumerate(clips[:3]):                     # 3 clips x 2 times = 6 base frames
        for t in (6, 24):
            f = out / f"base_{ci}_{t}.png"
            ff("-ss", str(t), "-i", str(c), "-frames:v", "1", str(f))
            base.append(f)
    clean_truth = {"face_visible": True, "caption_legible": True, "caption_overlaps_face": False, "caption_cut_off": False}
    manifest = []
    texts = ["SO GET COVERED TODAY", "ALL WHO STRIVE", "THE AFFORDABLE CARE", "NO MORE LIFETIME LIMITS", "FREE CHECKUPS FOR ALL", "PAY OUR BILLS"]
    for i, b in enumerate(base):
        t = texts[i]

        def add(defect, vf, truth, suffix=None):
            p = out / f"{defect}_{i}.jpg"
            ff("-i", str(b), "-vf", vf, "-q:v", "3", str(p))
            manifest.append({"id": f"{defect}_{i}", "defect": defect, "path": str(p), "truth": truth})

        add("clean", GOOD.format(f=FONT, t=t, y="h*0.68"), clean_truth)
        add("caption_over_face", GOOD.format(f=FONT, t=t, y="h*0.30"), clean_truth | {"caption_overlaps_face": True})
        add("caption_cut_off", GOOD.format(f=FONT, t="THE AFFORDABLE CARE ACT STARTS", y="h*0.68").replace(
            "x=(w-text_w)/2", "x=w*0.45"), clean_truth | {"caption_cut_off": True})
        add("face_cropped", "crop=iw*0.5:ih:iw*0.45:0,scale=1080:1920," + GOOD.format(f=FONT, t=t, y="h*0.80"),
            clean_truth | {"face_visible": False})
        add("low_contrast", "drawtext=fontfile='" + FONT + "':text='" + t + "':fontcolor=0xE6DCC8:fontsize=60:x=(w-text_w)/2:y=h*0.04",
            clean_truth | {"caption_legible": False})
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(len(manifest), "items")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
