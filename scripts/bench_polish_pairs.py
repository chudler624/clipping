"""Pair each baseline clip with its polish re-render (same moment, cut points, words, headline) and measure the difference.

  python scripts/bench_polish_pairs.py --out runs/bench-creative-v1/polish/pairs.json
"""
from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import bench_review as BR  # noqa: E402
import engine_run as ER  # noqa: E402
from clipcore import campaign as C  # noqa: E402
from clipcore import entities as N  # noqa: E402
from clipcore import readiness as R  # noqa: E402

B = ROOT / "runs" / "bench-creative-v1"
PAIRS = [("business or technology insight", "armA", "polish-A15", 15),
         ("emotional / human-interest story", "armB", "polish-B11", 11)]


def load(folder: str, cid: int):
    d = B / folder
    cards, vis = ER.jload(d / "cards.json"), ER.jload(d / "visual.json")
    c = next(x for x in cards if x["candidate_id"] == cid)
    return c, vis[c["file"]]


def face_stats(v: dict) -> dict:
    boxes = [b for fl in v.get("_faces", {}).values() for b in fl]
    if not boxes:
        return {}
    return {"median_face_height_share": round(statistics.median(b[3] / 1920 for b in boxes), 3),
            "median_face_top_share": round(statistics.median(b[1] / 1920 for b in boxes), 3), "samples": len(boxes)}


def sw(card: dict) -> int | None:
    return R._switches(card)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    spec = C.load_spec(ER.SPEC_PATH)
    gloss, ev = spec.get("glossary", {}), BR.evidence_map()
    raw = ER.E.words_from_transcript(ER.jload(ER.BASE_PREPARED / "transcript.json"))
    pairs = []
    for kind, base_f, pol_f, cid in PAIRS:
        (cb, vb), (cp, vp) = load(base_f, cid), load(pol_f, cid)
        sides = {}
        for side, c, v in (("baseline", cb, vb), ("improved", cp, vp)):
            text = " ".join(w["word"] for w in raw if c["source_start"] - 0.2 <= w["start"] <= c["source_end"] + 0.2)
            ent = N.audit(text, gloss, ev, headline=c.get("headline") or "")
            gates = R.assess(c, v, ent, spec, c.get("headline") or "", any(m.get("kind") == "disclosure" for m in v.get("_measured", [])))
            sides[side] = {"path": c["path"], "gates": gates, "faces": face_stats(v), "switches": sw(c), "card": c}
        fb, fp = sides["baseline"]["faces"], sides["improved"]["faces"]
        same = (abs(cb["source_start"] - cp["source_start"]) < 0.01 and abs(cb["source_end"] - cp["source_end"]) < 0.01
                and cb["headline"] == cp["headline"])
        measured = (f"same cut points and headline: {same}. Speaker/camera switches {sides['baseline']['switches']} -> {sides['improved']['switches']}. "
                    f"Median face height {fb.get('median_face_height_share')} -> {fp.get('median_face_height_share')} of frame; "
                    f"median face-box top {fb.get('median_face_top_share')} -> {fp.get('median_face_top_share')}. "
                    f"Rendered-text problems {len(vb['problems'])} -> {len(vp['problems'])}. Audio unchanged (not auditioned).")
        pairs.append({"kind": f"{kind} (cut {cb['source_start']:.1f}-{cb['source_end']:.1f} s)", "baseline": sides["baseline"],
                      "improved": sides["improved"], "same_moment": same, "measured": measured,
                      "changes": ["camera choice held at least 3.2 s instead of 2.0 s (fewer switches)",
                                  "tighter framing target: face about 30% of frame height instead of 26%, eyes at 35% instead of 36%",
                                  "captions 80 pt, up to 14 characters per line (was 70 pt / 16), outline 8, highlight spacing 1.6 s (was 2.0)",
                                  "headline 60 pt with larger padding (was 52 pt / 16)"],
                      "unchanged": "source moment, cut points, spoken words, headline text, disclosure, watermark, audio processing"})
    ER.jdump(Path(a.out), pairs)
    for p in pairs:
        print(p["kind"], "|", p["measured"])


if __name__ == "__main__":
    main()
