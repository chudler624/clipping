from clipcore.gates import eligible, failures
from clipcore.selection import Candidate


def cand(text, start=100.0, end=140.0, cid=1):
    return Candidate(id=cid, start=start, end=end, text=text, before="", after="")


GOOD = "Nobody tells founders this. Most startups die from running out of focus, not money. Here is the proof."


def test_clean_candidate_passes():
    assert failures(cand(GOOD), 20, 60) == [] and eligible(cand(GOOD), 20, 60)


def test_dangling_opener_detected():
    assert "dangling_opener" in failures(cand("And many of you will be eligible for credits."), 20, 60)
    assert "dangling_opener" in failures(cand("He said it was fine. Then he left."), 20, 60)


def test_sponsor_phrases_detected():
    for t in ["This episode is brought to you by Acme. Use code SAVE for 20% off.",
              "Head over to the link in the description to subscribe."]:
        assert "sponsor_or_promo" in failures(cand(t), 20, 60)


def test_time_bound_language_detected():
    assert "time_bound" in failures(cand("Tomorrow we launch the new product. It will change things."), 20, 60)
    assert "time_bound" in failures(cand("The upcoming election matters. Everyone knows it."), 20, 60)


def test_duration_outside_range_detected():
    assert "too_short" in failures(cand(GOOD, 0, 10), 20, 60)
    assert "too_long" in failures(cand(GOOD, 0, 90), 20, 60)


def test_incomplete_end_detected():
    assert "incomplete_end" in failures(cand("This is a long sentence that just stops without an ending"), 20, 60)


def test_eligible_false_when_any_failure():
    assert not eligible(cand("But that is another story entirely."), 20, 60)
