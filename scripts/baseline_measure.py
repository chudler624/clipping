"""Measure the rejected baseline (runs/explore-hf/REVIEW) with the same gates as engine v2, for a fair before/after.

    python scripts/baseline_measure.py --rerender runs/engine-v2/rerender --out runs/engine-v2/baseline

Read-only on the baseline files. Opening line, payoff timing and penalties are computed on the baseline's own cut
points with the payoff sentence the v2 editorial pass chose for the same source selection (so both are judged on the
same payoff). Then the final-file gate, Windows Media Player durations and the visual text check.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from clipcore import campaign as C  # noqa: E402
from clipcore import deliverable as D  # noqa: E402
from clipcore import editorial as E  # noqa: E402
import engine_run as ER  # noqa: E402

BASE = ROOT / "runs" / "explore-hf"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rerender", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    spec = C.load_spec(ER.SPEC_PATH)
    old_spec = json.loads(json.dumps(spec))
    old_spec["watermark"]["y_center_frac"] = 0.76  # what the baseline was rendered with
    rules = E.load_rules(ER.RULES_PATH)
    _, sents = ER.load_episode(ER.BASE_PREPARED, E.glossary(spec))
    plan = json.loads((BASE / "hf20vc" / "production_plan.json").read_text(encoding="utf-8"))["clips"]
    review = json.loads((BASE / "REVIEW" / "cards.json").read_text(encoding="utf-8"))
    v2 = {d["candidate_id"]: d for d in json.loads((Path(a.rerender) / "selection.json").read_text(encoding="utf-8"))["decisions"]}
    clips = json.loads((BASE / "hf20vc" / "production" / "ep" / "clips.json").read_text(encoding="utf-8"))
    clips = clips["clips"] if isinstance(clips, dict) else clips
    cards = []
    for p, r, c in zip(plan, review, clips):
        f = BASE / "REVIEW" / Path(r["file"]).name
        d = v2.get(p["pick_id"])
        payoff_k = d["plan"]["payoff_k"] if d and d.get("plan") else E.payoff_index(sents, *ER.window_ks(sents, p["start"], p["end"], 0, 0))
        ev = E.evaluate_cut(sents, p["start"], p["end"], payoff_k, rules)
        x, y, w, h = C.watermark_box(old_spec, 1993, 615, 1080, 1920)
        gate = D.check(f, expected_s=float(r["duration_s"]), spec=D.export_spec(spec))
        cards.append({"n": r["n"], "file": f.name, "path": str(f), "candidate_id": p["pick_id"],
                      "source_start": p["start"], "source_end": p["end"], "duration_render_s": r["duration_s"],
                      "first_spoken_line": ev["first_line"], "last_line": ev["last_line"],
                      "payoff_line": ev["payoff_line"], "time_to_payoff_s": ev["time_to_payoff_s"],
                      "payoff_reveal_s": ev["payoff_reveal_s"], "penalties": ev["penalties"], "headline": p["hook"],
                      "headline_reveal_s": E.headline_reveal(sents, ev, p["hook"]), "watermark_box": [x, y, w, h],
                      "file_gate": gate, "model_reason": r.get("model_reason"),
                      "ass": str(BASE / "hf20vc" / "production" / "ep" / "work" / (Path(c["file"]).stem + ".ass")),
                      "srt": str(BASE / "hf20vc" / "production" / "ep" / c["srt"]) if c.get("srt") else ""})
        print(f"{f.name}: payoff@{ev['time_to_payoff_s']}s pen {ev['penalties']} gate {[q['check'] for q in gate['problems']]}")
    wmp = ER.wmp_durations([Path(c["path"]) for c in cards])
    for c in cards:
        c["windows_media_player"] = wmp.get(c["file"], wmp)
    ER.jdump(out / "cards.json", cards)
    ER.visual(out, cards)


if __name__ == "__main__":
    main()
