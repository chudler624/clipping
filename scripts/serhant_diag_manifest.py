"""Serhant diagnostic (V3.2 frozen results, read-only): build the manifest of rejected near-miss cuts, deduplicate and map them.

Reads runs/v33/serhant/plan_merged.json (never writes it). Writes runs/v34/diag/manifest.json.
"""
from __future__ import annotations
import json, random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "runs" / "v33" / "serhant" / "plan_merged.json"
OUT = ROOT / "runs" / "v34" / "diag"


def overlap(a, b):
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    inter = max(0.0, hi - lo)
    return inter, inter / max(1e-9, min(a[1] - a[0], b[1] - b[0]))


def build():
    d = json.loads(PLAN.read_text(encoding="utf-8"))
    cands = []
    for r in d["records"]:
        cid = r["candidate_id"]
        v3 = r["v3"]
        if v3.get("status") == "ok":
            rv = r.get("v3_review") or {}
            ans = rv.get("answer") or {}
            cands.append({"cand_key": f"V3-{cid}", "path": "v3", "candidate_id": cid, "plan": v3["plan"], "headline": v3["headline"],
                          "emphasis": v3.get("emphasis", []), "reviewer_verdict": ans.get("verdict"), "reviewer_reason": ans.get("reason"),
                          "reviewer_vetoes": rv.get("vetoes", []), "reviewer_answer": ans, "reviewer_model": "qwen3.5:9b",
                          "reviewer_confidence": None})
        s = r.get("story") or {}
        cut = s.get("cut") or {}
        if cut.get("status") == "ok":
            ans = (s.get("review") or {}).get("answer") or {}
            accepted = (s.get("decision") or {}).get("status") == "ok"
            sa = (s.get("story") or {}).get("answer") or {}
            cands.append({"cand_key": f"SF-{cid}", "path": "story_first", "candidate_id": cid, "plan": cut["plan"],
                          "headline": (s.get("headline") or {}).get("final"), "emphasis": sa.get("emphasis_words", []),
                          "reviewer_verdict": ans.get("verdict"), "reviewer_reason": ans.get("reason"),
                          "reviewer_vetoes": [] if accepted else [(s.get("decision") or {}).get("reject_reason")],
                          "reviewer_answer": ans, "reviewer_model": "qwen3.5:9b", "reviewer_confidence": None,
                          "planner_story": sa, "accepted_by_reviewer": accepted})
    return d, cands


def group(cands):
    """Cluster cuts that are the same or effectively the same: >=90% mutual overlap of the shorter cut, or identical start and end within 0.5 s."""
    n = len(cands)
    parent = list(range(n))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    rel = []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = cands[i]["plan"], cands[j]["plan"]
            inter, frac = overlap((a["start"], a["end"]), (b["start"], b["end"]))
            same = abs(a["start"] - b["start"]) <= 0.5 and abs(a["end"] - b["end"]) <= 0.5
            if inter > 0:
                rel.append({"a": cands[i]["cand_key"], "b": cands[j]["cand_key"], "overlap_s": round(inter, 2), "overlap_of_shorter": round(frac, 3),
                            "identical_cut": same})
            if same:
                parent[find(i)] = find(j)
    return rel, [find(i) for i in range(n)]


if __name__ == "__main__":
    d, cands = build()
    rel, roots = group(cands)
    print(len(cands), "cuts;", len(set(roots)), "after identical-cut merge")
    for r in rel:
        print(r)
