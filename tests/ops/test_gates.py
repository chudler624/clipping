from datetime import date, timedelta

import pytest

from ops import gates as G
from ops.tracker import PostRow, TimeRow

START = date(2026, 12, 14)


def post(day=1, platform="tiktok", producer="opusclip", arm="standard", submitted="Y", views=None, cleared="pending",
         approval="pending", arriving=0.0, received=0.0, flag="none", first_received=None, pid="p"):
    return PostRow(post_id=pid, date_posted=START + timedelta(days=day - 1), campaign_id="c", platform=platform,
                   account="a", producer=producer, arm=arm, transformation=["none"], clip_file="", post_url="",
                   submitted=submitted, submitted_at="", views_7d=views, eligible_views=None, paid_views=None,
                   nonfollower_pct=None, shorts_feed_pct=None, viewed_vs_swiped_pct=None, avg_pct_viewed=None,
                   cleared_min=cleared, approval=approval, rejection_reason="", queued_usd=0.0, arriving_usd=arriving,
                   received_usd=received, first_received_date=first_received, flag=flag, notes="",
                   edit_id="", selection_arm="", budget_exhausted="unknown")


def t(day, activity, minutes):
    return TimeRow(START + timedelta(days=day - 1), activity, minutes)


def test_study_day_is_one_based():
    assert G.study_day(START, START) == 1 and G.study_day(START + timedelta(days=13), START) == 14


def test_cohort_only_submitted_posts_in_day_range():
    ps = [post(1), post(14), post(15), post(3, submitted="N")]
    assert len(G.cohort(ps, START, 1, 14)) == 2


@pytest.mark.parametrize("usd,band", [(120, "GO"), (119.99, "INVESTIGATE"), (50, "INVESTIGATE"), (49.99, "NO_GO")])
def test_approved_usd_bands(usd, band):
    assert G.band_approved(usd) == band


@pytest.mark.parametrize("v,band", [(0.30, "GO"), (0.2999, "INVESTIGATE"), (0.15, "INVESTIGATE"), (0.1499, "NO_GO")])
def test_cleared_rate_bands(v, band):
    assert G.band_cleared(v) == band


@pytest.mark.parametrize("v,band", [(0.75, "GO"), (0.7499, "INVESTIGATE"), (0.5, "INVESTIGATE"), (0.4999, "NO_GO")])
def test_approval_rate_bands(v, band):
    assert G.band_approval(v) == band


@pytest.mark.parametrize("v,band", [(10, "GO"), (9.99, "INVESTIGATE"), (5, "INVESTIGATE"), (4.99, "NO_GO")])
def test_per_hour_bands(v, band):
    assert G.band_per_hour(v) == band


def test_pending_rows_excluded_from_rates():
    ps = [post(cleared="Y", approval="approved"), post(cleared="N", approval="rejected"),
          post(cleared="pending", approval="pending"), post(cleared="pending")]
    m = G.g2a_metrics(ps, [t(1, "posting", 60)], START)
    assert m.cleared_rate == 0.5 and m.approval_rate == 0.5


def test_clawback_not_counted_in_approved_money():
    ps = [post(arriving=10, received=5), post(arriving=100, received=0, flag="clawback")]
    assert G.g2a_metrics(ps, [t(1, "posting", 60)], START).approved_usd == 15.0


def test_dev_technical_retainer_and_setup_minutes_excluded_from_ops_hours():
    ps = [post(arriving=30)]
    times = [t(1, "posting", 30), t(2, "video_review", 30), t(2, "dev", 600), t(3, "technical_evaluation", 90),
             t(3, "retainer", 60), t(1, "setup", 120), t(20, "posting", 500)]          # day 20 is outside days 1-14
    assert G.operating_hours(times, START, 1, 14) == 1.0
    assert G.g2a_metrics(ps, times, START).approved_per_ops_hour == 30.0


def test_overall_no_go_when_money_and_clearing_both_fail():
    ps = [post(cleared="N"), post(cleared="N")]
    d = G.g2a_decision(G.g2a_metrics(ps, [t(1, "posting", 600)], START), today_day=28)
    assert d["approved_usd"] == "NO_GO" and d["cleared_rate"] == "NO_GO" and d["overall"] == "NO_GO"


def test_overall_go_requires_money_go_and_no_no_go_metric():
    good = [post(cleared="Y", approval="approved", arriving=130, received=10, first_received=START + timedelta(days=12)),
            post(cleared="N", approval="approved")] + [post(cleared="Y", approval="approved") for _ in range(3)]
    m = G.g2a_metrics(good, [t(1, "posting", 600)], START)
    assert G.g2a_decision(m, 28)["overall"] == "GO"
    meh = [post(cleared="Y", approval="approved", arriving=80, received=0, first_received=START + timedelta(days=10))]
    assert G.g2a_decision(G.g2a_metrics(meh, [t(1, "posting", 600)], START), 28)["overall"] == "INVESTIGATE"


def test_all_platforms_flagged_is_no_go_and_one_flag_only_drops_that_platform():
    one = [post(platform="tiktok", flag="originality"), post(platform="youtube"), post(platform="instagram")]
    d = G.g2a_decision(G.g2a_metrics(one, [t(1, "posting", 60)], START), 28)
    assert d["platform_tiktok"] == "NO_GO" and d["platform_youtube"] == "OK" and d["platform_instagram"] == "OK"
    allf = [post(platform=p, flag="bot") for p in ("tiktok", "youtube", "instagram")]
    assert G.g2a_decision(G.g2a_metrics(allf, [t(1, "posting", 60)], START), 28)["overall"] == "NO_GO"
    assert G.g2a_metrics(one, [t(1, "posting", 60)], START).flagged_platforms == {"tiktok"}


def test_settlement_days_from_first_approved_qualifying_post_to_first_received():
    ps = [post(day=3, cleared="Y", approval="approved", received=2, first_received=START + timedelta(days=18)),
          post(day=2, cleared="Y", approval="approved")]
    assert G.g2a_metrics(ps, [t(1, "posting", 60)], START).settlement_days == 17      # posted day 2 (Dec 15) -> received Jan 1 (day 19)


def test_settlement_unpaid_day_30_investigate_day_36_no_go_and_late_paid_investigate():
    ps = [post(cleared="Y", approval="approved")]
    m = G.g2a_metrics(ps, [t(1, "posting", 60)], START)
    assert m.settlement_days is None
    assert G.g2a_decision(m, 30)["settlement"] == "INVESTIGATE" and G.g2a_decision(m, 36)["settlement"] == "NO_GO"
    late = [post(cleared="Y", approval="approved", received=1, first_received=START + timedelta(days=24))]
    assert G.g2a_decision(G.g2a_metrics(late, [t(1, "posting", 60)], START), 30)["settlement"] == "INVESTIGATE"
    ok = [post(cleared="Y", approval="approved", received=1, first_received=START + timedelta(days=16))]
    assert G.g2a_decision(G.g2a_metrics(ok, [t(1, "posting", 60)], START), 30)["settlement"] == "GO"


def test_early_warning_requires_positive_control_also_low():
    weak = [post(day=d, views=100) for d in range(1, 8)]
    assert G.early_warning(weak + [post(day=2, arm="positive_control", views=300)], START) is True
    assert G.early_warning(weak + [post(day=2, arm="positive_control", views=4000)], START) is False
    assert G.early_warning(weak, START) is False                        # no positive-control data: no verdict
    strong = [post(day=d, views=900, platform="youtube") for d in range(1, 8)] + weak
    assert G.early_warning(strong + [post(day=2, arm="positive_control", views=300)], START) is False


def test_g2b_band_boundaries():
    got = [G.g2b_band(x) for x in (4.99, 5, 14.99, 15, 25, 40, 40.01)]
    assert got == ["STOP", "INVESTIGATE", "INVESTIGATE", "CONTINUE", "CONTINUE_CONSIDER_NICHE",
                   "CONTINUE_CONSIDER_NICHE", "SCALE_REVIEW"]


def test_payback_example():
    assert G.payback_ok(30, 15.0, 27) is True and G.payback_ok(30, 15.0, 28) is False


# ---- review fix #5: gates follow docs/10 section 8 ----------------------------------------------------------------
def test_first_payout_after_day_35_is_no_go_even_when_it_eventually_arrived():
    late = [post(cleared="Y", approval="approved", received=1, first_received=START + timedelta(days=49))]
    m = G.g2a_metrics(late, [t(1, "posting", 60)], START)
    assert m.first_payout_day == 50 and G.g2a_decision(m, 55)["settlement"] == "NO_GO"
    ok = [post(cleared="Y", approval="approved", received=1, first_received=START + timedelta(days=30))]
    assert G.g2a_decision(G.g2a_metrics(ok, [t(1, "posting", 60)], START), 40)["settlement"] == "INVESTIGATE"


def test_partial_clawback_reduces_approved_money_without_an_exclusive_flag():
    p1 = post(arriving=10, received=20)
    p1.clawback_usd = 12.0
    assert G.g2a_metrics([p1], [t(1, "posting", 60)], START).approved_usd == 18.0


def test_g2b_uses_the_day_15_to_28_cohort_and_requires_80_percent_received():
    from ops.tracker import CostRow
    inside = post(day=20, received=100.0, arriving=10.0, approval="approved", cleared="Y", pid="i")
    outside = post(day=3, received=999.0, pid="o")                       # days 1-14 cohort must not leak in
    times = [t(20, "posting", 120)]
    costs = [CostRow(START + timedelta(days=19), "tools", 20.0)]
    m = G.g2b_metrics([inside, outside], times, costs, START)
    assert m.net_per_ops_hour == pytest.approx((100.0 - 20.0) / 2.0)     # $40/h
    assert m.received_share == pytest.approx(100 / 110)
    assert G.g2b_decision(m)["band"] == "CONTINUE_CONSIDER_NICHE" and G.g2b_decision(m)["settled_ok"] is True
    low = post(day=20, received=50.0, arriving=100.0, approval="approved", cleared="Y", pid="l")
    d = G.g2b_decision(G.g2b_metrics([low], times, costs, START))
    assert d["settled_ok"] is False and d["band"] == "INVESTIGATE"        # an otherwise-good band is downgraded
