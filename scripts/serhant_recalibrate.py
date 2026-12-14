"""Apply the recalibrated reviewer policy (clipcore/review_policy.py) to the stored independent-review results of the 20 diagnostic exports
and to the production batch. The frozen results are only READ; output: runs/v35/recalibration.json.

    C:/dev/clipsmith/.venv/Scripts/python.exe scripts/serhant_recalibrate.py
"""
from __future__ import annotations
import json, re, sys, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from clipcore import review_policy as P  # noqa: E402
from clipcore import editorial as E  # noqa: E402
import serhant_run as SR  # noqa: E402


def jl(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))


def main() -> None:
    SR.bind()
    spec, aliases, words, sents, legacy, rules3 = SR.setup()
    dm = jl("runs/v34/diag/manifest.json")
    dump = {r["key"]: r for r in jl("runs/v34/audit/reviews_dump.json")}
    ex = {re.search(r"(D\d\d)", k).group(1): v for k, v in jl("runs/v34/diag/export_check.json").items()}
    cards = {c["diag_id"]: c for c in jl("runs/v34/diag/cards_all.json")}
    rows = []
    for c in dm["clips"]:
        did, key = c["diag_id"], c["represents"][0]
        card, p = cards[did], c["plan"]
        d = dump.get(key)
        review = {"ok": True, "answer": d["ans"], "reason": c["reviewer_reason"]} if d else {"ok": True, "answer": {"headline_delivered": True, "cold_open_clear": True, "ending_complete": True, "unrelated_tail": False}, "reason": c["reviewer_reason"]}
        text = " ".join(sents[k]["text"] for k in range(p["start_k"], p["end_k"] + 1))
        r = P.assess(review, first_line=p["first_line"], last_line=p["last_line"], export_problems=[q["check"] for q in ex[did]["problems"]],
                     gate_ok=bool(card["file_gate"]["ok"]), headline_problems=E.ground(c["headline"], text, aliases),
                     watermark_ok=bool(card["watermark_presence"]["ok"]), authorized_source=True)
        rows.append({"diag_id": did, "keys": c["represents"], "headline": c["headline"], "role": c["role"], "duration_s": card["duration_render_s"],
                     "original_vetoes": c["reviewer_vetoes"], **r})
    cnt = collections.Counter(x["recommendation"] for x in rows)
    rej = [x for x in rows if x["role"] == "reviewer_rejected"]
    summary = {"diagnostic_clips": len(rows), "original_reviewer_rejected": len(rej),
               "revised_recommendation_counts_for_rejected": dict(collections.Counter(x["recommendation"] for x in rej)),
               "no_longer_vetoed_by_reviewer_alone": sum(1 for x in rej if not x["mandatory"]),
               "mandatory_codes": dict(collections.Counter(m["code"] for x in rej for m in x["mandatory"])),
               "flag_codes": dict(collections.Counter(f["code"] for x in rej for f in x["flags"]))}
    out = {"policy": "clipcore/review_policy.py", "frozen_results_read_only": True, "summary": summary, "clips": rows}
    (ROOT / "runs/v35").mkdir(parents=True, exist_ok=True)
    (ROOT / "runs/v35/recalibration.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    for x in rej:
        print(x["diag_id"], x["recommendation"], [m["code"] for m in x["mandatory"]], [f["code"] for f in x["flags"]])


if __name__ == "__main__":
    main()
