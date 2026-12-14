from clipcore import plan_compare as PC


def plan(name, dur, scores, hard=None, source="existing"):
    return {"name": name, "source": source, "duration_s": dur, "scores": scores, "hard_problems": hard or []}


GOOD = dict(interest=4, opening_clarity=4, completeness=4, payoff_quality=4, resolution=4, context=4, headline_relevance=4)


def test_does_not_prefer_shortest():
    long = plan("v3", 31.0, {**GOOD, "resolution": 5, "payoff_quality": 5})
    short = plan("ending_first", 25.0, GOOD)
    r = PC.select([short, long], (None, None))
    assert r["selected"] == "v3"


def test_does_not_prefer_ending_first():
    a = plan("ending_first", 24.0, {**GOOD, "completeness": 2})
    b = plan("v3", 33.0, GOOD)
    assert PC.select([a, b], (None, None))["selected"] == "v3"


def test_hard_problems_exclude_even_a_high_score():
    a = plan("a", 28.0, {k: 5 for k in GOOD}, hard=["trailing_conjunction"])
    b = plan("b", 30.0, GOOD)
    r = PC.select([a, b], (None, None))
    assert r["selected"] == "b" and r["excluded"][0]["name"] == "a"


def test_campaign_range_is_hard_but_none_means_no_limit():
    a = plan("short", 23.0, {k: 5 for k in GOOD})
    b = plan("ok", 31.0, GOOD)
    assert PC.select([a, b], (30, 60))["selected"] == "ok"
    assert PC.select([a, b], (None, None))["selected"] == "short"


def test_concision_only_breaks_near_ties():
    a = plan("a", 45.0, GOOD)
    b = plan("b", 30.0, GOOD)
    assert PC.select([a, b], (None, None))["selected"] == "b"


def test_protected_original_stays_unless_alternative_clearly_better():
    orig = plan("v3_approved", 31.2, GOOD, source="approved")
    alt = plan("ending_first", 25.2, {**GOOD, "interest": 5})
    r = PC.select([orig, alt], (None, None), protected="v3_approved")
    assert r["selected"] == "v3_approved" and "preferred" in r["regression_note"]["verdict"]
    alt2 = plan("ending_first", 25.2, {k: 5 for k in GOOD})
    r2 = PC.select([orig, alt2], (None, None), protected="v3_approved")
    assert r2["selected"] == "ending_first" and r2["regression_note"]["changed"]


def test_protected_failing_hard_check_can_be_replaced():
    orig = plan("v3_approved", 31.2, GOOD, hard=["non_compliant"], source="approved")
    alt = plan("alt", 30.0, GOOD)
    assert PC.select([orig, alt], (30, 60), protected="v3_approved")["selected"] == "alt"
