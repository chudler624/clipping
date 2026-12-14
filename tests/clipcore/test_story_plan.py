"""Story-first planning (engine v3.1): conclusion-first contract, cut exactly the stated story, never extend toward a duration,
reject a story the campaign range cannot hold, independent review vetoes. Synthetic transcripts and mock model calls only."""
import json

from clipcore import boundaries as B
from clipcore import story_plan as S
from tests.clipcore.test_boundaries import mk, RULES

V3 = B.default_rules()
LEGACY = {**RULES}

LINES = [
    ("A", "Honestly the hardest part was never the technology itself.", 0),                                   # 0 context
    ("B", "What are your margins like on the open models today?", 1.0),                                        # 1 question
    ("A", "Our margins on open models are over eighty percent today.", 0.4),                                  # 2 payoff
    ("A", "That is because we host every model on our own infrastructure.", 0.3),                              # 3 conclusion
    ("A", "So we keep most of every dollar that customers pay us each month.", 0.3),                           # 4 elaboration
    ("B", "And how do you hire for that kind of company over time?", 1.4),                                     # 5 new question
    ("A", "We only hire very senior people who have shipped products before and care about quality.", 0.5),    # 6
    ("A", "That keeps the team small and the meetings short and the roadmap honest.", 0.3),                    # 7
]


def make():
    words, sents = mk(LINES)
    return words, sents


def ans(**kw):
    a = {"central_insight": "Open models give over 80% margins", "audience": "founders", "reason_to_watch": "a hard number",
         "conclusion_sentence": 3, "payoff_sentence": 2, "opening_sentence": 1, "optional_context_sentence": 0,
         "necessary_context": "the question about margins", "qualifications": [], "headline_promise": "the margin figure",
         "headline": "Margins over eighty percent", "headline_basis": [2], "emphasis_words": ["eighty percent"],
         "story_complete": True, "weaknesses": [], "viable": True, "reason": "states the margin and why"}
    a.update(kw)
    return a


def test_validate_plan_requires_order_and_range():
    _, sents = make()
    assert S.validate_plan(ans(), sents, 0, 7) == []
    assert any("opening" in p for p in S.validate_plan(ans(opening_sentence=4), sents, 0, 7))        # opening after payoff
    assert any("not one of the lines" in p for p in S.validate_plan(ans(conclusion_sentence=40), sents, 0, 7))
    a = ans(optional_context_sentence=3)    # an out-of-order OPTIONAL field is dropped and recorded, never a reason to reject the story
    assert S.validate_plan(a, sents, 0, 7) == [] and a["optional_context_sentence"] == -1 and a["repairs"]


def test_the_story_is_cut_where_it_concludes_not_where_the_minimum_is():
    _, sents = make()
    r = S.build_cut(sents, ans(), V3, LEGACY, lo=5.0, hi=60.0)
    assert r["status"] == "ok"
    assert r["plan"]["end_k"] == 3 and "infrastructure" in r["plan"]["last_line"]      # not line 4 or beyond
    assert r["plan"]["start_k"] == 1 and r["plan"]["first_line"].startswith("What are your margins")


def test_a_story_shorter_than_the_campaign_minimum_is_rejected_not_padded():
    _, sents = make()
    r = S.build_cut(sents, ans(optional_context_sentence=-1), V3, LEGACY, lo=30.0, hi=60.0)
    assert r["status"] == "rejected" and r["stage"] == "shorter_than_campaign_minimum" and r["short_form"] is True
    assert r["natural_duration_s"] < 30.0 and "shorter range" in r["reject_reason"]


def test_relevant_context_is_added_only_when_it_is_needed_and_from_the_model():
    _, sents = make()
    base = S.build_cut(sents, ans(), V3, LEGACY, lo=5.0, hi=60.0)["plan"]["duration"]
    with_ctx = S.build_cut(sents, ans(), V3, LEGACY, lo=base + 1.0, hi=60.0)   # needs more than the opening: use the context line
    assert with_ctx["status"] == "ok" and with_ctx["plan"]["start_k"] == 0 and with_ctx["plan"]["duration"] > base


def test_conclusion_without_a_natural_boundary_is_rejected():
    words, sents = mk([("A", "we grew because of the", 0), ("A", "product", 0.05), ("A", "we built over many many years of work.", 0.05)])
    r = S.build_cut(sents, {"opening_sentence": 0, "payoff_sentence": 0, "conclusion_sentence": 0,
                            "optional_context_sentence": -1}, V3, LEGACY, lo=1.0, hi=60.0)
    assert r["status"] != "ok" or r["plan"]["last_line"].endswith(".")   # never ends on the dangling "the"


def test_independent_review_vetoes_and_a_failed_reviewer_blocks_nothing():
    ok = {"ok": True, "answer": {"summary": "s", "headline_delivered": True, "headline_gap": "", "cold_open_clear": True,
                                 "ending_complete": True, "unrelated_tail": False, "tail_lines": [], "padding_lines": [],
                                 "verdict": "accept", "reason": "fine"}}
    assert S.review_vetoes(ok) == []
    bad = {"ok": True, "answer": {**ok["answer"], "headline_delivered": False, "headline_gap": "never says what they get",
                                  "unrelated_tail": True, "tail_lines": [6, 7]}}
    v = S.review_vetoes(bad)
    assert any("headline not delivered" in x for x in v) and any("unrelated" in x for x in v)
    assert S.review_vetoes({"ok": False, "answer": {}}) == [] and S.review_vetoes(None) == []


def test_contract_carries_every_required_field():
    _, sents = make()
    cut = S.build_cut(sents, ans(), V3, LEGACY, lo=5.0, hi=60.0)
    c = S.make_contract(ans(), cut, None, sents, [], "accepted")
    for k in ("central_story", "audience", "reason_to_watch", "headline_promise", "opening_line", "opening_context",
              "first_meaningful_insight", "main_payoff", "concluding_statement", "proposed_duration_s", "qualifications",
              "why_material_before_payoff", "why_material_after_payoff", "known_weaknesses", "decision"):
        assert k in c, k
    assert c["decision"] == "accepted" and c["concluding_statement"].startswith("That is because")


def test_run_planner_retries_with_the_problems_and_returns_the_valid_answer(tmp_path):
    _, sents = make()
    (tmp_path / "prompt.md").write_text("system", encoding="utf-8")
    seen = []

    def call(system, user, schema):
        seen.append(user)
        return json.dumps(ans(opening_sentence=4) if len(seen) == 1 else ans())
    r = S.run_planner(call, tmp_path, sents, 0, 7, None)
    assert r["ok"] and len(seen) == 2 and "had problems" in seen[1] and r["answer"]["opening_sentence"] == 1


def _review(**kw):
    a = {"summary": "s", "headline_delivered": True, "headline_gap": "", "cold_open_clear": True, "unclear_phrase": "",
         "ending_complete": True, "still_waiting_for": "", "unrelated_tail": False, "tail_lines": [], "padding_lines": [],
         "verdict": "accept", "reason": "r"}
    a.update(kw)
    return {"ok": True, "answer": a}


def test_not_viable_answer_is_valid_even_with_minus_one_lines():
    _, sents = make()
    assert S.validate_plan({"viable": False, "opening_sentence": -1, "payoff_sentence": -1, "conclusion_sentence": -1}, sents, 0, 7) == []


def test_conclusion_before_payoff_and_payoff_outside_the_moment_are_sent_back():
    _, sents = make()
    assert any("AFTER the payoff" in p for p in S.validate_plan(ans(conclusion_sentence=1, payoff_sentence=2, opening_sentence=1), sents, 0, 7))
    assert any("selected moment" in p for p in S.validate_plan(ans(), sents, 0, 7, moment=(5, 7)))


def test_an_unsupported_reviewer_assertion_does_not_outvote_the_cut():
    _, sents = make()
    plan = S.build_cut(sents, ans(), V3, LEGACY, lo=5.0, hi=60.0)["plan"]
    # says the opening is unclear but quotes nothing that is in the first lines; says the ending is incomplete without saying why
    r = _review(cold_open_clear=False, unclear_phrase="the bananas", ending_complete=False, still_waiting_for="")
    assert S.review_vetoes(r, sents, plan) == []
    # unrelated tail pointing at lines nowhere near the end of the cut
    assert S.review_vetoes(_review(unrelated_tail=True, tail_lines=[7]), sents, plan) == []


def test_supported_reviewer_objections_do_veto():
    _, sents = make()
    plan = S.build_cut(sents, ans(), V3, LEGACY, lo=5.0, hi=60.0)["plan"]
    r = _review(cold_open_clear=False, unclear_phrase="margins like", ending_complete=False, still_waiting_for="the reason",
                unrelated_tail=True, tail_lines=[plan["end_k"]])
    v = S.review_vetoes(r, sents, plan)
    assert len(v) == 3 and any("margins like" in x for x in v)


def test_a_finished_sentence_followed_by_a_continuer_is_kept_but_flagged():
    _, sents = mk([("A", "We sold the company and I spent the money on apartments for my whole family.", 0),
                   ("A", "I felt I had to give back to the family who sacrificed so much for me.", 0.2),
                   ("A", "But I drive a Tesla and I am not a flashy guy at all really.", 0.2)])
    a = {"opening_sentence": 0, "payoff_sentence": 0, "conclusion_sentence": 1, "optional_context_sentence": -1}
    r = S.build_cut(sents, a, V3, LEGACY, lo=1.0, hi=60.0)
    assert r["status"] == "ok" and r["plan"]["end_k"] == 1
    assert any("continuer" in s for s in r["steps"])


def test_a_story_whose_payoff_arrives_far_into_the_clip_is_rejected():
    # 9 lines of set-up (~38 s) before a one-line payoff: the payoff arrives long after this speaker's pace allows
    lines = [("A", "We had a very long period where nothing at all was happening in the business.", 0)] * 6 + \
            [("A", "Then our revenue reached ten million dollars a year in just one quarter.", 0.3),
             ("A", "That is the number that changed everything for the whole company.", 0.3)]
    _, sents = mk(lines)
    a = {"opening_sentence": 0, "payoff_sentence": 6, "conclusion_sentence": 7, "optional_context_sentence": -1}
    r = S.build_cut(sents, a, V3, LEGACY, lo=5.0, hi=120.0)
    assert r["status"] == "rejected" and r["stage"] == "late_payoff" and "plan" in r


def test_the_cut_never_ends_in_the_middle_of_the_next_sentence():
    """Regression (V3.2, found by verifying the export): the conclusion sentence ran straight into 'And frankly, I feel I am ...' with no gap,
    so it was not a valid ending itself; the planner then snapped forward to a pause INSIDE the next sentence and ended on 'I feel I am'."""
    from clipcore import editorial as E
    lines = [("A", "We burned more than ten million dollars of the sixteen million we raised.", 0),          # 0 payoff
             ("A", "So we felt we had just one attempt left.", 0.0),                                         # 1 conclusion (gap 0 to the next)
             ("A", "And frankly I feel I am responsible because I was focusing on the wrong things.", 0.0),   # 2 continues the thought
             ("A", "I think I lost the touch with reality back then.", 0.3)]                                 # 3
    words, _ = mk(lines)
    k = next(i for i, w in enumerate(words) if w["word"] == "frankly")
    for w in words[k + 1:]:                                    # a pause inside sentence 2, right after the opener "And frankly"
        w["start"] += 0.3
        w["end"] += 0.3
    sents = E.sentences(words)
    a = ans(conclusion_sentence=1, payoff_sentence=0, opening_sentence=0, optional_context_sentence=-1, headline_basis=[0])
    r = S.build_cut(sents, a, V3, LEGACY, lo=0.0, hi=60.0)
    assert "frankly" not in r.get("plan", {}).get("last_line", "")[-12:] or r["status"] != "ok"
    if r["status"] == "ok":
        fl = B.flat(sents)
        end_i = max(i for i, w in enumerate(fl) if w["end"] <= r["plan"]["end"] + 1e-6)
        assert any(end_i == s["i1"] for s in sents), "the cut must end where a sentence ends, not inside one"
