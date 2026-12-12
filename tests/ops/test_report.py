from datetime import date, timedelta

from ops import report as RP
from ops.tracker import CostRow, TimeRow
from tests.ops.test_gates import START, post, t

COSTS = [CostRow(START, "OpusClip Starter", 15.0), CostRow(START, "Anthropic credits", 10.0)]


def build(today_day, posts=None, times=None, income=None, machine=None, costs=COSTS):
    return RP.render_report(posts or [], times or [], [], costs, START, START + timedelta(days=today_day - 1),
                            income=income or [], machine_minutes=machine or 0.0)


def test_three_view_tiers_and_money_states_are_reported_separately():
    ps = [post(views=1000, cleared="Y", approval="approved", arriving=20, received=5, pid="a"),
          post(views=400, cleared="N", approval="rejected", pid="b", day=2)]
    ps[0].eligible_views, ps[0].paid_views = 800, 600
    ps[1].eligible_views, ps[1].budget_exhausted = 300, "Y"
    md = build(10, ps)
    assert "Raw views (platform counter, 7 d): total 1,400" in md
    assert "Eligible views (tracked by the marketplace): total 1,100" in md
    assert "Paid views (qualified, within caps and budget): total 600" in md
    assert "Rejected submissions: 1" in md and "Budget-exhausted posts: 1" in md
    assert "Approved but unsettled (arriving): $20.00" in md and "Received (realized cash): $5.00" in md


def test_gates_not_yet_due_are_marked():
    md = build(10, [post()])
    assert "Early warning: due on day 14" in md
    assert "G2a due on day 28" in md and "G2b due on day ~45" in md


def test_g2a_and_early_warning_are_evaluated_when_due():
    weak = [post(day=d, views=100, pid=f"w{d}") for d in range(1, 8)]
    pc = [post(day=2, arm="positive_control", views=200, pid="pc")]
    md = build(28, weak + pc, [t(1, "posting", 60)])
    assert "Early warning: FIRES" in md and "G2a (cohort days 1-14)" in md and "overall: " in md


def test_operating_profit_per_hour_and_cumulative_profitability_are_distinct():
    ps = [post(received=50.0, arriving=0.0, pid="a")]
    times = [t(1, "posting", 120), t(1, "dev", 600), t(2, "technical_evaluation", 60), t(2, "setup", 60)]
    md = build(10, ps, times)
    # operating: (received 50 - costs 25) / 2 operating hours = $12.50 ; cumulative: 50 - 25 = $25 over 14 human hours
    assert "Operating profit per operating hour: $12.50" in md
    assert "Cumulative project profit: $25.00" in md and "Total human hours: 14.0" in md
    assert "All-in $/hour: $1.79" in md


def test_retainer_is_reported_in_its_own_section():
    from ops.tracker import CostRow
    md = build(10, [post()], [t(1, "retainer", 90), t(1, "posting", 30)], income=[CostRow(START, "pilot", 250.0)])
    assert "## Retainer (tracked separately)" in md and "Hours: 1.5" in md and "Income: $250.00" in md
    assert "Operating hours: 0.5" in md          # retainer time is not operating time


def test_machine_time_and_electricity_estimate():
    md = build(10, [post()], machine=120.0)      # 2 hours at 0.15 kW x $0.15/kWh = $0.045
    assert "Machine hours: 2.0" in md and "Estimated electricity: $0.05" in md


def test_positive_control_and_transformation_sections():
    a = post(arm="positive_control", views=2500, cleared="Y", pid="a")
    b = post(arm="standard", views=300, cleared="N", pid="b")
    a.transformation, b.transformation = ["context_card"], ["none"]
    a.nonfollower_pct, b.nonfollower_pct = 40.0, 10.0
    md = build(10, [a, b])
    assert "Positive control: n=1, median 7-day views 2,500, share >500: 100%" in md
    assert "Standard: n=1, median 7-day views 300, share >500: 0%" in md
    assert "context_card: n=1, median non-followers 40%" in md and "directional only" in md


def test_fixed_not_enough_evidence_paragraph_is_last():
    md = build(10, [post()])
    assert md.rstrip().splitlines()[-1].startswith("Single viral clips")
    assert "Not enough evidence to conclude" in md


def test_cli_writes_week_file(tmp_path):
    (tmp_path / "tracker").mkdir()
    from ops.tracker import POST_COLUMNS
    (tmp_path / "tracker" / "posts.csv").write_text(",".join(POST_COLUMNS) + "\n", encoding="utf-8")
    (tmp_path / "tracker" / "time_log.csv").write_text("date,activity,minutes\n", encoding="utf-8")
    (tmp_path / "tracker" / "costs.csv").write_text("date,item,usd\n2026-12-12,OpusClip,15\n", encoding="utf-8")
    (tmp_path / "tracker" / "campaigns.csv").write_text("campaign_id,name,url,niche,cpm_usd,min_views,max_payout_usd,"
                                                        "platforms,cross_post_allowed,launched_date,joined_date,"
                                                        "brief_snapshot,brief_sha256,status\n", encoding="utf-8")
    from ops.__main__ import main
    out = main(["report", "--tracker", str(tmp_path / "tracker"), "--start", "2026-12-14", "--today", "2026-12-21",
                "--out", str(tmp_path / "reports")])
    assert out.name == "week-2.md" and "Validation report" in out.read_text(encoding="utf-8")


def test_early_warning_says_no_data_rather_than_not_triggered_when_nothing_is_measured():
    md = build(15, [post(views=None, pid="x")])
    assert "Early warning: no 7-day data yet" in md and "not triggered" not in md


def test_report_g2b_uses_cohort_and_flags_unsettled_money():
    inside = post(day=20, received=50.0, arriving=100.0, approval="approved", cleared="Y", pid="i")
    md = RP.render_report([inside], [t(20, "posting", 120)], [], [CostRow(START + timedelta(days=19), "tools", 20.0)],
                          START, START + timedelta(days=44))
    assert "G2b (cohort days 15-28): realized net $15.00/operating hour" in md
    assert "NOT settled: no GO band allowed" in md and md.rstrip().count("-> INVESTIGATE") >= 1
