"""Story-first (ending-first) editorial planning, engine v3.1.

V3 anchored on the payoff and stretched forward until a grammatical ending cleared the campaign minimum; the model that
wrote the headline never saw the cut. Here the model first states the central story and where it CONCLUDES, then the
earliest opening a cold viewer needs; rules cut exactly that (snapping the conclusion to the nearest natural boundary, never
extending toward a duration); the campaign range then accepts or rejects the story as it is; and an independent model
reviews only the finished cut and its headline. Stdlib + clipcore only. ``call(system, user, schema) -> str`` is any chat
function (``editorial_pass.make_ollama_editor``).
"""
from __future__ import annotations

import json
from pathlib import Path

from clipcore import boundaries as B
from clipcore import editorial as E
from clipcore import editorial_pass as EP

PLANNER_SCHEMA = {
    "type": "object",
    "properties": {
        "central_insight": {"type": "string"},
        "audience": {"type": "string"},
        "reason_to_watch": {"type": "string"},
        "conclusion_sentence": {"type": "integer"},
        "payoff_sentence": {"type": "integer"},
        "opening_sentence": {"type": "integer"},
        "optional_context_sentence": {"type": "integer"},
        "necessary_context": {"type": "string"},
        "qualifications": {"type": "array", "items": {"type": "string"}},
        "headline_promise": {"type": "string"},
        "headline": {"type": "string"},
        "headline_basis": {"type": "array", "items": {"type": "integer"}},
        "emphasis_words": {"type": "array", "items": {"type": "string"}},
        "story_complete": {"type": "boolean"},
        "weaknesses": {"type": "array", "items": {"type": "string"}},
        "viable": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["central_insight", "audience", "reason_to_watch", "conclusion_sentence", "payoff_sentence", "opening_sentence",
                 "optional_context_sentence", "necessary_context", "qualifications", "headline_promise", "headline",
                 "headline_basis", "emphasis_words", "story_complete", "weaknesses", "viable", "reason"],
}
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "headline_delivered": {"type": "boolean"},
        "headline_gap": {"type": "string"},
        "cold_open_clear": {"type": "boolean"},
        "unclear_phrase": {"type": "string"},
        "ending_complete": {"type": "boolean"},
        "still_waiting_for": {"type": "string"},
        "unrelated_tail": {"type": "boolean"},
        "tail_lines": {"type": "array", "items": {"type": "integer"}},
        "padding_lines": {"type": "array", "items": {"type": "integer"}},
        "verdict": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["summary", "headline_delivered", "headline_gap", "cold_open_clear", "unclear_phrase", "ending_complete", "still_waiting_for",
                 "unrelated_tail",
                 "tail_lines", "padding_lines", "verdict", "reason"],
}
MAX_END_SEARCH_S = 8.0      # the conclusion may be snapped forward to a natural boundary by at most this much speech
GUARD_S = 0.4               # same tolerance as the V3 planner at the campaign minimum


# ------------------------------------------------------------------ planner
def planner_prompt(pack: Path, sents: list[dict], k0: int, k1: int, notes: str = "") -> tuple[str, str]:
    system = (Path(pack) / "prompt.md").read_text(encoding="utf-8")
    user = ((notes + "\n\n") if notes else "") + f"Transcript lines {k0}-{k1}:\n" + EP.window_lines(sents, k0, k1) + \
        "\n\nUse only line numbers shown above."
    return system, user


def validate_plan(ans: dict, sents: list[dict], k0: int, k1: int, aliases: dict | None = None, self_names: tuple = (),
                  max_line_chars: int | None = None, moment: tuple[int, int] | None = None) -> list[str]:
    """Blocking problems: line numbers out of order or range, ungrounded or malformed headline."""
    probs = []
    if ans.get("viable") is False:       # "no complete story here" is a good answer; its line numbers are not used
        return []
    ints = {n: ans.get(n) for n in ("conclusion_sentence", "payoff_sentence", "opening_sentence")}
    for n, v in ints.items():
        if not (isinstance(v, int) and k0 <= v <= k1):
            probs.append(f"{n} {v!r} is not one of the lines {k0}-{k1}")
    if not probs:
        o, p, c = ints["opening_sentence"], ints["payoff_sentence"], ints["conclusion_sentence"]
        if not (o <= p <= c):
            probs.append(f"the lines must run opening {o} <= payoff {p} <= conclusion {c}: the conclusion comes at or AFTER the payoff")
        if moment and not (moment[0] <= p <= moment[1]):
            probs.append(f"payoff_sentence {p} must be one of lines {moment[0]}-{moment[1]} (the selected moment; other lines are context)")
    ctx = ans.get("optional_context_sentence")
    if not (isinstance(ctx, int) and (ctx == -1 or k0 <= ctx <= k1)):
        probs.append(f"optional_context_sentence {ctx!r} must be -1 or one of the lines {k0}-{k1}")
    elif isinstance(ctx, int) and ctx != -1 and isinstance(ints["opening_sentence"], int) and ctx > ints["opening_sentence"]:
        ans["optional_context_sentence"] = -1      # an out-of-order optional field is dropped (recorded), not a reason to reject the story
        ans.setdefault("repairs", []).append(f"optional_context_sentence {ctx} was after the opening and was ignored")
    if probs:
        return probs
    return probs


def headline_problems(ans: dict, sents: list[dict], k0: int, k1: int, aliases: dict | None = None, self_names: tuple = (),
                      max_line_chars: int | None = None) -> list[str]:
    """Problems with the planner's headline and emphasis words (the same checks as the editorial pass). Not blocking: the
    headline is regenerated from the finished cut when it fails (``final_headline``)."""
    adapted = {"payoff_sentence": ans["payoff_sentence"], "context_sentence": ans["opening_sentence"],
               "headline": ans.get("headline", ""), "headline_basis": ans.get("headline_basis", []),
               "emphasis_words": ans.get("emphasis_words", []), "editorial_score": 5}
    probs = EP.validate(adapted, sents, k0, k1, aliases, (ans["opening_sentence"], ans["conclusion_sentence"]), self_names,
                        max_line_chars)
    ans["emphasis_words"] = adapted["emphasis_words"]
    return probs


def final_headline(call, pack: Path, sents: list[dict], plan: dict, payoff_k: int, aliases: dict | None, notes: str = "",
                   self_names: tuple = (), max_line_chars: int | None = None) -> dict:
    """The headline written from the lines of the FINISHED cut (step 7: it must reflect what the cut actually delivers)."""
    res = EP.run_pass(call, pack, sents, plan["start_k"], plan["end_k"], aliases, notes=notes,
                      payoff_range=(min(payoff_k, plan["end_k"]), plan["end_k"]), self_names=self_names, max_line_chars=max_line_chars)
    return res


def run_planner(call, pack: Path, sents: list[dict], k0: int, k1: int, aliases: dict | None, notes: str = "",
                retries: int = 2, self_names: tuple = (), max_line_chars: int | None = None,
                moment: tuple[int, int] | None = None) -> dict:
    if moment:
        notes = (notes + "\n" if notes else "") + (f"The selected moment is lines {moment[0]}-{moment[1]}: the payoff must be one "
                                                    "of them; the other lines are context (the story may begin before or conclude after the moment).")
    system, user = planner_prompt(pack, sents, k0, k1, notes)
    attempts, ans, probs = [], {}, []
    for _ in range(retries + 1):
        text = call(system, user, PLANNER_SCHEMA)
        try:
            ans = json.loads(text)
        except json.JSONDecodeError:
            ans, probs = {}, ["answer was not valid JSON"]
        else:
            EP.sanitize_emphasis(ans, sents, k0, k1)
            probs = validate_plan(ans, sents, k0, k1, aliases, self_names, max_line_chars, moment)
        attempts.append({"answer": dict(ans), "problems": probs})
        if not probs:
            hp = [] if ans.get("viable") is False else headline_problems(ans, sents, k0, k1, aliases, self_names, max_line_chars)
            return {"ok": True, "answer": ans, "problems": [], "headline_problems": hp, "attempts": attempts}
        user = user.split("\n\nYour previous answer had problems")[0] + \
            "\n\nYour previous answer had problems; fix them and answer again:\n- " + "\n- ".join(probs)
    return {"ok": False, "answer": ans, "problems": probs, "attempts": attempts}


# ------------------------------------------------------------------ cut (rules only)
def _cut(sents: list[dict], start_k: int, end_i: int, payoff_k: int, legacy: dict, rules3: dict, lo: float, hi: float) -> dict:
    """The plan for opening sentence ``start_k`` and ending after flat-word ``end_i`` (a natural boundary)."""
    fl = B.flat(sents)
    first = sents[start_k]
    prev_end = sents[start_k - 1]["end"] if start_k > 0 else 0.0
    start_t = max(first["start"] - rules3["lead_in_s"], prev_end + 0.02, 0.0)
    w = fl[end_i]
    nxt = fl[end_i + 1]["start"] if end_i + 1 < len(fl) else w["end"] + rules3["tail_s"]
    end_t = min(w["end"] + rules3["tail_s"], nxt - 0.05)
    dur = end_t - start_t
    if lo <= dur < lo + GUARD_S:   # natural silence borrowed to clear the minimum, never words
        end_t = min(end_t + min(0.6, lo + GUARD_S - dur), nxt - 0.05)
        dur = end_t - start_t
    ev = E.evaluate_cut(sents, start_t, end_t, payoff_k, {**legacy, "min_s": lo, "max_s": hi})
    return ev


def _opening_problems(sents: list[dict], start_k: int, rules3: dict) -> list[str]:
    fl = B.flat(sents)
    first = sents[start_k]
    why = []
    of = B.opening_features(fl, first["i0"], rules3)
    if first["i0"] > 0:
        f0 = B.gap_features(fl, sents, first["i0"] - 1, rules3, 0)
        if (not f0["hard_ok"]) and not first["question"]:
            why.append("the opening begins in the middle of a thought")
    if of["hesitation"] >= rules3["reject"]["max_opening_hesitation"]:
        why.append(f"hesitant opening ({of['fillers']} fillers, {of['repeats']} repeats in the first words)")
    if of.get("turns_8s", 0) >= rules3["opening"]["max_turns"]:
        why.append(f"{of['turns_8s']} speaker changes in the first 8 s (rapid banter)")
    return why


def build_cut(sents: list[dict], ans: dict, rules3: dict, legacy: dict, lo: float, hi: float) -> dict:
    """Cut the planner's story as stated. Returns {'status': 'ok', 'plan', 'steps'} or {'status': 'rejected', 'stage',
    'reject_reason', 'short_form'/'long_form' flags}. Nothing here moves the ending toward a duration."""
    steps = []
    o, p, c = ans["opening_sentence"], ans["payoff_sentence"], ans["conclusion_sentence"]
    ctx = ans.get("optional_context_sentence", -1)
    fl = B.flat(sents)
    conc = sents[c]
    ends = B.end_options(fl, sents, conc["i1"], rules3, conc["end"] + MAX_END_SEARCH_S, None, sents[p]["i0"], max_cross=0)
    # A snap forward may only land where a sentence ends. A pause after an opener ("And frankly, | I feel...") is a boundary for the
    # V3 planner but is the middle of a thought here; it made V3.1 end a clip on "And" (found by verifying the export).
    ends = [x for x in ends if x["terminal"] or x["i"] == conc["i1"]]
    f_at = B.gap_features(fl, sents, conc["i1"], rules3, sents[p]["i0"])
    if ends and ends[0]["i"] == conc["i1"]:
        e = ends[0]
    elif f_at["terminal"] and not f_at["dangling"] and not f_at["introduces_topic"] and f_at["gap"] >= 0.15:
        # a finished sentence the rules would not end on only because the next line starts with and/but/so: the planner stated
        # this as the conclusion, so it is kept - and flagged, because the independent reviewer must confirm it
        e = {**f_at, "off_speaker": False, "crossed": 0, "hard_ok": False}
        steps.append("the conclusion is a finished sentence but the next line starts with a continuer (and/but/so); kept as the stated "
                     "conclusion, subject to the independent review")
    elif ends:
        e = ends[0]
    else:
        return {"status": "rejected", "stage": "no_natural_ending",
                "reject_reason": "no natural boundary (a finished sentence at a pause or turn) at or just after the stated conclusion"}
    steps.append(f"conclusion line {c} snapped to the first natural boundary at {fl[e['i']]['end']:.1f}s "
                 f"({B._end_type(e)}); {fl[e['i']]['end'] - conc['end']:+.1f}s from the stated conclusion")
    end_sent = B._sent_of(sents, e["i"])

    def trial(start_k):
        return _cut(sents, start_k, e["i"], p, legacy, rules3, lo, hi)
    plan = trial(o)
    start_k = o
    if plan["duration"] < lo + GUARD_S and ctx not in (-1, None) and ctx < o:
        steps.append(f"story is {plan['duration']:.1f}s, under the campaign minimum of {lo:.0f}s: adding the relevant context "
                     f"from line {ctx} (model-identified, same subject)")
        bad = _opening_problems(sents, ctx, rules3)
        if bad:
            steps.append("the context opening is not usable: " + "; ".join(bad))
        else:
            start_k, plan = ctx, trial(ctx)
    plan.update(start_reason="story-first: " + ("the opening the planner needs for a cold viewer"
                                                if start_k == o else "the opening plus relevant context the planner identified"),
                end_reason="story-first: the story's stated conclusion, at a natural boundary (" + B._end_type(e) + ")",
                score=0.0, resolve_k=c, ending=e, opening=B.opening_features(fl, sents[start_k]["i0"], rules3),
                post_payoff_s=round(max(0.0, fl[e["i"]]["end"] - sents[p]["end"]), 2), campaign_duration_s=[lo, hi], status="ok")
    if plan["duration"] < lo + GUARD_S - 1e-9:
        return {"status": "rejected", "stage": "shorter_than_campaign_minimum", "short_form": True, "plan": plan,
                "natural_duration_s": plan["duration"],
                "reject_reason": f"the complete story is {plan['duration']:.1f}s; the campaign minimum is {lo:.0f}s and no relevant "
                                 "context extends it without padding. Kept as a candidate for a campaign with a shorter range.",
                "steps": steps, "span": [o, end_sent]}
    if plan["duration"] > hi - GUARD_S:
        return {"status": "rejected", "stage": "longer_than_campaign_maximum", "long_form": True, "plan": plan,
                "natural_duration_s": plan["duration"], "steps": steps,
                "reject_reason": f"the complete story is {plan['duration']:.1f}s; the campaign maximum is {hi:.0f}s."}
    bad = _opening_problems(sents, start_k, rules3)
    # the viewer must reach the payoff within what this speaker's pace allows (same rule as engine v3's quality gate)
    prof = B.delivery_profile(fl, sents, sents[p]["start"] - 25.0, sents[p]["end"] + 25.0, rules3)
    allow = B.setup_allowance_s(prof, rules3)
    plan.update(setup_allowance_s=allow, delivery=prof)
    if plan["time_to_payoff_s"] > 2.2 * allow:
        bad.append(f"payoff arrives {plan['time_to_payoff_s']:.0f}s in (more than 2.2 x the {allow:.0f}s setup this speaker's pace allows): "
                   "the story needs more set-up than a clip can carry")
    if bad:
        return {"status": "rejected", "stage": "opening" if "payoff arrives" not in bad[-1] else "late_payoff",
                "reject_reason": "; ".join(bad), "steps": steps, "plan": plan}
    return {"status": "ok", "plan": plan, "steps": steps}


# ------------------------------------------------------------------ independent review
def reviewer_prompt(pack: Path, sents: list[dict], plan: dict, headline: str) -> tuple[str, str]:
    system = (Path(pack) / "reviewer.md").read_text(encoding="utf-8")
    lines = EP.window_lines(sents, plan["start_k"], plan["end_k"])
    return system, f"On-screen headline: {headline}\n\nClip transcript (lines {plan['start_k']}-{plan['end_k']}, {plan['duration']:.0f} s):\n{lines}"


def run_reviewer(call, pack: Path, sents: list[dict], plan: dict, headline: str, retries: int = 1) -> dict:
    system, user = reviewer_prompt(pack, sents, plan, headline)
    attempts, ans = [], {}
    for _ in range(retries + 1):
        text = call(system, user, REVIEW_SCHEMA)
        try:
            ans = json.loads(text)
            probs = [] if all(k in ans for k in REVIEW_SCHEMA["required"]) else ["answer is missing fields"]
        except json.JSONDecodeError:
            ans, probs = {}, ["answer was not valid JSON"]
        attempts.append({"answer": dict(ans), "problems": probs})
        if not probs:
            return {"ok": True, "answer": ans, "attempts": attempts}
    return {"ok": False, "answer": ans, "attempts": attempts}


def review_vetoes(review: dict | None, sents: list[dict] | None = None, plan: dict | None = None) -> list[str]:
    """Reasons from the independent review that block the cut. An assertion needs evidence the rules can check, so one unsupported
    claim does not outvote the cut: the opening objection must quote words that really are in the first two lines, the tail
    objection must point at lines inside the last four lines of the cut, and an incomplete ending must say what the viewer is still
    waiting for. A reviewer that failed to answer blocks nothing (recorded)."""
    if not review or not review.get("ok"):
        return []
    a, out = review["answer"], []
    if not a["headline_delivered"] and str(a.get("headline_gap", "")).strip():
        out.append("headline not delivered: " + str(a.get("headline_gap", ""))[:160])
    if not a["cold_open_clear"]:
        phrase = E.clean_text(str(a.get("unclear_phrase", ""))).lower().strip()
        if sents is None or plan is None:
            out.append("opening unclear to a cold viewer")
        else:
            head = E.clean_text(" ".join(sents[k]["text"] for k in range(plan["start_k"], min(plan["start_k"] + 2, plan["end_k"]) + 1))).lower()
            if phrase and phrase in head:
                out.append(f"opening unclear to a cold viewer (relies on \"{phrase}\")")
    if not a["ending_complete"] and str(a.get("still_waiting_for", "")).strip():
        out.append("ending leaves the viewer waiting for: " + str(a["still_waiting_for"])[:120])
    if a["unrelated_tail"]:
        tl = [x for x in a.get("tail_lines", []) if isinstance(x, int)]
        if plan is None or (tl and all(max(plan["start_k"], plan["end_k"] - 3) <= x <= plan["end_k"] for x in tl)):
            out.append(f"unrelated material at the end (lines {tl})")
    return out


# ------------------------------------------------------------------ contract
def make_contract(ans: dict, cut: dict, review: dict | None, sents: list[dict], vetoes: list[str], decision: str,
                  reject_reason: str = "") -> dict:
    """The structured editorial plan that must exist before anything is rendered."""
    plan = cut.get("plan") or {}
    rv = (review or {}).get("answer") or {}
    pre = [k for k in range(plan.get("start_k", 0), ans["payoff_sentence"])] if plan else []
    post = [k for k in range(ans["payoff_sentence"] + 1, plan.get("end_k", ans["payoff_sentence"]) + 1)] if plan else []
    return {
        "central_story": ans.get("central_insight"), "audience": ans.get("audience"), "reason_to_watch": ans.get("reason_to_watch"),
        "headline": ans.get("headline"), "headline_promise": ans.get("headline_promise"),
        "opening_line": plan.get("first_line"), "opening_context": ans.get("necessary_context"),
        "first_meaningful_insight": sents[ans["payoff_sentence"]]["text"] if 0 <= ans.get("payoff_sentence", -1) < len(sents) else None,
        "main_payoff": plan.get("payoff_line"), "concluding_statement": plan.get("last_line"),
        "proposed_duration_s": plan.get("duration"), "qualifications": ans.get("qualifications", []),
        "why_material_before_payoff": (f"{len(pre)} line(s) of set-up the planner needs for a cold viewer: {ans.get('necessary_context')}"
                                       if pre else "none: the cut opens on the payoff"),
        "why_material_after_payoff": (f"{len(post)} line(s) that complete the stated conclusion: {ans.get('reason')}" if post
                                      else "none: the payoff line is the conclusion"),
        "known_weaknesses": list(ans.get("weaknesses", [])) + vetoes,
        "independent_review": {k: rv.get(k) for k in ("summary", "headline_delivered", "cold_open_clear", "ending_complete",
                                                      "unrelated_tail", "verdict", "reason")} if rv else None,
        "decision": decision, "reject_reason": reject_reason,
    }
