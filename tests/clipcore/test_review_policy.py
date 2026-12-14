"""Reviewer recalibration: the independent reviewer is an ADVISORY creative critic. Only confirmed defects (checked by rules or
measurements, not by the reviewer's opinion) are mandatory; subjective or uncertain findings stay visible as review flags."""
from clipcore import review_policy as P

REJECT = {"ok": True, "answer": {"headline_delivered": True, "cold_open_clear": False, "ending_complete": False, "unrelated_tail": False,
                                 "unclear_phrase": "that", "still_waiting_for": "an example"},
          "reason": "The opening relies on context and the ending leaves the viewer waiting."}
ACCEPT = {"ok": True, "answer": {"headline_delivered": True, "cold_open_clear": True, "ending_complete": True, "unrelated_tail": False}, "reason": "Complete."}
CLEAN = dict(first_line="We have strict requirements.", last_line="You should stay where you are.", export_problems=[], gate_ok=True,
             headline_problems=[], watermark_ok=True, authorized_source=True)


def assess(review=REJECT, **kw):
    return P.assess(review, **{**CLEAN, **kw})


def test_soft_objections_alone_do_not_veto_and_stay_visible():
    r = assess()
    assert r["mandatory"] == []
    assert r["recommendation"] == "publish_candidate_with_flags"
    assert {f["code"] for f in r["flags"]} == {"reviewer_opening_unclear", "reviewer_ending_incomplete"}
    assert r["original_reason"] == REJECT["reason"]
    assert r["original_verdict"] == "reject"


def test_accept_has_no_flags():
    r = assess(ACCEPT)
    assert r["flags"] == [] and r["recommendation"] == "publish_candidate"


def test_cut_ending_on_a_question_is_mandatory_and_fixable():
    r = assess(last_line="What do you think about that?")
    assert [m["code"] for m in r["mandatory"]] == ["ends_on_question"]
    assert r["recommendation"] == "fix_required"


def test_cut_without_terminal_punctuation_is_incomplete():
    r = assess(last_line="and then we went to the")
    assert "ends_mid_sentence" in [m["code"] for m in r["mandatory"]]


def test_lowercase_fragment_start_is_incomplete():
    r = assess(first_line="people, I'm incredibly focused on it.")
    assert "starts_mid_sentence" in [m["code"] for m in r["mandatory"]]


def test_export_check_defects_are_mandatory():
    r = assess(export_problems=["ending_differs_from_plan"])
    assert [m["code"] for m in r["mandatory"]] == ["export:ending_differs_from_plan"]
    assert r["recommendation"] == "fix_required"


def test_headline_not_grounded_is_a_factual_reject():
    r = assess(headline_problems=["name 'CFO' does not appear in the source"])
    assert r["recommendation"] == "reject"
    assert r["mandatory"][0]["code"] == "headline_not_grounded"


def test_unauthorized_source_and_missing_watermark_block():
    assert assess(authorized_source=False)["recommendation"] == "reject"
    r = assess(watermark_ok=False)
    assert r["recommendation"] == "fix_required" and r["mandatory"][0]["code"] == "watermark_missing"


def test_failed_gate_blocks():
    assert assess(gate_ok=False)["mandatory"][0]["code"] == "file_gate_failed"


def test_reviewer_failure_blocks_nothing_but_is_flagged():
    r = assess({"ok": False, "error": "timeout"})
    assert r["mandatory"] == [] and r["flags"][0]["code"] == "reviewer_unavailable"


def test_flags_lower_the_rank_but_do_not_remove():
    assert assess()["rank_penalty"] > assess(ACCEPT)["rank_penalty"] == 0


def test_reviewer_headline_objection_is_advisory():
    rv = {"ok": True, "answer": {"headline_delivered": False, "headline_gap": "no concrete example", "cold_open_clear": True,
                                 "ending_complete": True, "unrelated_tail": False}, "reason": "headline"}
    r = assess(rv)
    assert r["mandatory"] == [] and [f["code"] for f in r["flags"]] == ["reviewer_headline_not_delivered"]


def test_unpunctuated_last_line_that_is_complete_is_not_mandatory():
    r = assess(last_line="and you do not have to do the work anymore")
    assert r["mandatory"] == []
