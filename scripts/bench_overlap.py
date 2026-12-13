"""Post-hoc diagnostic (after all selections are final): how much of each independently chosen clip lies inside a
campaign-suggested moment. Campaign moments are human-curated references, not verified performers."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "runs" / "bench-creative-v1"
ref = json.loads((ROOT / "campaigns/higgsfield-20vc/reference-isolated/suggested_moments.json").read_text(encoding="utf-8"))["moments"]


def ov(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


out = {}
for arm in ("armA", "armB", "armB2"):
    sel = json.loads((B / arm / "selection.json").read_text(encoding="utf-8"))
    rows = []
    for d in sel["decisions"]:
        if d["candidate_id"] not in sel["chosen"]:
            continue
        a, b = d["plan"]["start"], d["plan"]["end"]
        hits = []
        for m in ref:
            o = sum(ov(a, b, s["start_s"], s["end_s"]) for s in m["segments"])
            if o >= 8.0:
                hits.append({"moment": m["n"], "category": m["category"], "overlap_s": round(o, 1)})
        rows.append({"candidate_id": d["candidate_id"], "window": [round(a, 1), round(b, 1)], "headline": d["headline"], "campaign_moments_overlapped": hits})
    out[arm] = rows
    found = sorted({h["moment"] for r in rows for h in r["campaign_moments_overlapped"]})
    print(arm, "clips overlapping a campaign moment:", sum(1 for r in rows if r["campaign_moments_overlapped"]), "of", len(rows), "moments:", found)
(B / "overlap_with_campaign.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
