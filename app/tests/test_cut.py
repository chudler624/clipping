"""Pure sentence-cut logic: no engine, no media."""
import pytest
from engine_adapter import cut


def S(i, start, end, text, speaker="S1"):
    return {"k": i, "start": start, "end": end, "text": text, "speaker": speaker}


SENTS = [
    S(0, 0.0, 4.0, "Intro line."),
    S(1, 4.5, 9.0, "Second line here."),
    S(2, 9.2, 15.0, "Third line follows."),
    S(3, 16.0, 20.0, "Fourth and last."),
    S(4, 20.05, 22.0, "Next speaker starts almost at once.", "S2"),
]


def test_plan_pads_like_the_production_manifest():
    p = cut.plan_from_range(SENTS, 1, 2)
    assert p["start"] == pytest.approx(4.4)          # first start - 0.10
    assert p["end"] == pytest.approx(15.35)          # last end + 0.35 (next sentence is 1.0 s away)
    assert p["duration"] == pytest.approx(10.95)
    assert p["start_k"] == 1 and p["end_k"] == 2
    assert p["first_line"] == "Second line here." and p["last_line"] == "Third line follows."


def test_end_pad_shrinks_to_the_floor_when_the_next_sentence_is_close():
    p = cut.plan_from_range(SENTS, 2, 3)               # next sentence starts 0.05 s after this one ends
    assert p["end"] == pytest.approx(20.08)            # same rule as the production manifest: pad = max(0.08, gap - 0.05)


@pytest.mark.parametrize("a,b", [(-1, 2), (2, 1), (0, 5), (3, 99)])
def test_bad_ranges_are_rejected(a, b):
    with pytest.raises(cut.CutError):
        cut.plan_from_range(SENTS, a, b)


def test_payoff_defaults_to_first_line_when_outside_range():
    p = cut.plan_from_range(SENTS, 1, 2, payoff_k=3)
    assert p["payoff_k"] == 1 and p["payoff_line"] == "Second line here."
    p = cut.plan_from_range(SENTS, 1, 3, payoff_k=3)
    assert p["payoff_k"] == 3 and p["payoff_line"] == "Fourth and last."


def test_snap_seconds_to_a_sentence_start_never_inside_a_sentence():
    # "cut the first 2 seconds" of a cut that starts at sentence 1 (4.5 s): the next sentence start at or after 4.5+2 is sentence 2
    r = cut.snap_start_forward(SENTS, current_k=1, trim_s=2.0, end_k=3)
    assert r["start_k"] == 2 and r["removed_s"] == pytest.approx(SENTS[2]["start"] - SENTS[1]["start"])
    assert r["note"]  # explains that the request was snapped to a sentence boundary


def test_snap_forward_refuses_to_remove_everything():
    with pytest.raises(cut.CutError):
        cut.snap_start_forward(SENTS, current_k=1, trim_s=60.0, end_k=2)


def test_snap_zero_or_negative_is_rejected():
    with pytest.raises(cut.CutError):
        cut.snap_start_forward(SENTS, current_k=1, trim_s=0, end_k=3)


def test_find_sentence_by_time():
    assert cut.sentence_at(SENTS, 10.0) == 2
    assert cut.sentence_at(SENTS, 15.5) is None        # in a gap
    assert cut.nearest_sentence_start(SENTS, 15.9) == 3


def test_duration_findings_distinguish_preference_from_campaign_rule():
    prefs = {"owner_duration_s": [30, 45], "campaign_duration_s": None}
    f = cut.duration_findings(15.8, prefs)
    assert [x["code"] for x in f] == ["owner_preference_short"]
    assert f[0]["kind"] == "owner_preference" and f[0]["blocking"] is False
    assert cut.duration_findings(39.0, prefs) == []
    f = cut.duration_findings(70.0, {"owner_duration_s": [30, 45], "campaign_duration_s": [0, 60]})
    codes = {x["code"] for x in f}
    assert codes == {"owner_preference_long", "campaign_duration_exceeded"}
    assert next(x for x in f if x["code"] == "campaign_duration_exceeded")["blocking"] is True
