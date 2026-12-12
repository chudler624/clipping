"""Tracker CSV schema and loaders. Standard library only. Real data stays git-ignored; templates are tracked.

Rows are numbered as in a spreadsheet (header = row 1) so error messages point at the cell to fix. Files saved by
Excel load: UTF-8 BOM, M/D/YYYY dates, "1,234" and "$15.00" numbers, trailing blank rows.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

POST_COLUMNS = ["post_id", "date_posted", "campaign_id", "platform", "account", "producer", "arm", "transformation",
                "clip_file", "post_url", "submitted", "submitted_at", "views_7d", "eligible_views", "paid_views",
                "nonfollower_pct", "shorts_feed_pct", "viewed_vs_swiped_pct", "avg_pct_viewed", "cleared_min",
                "approval", "rejection_reason", "queued_usd", "arriving_usd", "received_usd", "first_received_date",
                "flag", "notes", "edit_id", "selection_arm", "budget_exhausted", "clawback_usd"]
CAMPAIGN_COLUMNS = ["campaign_id", "name", "url", "niche", "cpm_usd", "min_views", "max_payout_usd", "platforms",
                    "cross_post_allowed", "launched_date", "joined_date", "brief_snapshot", "brief_sha256", "status"]
TIME_COLUMNS = ["date", "activity", "minutes"]
COST_COLUMNS = ["date", "item", "usd"]

OPERATING_ACTIVITIES = {"campaign_discovery", "campaign_evaluation", "source_acquisition", "creative_evaluation",
                        "video_review", "editing_corrections", "publication", "submission", "analytics",
                        "troubleshooting", "maintenance", "posting", "review"}   # posting/review: Revision-1 aliases
SEPARATE_ACTIVITIES = {"retainer", "technical_evaluation", "dev", "setup"}
PLATFORMS = {"tiktok", "youtube", "instagram"}


class TrackerError(ValueError):
    pass


def is_operating(activity: str) -> bool:
    return activity in OPERATING_ACTIVITIES


@dataclass
class PostRow:
    post_id: str
    date_posted: date
    campaign_id: str
    platform: str
    account: str
    producer: str
    arm: str
    transformation: list
    clip_file: str
    post_url: str
    submitted: str
    submitted_at: str
    views_7d: "int | None"
    eligible_views: "int | None"
    paid_views: "int | None"
    nonfollower_pct: "float | None"
    shorts_feed_pct: "float | None"
    viewed_vs_swiped_pct: "float | None"
    avg_pct_viewed: "float | None"
    cleared_min: str
    approval: str
    rejection_reason: str
    queued_usd: float
    arriving_usd: float
    received_usd: float
    first_received_date: "date | None"
    flag: str
    notes: str
    edit_id: str
    selection_arm: str
    budget_exhausted: str
    clawback_usd: float = 0.0     # partial clawbacks; the 'clawback' flag still excludes a whole post


@dataclass
class CampaignRow:
    campaign_id: str
    name: str
    url: str
    niche: str
    cpm_usd: float
    min_views: "int | None"
    max_payout_usd: float
    platforms: list
    cross_post_allowed: str
    launched_date: "date | None"
    joined_date: "date | None"
    brief_snapshot: str
    brief_sha256: str
    status: str


@dataclass
class TimeRow:
    date: date
    activity: str
    minutes: int


@dataclass
class CostRow:
    date: date
    item: str
    usd: float


# ------------------------------------------------------------------------------------------ cell parsers
def _date(v: str, required: bool):
    v = v.strip()
    if not v:
        if required:
            raise ValueError("a date is required")
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"'{v}' is not a date (use YYYY-MM-DD or M/D/YYYY)")


def _num(v: str) -> "float | None":
    v = re.sub(r"[,$\s]", "", v)
    return float(v) if v else None


def _int(v: str) -> "int | None":
    n = _num(v)
    return None if n is None else int(round(n))


def _enum(v: str, allowed: set, default: "str | None" = None) -> str:
    v = v.strip()
    if not v:
        if default is None:
            raise ValueError(f"required; one of {sorted(allowed)}")
        return default
    if v not in allowed:
        raise ValueError(f"'{v}' is not one of {sorted(allowed)}")
    return v


def _rows(path: Path, columns: list[str]):
    path = Path(path)
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in columns if c not in (reader.fieldnames or [])]
        if missing:
            raise TrackerError(f"{path.name}: missing column(s) {missing}")
        for n, raw in enumerate(reader, start=2):
            if not any((v or "").strip() for v in raw.values()):
                continue
            yield n, {k: (v or "") for k, v in raw.items()}


def _wrap(path, n, col, fn):
    try:
        return fn()
    except ValueError as e:
        raise TrackerError(f"{Path(path).name} row {n}, column '{col}': {e}") from None


def load_posts(path: Path) -> list[PostRow]:
    out = []
    for n, r in _rows(path, POST_COLUMNS):
        w = lambda col, fn: _wrap(path, n, col, fn)  # noqa: E731
        out.append(PostRow(
            post_id=r["post_id"].strip(), date_posted=w("date_posted", lambda: _date(r["date_posted"], True)),
            campaign_id=r["campaign_id"].strip(),
            platform=w("platform", lambda: _enum(r["platform"], PLATFORMS)), account=r["account"].strip(),
            producer=w("producer", lambda: _enum(r["producer"], {"opusclip", "pipeline"})),
            arm=w("arm", lambda: _enum(r["arm"], {"standard", "positive_control"}, "standard")),
            transformation=w("transformation", lambda: [x for x in (t.strip() for t in r["transformation"].split(";"))
                                                        if x] or ["none"]),
            clip_file=r["clip_file"].strip(), post_url=r["post_url"].strip(),
            submitted=w("submitted", lambda: _enum(r["submitted"], {"Y", "N"}, "N")),
            submitted_at=r["submitted_at"].strip(),
            views_7d=w("views_7d", lambda: _int(r["views_7d"])),
            eligible_views=w("eligible_views", lambda: _int(r["eligible_views"])),
            paid_views=w("paid_views", lambda: _int(r["paid_views"])),
            nonfollower_pct=w("nonfollower_pct", lambda: _num(r["nonfollower_pct"])),
            shorts_feed_pct=w("shorts_feed_pct", lambda: _num(r["shorts_feed_pct"])),
            viewed_vs_swiped_pct=w("viewed_vs_swiped_pct", lambda: _num(r["viewed_vs_swiped_pct"])),
            avg_pct_viewed=w("avg_pct_viewed", lambda: _num(r["avg_pct_viewed"])),
            cleared_min=w("cleared_min", lambda: _enum(r["cleared_min"], {"Y", "N", "pending"}, "pending")),
            approval=w("approval", lambda: _enum(r["approval"], {"pending", "approved", "rejected"}, "pending")),
            rejection_reason=r["rejection_reason"].strip(),
            queued_usd=w("queued_usd", lambda: _num(r["queued_usd"]) or 0.0),
            arriving_usd=w("arriving_usd", lambda: _num(r["arriving_usd"]) or 0.0),
            received_usd=w("received_usd", lambda: _num(r["received_usd"]) or 0.0),
            first_received_date=w("first_received_date", lambda: _date(r["first_received_date"], False)),
            flag=w("flag", lambda: _enum(r["flag"], {"none", "originality", "bot", "restriction", "clawback"}, "none")),
            notes=r["notes"].strip(), edit_id=r["edit_id"].strip(), selection_arm=r["selection_arm"].strip(),
            budget_exhausted=w("budget_exhausted", lambda: _enum(r["budget_exhausted"], {"Y", "N", "unknown"},
                                                                 "unknown")),
            clawback_usd=w("clawback_usd", lambda: _num(r["clawback_usd"]) or 0.0)))
    return out


def load_campaigns(path: Path) -> list[CampaignRow]:
    out = []
    for n, r in _rows(path, CAMPAIGN_COLUMNS):
        w = lambda col, fn: _wrap(path, n, col, fn)  # noqa: E731
        out.append(CampaignRow(
            r["campaign_id"].strip(), r["name"].strip(), r["url"].strip(), r["niche"].strip(),
            w("cpm_usd", lambda: _num(r["cpm_usd"]) or 0.0), w("min_views", lambda: _int(r["min_views"])),
            w("max_payout_usd", lambda: _num(r["max_payout_usd"]) or 0.0),
            [x.strip() for x in r["platforms"].split(";") if x.strip()],
            w("cross_post_allowed", lambda: _enum(r["cross_post_allowed"], {"Y", "N", "UNCLEAR"}, "UNCLEAR")),
            w("launched_date", lambda: _date(r["launched_date"], False)),
            w("joined_date", lambda: _date(r["joined_date"], False)),
            r["brief_snapshot"].strip(), r["brief_sha256"].strip(), r["status"].strip()))
    return out


def load_time_log(path: Path) -> list[TimeRow]:
    out = []
    for n, r in _rows(path, TIME_COLUMNS):
        w = lambda col, fn: _wrap(path, n, col, fn)  # noqa: E731
        out.append(TimeRow(w("date", lambda: _date(r["date"], True)),
                           w("activity", lambda: _enum(r["activity"], OPERATING_ACTIVITIES | SEPARATE_ACTIVITIES)),
                           w("minutes", lambda: _int(r["minutes"]) or 0)))
    return out


def _money(path: Path) -> list[CostRow]:
    out = []
    for n, r in _rows(path, COST_COLUMNS):
        w = lambda col, fn: _wrap(path, n, col, fn)  # noqa: E731
        out.append(CostRow(w("date", lambda: _date(r["date"], True)), r["item"].strip(),
                           w("usd", lambda: _num(r["usd"]) or 0.0)))
    return out


def load_costs(path: Path) -> list[CostRow]:
    return _money(path)


def load_income(path: Path) -> list[CostRow]:
    """Retainer income (kept apart from clipping earnings). A missing file means none yet."""
    return _money(path) if Path(path).exists() else []
