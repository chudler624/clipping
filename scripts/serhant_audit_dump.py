"""Dump every independent-reviewer decision with the cut text and its source neighbours (read-only audit helper)."""
from __future__ import annotations
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_run as SR
import serhant_diag_manifest as M

SR.bind()
spec, aliases, words, sents, legacy, rules3 = SR.setup()
d, cands = M.build()
recs = {r["candidate_id"]: r for r in d["records"]}
rows = []
for c in cands:
    if c["cand_key"] == "SF-1":
        continue
    p = c["plan"]
    sk, ek = p["start_k"], p["end_k"]
    cid = c["candidate_id"]
    r = recs[cid]
    rev = (r.get("v3_review") if c["path"] == "v3" else (r["story"].get("review"))) or {}
    ans = rev.get("answer") or {}
    rows.append({"key": c["cand_key"], "ok_flag": rev.get("ok"), "attempts": len(rev.get("attempts", [])), "headline": c["headline"], "start": p["start"], "end": p["end"], "dur": p["duration"],
                 "start_k": sk, "end_k": ek, "ans": ans,
                 "before": [f"[{k}] {sents[k]['speaker']}: {sents[k]['text']}" for k in range(max(0, sk - 2), sk)],
                 "cut": [f"[{k}] {sents[k]['speaker']}: {sents[k]['text']}" for k in range(sk, ek + 1)],
                 "after": [f"[{k}] {sents[k]['speaker']}: {sents[k]['text']}" for k in range(ek + 1, min(len(sents), ek + 4))]})
Path(ROOT / "runs/v34/audit").mkdir(parents=True, exist_ok=True)
json.dump(rows, open(ROOT / "runs/v34/audit/reviews_dump.json", "w", encoding="utf-8"), indent=1)
out = []
for r in rows:
    a = r["ans"]
    out.append(f"### {r['key']} | {r['dur']:.1f}s | headline: {r['headline']} | review ok={r['ok_flag']} attempts={r['attempts']}")
    out.append("BEFORE: " + " / ".join(x[:140] for x in r["before"]))
    out.append("CUT:\n" + "\n".join("  " + x for x in r["cut"]))
    out.append("AFTER: " + " / ".join(x[:140] for x in r["after"]))
    out.append(f"REVIEW: verdict={a.get('verdict')} hl_delivered={a.get('headline_delivered')} cold_open_clear={a.get('cold_open_clear')} ending_complete={a.get('ending_complete')} unrelated_tail={a.get('unrelated_tail')} tail={a.get('tail_lines')} padding={a.get('padding_lines')}")
    out.append(f"  unclear_phrase: {a.get('unclear_phrase')!r}\n  still_waiting_for: {a.get('still_waiting_for')!r}\n  headline_gap: {a.get('headline_gap')!r}\n  summary: {a.get('summary')}\n  reason: {a.get('reason')}\n")
(ROOT / "runs/v34/audit/reviews_dump.md").write_text("\n".join(out), encoding="utf-8")
print(len(rows), "reviews;", "ok flags:", {r['ok_flag'] for r in rows}, "attempts:", sorted({r['attempts'] for r in rows}))
