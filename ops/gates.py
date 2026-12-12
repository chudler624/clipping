"""Validation gate metrics and decisions (docs/10 section 8). Pure functions over tracker rows.

Money states: ``approved_usd`` = arriving + received (excluding clawed-back posts); only ``received_usd`` is
realized cash. Pending metrics are never counted as zero: they are excluded from rates.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from statistics import median

from .tracker import PLATFORMS, CostRow, PostRow, TimeRow, is_operating

ACCOUNT_FLAGS = {"originality", "bot", "restriction"}   # account-health flags; "clawback" is a money event


def study_day(d: date, start: date) -> int:
    return (d - start).days + 1


def cohort(posts: list[PostRow], start: date, first_day: int, last_day: int) -> list[PostRow]:
    return [p for p in posts if p.submitted == "Y" and first_day <= study_day(p.date_posted, start) <= last_day]


def operating_hours(times: list[TimeRow], start: date, first_day: int, last_day: int) -> float:
    mins = sum(t.minutes for t in times if is_operating(t.activity) and first_day <= study_day(t.date, start) <= last_day)
    return mins / 60.0


def _band(v: float, go: float, inv: float) -> str:
    return "GO" if v >= go else "INVESTIGATE" if v >= inv else "NO_GO"


def band_approved(usd: float) -> str:
    return _band(usd, 120, 50)


def band_cleared(rate: float) -> str:
    return _band(rate, 0.30, 0.15)


def band_approval(rate: float) -> str:
    return _band(rate, 0.75, 0.50)


def band_per_hour(v: float) -> str:
    return _band(v, 10, 5)


@dataclass
class G2aMetrics:
    approved_usd: float
    cleared_rate: "float | None"
    approval_rate: "float | None"
    approved_per_ops_hour: "float | None"
    flagged_platforms: set = field(default_factory=set)
    settlement_days: "int | None" = None
    first_payout_day: "int | None" = None


def g2a_metrics(posts: list[PostRow], times: list[TimeRow], start: date) -> G2aMetrics:
    c = cohort(posts, start, 1, 14)
    approved = round(sum(max(0.0, p.arriving_usd + p.received_usd - p.clawback_usd) for p in c
                         if p.flag != "clawback"), 2)
    y, n = sum(p.cleared_min == "Y" for p in c), sum(p.cleared_min == "N" for p in c)
    a, r = sum(p.approval == "approved" for p in c), sum(p.approval == "rejected" for p in c)
    hours = operating_hours(times, start, 1, 14)
    qualifying = [p.date_posted for p in posts if p.cleared_min == "Y" and p.approval == "approved"]
    paid = [p.first_received_date for p in posts if p.received_usd > 0 and p.first_received_date and p.flag != "clawback"]
    settle = (min(paid) - min(qualifying)).days if qualifying and paid else None
    return G2aMetrics(approved, y / (y + n) if y + n else None, a / (a + r) if a + r else None,
                      approved / hours if hours else None, {p.platform for p in posts if p.flag in ACCOUNT_FLAGS},
                      settle, study_day(min(paid), start) if paid else None)


def g2a_decision(m: G2aMetrics, today_day: int) -> dict[str, str]:
    """GO / INVESTIGATE / NO_GO per metric (a metric with no data yet is INVESTIGATE, never silently GO)."""
    d = {"approved_usd": band_approved(m.approved_usd),
         "cleared_rate": band_cleared(m.cleared_rate) if m.cleared_rate is not None else "INVESTIGATE",
         "approval_rate": band_approval(m.approval_rate) if m.approval_rate is not None else "INVESTIGATE",
         "approved_per_ops_hour": (band_per_hour(m.approved_per_ops_hour) if m.approved_per_ops_hour is not None
                                   else "INVESTIGATE")}
    if m.settlement_days is not None:
        # docs/10: GO within 17 days of the first qualifying post; late is INVESTIGATE only if paid by study day 35
        d["settlement"] = ("GO" if m.settlement_days <= 17
                           else "INVESTIGATE" if (m.first_payout_day or 0) <= 35 else "NO_GO")
    else:
        d["settlement"] = "INVESTIGATE" if today_day <= 35 else "NO_GO"
    for p in sorted(PLATFORMS):
        d[f"platform_{p}"] = "NO_GO" if p in m.flagged_platforms else "OK"
    metrics = [d["approved_usd"], d["cleared_rate"], d["approval_rate"], d["approved_per_ops_hour"], d["settlement"]]
    if (d["approved_usd"] == "NO_GO" and d["cleared_rate"] == "NO_GO") or PLATFORMS <= m.flagged_platforms \
            or d["settlement"] == "NO_GO":
        d["overall"] = "NO_GO"
    elif "NO_GO" not in metrics and d["approved_usd"] == "GO":
        d["overall"] = "GO"
    else:
        d["overall"] = "INVESTIGATE"
    return d


def early_warning(posts: list[PostRow], start: date) -> bool:
    """Distribution failure: on every platform with data < 10% of day 1-14 posts exceed 500 views, AND the
    positive-control posts also have a median below 500. No positive-control data means no verdict (False)."""
    early = [p for p in posts if 1 <= study_day(p.date_posted, start) <= 14 and p.views_7d is not None]
    by: dict[str, list[int]] = {}
    for p in early:
        by.setdefault(p.platform, []).append(p.views_7d)
    if not by or any(sum(v > 500 for v in vs) / len(vs) >= 0.10 for vs in by.values()):
        return False
    pc = [p.views_7d for p in early if p.arm == "positive_control"]
    return bool(pc) and median(pc) < 500


def g2b_band(net_per_ops_hour: float) -> str:
    x = net_per_ops_hour
    if x < 5:
        return "STOP"
    if x < 15:
        return "INVESTIGATE"
    if x < 25:
        return "CONTINUE"
    if x <= 40:
        return "CONTINUE_CONSIDER_NICHE"
    return "SCALE_REVIEW"


def payback_ok(minutes_saved_per_day: float, realized_per_hour: float, build_hours: float,
               reservation_rate: float = 25.0, months: int = 3) -> bool:
    return (minutes_saved_per_day * 30 / 60 * realized_per_hour) * months >= build_hours * reservation_rate


@dataclass
class G2bMetrics:
    net_per_ops_hour: "float | None"
    received_usd: float
    cost_usd: float
    ops_hours: float
    received_share: "float | None"


def g2b_metrics(posts: list[PostRow], times: list[TimeRow], costs: list[CostRow], start: date) -> G2bMetrics:
    """docs/10 section 8: realized net $ per operating hour for the cohort of posts submitted on study days 15-28
    (costs and hours from the same window), plus the settlement check (received / approved for settled rounds)."""
    c = cohort(posts, start, 15, 28)
    received = sum(max(0.0, p.received_usd - p.clawback_usd) for p in c if p.flag != "clawback")
    cost = sum(x.usd for x in costs if 15 <= study_day(x.date, start) <= 28)
    hours = operating_hours(times, start, 15, 28)
    approved_posts = [p for p in c if p.approval == "approved" and p.flag != "clawback"]
    rec_a = sum(p.received_usd for p in approved_posts)
    arr_a = sum(p.arriving_usd for p in approved_posts)
    return G2bMetrics((received - cost) / hours if hours else None, received, cost, hours,
                      rec_a / (rec_a + arr_a) if rec_a + arr_a else None)


def g2b_decision(m: G2bMetrics) -> dict:
    """Band from realized net $/hour; a continue/scale band is downgraded to INVESTIGATE unless at least 80% of
    approved money in the cohort has actually been received (docs/10: required for any GO)."""
    if m.net_per_ops_hour is None:
        return {"band": "n/a", "settled_ok": False}
    band = g2b_band(m.net_per_ops_hour)
    settled_ok = m.received_share is not None and m.received_share >= 0.8
    if not settled_ok and band in ("CONTINUE", "CONTINUE_CONSIDER_NICHE", "SCALE_REVIEW"):
        band = "INVESTIGATE"
    return {"band": band, "settled_ok": settled_ok}
