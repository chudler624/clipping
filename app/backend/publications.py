"""Manual publication lifecycle, submission countdown, payout ledger and CSV export.

The app never posts or submits anything. The owner does it by hand and records it here. Every figure is entered by the owner; a missing figure stays NULL (never zero), and only
money actually received (settled) counts as realized."""
from __future__ import annotations
import csv, io, json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from sqlalchemy import select
from . import models as M, packages as P, requirements as R
from .services import audit, new_id, approval_state

HOSTS = {"Instagram": ("instagram.com",), "TikTok": ("tiktok.com",), "YouTube": ("youtube.com", "youtu.be")}
STATES = ("ready", "posted", "submitted", "accepted", "rejected", "paid")
CORRECTABLE = {"post_url", "posted_at", "submitted_at", "rejection_reason", "public_views", "eligible_views", "estimated_cents", "approved_cents", "settled_cents", "state"}
INT_FIELDS = {"public_views", "eligible_views", "estimated_cents", "approved_cents", "settled_cents"}


class PublicationError(Exception):
    def __init__(self, code: str, message: str, **detail):
        super().__init__(message)
        self.code, self.message, self.detail = code, message, detail


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_time(value, default_now=True) -> datetime | None:
    """A timezone-aware ISO-8601 time (or none = now), stored as naive UTC."""
    if value in (None, ""):
        return _utcnow() if default_now else None
    try:
        dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise PublicationError("bad_time", "That time could not be read. Use a full date and time with a timezone, for example 2026-12-14T10:30:00-05:00.")
    if dt.tzinfo is None:
        raise PublicationError("bad_time", "The time has no timezone. Use a full date and time with a timezone, for example 2026-12-14T10:30:00-05:00.")
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def iso_z(dt: datetime | None) -> str | None:
    return dt.replace(microsecond=0).isoformat() + "Z" if dt else None


def check_post_url(platform: str, url: str) -> str:
    u = (url or "").strip()
    p = urlsplit(u)
    if p.scheme != "https" or not p.hostname or p.username or p.password or len(u) > 500:
        raise PublicationError("bad_link", "Paste the full https link to your post.")
    host = p.hostname.lower()
    if not any(host == h or host.endswith("." + h) for h in HOSTS.get(platform, ())):
        raise PublicationError("bad_link", f"That link is not on {platform}. Expected an address on {' or '.join(HOSTS[platform])}.")
    return u


def _event(session, pub: M.Publication, kind: str, data: dict | None = None, note: str = ""):
    session.add(M.PublicationEvent(publication_id=pub.id, kind=kind, data_json=json.dumps(data or {}, default=str), note=note or ""))
    audit(session, f"publication.{kind}", "publication", pub.id, data or {})


def events(session, pub_id: str):
    return list(session.execute(select(M.PublicationEvent).where(M.PublicationEvent.publication_id == pub_id).order_by(M.PublicationEvent.id)).scalars())


def open_for_package(session, package_id: str) -> M.Publication:
    pkg = session.get(M.PostingPackage, package_id)
    existing = session.execute(select(M.Publication).where(M.Publication.package_id == package_id)).scalars().first()
    if existing:
        return existing
    pub = M.Publication(id=new_id("pub"), package_id=pkg.id, clip_id=pkg.clip_id, version_id=pkg.version_id, campaign_id=pkg.campaign_id, platform=pkg.platform, handle=pkg.handle, state="ready")
    session.add(pub)
    session.flush()
    _event(session, pub, "created", {"package": pkg.id, "version": pkg.version_id, "sha256": pkg.file_sha256})
    return pub


def _get(session, pub_id: str) -> M.Publication:
    pub = session.get(M.Publication, pub_id)
    if not pub:
        raise PublicationError("not_found", "No such publication.")
    return pub


def _need(pub: M.Publication, *states: str):
    if pub.state not in states:
        raise PublicationError("wrong_state", f"This is '{pub.state}'; this step needs {' or '.join(states)}.")


def mark_posted(session, pub_id: str, post_url: str, posted_at=None, note: str = "") -> M.Publication:
    pub = _get(session, pub_id)
    _need(pub, "ready")
    url = check_post_url(pub.platform, post_url)
    when = parse_time(posted_at)
    rv = P.reverify(session, pub.package_id)
    if not rv["ok"]:
        raise PublicationError("file_changed", rv["message"])
    r = P.readiness(session, pub.package_id)
    if not r["ready"]:
        raise PublicationError("not_ready", "This package is not ready: " + "; ".join(r["blockers"]), blockers=r["blockers"])
    if r["to_confirm"]:
        raise PublicationError("manual_checks_pending", "Confirm your own checks before marking this as posted.", to_confirm=r["to_confirm"])
    window = R.confirmed(session, pub.campaign_id, "submission_window_minutes")
    pub.post_url, pub.posted_at, pub.state = url, when, "posted"
    pub.deadline_at = when + timedelta(minutes=float(window)) if window else None
    _event(session, pub, "posted", {"post_url": url, "posted_at": iso_z(when), "deadline_at": iso_z(pub.deadline_at), "window_minutes": window}, note)
    session.flush()
    return pub


def mark_submitted(session, pub_id: str, submitted_at=None, note: str = "") -> M.Publication:
    pub = _get(session, pub_id)
    _need(pub, "posted")
    when = parse_time(submitted_at)
    pub.submitted_at, pub.state = when, "submitted"
    late = bool(pub.deadline_at and when > pub.deadline_at)
    _event(session, pub, "submitted", {"submitted_at": iso_z(when), "after_deadline": late}, note)
    session.flush()
    return pub


def decide(session, pub_id: str, outcome: str, reason: str = "", note: str = "") -> M.Publication:
    pub = _get(session, pub_id)
    _need(pub, "submitted")
    if outcome not in {"accepted", "rejected"}:
        raise PublicationError("bad_outcome", "The campaign's decision is either accepted or rejected.")
    if outcome == "rejected" and not (reason or "").strip():
        raise PublicationError("reason_required", "Write the reason the campaign gave for rejecting it.")
    pub.state, pub.decided_at = outcome, _utcnow()
    if outcome == "rejected":
        pub.rejection_reason = reason.strip()[:1000]
    _event(session, pub, outcome, {"reason": pub.rejection_reason}, note)
    session.flush()
    return pub


def _int(name: str, v, allow_none=True):
    if v is None and allow_none:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise PublicationError("bad_number", f"{name} must be a whole number of zero or more.")
    return v


def record_metrics(session, pub_id: str, **fields) -> M.Publication:
    pub = _get(session, pub_id)
    if pub.state == "ready":
        raise PublicationError("wrong_state", "Record views and amounts after the clip has been posted.")
    given = {k: _int(k, v) for k, v in fields.items() if k in INT_FIELDS and v is not None}
    if not given:
        raise PublicationError("nothing", "Enter at least one figure.")
    pv, ev = given.get("public_views", pub.public_views), given.get("eligible_views", pub.eligible_views)
    if pv is not None and ev is not None and ev > pv:
        raise PublicationError("bad_number", "Eligible views cannot be more than public views.")
    for k, v in given.items():
        setattr(pub, k, v)
    _event(session, pub, "metrics", given)
    session.flush()
    return pub


def mark_paid(session, pub_id: str, settled_cents: int, settled_at=None, note: str = "") -> M.Publication:
    pub = _get(session, pub_id)
    _need(pub, "accepted")
    pub.settled_cents = _int("settled_cents", settled_cents, allow_none=False)
    pub.settled_at, pub.state = parse_time(settled_at), "paid"
    _event(session, pub, "paid", {"settled_cents": pub.settled_cents, "settled_at": iso_z(pub.settled_at)}, note)
    session.flush()
    return pub


def correct(session, pub_id: str, field: str, value, reason: str) -> M.Publication:
    pub = _get(session, pub_id)
    if field not in CORRECTABLE:
        raise PublicationError("not_correctable", f"{field} cannot be corrected: it identifies the exact file and package.")
    if not (reason or "").strip():
        raise PublicationError("reason_required", "Say why you are correcting it. The old value is kept in the history.")
    old = getattr(pub, field)
    if field == "post_url":
        value = check_post_url(pub.platform, value)
    elif field in {"posted_at", "submitted_at"}:
        value = parse_time(value, default_now=False)
    elif field in INT_FIELDS:
        value = _int(field, value)
    elif field == "state" and value not in STATES:
        raise PublicationError("bad_state", "Unknown state.")
    setattr(pub, field, value)
    if field == "posted_at" and value:
        window = R.confirmed(session, pub.campaign_id, "submission_window_minutes")
        pub.deadline_at = value + timedelta(minutes=float(window)) if window else None
    _event(session, pub, "correction", {"field": field, "old": old.isoformat() if isinstance(old, datetime) else old, "new": value.isoformat() if isinstance(value, datetime) else value}, reason.strip())
    session.flush()
    return pub


def countdown(pub: M.Publication, now: datetime | None = None) -> dict:
    """Only a confirmed submission window gives a deadline. Otherwise the owner is told to confirm it with the brief; nothing is assumed."""
    now = now.astimezone(timezone.utc).replace(tzinfo=None) if now and now.tzinfo else (now or _utcnow())
    if pub.state in {"ready"}:
        return {"state": "not_started", "deadline_at": None, "seconds_remaining": None, "message": ""}
    if not pub.deadline_at:
        return {"state": "confirmation_needed", "deadline_at": None, "seconds_remaining": None,
                "message": "No submission window is confirmed for this campaign. Check the brief and confirm it in the campaign's requirements before relying on a deadline."}
    if pub.state != "posted":
        late = bool(pub.submitted_at and pub.submitted_at > pub.deadline_at)
        return {"state": "late" if late else "met", "deadline_at": iso_z(pub.deadline_at), "seconds_remaining": None, "message": "Submitted after the deadline." if late else "Submitted within the window."}
    secs = int((pub.deadline_at - now).total_seconds())
    return {"state": "running" if secs >= 0 else "overdue", "deadline_at": iso_z(pub.deadline_at), "seconds_remaining": secs, "message": ""}


# ---------------------------------------------------------------------------------------------------------------------------- views and money
def publication_dict(session, pub: M.Publication) -> dict:
    pkg = session.get(M.PostingPackage, pub.package_id)
    v = session.get(M.ClipVersion, pub.version_id)
    clip = session.get(M.Clip, pub.clip_id)
    camp = session.get(M.Campaign, pub.campaign_id)
    ap = approval_state(session, pub.version_id)
    return {"id": pub.id, "package_id": pub.package_id, "clip_id": pub.clip_id, "clip_code": clip.code, "version_number": v.number, "headline": v.headline, "campaign": {"id": camp.id, "name": camp.name, "url": camp.url},
            "platform": pub.platform, "handle": pub.handle, "state": pub.state, "post_url": pub.post_url, "posted_at": iso_z(pub.posted_at), "submitted_at": iso_z(pub.submitted_at),
            "decided_at": iso_z(pub.decided_at), "rejection_reason": pub.rejection_reason, "public_views": pub.public_views, "eligible_views": pub.eligible_views,
            "estimated_cents": pub.estimated_cents, "approved_cents": pub.approved_cents, "settled_cents": pub.settled_cents, "settled_at": iso_z(pub.settled_at), "currency": pub.currency,
            "countdown": countdown(pub), "is_test": ap["is_test"], "package_status": pkg.status,
            "events": [{"kind": e.kind, "at": iso_z(e.at), "data": json.loads(e.data_json or "{}"), "note": e.note} for e in events(session, pub.id)]}


def _sum(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) if vals else None


def money(session, campaign_id: str | None = None) -> dict:
    pubs = [p for p in session.execute(select(M.Publication)).scalars() if (not campaign_id or p.campaign_id == campaign_id) and not approval_state(session, p.version_id)["is_test"]]
    q = lambda model: [r for r in session.execute(select(model)).scalars() if not campaign_id or r.campaign_id == campaign_id]
    costs = _sum([c.cents for c in q(M.CostEntry)]) or 0
    minutes = _sum([w.minutes for w in q(M.WorkLog)])
    totals = {"public_views": _sum([p.public_views for p in pubs]), "eligible_views": _sum([p.eligible_views for p in pubs]), "estimated_cents": _sum([p.estimated_cents for p in pubs]),
              "approved_cents": _sum([p.approved_cents for p in pubs]), "settled_cents": _sum([p.settled_cents for p in pubs])}
    realized = totals["settled_cents"] or 0
    profit = realized - costs
    return {"totals": totals, "realized_revenue_cents": realized, "costs_cents": costs, "profit_cents": profit, "active_minutes": minutes,
            "profit_per_active_hour_cents": round(profit / (minutes / 60)) if minutes else None, "publication_count": len(pubs),
            "by_state": {s: sum(1 for p in pubs if p.state == s) for s in STATES},
            "note": "Only money actually received counts as realized revenue. Profit subtracts the costs you recorded. Hands-on time is only what you logged."}


def add_cost(session, campaign_id: str | None, kind: str, cents: int, note: str = "") -> M.CostEntry:
    c = M.CostEntry(campaign_id=campaign_id, kind=(kind or "other")[:40], cents=_int("cents", cents, allow_none=False), note=(note or "")[:300])
    session.add(c)
    audit(session, "cost.added", "campaign", campaign_id, {"kind": c.kind, "cents": c.cents})
    session.flush()
    return c


def add_work(session, campaign_id: str | None, activity: str, minutes: float, note: str = "", clip_id: str | None = None) -> M.WorkLog:
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or minutes <= 0 or minutes > 1440:
        raise PublicationError("bad_number", "Minutes must be more than 0 and no more than 1,440.")
    w = M.WorkLog(campaign_id=campaign_id, clip_id=clip_id, activity=(activity or "work")[:60], minutes=float(minutes), note=(note or "")[:300])
    session.add(w)
    session.flush()
    return w


def _safe(v) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in {"=", "+", "-", "@", "\t", "\r"} else s


def export_csv(session) -> str:
    cols = ["publication_id", "campaign", "clip", "version", "platform", "handle", "state", "post_url", "posted_at", "submitted_at", "decided_at", "rejection_reason",
            "public_views", "eligible_views", "estimated_cents", "approved_cents", "settled_cents", "settled_at", "currency", "test_record"]
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(cols)
    for p in session.execute(select(M.Publication).order_by(M.Publication.created_at)).scalars():
        d = publication_dict(session, p)
        row = {"publication_id": p.id, "campaign": d["campaign"]["name"], "clip": d["clip_code"], "version": d["version_number"], "platform": p.platform, "handle": p.handle, "state": p.state,
               "post_url": p.post_url, "posted_at": d["posted_at"], "submitted_at": d["submitted_at"], "decided_at": d["decided_at"], "rejection_reason": p.rejection_reason,
               "public_views": p.public_views, "eligible_views": p.eligible_views, "estimated_cents": p.estimated_cents, "approved_cents": p.approved_cents, "settled_cents": p.settled_cents,
               "settled_at": d["settled_at"], "currency": p.currency, "test_record": d["is_test"]}
        w.writerow([_safe(row[c]) for c in cols])
    return out.getvalue()
