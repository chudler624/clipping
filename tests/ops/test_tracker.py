from datetime import date
from pathlib import Path

import pytest

from ops import tracker as T

HEADER = ",".join(T.POST_COLUMNS)


def row(**kw):
    base = {c: "" for c in T.POST_COLUMNS}
    base.update(post_id="p1", date_posted="2026-12-14", campaign_id="c1", platform="tiktok", account="brand",
                producer="opusclip", arm="standard", transformation="none", submitted="Y")
    base.update(kw)
    return ",".join(f'"{base[c]}"' if "," in str(base[c]) else str(base[c]) for c in T.POST_COLUMNS)


def write(tmp_path, *rows, name="posts.csv", bom=False):
    p = tmp_path / name
    p.write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8-sig" if bom else "utf-8")
    return p


def test_loads_valid_fixture_with_types(tmp_path):
    p = write(tmp_path, row(views_7d="1200", eligible_views="900", paid_views="700", cleared_min="Y",
                            approval="approved", queued_usd="1.5", arriving_usd="2", received_usd="3.25",
                            first_received_date="2026-12-30", transformation="context_card;series",
                            budget_exhausted="N", selection_arm="D"),
              row(post_id="p2", platform="youtube", producer="pipeline", arm="positive_control"),
              row(post_id="p3", platform="instagram"))
    posts = T.load_posts(p)
    assert len(posts) == 3
    a = posts[0]
    assert a.date_posted == date(2026, 12, 14) and a.views_7d == 1200 and a.eligible_views == 900
    assert a.paid_views == 700 and a.received_usd == 3.25 and a.first_received_date == date(2026, 12, 30)
    assert a.transformation == ["context_card", "series"] and a.selection_arm == "D"
    assert posts[1].arm == "positive_control" and posts[1].producer == "pipeline"


def test_missing_column_names_the_column(tmp_path):
    p = tmp_path / "posts.csv"
    p.write_text(",".join(c for c in T.POST_COLUMNS if c != "views_7d") + "\n", encoding="utf-8")
    with pytest.raises(T.TrackerError, match="views_7d"):
        T.load_posts(p)


def test_bad_enum_reports_row_number_and_column(tmp_path):
    p = write(tmp_path, row(), row(post_id="p2", platform="facebook"))
    with pytest.raises(T.TrackerError) as e:
        T.load_posts(p)
    assert "row 3" in str(e.value) and "platform" in str(e.value) and "posts.csv" in str(e.value)


def test_excel_quirks_accepted(tmp_path):
    p = write(tmp_path, row(date_posted="12/31/2026", views_7d="1,234"), "", ",,,", bom=True)
    posts = T.load_posts(p)
    assert len(posts) == 1 and posts[0].date_posted == date(2026, 12, 31) and posts[0].views_7d == 1234


def test_blank_metrics_are_none_and_blank_states_are_pending(tmp_path):
    a = T.load_posts(write(tmp_path, row()))[0]
    assert a.views_7d is None and a.eligible_views is None and a.paid_views is None
    assert a.cleared_min == "pending" and a.approval == "pending" and a.flag == "none"
    assert a.budget_exhausted == "unknown" and a.queued_usd == 0.0


def test_time_log_has_operating_and_separate_categories(tmp_path):
    p = tmp_path / "time_log.csv"
    p.write_text("date,activity,minutes\n2026-12-14,posting,25\n2026-12-14,dev,120\n2026-12-14,technical_evaluation,40\n",
                 encoding="utf-8")
    rows = T.load_time_log(p)
    assert [r.minutes for r in rows] == [25, 120, 40]
    assert T.is_operating("posting") and not T.is_operating("dev") and not T.is_operating("technical_evaluation")
    assert not T.is_operating("retainer") and not T.is_operating("setup")
    bad = tmp_path / "bad.csv"
    bad.write_text("date,activity,minutes\n2026-12-14,napping,5\n", encoding="utf-8")
    with pytest.raises(T.TrackerError, match="activity"):
        T.load_time_log(bad)


def test_costs_and_income_loaders(tmp_path):
    c = tmp_path / "costs.csv"
    c.write_text("date,item,usd\n2026-12-12,OpusClip Starter,$15.00\n2026-12-12,Anthropic credits,10\n", encoding="utf-8")
    assert [r.usd for r in T.load_costs(c)] == [15.0, 10.0]
    assert T.load_income(tmp_path / "missing.csv") == []
    i = tmp_path / "retainer_income.csv"
    i.write_text("date,item,usd\n2027-01-05,pilot client,250\n", encoding="utf-8")
    assert T.load_income(i)[0].usd == 250.0


def test_campaigns_loader(tmp_path):
    p = tmp_path / "campaigns.csv"
    p.write_text(",".join(T.CAMPAIGN_COLUMNS) + "\n" + "c1,Show,https://x,biz,1.25,2000,175,tiktok;youtube,Y,"
                 "2026-12-10,2026-12-11,briefs/c1.pdf,abc123,open\n", encoding="utf-8")
    c = T.load_campaigns(p)[0]
    assert c.cpm_usd == 1.25 and c.min_views == 2000 and c.cross_post_allowed == "Y" and c.platforms == ["tiktok", "youtube"]


def test_csv_templates_match_the_code_column_lists():
    root = Path(__file__).resolve().parents[2] / "tracker"
    for name, cols in (("posts", T.POST_COLUMNS), ("campaigns", T.CAMPAIGN_COLUMNS), ("time_log", T.TIME_COLUMNS),
                       ("costs", T.COST_COLUMNS), ("retainer_income", T.COST_COLUMNS)):
        header = (root / f"{name}.template.csv").read_text(encoding="utf-8-sig").splitlines()[0]
        assert header.split(",") == cols, name
