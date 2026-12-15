"""Near-miss triage of a discovery plan (plan.json from the engine's plan stage).

The frozen engine accepts a cut only when its independent reviewer raises NO objection. The investigation of the app's real Serhant run (0 of 20 accepted) found that every
cut its rule planner had accepted was then vetoed on the reviewer's SUBJECTIVE objection (opening, ending, headline wording), none citing a campaign, rights, factual or technical rule.
This module does not change the engine or its accepted set. It reads the plan afterwards and applies the project's own review policy (clipcore/review_policy.py):

  * a MANDATORY defect (headline not supported by the words, a cut that starts on a lowercase fragment or ends on a question/dangling word) keeps a cut out of the offer;
    a fixable one is listed as `fix_required` (never rendered automatically);
  * everything the reviewer said about opening, ending or headline is kept as a visible ADVISORY flag in the reviewer's own words;
  * duplicates and heavy overlaps are collapsed to the better cut; an optional cap protects GPU time (the number left out is reported); there is no quota.

Nothing here is a prediction of how a clip will perform. It decides what reaches the owner's review queue, flagged, never what gets approved or posted."""
from __future__ import annotations

import sys

from .profiles import PROJECT_ROOT

OVERLAP = 0.5
TRUNCATION = ("OutputTruncated", "cut off at the length limit")


def _policy():
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    from clipcore import review_policy
    return review_policy


def _headline(v) -> str:
    if isinstance(v, dict):
        return str(v.get("final") or v.get("planner") or "")
    return str(v or "")


def _paths(rec: dict) -> list[dict]:
    """The cuts the rule planners accepted for this candidate that the reviewer then vetoed (one per planner path)."""
    out = []
    v3 = rec.get("v3") or {}
    if v3.get("status") == "ok" and v3.get("plan") and rec.get("v3_review"):
        p = v3["plan"]
        out.append({"path": "v3", "plan": p, "headline": _headline(v3.get("headline")), "emphasis": v3.get("emphasis") or [], "review": rec["v3_review"],
                    "payoff_k": v3.get("payoff_sentence"), "penalty": float(p.get("penalty_total") or 0.0)})
    st = rec.get("story") or {}
    cut = st.get("cut") or {}
    if cut.get("status") == "ok" and cut.get("plan") and st.get("review"):
        p = cut["plan"]
        out.append({"path": "story", "plan": p, "headline": _headline(st.get("headline")), "emphasis": ((st.get("story") or {}).get("answer") or {}).get("emphasis_words") or [],
                    "review": st["review"], "payoff_k": p.get("payoff_k") or ((st.get("story") or {}).get("answer") or {}).get("payoff_sentence"), "penalty": float(p.get("penalty_total") or 0.0)})
    return out


def _truncated(rec: dict) -> bool:
    texts = [str((rec.get("final") or {}).get("reject_reason") or ""), str((rec.get("v3") or {}).get("reject_reason") or ""),
             str(((rec.get("story") or {}).get("cut") or {}).get("reject_reason") or ""), str(((rec.get("story") or {}).get("decision") or {}).get("reject_reason") or "")]
    return any(t in x for x in texts for t in TRUNCATION)


def near_misses_from_plan(plan: dict, *, sents: list[dict], ground, aliases: dict | None = None, cap: int = 6) -> dict:
    """{candidates, fix_required, excluded, infrastructure, deferred, note}. ``ground(headline, text) -> problems`` is the project's headline grounding check."""
    pol = _policy()
    res = {"candidates": [], "fix_required": [], "excluded": [], "infrastructure": [], "deferred": 0, "note": ""}
    if plan.get("chosen"):
        res["note"] = "the engine accepted clips for this run; near misses are only offered when it accepted none"
        return res
    items = []
    for rec in plan.get("records", []):
        if (rec.get("final") or {}).get("status") == "ok":
            continue
        if _truncated(rec):
            res["infrastructure"].append({"candidate_id": rec["candidate_id"], "why": "the planner's answer was cut off at its length limit: an infrastructure failure, not a judgement about the moment"})
        for c in _paths(rec):
            p = c["plan"]
            text = " ".join((sents[k].get("text") or "") for k in range(p["start_k"], p["end_k"] + 1) if 0 <= k < len(sents))
            hp = ground(c["headline"], text) if sents else []
            a = pol.assess(c["review"], first_line=p["first_line"], last_line=p["last_line"], export_problems=[], gate_ok=True, headline_problems=hp, watermark_ok=True, authorized_source=True)
            row = {"candidate_id": rec["candidate_id"], "path": c["path"], "start_k": p["start_k"], "end_k": p["end_k"], "payoff_k": c["payoff_k"], "headline": c["headline"], "emphasis": c["emphasis"],
                   "duration_s": p.get("duration"), "first_line": p["first_line"], "last_line": p["last_line"], "votes": rec.get("votes"), "planner_penalty": c["penalty"],
                   "recommendation": a["recommendation"], "flags": a["flags"], "mandatory": a["mandatory"], "original_verdict": a["original_verdict"], "original_reason": a["original_reason"],
                   "rank_penalty": a["rank_penalty"]}
            items.append(row)
    items.sort(key=lambda r: (r["rank_penalty"], r["planner_penalty"], -(r["votes"] or 0), r["candidate_id"], r["path"]))
    keep: list[dict] = []
    for r in items:
        span = set(range(r["start_k"], r["end_k"] + 1))
        dup = next((k for k in keep if len(span & set(range(k["start_k"], k["end_k"] + 1))) / min(len(span), k["end_k"] - k["start_k"] + 1) >= OVERLAP), None)
        if dup:
            continue
        keep.append(r)
    for r in keep:
        if r["recommendation"] in ("publish_candidate", "publish_candidate_with_flags"):
            res["candidates"].append(r)
        elif r["recommendation"] == "fix_required":
            res["fix_required"].append(r)
        else:
            res["excluded"].append(r)
    if cap is not None and len(res["candidates"]) > cap:
        res["deferred"] = len(res["candidates"]) - cap
        res["candidates"] = res["candidates"][:cap]
    res["note"] = (f"{len(res['candidates'])} flagged near miss(es) offered"
                   + (f", {res['deferred']} more not rendered (cap)" if res["deferred"] else "") + (f", {len(res['fix_required'])} need a boundary fix first" if res["fix_required"] else ""))
    return res
