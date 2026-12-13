"""Engine v3 boundary system: where a clip should END (the central idea has resolved), how long it should be (the
shortest cut that carries opening, context, idea, payoff and ending, inside the *campaign's* duration range), and what
the opening sounds like to a cold viewer.

Everything here is deterministic and stdlib-only. Whisper punctuation is one signal among several: word timing, pauses,
speaker turns, dangling words and lexical topic shift are combined, because long stretches of the source come back
unpunctuated and a grammatical sentence boundary is not the same thing as a finished thought. A model may later choose
among the endings this module deems valid (``clipcore.boundary_pass``); it can never create one.

Weights live in ``default_rules()`` (versioned) and are ASSUMPTIONS tuned on the owner's first human review
(runs/v3/analysis), not measured constants.
"""
from __future__ import annotations

import bisect
import re
from copy import deepcopy

from clipcore import editorial as E

TERMINAL = E.TERMINAL
FILLERS = {"um", "uh", "er", "erm", "ah", "hmm", "uhm", "umm"}
# after a finished sentence these usually keep the SAME story going; "so"/"now"/"okay" more often open a new topic
STORY_CONTINUERS = {"and", "but", "because", "which", "or", "then", "plus", "although", "though", "except"}
MID_CLAUSE_STARTERS = {"and", "but", "so", "because", "which", "or", "that", "who", "to", "of", "with", "then", "than",
                       "when", "if", "as", "for", "in", "on", "at", "by", "from", "about", "where", "how", "what"}
DANGLING_EXTRA = {"even", "still", "too", "both", "each", "every", "either", "maybe", "perhaps", "kind", "sort", "gonna",
                  "going", "able", "want", "wanted", "need", "needs", "would", "could", "should", "can", "will", "may",
                  "might", "must", "did", "does", "do", "has", "have", "had", "get", "gets", "let", "lets", "am", "been",
                  "being", "than", "such", "many", "much", "more", "most", "other", "another", "some", "any", "no",
                  "one", "two", "three"} | FILLERS
STOP = set("""that this with have from they there what when which would about like just really think going know been were
then than them some more very also into over such much only your their ours will because could should other these those
being does done doing make made many most each even still while where after before again every thing things people
something anything someone yeah okay right well actually basically kind sort mean lot look want need""".split())


BANTER = {"thats the best question", "thats a great question", "great question", "good question", "yeah", "okay", "right",
          "exactly", "absolutely", "by the way", "yeah yeah", "thank you", "thanks", "sure", "wow", "amazing"}


def low_information(text: str) -> bool:
    """A closing line that carries nothing: a handful of words or pure banter ('That's the best question.')."""
    n = " ".join(E.norm(t) for t in text.split())
    return len(text.split()) <= 4 or n in BANTER


def default_rules() -> dict:
    return {
        "version": "0.2.0",
        "lead_in_s": 0.12, "tail_s": 0.25, "question_open_penalty": 0.5, "question_lookback_s": 20.0,
        "end": {"strength_ok": 1.0, "terminal": 1.0, "unpunct_base": 0.35, "unpunct_per_s": 0.6, "unpunct_gap_cap": 1.0,
                "turn_bonus": 0.5, "question_bonus": 0.3, "topic_weight": 1.5, "dangling": -2.0, "continues": -1.5,
                "min_gap_unpunct": 0.3, "story_continue_gap_s": 1.5, "post_payoff_per_s": 0.10, "strength_cap": 3.0,
                "topic_break": 0.85, "topic_before_words": 30, "topic_after_words": 14},
        "duration": {"ideal_extra_s": 10.0, "soft_extra_s": 20.0, "per_s_soft": 0.04, "per_s_long": 0.10},
        "context": {"lookback_s": 35.0, "free_lookback_s": 20.0, "per_s": 0.04, "drift_weight": 1.0},
        "opening": {"filler": 0.8, "repeat": 0.8, "long_pause": 0.6, "window_words": 12, "window_s": 5.0,
                    "long_pause_s": 0.7, "cap": 3.0, "turn_window_s": 8.0, "free_turns": 2, "turn_penalty": 0.8, "max_turns": 4},
        "setup": {"base_s": 10.0, "ref_wpm": 150.0, "max_factor": 1.5},
        "delivery": {"long_pause_s": 0.8, "pause_s": 0.25, "ref_wpm": 150.0},
        "reject": {"max_opening_hesitation": 2.4, "max_hesitation_index": 0.75},
        "ending_extra": {"low_information": 1.2, "mid_thought_start": 2.5, "ends_on_question": 1.5},
    }


# ------------------------------------------------------------------ word view
def flat(sents: list[dict]) -> list[dict]:
    """Every word of every sentence in order, with speaker flips that fall inside an unfinished clause repaired: when the
    label changes with no pause right after a word that cannot end a thought (a dangling word or a number), the stub that
    follows (up to 3 words, until a pause of 0.3 s) belongs to the previous speaker. Diarizers do this at overlaps."""
    fl = [dict(w) for s in sents for w in s["words"]]
    i = 1
    while i < len(fl):
        a, b = fl[i - 1], fl[i]
        if (a.get("speaker") and b.get("speaker") and a["speaker"] != b["speaker"] and b["start"] - a["end"] < 0.2
                and not TERMINAL.search(a["word"])):
            na = E.norm(a["word"])
            if na in E.INCOMPLETE_ENDINGS or na in DANGLING_EXTRA or na.replace(",", "").isdigit() or \
                    E.norm(b["word"]).isdigit():
                j = i
                while j < len(fl) and j < i + 3 and fl[j].get("speaker") == b["speaker"] and \
                        (j == i or fl[j]["start"] - fl[j - 1]["end"] < 0.3):
                    fl[j]["speaker"] = a["speaker"]
                    j += 1
                i = j
                continue
        i += 1
    return fl


def _sent_of(sents: list[dict], i: int) -> int:
    starts = [s["i0"] for s in sents]
    return max(0, bisect.bisect_right(starts, i) - 1)


def _content(fl: list[dict], lo: int, hi: int) -> set[str]:
    out = set()
    for w in fl[max(0, lo):max(0, hi)]:
        n = E.norm(w["word"])
        if len(n) >= 4 and n not in STOP and not n.isdigit():
            out.add(n[:5])
    return out


def topic_shift(fl: list[dict], i: int, before: int = 30, after: int = 14, floor_i: int = 0,
                limit_i: int | None = None) -> float:
    """0 = the next words talk about the same things as the words just spoken, 1 = nothing in common. Lexical overlap of
    content-word stems: a cheap proxy, used only together with pauses and punctuation."""
    a = _content(fl, max(floor_i, i + 1 - before), i + 1)
    b = _content(fl, i + 1, min(i + 1 + after, (limit_i + 1) if limit_i is not None else len(fl)))
    if not a or not b:
        return 0.5
    return round(1.0 - len(a & b) / min(len(a), len(b)), 3)


# ------------------------------------------------------------------ endings
def gap_features(fl: list[dict], sents: list[dict], i: int, rules: dict, floor_i: int = 0) -> dict:
    """Everything known about cutting right after word ``i``."""
    r = rules["end"]
    w = fl[i]
    n = fl[i + 1] if i + 1 < len(fl) else None
    gap = (n["start"] - w["end"]) if n else 9.9
    terminal = bool(TERMINAL.search(w["word"]))
    nw = E.norm(n["word"]) if n else ""
    turn = bool(n and w.get("speaker") and n.get("speaker") and n["speaker"] != w["speaker"])
    nn = E.norm(w["word"])
    dangling = (not terminal) and (nn in E.INCOMPLETE_ENDINGS or nn in DANGLING_EXTRA or
                                   (nn.isdigit() and n is not None and E.norm(n["word"]).isdigit() and gap < 0.5))
    if n is None:
        continues = False
    elif turn:
        continues = False
    elif terminal:
        continues = nw in STORY_CONTINUERS and gap < r["story_continue_gap_s"]
    else:
        continues = gap < r["min_gap_unpunct"] or (nw in MID_CLAUSE_STARTERS and gap < 0.8)
    nsent = sents[_sent_of(sents, i + 1)] if n else None
    next_q = bool(nsent and nsent["question"] and (turn or gap > 0.3))
    shift = topic_shift(fl, i, r["topic_before_words"], r["topic_after_words"], floor_i) if n else 1.0
    base = r["terminal"] if terminal else r["unpunct_base"] + r["unpunct_per_s"] * min(gap, r["unpunct_gap_cap"])
    strength = base + (r["turn_bonus"] if turn else 0.0) + (r["question_bonus"] if next_q else 0.0) + \
        r["topic_weight"] * shift * (0.5 if gap < 0.3 else 1.0)
    if dangling:
        strength += r["dangling"]
    if continues:
        strength += r["continues"]
    sid = _sent_of(sents, i)
    s0 = sents[sid]["i0"]
    intro = False
    if s0 > floor_i and s0 > 0:
        pre_gap = fl[s0]["start"] - fl[s0 - 1]["end"]
        pre_turn = bool(fl[s0].get("speaker") and fl[s0 - 1].get("speaker") and fl[s0]["speaker"] != fl[s0 - 1]["speaker"])
        opener = E.norm(fl[s0]["word"]) in {"so", "now", "okay", "anyway", "look", "another", "next", "but", "alright"}
        if (pre_gap >= 0.9 or pre_turn or opener) and \
                topic_shift(fl, s0 - 1, r["topic_before_words"], r["topic_after_words"], floor_i, sents[sid]["i1"]) >= r["topic_break"]:
            intro = True
    return {"i": i, "t": w["end"], "gap": round(gap, 3), "introduces_topic": intro, "terminal": terminal, "turn": turn, "next_question": next_q,
            "dangling": dangling, "continues": continues, "topic_shift": shift, "strength": round(strength, 3),
            "hard_ok": strength >= r["strength_ok"] and not dangling and not continues and not intro}


def end_options(fl: list[dict], sents: list[dict], from_i: int, rules: dict, max_t: float, speaker=None,
                floor_i: int = 0, max_cross: int = 1) -> list[dict]:
    """Valid endings at or after word ``from_i`` (the payoff sentence's last word) up to ``max_t``, in time order. A strong
    topic break (a pause or turn with almost no shared vocabulary) is a candidate ending itself; endings that lie beyond
    one are flagged ``crossed`` (they run on into what may be a new subject or a follow-up) and cost extra; a second
    break stops the scan. Running on is therefore possible only as an explicit, penalised, reviewable option."""
    out, crossed = [], 0
    for i in range(from_i, len(fl)):
        if fl[i]["end"] > max_t:
            break
        off = speaker is not None and fl[i].get("speaker") not in (speaker, None)
        if off:   # the other speaker may close the beat only with a complete, non-question statement of some substance
            sd = sents[_sent_of(sents, i)]
            if not (TERMINAL.search(fl[i]["word"]) and not sd["question"] and len(sd["text"].split()) >= 5
                    and sd["i1"] == i):
                continue
        f = gap_features(fl, sents, i, rules, floor_i)
        if not f["hard_ok"]:
            continue
        f["off_speaker"] = off
        f["crossed"] = crossed
        out.append(f)
        if f["topic_shift"] >= rules["end"]["topic_break"] and (f["gap"] >= 0.9 or f["turn"] or f["next_question"]):
            crossed += 1
            if crossed > max_cross:
                break
    return out


def _end_type(f: dict) -> str:
    bits = ["complete sentence" if f["terminal"] else f"pause of {f['gap']:.1f}s"]
    if f["turn"]:
        bits.append("the speaker's turn ends")
    if f["next_question"]:
        bits.append("a new question follows")
    if f["topic_shift"] >= 0.5:
        bits.append(f"next words change topic (shift {f['topic_shift']:.2f})")
    return ", ".join(bits)


# ------------------------------------------------------------------ opening and delivery
def opening_features(fl: list[dict], i0: int, rules: dict | None = None) -> dict:
    r = (rules or default_rules())["opening"]
    t0 = fl[i0]["start"]
    win = [w for w in fl[i0:i0 + r["window_words"]] if w["start"] - t0 <= r["window_s"]]
    norms = [E.norm(w["word"]) for w in win]
    fillers = sum(1 for n in norms if n in FILLERS)
    repeats = sum(1 for a, b in zip(norms, norms[1:]) if a and a == b and not a.isdigit())
    pauses = sum(1 for a, b in zip(win, win[1:]) if b["start"] - a["end"] > r["long_pause_s"])
    hes = fillers * r["filler"] + repeats * r["repeat"] + pauses * r["long_pause"]
    first8 = [w for w in fl[i0:i0 + 40] if w["start"] - t0 <= r.get("turn_window_s", 8.0)]
    spk = [w.get("speaker") for w in first8]
    turns = sum(1 for a, b in zip(spk, spk[1:]) if a and b and a != b)
    return {"turns_8s": turns, "fillers": fillers, "repeats": repeats, "long_pauses": pauses, "hesitation": round(hes, 2),
            "first_words": " ".join(w["word"] for w in win[:8])}


def opening_penalty(f: dict, rules: dict) -> float:
    """Hesitation plus rapid speaker exchange: banter in the first seconds means the camera hops between faces and the
    viewer has no one to follow (owner: 'very jumpy in the beginning')."""
    r = rules["opening"]
    turn_pen = r.get("turn_penalty", 0.8) * max(0, f.get("turns_8s", 0) - r.get("free_turns", 2))
    return round(min(r["cap"], f["hesitation"] + turn_pen), 2)


def delivery_profile(fl: list[dict], sents: list[dict], t0: float, t1: float, rules: dict | None = None) -> dict:
    """Observable speech characteristics of a stretch (any speaker, any language background): pace, pauses, fillers,
    repeats, sentence length. Used to adapt thresholds and to reject unwatchable openings; never to alter speech."""
    r = (rules or default_rules())["delivery"]
    ws = [w for w in fl if w["start"] >= t0 - 1e-6 and w["end"] <= t1 + 1e-6]
    if not ws:
        return {"words": 0, "wpm": 0.0, "avg_pause_s": 0.0, "long_pauses": 0, "fillers": 0, "repeats": 0,
                "mean_sentence_words": 0.0, "hesitation_index": 0.0, "pace_factor": 1.0, "turns": 0}
    span = max(0.1, ws[-1]["end"] - ws[0]["start"])
    norms = [E.norm(w["word"]) for w in ws]
    gaps = [b["start"] - a["end"] for a, b in zip(ws, ws[1:])]
    pauses = [g for g in gaps if g >= r["pause_s"]]
    fillers = sum(1 for n in norms if n in FILLERS)
    repeats = sum(1 for a, b in zip(norms, norms[1:]) if a and a == b and not a.isdigit())
    long_p = sum(1 for g in gaps if g >= r["long_pause_s"])
    ss = [s for s in sents if s["start"] >= t0 - 1e-6 and s["end"] <= t1 + 1e-6]
    spk = [w.get("speaker") for w in ws]
    turns = sum(1 for a, b in zip(spk, spk[1:]) if a and b and a != b)
    wpm = round(len(ws) / span * 60.0, 1)
    events = fillers + repeats + long_p
    return {"words": len(ws), "wpm": wpm, "avg_pause_s": round(sum(pauses) / len(pauses), 2) if pauses else 0.0,
            "long_pauses": long_p, "fillers": fillers, "repeats": repeats,
            "mean_sentence_words": round(sum(len(s["text"].split()) for s in ss) / len(ss), 1) if ss else 0.0,
            "hesitation_index": round(min(1.0, events / max(1.0, len(ws) / 10.0) / 2.0), 2),
            "pace_factor": round(min(1.5, max(1.0, r["ref_wpm"] / max(wpm, 60.0))), 2), "turns": turns}


def setup_allowance_s(profile: dict, rules: dict) -> float:
    """Seconds of setup before the payoff a cold viewer will tolerate. A slower or more deliberate speaker gets a longer
    allowance (their idea simply takes longer to say), capped; it is never a penalty for a speaker's delivery."""
    s = rules["setup"]
    wpm = max(float(profile.get("wpm") or s["ref_wpm"]), 60.0)
    return round(s["base_s"] * min(s["max_factor"], max(1.0, s["ref_wpm"] / wpm)), 2)


# ------------------------------------------------------------------ the planner
def _duration_cost(dur: float, min_s: float, r: dict) -> float:
    extra = dur - min_s
    if extra <= r["ideal_extra_s"]:
        return 0.0
    mid = min(extra, r["soft_extra_s"]) - r["ideal_extra_s"]
    return round(r["per_s_soft"] * mid + r["per_s_long"] * max(0.0, extra - r["soft_extra_s"]), 3)


def plan_options(sents: list[dict], payoff_k: int, rules: dict, min_s: float = 30.0, max_s: float = 60.0,
                 latest_start_k: int | None = None, end_speaker=None, legacy_rules: dict | None = None,
                 guard_s: float = 0.4, anchor_k: int | None = None) -> dict:
    """All cuts worth considering for the moment whose payoff is ``sents[payoff_k]``, best first (``options``), or the
    reason none exists (``reject_reason``).

    A cut = (opening sentence within the context look-back) x (valid ending). Scored: opening penalties (reply to a
    missing question, connective/fragment opening, hesitant delivery, long setup for this speaker's pace), ending strength
    (resolution of the idea; seconds spent after the payoff cost; crossing a topic break costs extra), duration beyond the
    campaign minimum, and distance to the opening. ``min_s``/``max_s`` come from the campaign. Nothing is forced."""
    fl = flat(sents)
    p = sents[payoff_k]                       # the idea must have resolved at or after this sentence
    ak = payoff_k if anchor_k is None else min(anchor_k, payoff_k)
    a_ = sents[ak]                            # where the viewer first gets the payoff claim (timing, opening look-back)
    spk = end_speaker if end_speaker is not None else p["speaker"]
    re_, rc, rd = rules["end"], rules["context"], rules["duration"]
    lead, tail = rules["lead_in_s"], rules["tail_s"]
    prof = delivery_profile(fl, sents, a_["start"] - 25.0, p["end"] + 25.0, rules)
    allow = setup_allowance_s(prof, rules)
    ignored = (latest_start_k is not None and
               a_["start"] - sents[max(0, min(ak, latest_start_k))]["start"] > rc["lookback_s"])
    top = ak if latest_start_k is None or ignored else max(0, min(ak, latest_start_k))
    starts = [k for k in range(top, -1, -1) if a_["start"] - sents[k]["start"] <= rc["lookback_s"]] or [top]
    legacy = {**(legacy_rules or {}), "min_s": min_s, "max_s": max_s, "max_setup_s": allow,
              "question_lookback_s": rules["question_lookback_s"], "natural_end_pause_s": 0.6}
    opts_all = end_options(fl, sents, p["i1"], rules, sents[starts[0]]["start"] + max_s + 2, spk, p["i0"])
    considered, built, short_only = 0, [], False
    for k in starts:
        first = sents[k]
        prev_end = sents[k - 1]["end"] if k > 0 else 0.0
        start_t = max(first["start"] - lead, prev_end + 0.02, 0.0)
        of = opening_features(fl, first["i0"], rules)
        open_pen = opening_penalty(of, rules)
        mid_start = False
        if first["i0"] > 0:
            f0 = gap_features(fl, sents, first["i0"] - 1, rules, 0)
            mid_start = (not f0["hard_ok"]) and not first["question"]
        far = a_["start"] - first["start"] - rc["free_lookback_s"]
        drift = 0.0
        if far > 0:
            fa, fb = _content(fl, first["i0"], first["i1"] + 1), _content(fl, a_["i0"], a_["i1"] + 1)
            drift = rc["drift_weight"] * (1.0 - len(fa & fb) / min(len(fa), len(fb))) if fa and fb else rc["drift_weight"] * 0.5
        ctx_cost = rc["per_s"] * max(0.0, far) + drift
        for f in opts_all:
            w = fl[f["i"]]
            nxt_start = fl[f["i"] + 1]["start"] if f["i"] + 1 < len(fl) else w["end"] + tail
            end_t = min(w["end"] + tail, nxt_start - 0.05)
            dur = end_t - start_t
            if min_s <= dur < min_s + guard_s:   # natural silence borrowed to clear the campaign minimum, never words
                end_t = min(end_t + min(0.6, min_s + guard_s - dur), nxt_start - 0.05)
                dur = end_t - start_t
            considered += 1
            if dur < min_s + guard_s:
                short_only = True
                continue
            if dur > max_s - guard_s:
                continue
            post = max(0.0, w["end"] - p["end"])
            cost_end = (-min(f["strength"], re_["strength_cap"]) + re_["post_payoff_per_s"] * post + 1.5 * f["crossed"]
                        + (0.5 if f.get("off_speaker") else 0.0))
            cost_dur = _duration_cost(dur, min_s, rd)
            last_k = _sent_of(sents, f["i"])
            ev = E.evaluate_cut(sents, start_t, end_t, ak, legacy)
            pen = {kk: v for kk, v in ev["penalties"].items() if kk not in ("mid_thought_end", "too_short", "too_long")}
            if open_pen > 0:
                pen["hesitant_opening"] = open_pen
            if mid_start:
                pen["mid_thought_start"] = rules["ending_extra"]["mid_thought_start"]
            if sents[last_k]["question"]:
                pen["ends_on_question"] = rules["ending_extra"]["ends_on_question"]
            if low_information(sents[last_k]["text"]):
                pen["low_information_ending"] = rules["ending_extra"]["low_information"]
            score = sum(pen.values()) - E.hook_bonus(first, p["speaker"]) + \
                (rules["question_open_penalty"] if first["question"] else 0.0) + ctx_cost + cost_end + cost_dur
            ev.update(penalties=pen, penalty_total=round(sum(pen.values()), 2), start=round(start_t, 3),
                      end=round(end_t, 3), duration=round(dur, 3), start_k=k, end_k=last_k, payoff_k=ak, resolve_k=payoff_k,
                      first_line=first["text"], last_line=sents[last_k]["text"], score=round(score, 2),
                      hook_bonus=E.hook_bonus(first, p["speaker"]), options_tried=len(starts), context_ignored=ignored,
                      start_reason=("starts on the interviewer's question that the payoff answers"
                                    if first["question"] and first["speaker"] != p["speaker"]
                                    else "starts on the payoff sentence itself (self-contained)" if k == payoff_k
                                    else "starts on a self-contained statement that sets up the payoff"),
                      end_reason="resolution: " + _end_type(f) + ("; runs on past a topic break" if f["crossed"] else ""),
                      ending=f, opening=of, delivery=prof, setup_allowance_s=allow, post_payoff_s=round(post, 2),
                      cost={"end": round(cost_end, 2), "duration": cost_dur, "context": round(ctx_cost, 2), "opening": open_pen},
                      campaign_duration_s=[min_s, max_s], status="ok")
            built.append(ev)
    built.sort(key=lambda e: e["score"])
    if built:
        return {"status": "ok", "options": built, "delivery": prof, "setup_allowance_s": allow}
    if not opts_all:
        reason = "no natural ending (a resolved idea at a pause, turn or topic change) before the campaign maximum"
    elif short_only:
        reason = ("the idea resolves naturally but is shorter than the campaign minimum, and no relevant context or "
                  "coherent continuation extends it without padding")
    else:
        reason = "every natural ending falls outside the campaign duration range"
    return {"status": "rejected", "reject_reason": reason, "campaign_duration_s": [min_s, max_s],
            "options_considered": considered, "delivery": prof, "payoff_k": payoff_k}


def quality_gate(plan: dict, rules: dict) -> list[str]:
    """Why a planned cut should not be rendered even though it is technically possible. Empty list = acceptable."""
    why = []
    allow = plan.get("setup_allowance_s", rules["setup"]["base_s"])
    if plan["time_to_payoff_s"] > 2.2 * allow:
        why.append(f"payoff arrives {plan['time_to_payoff_s']:.0f}s in (more than 2.2 x the {allow:.0f}s setup this "
                   "speaker's pace allows)")
    if "mid_thought_start" in plan["penalties"]:
        why.append("the opening begins in the middle of a thought and no earlier clean opening is within reach")
    if plan["opening"].get("turns_8s", 0) >= rules["opening"]["max_turns"]:
        why.append(f"{plan['opening']['turns_8s']} speaker changes in the first 8 s (rapid banter: the camera would hop between faces)")
    if plan["opening"]["hesitation"] >= rules["reject"]["max_opening_hesitation"]:
        why.append(f"hesitant opening ({plan['opening']['fillers']} fillers, {plan['opening']['repeats']} repeats, "
                   f"{plan['opening']['long_pauses']} long pauses in the first words) and no cleaner opening exists")
    return why


def plan_v3(sents: list[dict], payoff_k: int, rules: dict, min_s: float = 30.0, max_s: float = 60.0,
            latest_start_k: int | None = None, end_speaker=None, legacy_rules: dict | None = None,
            gate: bool = True, anchor_k: int | None = None) -> dict:
    """The single best cut by rules alone (no model), or a rejection. ``alternatives`` lists the runners-up."""
    o = plan_options(sents, payoff_k, rules, min_s, max_s, latest_start_k, end_speaker, legacy_rules, anchor_k=anchor_k)
    if o["status"] != "ok":
        return o
    first_why = None
    for opt in o["options"]:
        why = quality_gate(opt, rules) if gate else []
        if not why:
            best = dict(opt)
            best["alternatives"] = [{k: x[k] for k in ("start", "end", "duration", "last_line", "score")}
                                    for x in o["options"] if x is not opt][:3]
            best["gate_skipped_better_scored"] = first_why is not None
            return best
        first_why = first_why or (opt, why)
    opt, why = first_why
    return {"status": "rejected", "reject_reason": "; ".join(why), "campaign_duration_s": [min_s, max_s],
            "best_rejected": {k: opt[k] for k in ("start", "end", "duration", "first_line", "last_line", "end_reason")},
            "delivery": o["delivery"], "payoff_k": payoff_k, "options_considered": len(o["options"])}


def payoff_anchor(sents: list[dict], payoff_k: int, headline: str | None, lo_k: int | None = None, max_back: int = 14) -> int:
    """Where the viewer first hears the claim the headline promises: the earliest sentence (within ``max_back`` sentences
    before the model's payoff line, not before ``lo_k``) that states every figure in the headline, else any figure of it.
    A long story whose last line repeats the number ('...30,000 in a week') is paid off at the first mention, not the last;
    the ending still has to resolve at or after the model's own payoff line."""
    need = E.numbers(headline or "")
    if not need:
        return payoff_k
    lo = max(0, payoff_k - max_back, lo_k if lo_k is not None else 0)
    for want_all in (True, False):
        for k in range(lo, payoff_k + 1):
            have = E.numbers(sents[k]["text"])
            hit = [any(E._same_number(n, h) for h in have) for n in need]
            if (all(hit) if want_all else any(hit)):
                return k
    return payoff_k


def default_legacy_rules(rules_json: dict) -> dict:
    """The v0.1 rule keys still read by ``editorial.evaluate_cut`` (reference-edit measurements)."""
    return deepcopy(rules_json.get("rules", rules_json))
