"""Independent candidate evaluation: every candidate is judged ALONE against the editorial rubric (one model call
each, identical instructions, surrounding transcript context), and the ranking is deterministic code. Because no call
ever sees another candidate, list position cannot influence a judgment (the measured weakness of comparative
ranking, docs/16). Optionally a comparative review of a small finalist pool follows.

Nothing the model sees identifies the candidate: no id, timestamp, heuristic rank, neighbour list or earlier score.
Standard library only; the model client is injected like everywhere else (``call(system, user[, schema=])``).
"""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from . import gates
from . import selection as S
from .selection import Candidate, SelectionError

CONTEXT_WORDS_INDEPENDENT = 120
MIN_COVERAGE = 0.8          # fewer evaluated candidates than this share of the pool fails the arm


def format_candidate(c: Candidate, context_words: int = CONTEXT_WORDS_INDEPENDENT) -> str:
    return (f"LENGTH: {c.end - c.start:.0f}s\n"
            f"BEFORE: {S._tail(c.before, context_words) or '(start of episode)'}\n"
            f"CLIP: {c.text}\n"
            f"AFTER: {S._head(c.after, context_words) or '(end of episode)'}")


def build_eval_prompt(mode: str, pack: Path, c: Candidate, brief: str, *, min_s: float = 20, max_s: float = 60,
                      context_words: int = CONTEXT_WORDS_INDEPENDENT) -> tuple[str, str]:
    pack = Path(pack)
    name = {"skilled": "evaluate.md", "basic": "evaluate_basic.md"}.get(mode)
    if name is None:
        raise ValueError(f"unknown mode {mode!r}")
    system = (pack / name).read_text(encoding="utf-8").strip()
    user = []
    if brief.strip():
        user.append("CAMPAIGN BRIEF:\n" + brief.strip())
    if mode == "skilled":
        user.append(f"ALLOWED LENGTH: {min_s:.0f}-{max_s:.0f} seconds.")
    user.append("CANDIDATE:\n\n" + format_candidate(c, context_words))
    user.append("Evaluate this candidate. Reply with the JSON object only.")
    return system, "\n\n".join(user)


def eval_schema(mode: str) -> dict:
    if mode == "basic":
        return {"type": "object", "required": ["score_1_10", "reason"], "properties": {
            "score_1_10": {"type": "integer", "minimum": 1, "maximum": 10}, "reason": {"type": "string"}}}
    dim = {"type": "object", "required": ["score", "quote"], "properties": {
        "score": {"type": "integer", "minimum": 1, "maximum": 5}, "quote": {"type": "string"}}}
    return {"type": "object", "required": ["gate_pass", "gate_failed", "overall_1_10", "reason", "rubric"], "properties": {
        "gate_pass": {"type": "boolean"}, "gate_failed": {"type": "string"},
        "overall_1_10": {"type": "integer", "minimum": 1, "maximum": 10}, "reason": {"type": "string"},
        "rubric": {"type": "object", "required": S.RUBRIC_DIMENSIONS, "properties": {d: dim for d in S.RUBRIC_DIMENSIONS}}}}


def parse_eval(mode: str, text: str) -> dict:
    obj = S.extract_json_object(text)
    if mode == "basic":
        v = obj.get("score_1_10")
        if not S._is_int(v) or not 1 <= v <= 10:
            raise SelectionError("'score_1_10' must be an integer 1-10")
        return {"gate_pass": True, "gate_failed": "", "overall_1_10": v, "reason": str(obj.get("reason", "")), "rubric": None}
    if not isinstance(obj.get("gate_pass"), bool):
        raise SelectionError("'gate_pass' must be true or false")
    ov = obj.get("overall_1_10")
    if not S._is_int(ov) or not 1 <= ov <= 10:
        raise SelectionError("'overall_1_10' must be an integer 1-10")
    rub = obj.get("rubric")
    if not isinstance(rub, dict):
        raise SelectionError("'rubric' is missing")
    for d in S.RUBRIC_DIMENSIONS:
        e = rub.get(d)
        if not isinstance(e, dict):
            raise SelectionError(f"rubric is missing dimension '{d}'")
        if not S._is_int(e.get("score")) or not 1 <= e["score"] <= 5:
            raise SelectionError(f"rubric '{d}' score must be an integer 1-5")
        if not str(e.get("quote", "")).strip():
            raise SelectionError(f"rubric '{d}' needs a non-empty quote")
    return {"gate_pass": obj["gate_pass"], "gate_failed": str(obj.get("gate_failed", "")), "overall_1_10": ov,
            "reason": str(obj.get("reason", "")), "rubric": {d: {"score": rub[d]["score"], "quote": str(rub[d]["quote"])}
                                                            for d in S.RUBRIC_DIMENSIONS}}


def quality(ev: dict) -> float:
    """Deterministic editorial score: mean of the 12 dimension scores (skilled) or the single 1-10 rating (basic)."""
    if ev.get("rubric"):
        return sum(e["score"] for e in ev["rubric"].values()) / len(ev["rubric"])
    return float(ev["overall_1_10"])


def rank_evaluations(evals: dict[int, dict], by_id: dict) -> list[int]:
    """Gate passers first, then higher quality, then higher overall, then earlier start (all deterministic)."""
    return sorted(evals, key=lambda i: (not evals[i]["gate_pass"], -quality(evals[i]), -evals[i]["overall_1_10"],
                                        by_id[i].start, i))


def run_independent(arm: str, mode: str, call, pool: list[Candidate], brief: str, k: int, pack: Path, episode: str = "",
                    retries: int = 2, min_s: float = 20, max_s: float = 60, with_schema: bool = False,
                    call_order: str = "chrono", context_words: int = CONTEXT_WORDS_INDEPENDENT,
                    review: "str | None" = None, review_orders: "tuple[str, ...]" = ("chrono", "reversed"),
                    batch_size: int = 30, review_call=None) -> S.Selection:
    """Evaluate every candidate alone, rank deterministically, keep the best ``k`` that share no footage.
    ``review`` ('basic' or 'skilled') adds a comparative pass over the top k+3 finalists, voted over ``review_orders``.
    A candidate whose evaluation still fails after ``retries`` is excluded and listed; fewer than MIN_COVERAGE of the
    pool evaluated fails the arm. Nothing is padded. ``review_call`` lets the finalist review use a client with a larger
    output budget than the one-candidate evaluations."""
    by_id = {c.id: c for c in pool}
    schema = eval_schema(mode)
    evals: dict[int, dict] = {}
    failed: list[int] = []
    calls: list = []
    settings = {"mode": f"independent-{mode}", "k": k, "pool_size": len(pool), "retries": retries,
                "pack_version": S._pack_version(Path(pack)), "call_order": call_order, "context_words": context_words,
                "review": None}
    for c in S.sequence(pool, call_order):
        system, user = build_eval_prompt(mode, pack, c, brief, min_s=min_s, max_s=max_s, context_words=context_words)
        try:
            evals[c.id] = S._ask(call, system, user, lambda t, m=mode: parse_eval(m, t), retries, "evaluate", calls,
                                 schema, with_schema)
        except SelectionError:
            failed.append(c.id)
    failed.sort()
    settings["coverage"] = {"evaluated": len(evals), "pool": len(pool), "failed": failed}
    if len(evals) < max(1, MIN_COVERAGE * len(pool)) or len(evals) == 0:
        return S.Selection(arm, episode, [], [], settings, calls, False,
                           f"only {len(evals)} of {len(pool)} candidates could be evaluated")
    order = rank_evaluations(evals, by_id)
    verdicts = [{"id": i, "gate_pass": evals[i]["gate_pass"], "gate_failed": evals[i]["gate_failed"],
                 "score_1_10": evals[i]["overall_1_10"], "reason": evals[i]["reason"]} for i in sorted(evals)]
    settings["evaluations"] = {str(i): {"gate_pass": evals[i]["gate_pass"], "gate_failed": evals[i]["gate_failed"],
                                        "overall_1_10": evals[i]["overall_1_10"], "quality": round(quality(evals[i]), 3)}
                               for i in sorted(evals)}
    if mode == "skilled":
        found, total, missing = S.quote_check([{"id": i, "rubric": evals[i]["rubric"]} for i in sorted(evals)], by_id)
        settings["quote_check"] = {"found": found, "total": total, "missing": missing}
    ranked_picks = [{"id": i, "rank": r + 1, "reason": evals[i]["reason"], "rubric": evals[i]["rubric"]}
                    for r, i in enumerate(order)]
    if review:
        m = S.list_size(k, len(order))
        finalists = [i for i in order[:m]]
        settings["review"] = {"mode": review, "finalists": finalists, "orders": list(review_orders)}
        sub = S.run_arm(arm, review, review_call or call, [by_id[i] for i in finalists], brief, k, pack, episode, retries, batch_size,
                        min_s, max_s, with_schema, orders=tuple(review_orders))
        calls += sub.calls
        if not sub.ok:
            return S.Selection(arm, episode, [], verdicts, settings, calls, False, f"finalist review failed: {sub.error}")
        kept, dropped = sub.picks, sub.settings.get("dropped", {"overlap": [], "gate": []})
        for p in kept:
            p["rubric"] = evals[p["id"]]["rubric"]
        settings["review"]["order_agreement"] = sub.settings.get("order_agreement")
    else:
        kept, dropped = S.select_from_ranked(ranked_picks, verdicts, by_id, k)
    settings.update({"dropped": dropped, "shortfall": k - len(kept),
                     "deterministic_flags": {str(p["id"]): f for p in kept
                                             if (f := gates.failures(by_id[p["id"]], min_s, max_s))}})
    return S.Selection(arm, episode, kept, verdicts, settings, calls, True, None)
