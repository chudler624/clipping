"""Choose between competing editorial plans for one moment.

Plans (the existing plan, the ending-first plan, alternative boundaries) are each scored on a rubric by a reviewer that
sees only the headline and the cut's words, then filtered by hard problems (campaign duration range, boundary defects found
in the actual cut or export). The strongest complete story wins. Neither the shortest plan nor the ending-first plan is
preferred; duration only breaks near-ties. A previously approved cut is protected: it is replaced only when an alternative is
clearly better on the rubric and the approved cut has no hard problem, and every such decision records its reason.
"""
from __future__ import annotations

WEIGHTS = {"interest": 1.5, "opening_clarity": 1.5, "completeness": 2.0, "payoff_quality": 1.5, "resolution": 1.5, "context": 1.0,
           "headline_relevance": 1.0}
TIE_BAND = 0.02          # share of the maximum score within which the shorter plan wins
REPLACE_MARGIN = 0.10    # an approved cut is replaced only by a plan at least this much better (share of the maximum)


def rubric_score(scores: dict) -> float:
    tot = sum(WEIGHTS.values()) * 5.0
    return sum(WEIGHTS[k] * float(scores.get(k, 0)) for k in WEIGHTS) / tot


def duration_problems(duration_s: float, rng: tuple) -> list[str]:
    lo, hi = rng
    out = []
    if lo is not None and duration_s < lo:
        out.append(f"shorter_than_campaign_minimum ({duration_s:.1f} s < {lo} s)")
    if hi is not None and duration_s > hi:
        out.append(f"longer_than_campaign_maximum ({duration_s:.1f} s > {hi} s)")
    return out


def select(plans: list[dict], rng: tuple, protected: str | None = None) -> dict:
    """plans: [{'name', 'duration_s', 'scores' {rubric}, 'hard_problems' [...]}]. rng: (min_s or None, max_s or None)."""
    rows, excluded = [], []
    for p in plans:
        probs = list(p.get("hard_problems") or []) + duration_problems(p["duration_s"], rng)
        row = {**p, "score": round(rubric_score(p["scores"]), 4), "problems": probs}
        (excluded if probs else rows).append(row)
    out = {"ranked": [], "excluded": [{"name": e["name"], "problems": e["problems"], "score": e["score"]} for e in excluded],
           "selected": None, "regression_note": None}
    if not rows:
        return out
    best = max(r["score"] for r in rows)
    near = [r for r in rows if best - r["score"] <= TIE_BAND]
    winner = min(near, key=lambda r: r["duration_s"])
    out["ranked"] = [{"name": r["name"], "score": r["score"], "duration_s": r["duration_s"]} for r in sorted(rows, key=lambda r: -r["score"])]
    out["selected"] = winner["name"]
    if protected:
        prot = next((r for r in rows if r["name"] == protected), None)
        prot_ex = next((e for e in excluded if e["name"] == protected), None)
        if prot is not None:
            if winner["name"] != protected and winner["score"] - prot["score"] < REPLACE_MARGIN:
                out["selected"] = protected
                out["regression_note"] = {"changed": False, "verdict": "the approved cut stays preferred: the alternative is not clearly better "
                                          f"({winner['score']:.2f} vs {prot['score']:.2f}, margin needed {REPLACE_MARGIN})",
                                          "alternative": winner["name"]}
            elif winner["name"] != protected:
                out["regression_note"] = {"changed": True, "verdict": f"{winner['name']} replaces the approved cut ({winner['score']:.2f} vs {prot['score']:.2f})",
                                          "alternative": winner["name"]}
        elif prot_ex is not None:
            out["regression_note"] = {"changed": True, "verdict": f"the approved cut has hard problems: {prot_ex['problems']}", "alternative": winner["name"]}
    return out


# ------------------------------------------------------------------ building and scoring plans (needs the sentence list)
RUBRIC_SCHEMA = {"type": "object", "properties": {
    **{k: {"type": "integer", "minimum": 0, "maximum": 5} for k in WEIGHTS},
    "summary": {"type": "string"}, "weakest": {"type": "string"}},
    "required": [*WEIGHTS, "summary", "weakest"]}


def alternatives(sents: list[dict], anchors: list[dict], payoff_k: int, legacy: dict, rules3: dict, cut, end_options, flat, max_extra: int = 3) -> list[dict]:
    """Competing cuts of one moment. anchors: [{'name', 'start_k', 'end_i'}] (existing plan, ending-first plan; end_i = flat word index of the
    last word). Every combination of the anchors' openings with the anchors' endings plus up to ``max_extra`` natural endings between them.
    cut/end_options/flat are story_plan._cut, boundaries.end_options, boundaries.flat (passed in so this module stays pure)."""
    fl = flat(sents)
    starts = sorted({a["start_k"] for a in anchors})
    end_is = {a["end_i"] for a in anchors}
    lo_i, hi_i = min(end_is), max(end_is)
    if hi_i > lo_i:
        opts = end_options(fl, sents, sents[payoff_k]["i1"], rules3, fl[hi_i]["end"] + 0.1, None, sents[payoff_k]["i0"], max_cross=1)
        mids = [o["i"] for o in opts if lo_i < o["i"] < hi_i and o["i"] not in end_is]
        step = max(1, len(mids) // max_extra) if mids else 1
        end_is |= set(mids[::step][:max_extra])
    out, seen = [], set()
    for sk in starts:
        for ei in sorted(end_is):
            if sk > payoff_k or fl[ei]["end"] < sents[payoff_k]["end"]:
                continue
            try:
                p = cut(sents, sk, ei, payoff_k, legacy, rules3, 0.0, 999.0)
            except Exception:
                continue
            key = (round(p["start"], 1), round(p["end"], 1))
            if key in seen:
                continue
            seen.add(key)
            names = [a["name"] for a in anchors if a["start_k"] == sk and a["end_i"] == ei]
            out.append({"name": "+".join(names) if names else f"alt_s{sk}_e{ei}", "source": "anchor" if names else "alternative",
                        "start_k": sk, "end_i": ei, "end_k": next((j for j, s2 in enumerate(sents) if s2["i0"] <= ei <= s2["i1"]), None),
                        "plan": p, "duration_s": p["duration"]})
    return out


def rubric_prompt(pack, sents: list[dict], start_k: int, end_k: int, headline: str, dur: float) -> tuple[str, str]:
    from pathlib import Path

    from clipcore import editorial_pass as EP
    system = (Path(pack) / "rubric.md").read_text(encoding="utf-8")
    return system, f"On-screen headline: {headline}\n\nClip transcript ({dur:.0f} s):\n{EP.window_lines(sents, start_k, end_k)}"


def run_rubric(call, pack, sents: list[dict], start_k: int, end_k: int, headline: str, dur: float, retries: int = 1) -> dict:
    import json
    system, user = rubric_prompt(pack, sents, start_k, end_k, headline, dur)
    for _ in range(retries + 1):
        try:
            ans = json.loads(call(system, user, RUBRIC_SCHEMA))
        except json.JSONDecodeError:
            continue
        if all(k in ans for k in RUBRIC_SCHEMA["required"]):
            return {"ok": True, "answer": ans}
    return {"ok": False, "answer": {}}
