"""Reconcile the owner's exported blind ratings with the AI reviewer's decisions (run AFTER rating).

    python scripts/diag_reconcile.py ratings_serhant_diagnostic.json runs/v34/REVIEW/answer_key.json [--out runs/v34/reconciliation.json]

Measures potential false rejection (reviewer rejected, owner would publish as-is / after minor corrections) and, per reviewer objection type
(opening unclear / ending incomplete / headline not delivered) and per assistant-classified reason category (A-E), what the owner thought of the
dimension concerned. Owner ratings are preferences and perceived publication readiness, not audience performance.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path

PUB = ["Would publish as-is", "Would publish after minor corrections", "Would publish after substantial corrections", "Would reject"]
DIMS = ["moment", "hook", "headline", "complete", "captions", "visual", "audio", "overall"]
FLAG_DIM = {"opening": "hook", "ending": "complete", "headline": "headline"}


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def reconcile(ratings: dict, key: dict) -> dict:
    r = ratings.get("ratings", ratings)
    rows = []
    for k in key["A"]:
        pub = r.get(f"{k['id']}|pub") or None
        rows.append({"id": k["id"], "role": k["role"], "reviewer": k["reviewer_verdict"], "owner_decision": pub, "flags": k["flags"],
                     "scores": {d: _num(r.get(f"{k['id']}|{d}")) for d in DIMS}, "note": r.get(f"{k['id']}|note", ""),
                     "cats": sorted({c["cat"] for c in k.get("assistant_classification", [])}), "classification": k.get("assistant_classification", [])})
    rated = [x for x in rows if x["owner_decision"]]
    rej = [x for x in rated if x["role"] == "reviewer_rejected"]
    cnt = {p: sum(1 for x in rej if x["owner_decision"] == p) for p in PUB}
    out = {"rated_clips": len(rated), "clips": len(rows), "reviewer_rejected_rated": len(rej), "owner_decisions_on_rejected": cnt,
           "false_rejection_strict": {"n": cnt[PUB[0]], "of": len(rej), "rate": round(cnt[PUB[0]] / len(rej), 3) if rej else None},
           "false_rejection_lenient": {"n": cnt[PUB[0]] + cnt[PUB[1]], "of": len(rej), "rate": round((cnt[PUB[0]] + cnt[PUB[1]]) / len(rej), 3) if rej else None},
           "control_reviewer_accepted": [{"id": x["id"], "owner_decision": x["owner_decision"], "overall": x["scores"]["overall"]} for x in rows if x["role"] != "reviewer_rejected"]}
    by_flag = {}
    for f, dim in FLAG_DIM.items():
        a = [x for x in rej if x["flags"].get(f)]
        b = [x for x in rej if not x["flags"].get(f)]
        by_flag[f] = {"dimension": dim, "flagged_n": len(a), "flagged_mean": _mean([x["scores"][dim] for x in a]), "unflagged_n": len(b), "unflagged_mean": _mean([x["scores"][dim] for x in b]),
                      "flagged_publish_ok_n": sum(1 for x in a if x["owner_decision"] in PUB[:2])}
    out["by_reviewer_objection"] = by_flag
    by_cat = {}
    for cat in "ABCDE":
        xs = [x for x in rej if cat in x["cats"]]
        only = [x for x in xs if x["cats"] == [cat]]
        by_cat[cat] = {"clips_with_reason_of_category": len(xs), "overall_mean": _mean([x["scores"]["overall"] for x in xs]),
                       "publish_ok_n": sum(1 for x in xs if x["owner_decision"] in PUB[:2]), "clips_with_only_this_category": len(only),
                       "only_overall_mean": _mean([x["scores"]["overall"] for x in only]), "only_publish_ok_n": sum(1 for x in only if x["owner_decision"] in PUB[:2])}
    out["by_assistant_reason_category"] = by_cat
    out["per_clip"] = [{k: x[k] for k in ("id", "role", "reviewer", "owner_decision", "scores", "cats", "note")} for x in rows]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ratings")
    ap.add_argument("key")
    ap.add_argument("--out", default="runs/v34/reconciliation.json")
    a = ap.parse_args()
    res = reconcile(json.loads(Path(a.ratings).read_text(encoding="utf-8")), json.loads(Path(a.key).read_text(encoding="utf-8")))
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "per_clip"}, indent=1))
