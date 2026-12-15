"""Classification of verification measurements into mandatory / advisory results (pure logic)."""
import pytest
from engine_adapter import checks as C

GOOD = {
    "probe": {"width": 1080, "height": 1920, "fps": 30.0, "vcodec": "h264", "acodec": "aac", "duration_s": 39.03},
    "gate": {"ok": True, "problems": []},
    "watermark": {"ok": True, "present_frames": 79, "frames": 79},
    "loudness": {"lufs": -14.4, "true_peak_dbtp": -1.3},
    "visual": {"problems": [], "watermark_in_ui_zone": []},
    "clipsmith_qa": {"ok": True, "problems": []},
    "headline_problems": [],
    "ass_text": "Regret what you did,\\Nnot what you missed",
    "first_cue": "My brother-in-law is",
    "moments": {"start": 2935.07, "end": 2974.33},
}
EXPECTED = {"duration_s": 39.03, "headline": "Regret what you did, not what you missed", "first_line": "My brother-in-law is a surgical oncologist",
            "last_line": "that you went on to build.", "plan_start": 2935.07, "plan_end": 2974.33}
PREFS = {"owner_duration_s": [30, 45], "campaign_duration_s": None}


def by_id(res):
    return {c["id"]: c for c in res["checks"]}


def test_all_good_is_approvable_with_no_failures():
    r = C.build_checks(GOOD, EXPECTED, PREFS)
    ids = by_id(r)
    assert r["summary"]["mandatory_failed"] == 0 and r["summary"]["approvable"] is True
    assert ids["change.headline_in_render"]["status"] == "pass"
    assert ids["change.first_cue"]["status"] == "pass"
    assert ids["change.source_range"]["status"] == "pass"
    assert ids["disclosure.overlay"]["status"] == "unchecked"       # honest: not measured here


def test_every_check_has_the_required_fields():
    for c in C.build_checks(GOOD, EXPECTED, PREFS)["checks"]:
        assert set(c) >= {"id", "title", "severity", "status", "detail"}
        assert c["severity"] in {"mandatory", "advisory"} and c["status"] in {"pass", "fail", "warn", "unchecked"}


@pytest.mark.parametrize("path,value,check", [
    (("probe", "width"), 720, "media.format"),
    (("probe", "acodec"), None, "media.format"),
    (("gate", "ok"), False, "file.gate"),
    (("watermark", "ok"), False, "watermark.present"),
    (("clipsmith_qa", "ok"), False, "engine.qa"),
])
def test_mandatory_failures_block_approval(path, value, check):
    m = {**GOOD, path[0]: {**GOOD[path[0]], path[1]: value}}
    r = C.build_checks(m, EXPECTED, PREFS)
    assert by_id(r)[check]["status"] == "fail" and by_id(r)[check]["severity"] == "mandatory"
    assert r["summary"]["approvable"] is False


def test_headline_grounding_failure_is_mandatory():
    r = C.build_checks({**GOOD, "headline_problems": ["'billion' is not in the cut"]}, EXPECTED, PREFS)
    assert by_id(r)["headline.grounded"]["status"] == "fail" and r["summary"]["approvable"] is False


def test_requested_change_must_be_present_in_the_render():
    r = C.build_checks({**GOOD, "ass_text": "Some other headline"}, EXPECTED, PREFS)
    assert by_id(r)["change.headline_in_render"]["status"] == "fail"
    r = C.build_checks({**GOOD, "first_cue": "And his residency"}, EXPECTED, PREFS)
    assert by_id(r)["change.first_cue"]["status"] == "fail"
    r = C.build_checks({**GOOD, "moments": {"start": 2944.43, "end": 2974.33}}, EXPECTED, PREFS)
    assert by_id(r)["change.source_range"]["status"] == "fail"


def test_duration_mismatch_between_file_and_render_report_is_mandatory():
    r = C.build_checks({**GOOD, "probe": {**GOOD["probe"], "duration_s": 30.0}}, EXPECTED, PREFS)
    assert by_id(r)["duration.matches"]["status"] == "fail"


def test_short_clip_is_an_owner_preference_warning_not_a_campaign_failure():
    m = {**GOOD, "probe": {**GOOD["probe"], "duration_s": 15.8}}
    r = C.build_checks(m, {**EXPECTED, "duration_s": 15.8}, PREFS)
    d = by_id(r)["duration.owner_preference"]
    assert d["status"] == "warn" and d["severity"] == "advisory"
    assert r["summary"]["approvable"] is True and r["summary"]["advisory_flags"] >= 1
    assert "duration.campaign" not in by_id(r) or by_id(r)["duration.campaign"]["status"] != "fail"


def test_stated_campaign_duration_rule_is_mandatory():
    r = C.build_checks(GOOD, EXPECTED, {"owner_duration_s": [30, 45], "campaign_duration_s": [0, 30]})
    assert by_id(r)["duration.campaign"]["status"] == "fail" and r["summary"]["approvable"] is False


def test_visual_layout_problems_are_advisory_flags():
    r = C.build_checks({**GOOD, "visual": {"problems": [{"check": "caption_on_chin"}], "watermark_in_ui_zone": []}}, EXPECTED, PREFS)
    assert by_id(r)["text.layout"]["status"] == "warn" and r["summary"]["approvable"] is True


def test_loudness_out_of_range_is_advisory():
    r = C.build_checks({**GOOD, "loudness": {"lufs": -9.0, "true_peak_dbtp": 0.2}}, EXPECTED, PREFS)
    assert by_id(r)["audio.loudness"]["status"] == "warn" and r["summary"]["approvable"] is True


def test_text_defects_from_the_existing_policy_are_mandatory():
    r = C.build_checks(GOOD, {**EXPECTED, "last_line": "and then we"}, PREFS)
    assert by_id(r)["text.complete"]["status"] == "fail" and r["summary"]["approvable"] is False


# ---- fine trims and caption corrections -------------------------------------------------------------------------------------------------------------
def test_a_trim_inside_the_padding_leaves_speech_untouched():
    r = C.build_checks(GOOD, {**EXPECTED, "speech_clipped": {"start_s": 0.0, "end_s": 0.0}}, PREFS)
    assert by_id(r)["boundary.speech_clipped"]["status"] == "pass"


def test_a_trim_into_speech_is_an_advisory_flag_the_owner_must_accept():
    r = C.build_checks(GOOD, {**EXPECTED, "speech_clipped": {"start_s": 0.0, "end_s": 0.62}}, PREFS)
    c = by_id(r)["boundary.speech_clipped"]
    assert c["status"] == "warn" and c["severity"] == "advisory" and "0.62" in c["detail"]
    assert r["summary"]["approvable"] is True


def test_no_trim_record_means_the_check_is_not_added():
    assert "boundary.speech_clipped" not in by_id(C.build_checks(GOOD, EXPECTED, PREFS))


def test_caption_fix_must_be_in_the_rendered_captions():
    exp = {**EXPECTED, "caption_fixes": [{"from": "Sloan", "to": "Slone"}]}
    ok = C.build_checks({**GOOD, "srt_text": "my uncle works at Slone\nKettering"}, exp, PREFS)
    assert by_id(ok)["change.caption_fix_in_render"]["status"] == "pass"
    bad = C.build_checks({**GOOD, "srt_text": "my uncle works at Sloan\nKettering"}, exp, PREFS)
    assert by_id(bad)["change.caption_fix_in_render"]["status"] == "fail" and bad["summary"]["approvable"] is False


def test_first_cue_check_accounts_for_a_caption_fix():
    exp = {**EXPECTED, "first_line": "Sloan Kettering called me", "caption_fixes": [{"from": "Sloan", "to": "Slone"}]}
    r = C.build_checks({**GOOD, "first_cue": "Slone Kettering called", "srt_text": "Slone Kettering called"}, exp, PREFS)
    assert by_id(r)["change.first_cue"]["status"] == "pass"


def test_a_clip_that_starts_at_the_very_beginning_of_the_episode_is_not_failed_for_the_missing_lead_in():
    """Found by the real-engine production run: sentence 0 starts at 0.00 s; the planned lead-in would begin at -0.10 s, which cannot exist."""
    r = C.build_checks({**GOOD, "moments": {"start": 0.0, "end": 17.69}}, {**EXPECTED, "plan_start": -0.10, "plan_end": 17.69}, PREFS)
    assert by_id(r)["change.source_range"]["status"] == "pass"
    r = C.build_checks({**GOOD, "moments": {"start": 3.0, "end": 17.69}}, {**EXPECTED, "plan_start": -0.10, "plan_end": 17.69}, PREFS)
    assert by_id(r)["change.source_range"]["status"] == "fail"                        # a real mismatch still fails


def test_a_near_miss_carries_the_reviewers_objections_as_advisory_checks_that_never_block():
    disc = {"path": "v3", "recommendation": "publish_candidate_with_flags", "original_verdict": "reject", "original_reason": "the ending trails off",
            "flags": [{"code": "reviewer_ending", "severity": "advisory", "detail": "the ending trails off"}]}
    r = C.build_checks(GOOD, {**EXPECTED, "discovery": disc}, PREFS)
    d = [c for c in r["checks"] if c["id"].startswith("discovery.")]
    assert d and all(c["severity"] == "advisory" and c["status"] == "warn" for c in d)
    assert "ending trails off" in d[0]["detail"] and r["summary"]["approvable"] is True
    assert not [c for c in C.build_checks(GOOD, EXPECTED, PREFS)["checks"] if c["id"].startswith("discovery.")]
