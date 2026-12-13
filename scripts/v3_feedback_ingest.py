"""Build the feedback ledger from the owner's exported ratings and the benchmark answer key (read-only inputs)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from clipcore import feedback as F  # noqa: E402
import v3_analyze_ratings as A  # noqa: E402
import v3_replan as V  # noqa: E402


def main() -> None:
    ratings = json.loads((ROOT / "runs/v3/ratings.original.json").read_text(encoding="utf-8"))
    key = json.loads((ROOT / "runs/bench-creative-v1/REVIEW/answer_key.json").read_text(encoding="utf-8"))
    kmap = {c["neutral_id"]: c for c in key["clips"]}
    out = []
    for e in ratings:
        c = kmap.get(e["clip"])
        pub = (e.get("Would publish as-is") or "").strip().lower() or "undecided"
        ratings_num = {d: A.num(e.get(d)) for d in A.DIMS}
        if c is None:
            out.append(F.record(e["clip"], method="production-polish demonstration (config only)", ratings=ratings_num,
                                publication=pub, notes=e.get("notes", ""), rejection_reasons=A.DEFECTS.get(e["clip"], []),
                                preset="campaign-higgsfield-v2-polish"))
            continue
        old, ctx = V.old_decision(c)
        p = old["plan"]
        out.append(F.record(
            e["clip"], source_moment={"candidate": c["candidate_id"], "start_s": c["source_start"], "end_s": c["source_end"]},
            method=A.CHAIN[c["arm"]] | {"arm": c["arm"]}, headline=c["headline"],
            boundaries={"first_line": p["first_line"], "last_line": p["last_line"], "end_reason": p["end_reason"],
                        "time_to_payoff_s": p["time_to_payoff_s"], "duration_s": p["duration"]},
            preset="campaign-higgsfield-v2", plan={"penalties": p["penalties"]}, ratings=ratings_num, publication=pub,
            rejection_reasons=A.DEFECTS.get(e["clip"], []), notes=e.get("notes", ""),
            campaign_constraints={"duration_s": [30, 60], "watermark": True, "disclosure": True, "spoken_words_unchanged": True}))
    dst = ROOT / "config/feedback/ledger-2026-12-13.json"
    dst.write_text(json.dumps({"source": "runs/v3/ratings.original.json + runs/bench-creative-v1/REVIEW/answer_key.json",
                               "records": out}, indent=1), encoding="utf-8")
    print(len(out), "records ->", dst)


if __name__ == "__main__":
    main()
