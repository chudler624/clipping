"""Editorial scoring rubric editorial-v1: weights, evidence, provisional handling, independence from mandatory checks."""
import pytest
from backend import scoring as SC

LINES = [
    {"k": 0, "start": 0.0, "end": 4.0, "speaker": "A", "text": "We spent four years building a company with no investor money."},
    {"k": 1, "start": 4.3, "end": 9.0, "speaker": "A", "text": "Every hire had to pay for itself within a quarter."},
    {"k": 2, "start": 9.4, "end": 15.0, "speaker": "A", "text": "That discipline is why we are still here today."},
]
GOOD_CHECKS = [
    {"id": "headline.grounded", "severity": "mandatory", "status": "pass", "detail": "ok"},
    {"id": "text.complete", "severity": "mandatory", "status": "pass", "detail": "ok"},
    {"id": "watermark.present", "severity": "mandatory", "status": "pass", "detail": "30/30"},
    {"id": "text.layout", "severity": "advisory", "status": "pass", "detail": "none", "evidence": {"flags": []}},
    {"id": "audio.loudness", "severity": "advisory", "status": "pass", "detail": "-14", "evidence": {"lufs": -14.0, "true_peak_dbtp": -1.5}},
    {"id": "duration.owner_preference", "severity": "advisory", "status": "pass", "detail": "15 s"},
]


def inputs(**kw):
    base = dict(lines=LINES, headline="No investor money for four years", duration_s=15.0, checks=GOOD_CHECKS)
    base.update(kw)
    return SC.ScoreInputs(**base)


def top_judge(inp=None):
    q = "four years building a company with no investor money"
    return {k: {"score": 4, "quote": q, "why": "clear", "confidence": "high", "model": "fake"} for k in SC.MODEL_ASPECTS}


def aspect(res, key):
    return next(a for c in res["criteria"] for a in c["aspects"] if a["key"] == key)


def test_rubric_weights_total_100_and_criterion_maxima():
    assert sum(c["max"] for c in SC.score(inputs())["criteria"]) == 100
    assert [c["max"] for c in SC.score(inputs())["criteria"]] == [20, 25, 15, 15, 15, 10]


def test_clean_clip_can_score_full_marks_once_a_person_has_checked_the_human_aspects():
    res = SC.score(inputs(human={"caption_accuracy": "ok", "intelligibility": "ok"}), top_judge())
    assert res["awarded"] == 100 and res["status"] == "complete" and res["coverage"] == 1.0 and res["normalized_estimate"] is None


def test_without_the_human_check_the_score_is_provisional_and_keeps_points_and_coverage():
    res = SC.score(inputs(), top_judge())
    assert res["status"] == "provisional" and res["assessed_max"] == 95 and res["awarded"] == 95 and res["coverage"] == 0.95
    assert res["normalized_estimate"] == 100.0
    assert {m["aspect"] for m in res["missing"]} == {"caption_accuracy", "intelligibility"}
    assert aspect(res, "caption_accuracy")["status"] == "requires_human_review" and aspect(res, "caption_accuracy")["awarded"] is None


def test_no_model_means_model_aspects_are_not_assessed_and_not_scored_zero():
    res = SC.score(inputs(), None)
    for k in SC.MODEL_ASPECTS:
        a = aspect(res, k)
        assert a["status"] == "not_assessed" and a["awarded"] is None
    model_max = sum(m for _, (_, asp) in SC.RUBRIC.items() for k, _, m, meth in asp if meth == "model")
    assert res["assessed_max"] == 100 - model_max - 5


def test_model_judgement_with_an_invented_quote_is_not_accepted():
    j = top_judge(); j["opening_strength"]["quote"] = "we cured every disease"
    res = SC.score(inputs(), j)
    assert aspect(res, "opening_strength")["status"] == "not_assessed" and "cannot be verified" in aspect(res, "opening_strength")["explanation"]


def test_weak_opening_and_mid_thought_ending_are_deducted_with_reasons():
    lines = [{"k": 0, "start": 0, "end": 2, "speaker": "A", "text": "So yeah."}, {"k": 1, "start": 2.2, "end": 8, "speaker": "A", "text": "We grew because of the"}]
    chk = [dict(c) for c in GOOD_CHECKS]; chk[1] = {"id": "text.complete", "severity": "mandatory", "status": "fail", "detail": "mid-sentence"}
    res = SC.score(inputs(lines=lines, checks=chk, duration_s=8.0), None)
    assert aspect(res, "opening_filler")["awarded"] == 0 and aspect(res, "opening_filler")["deductions"]
    assert aspect(res, "clean_ending")["awarded"] == 0


def test_long_pauses_cost_pacing_points_with_evidence():
    lines = [dict(LINES[0]), {**LINES[1], "start": 7.0, "end": 12.0}]
    res = SC.score(inputs(lines=lines), None)
    a = aspect(res, "pauses")
    assert a["awarded"] < 5 and any("pause" in d for d in a["deductions"])


def test_effects_earn_nothing_and_unmotivated_edits_cost_restraint():
    clean = SC.score(inputs(), top_judge())
    busy = SC.score(inputs(edits=[{"technique_id": "punch_in", "rationale": "", "evidence": "", "verified": True}] * 3, music_used=False), top_judge())
    assert aspect(clean, "restraint")["awarded"] == 3
    assert busy["awarded"] <= clean["awarded"] and aspect(busy, "restraint")["awarded"] < 3


def test_music_without_a_mix_measurement_is_not_assessed_rather_than_assumed_good():
    res = SC.score(inputs(music_used=True), top_judge())
    assert aspect(res, "mix")["status"] == "not_assessed"


def test_mandatory_failure_is_independent_of_a_high_score():
    chk = [dict(c) for c in GOOD_CHECKS]; chk[2] = {"id": "watermark.present", "severity": "mandatory", "status": "fail", "detail": "0/30"}
    res = SC.score(inputs(checks=chk, human={"caption_accuracy": "ok", "intelligibility": "ok"}), top_judge())
    r = SC.readiness(chk)
    assert res["awarded"] >= 90 and r["blocked"] and r["reasons"][0]["id"] == "watermark.present"
    assert SC.readiness(chk, ["music not cleared"])["reasons"][-1]["id"] == "rights"
    assert not SC.readiness(GOOD_CHECKS)["blocked"]


def test_low_score_is_not_a_violation():
    res = SC.score(inputs(lines=[{"k": 0, "start": 0, "end": 2, "speaker": "A", "text": "So yeah."}]), None)
    assert not SC.readiness(GOOD_CHECKS)["blocked"] and res["awarded"] < 60


def test_judge_asks_for_model_aspects_only_and_uses_the_injected_chat():
    seen = {}
    def chat(model, system, user, schema, **kw):
        seen.update(model=model, user=user, schema=schema); return {k: {"score": 3, "quote": "x", "why": "y", "confidence": "low"} for k in SC.MODEL_ASPECTS}
    out = SC.make_judge("m", chat)(inputs())
    assert set(out) == set(SC.MODEL_ASPECTS) and "HEADLINE: No investor money" in seen["user"] and set(seen["schema"]["properties"]) == set(SC.MODEL_ASPECTS)


def test_compelling_may_quote_the_headline_but_other_aspects_may_not():
    j = top_judge()
    j["compelling"]["quote"] = "No investor money for four years"
    j["opening_strength"]["quote"] = "No investor money for four years"          # headline words are not in the transcript
    res = SC.score(inputs(), j)
    assert aspect(res, "compelling")["status"] == "assessed"
    assert aspect(res, "opening_strength")["status"] == "not_assessed"
