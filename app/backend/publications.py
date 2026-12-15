"""Manual publication lifecycle, submission countdown, payout estimate, payout ledger and CSV export.

The app never posts or submits anything. The owner does it by hand and records it here. Every figure is entered by the owner; a missing figure stays NULL (never zero), and only
money actually received (settled) counts as realized."""
from __future__ import annotations
import csv, io, json, math, re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlsplit
from sqlalchemy import select
from . import models as M, packages as P, requirements as R
from .services import audit, new_id, approval_state

HOSTS = {"Instagram": ("instagram.com",), "TikTok": ("tiktok.com",), "YouTube": ("youtube.com", "youtu.be")}
STATES = ("ready", "posted", "submitted", "accepted", "rejected", "paid", "withdrawn")
INT_FIELDS = {"public_views", "eligible_views", "estimated_cents", "approved_cents", "settled_cents", "gross_cents", "fee_cents"}
TEXT_FIELDS = {"rejection_reason", "final_caption", "notes", "submission_ref", "evidence_notes", "marketplace_ref", "marketplace_feedback", "payment_ref"}
TIME_FIELDS = {"posted_at", "submitted_at", "decided_at", "settled_at"}
CORRECTABLE = {"post_url", "submitted_url", "state"} | INT_FIELDS | TEXT_FIELDS | TIME_FIELDS
DUE_SOON_S = 600                                   # "due soon" = ten minutes or less left
FUTURE_SLACK = timedelta(minutes=5)                # clock differences between this computer and the owner's phone
MAX_MINUTES = 5000.0
CURRENCY = re.compile(r"^[A-Za-z]{3}$")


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


def _not_future(dt: datetime | None, what: str) -> datetime | None:
    if dt and dt > _utcnow() + FUTURE_SLACK:
        raise PublicationError("bad_time", f"The {what} is in the future. Enter the time it actually happened.")
    return dt


def _https(url: str | None, what: str) -> str | None:
    if url in (None, ""):
        return None
    u = url.strip()
    p = urlsplit(u)
    if p.scheme != "https" or not p.hostname or p.username or p.password or len(u) > 500:
        raise PublicationError("bad_link", f"The {what} must be a full https link.")
    return u


def _pinned_fields(session, pkg: M.PostingPackage) -> dict:
    """The requirements this package was made under (never the campaign's newer ones)."""
    rv = session.get(M.RequirementVersion, pkg.requirement_version_id) if pkg.requirement_version_id else None
    return R.fields_of(rv)


def _confirmed(f: dict, key: str):
    v = f.get(key)
    return v["value"] if v and v.get("state") == "owner_confirmed" and v.get("value") is not None else None


# ---------------------------------------------------------------------------------------------------------------------------- lifecycle
def mark_posted(session, pub_id: str, post_url: str, posted_at=None, note: str = "", final_caption: str | None = None) -> M.Publication:
    pub = _get(session, pub_id)
    _need(pub, "ready")
    url = check_post_url(pub.platform, post_url)
    when = _not_future(parse_time(posted_at), "posting time")
    pkg = session.get(M.PostingPackage, pub.package_id)
    caption = (final_caption if final_caption is not None else pkg.caption).strip()
    if not caption or len(caption) > 2200:
        raise PublicationError("bad_caption", "The caption you posted must be between 1 and 2,200 characters.")
    rv = P.reverify(session, pub.package_id)
    if not rv["ok"]:
        raise PublicationError("file_changed", rv["message"])
    r = P.readiness(session, pub.package_id)
    if not r["ready"]:
        raise PublicationError("not_ready", "This package is not ready: " + "; ".join(r["blockers"]), blockers=r["blockers"])
    if r["to_confirm"]:
        raise PublicationError("manual_checks_pending", "Confirm your own checks before marking this as posted.", to_confirm=r["to_confirm"])
    f = _pinned_fields(session, pkg)
    window = _confirmed(f, "submission_window_minutes")
    pub.post_url, pub.posted_at, pub.state, pub.final_caption, pub.notes = url, when, "posted", caption, (note or "").strip() or None
    pub.window_minutes = float(window) if window else None
    pub.window_source = (f["submission_window_minutes"].get("source") or "")[:300] if window else None
    pub.window_requirement_version_id = pkg.requirement_version_id if window else None
    pub.deadline_at = when + timedelta(minutes=float(window)) if window else None
    _event(session, pub, "posted", {"post_url": url, "posted_at": iso_z(when), "deadline_at": iso_z(pub.deadline_at), "window_minutes": pub.window_minutes, "window_source": pub.window_source,
                                     "requirement_version": pkg.requirement_version_id, "caption_edited": caption != pkg.caption.strip()}, note)
    session.flush()
    return pub


def mark_submitted(session, pub_id: str, submitted_at=None, note: str = "", reference: str | None = None, submitted_url: str | None = None, evidence: str | None = None) -> M.Publication:
    pub = _get(session, pub_id)
    resub = pub.state == "rejected"
    if resub and pub.resubmission == "no":
        raise PublicationError("wrong_state", "The campaign said this cannot be resubmitted.")
    _need(pub, "posted", "rejected")
    when = _not_future(parse_time(submitted_at), "submission time")
    if pub.posted_at and when < pub.posted_at:
        raise PublicationError("bad_time", "The submission time is before the time the clip was posted.")
    link = _https(submitted_url, "submitted link")
    if reference is not None and reference.strip():
        pub.submission_ref = reference.strip()[:200]
    if link:
        pub.submitted_url = link
    elif not pub.submitted_url:
        pub.submitted_url = pub.post_url
    if evidence is not None and evidence.strip():
        pub.evidence_notes = evidence.strip()[:2000]
    if pub.submitted_at is None:
        pub.submitted_at = when                              # the first submission is what the deadline is judged on; a resubmission is in the history
    pub.state = "submitted"
    late = bool(pub.deadline_at and when > pub.deadline_at)
    _event(session, pub, "submitted", {"submitted_at": iso_z(when), "after_deadline": late, "resubmission": resub, "reference": pub.submission_ref, "submitted_url": pub.submitted_url}, note)
    session.flush()
    return pub


def decide(session, pub_id: str, outcome: str, reason: str = "", note: str = "", decided_at=None, eligible_views=None, approved_cents=None, marketplace_ref: str | None = None,
           feedback: str | None = None, resubmission: str | None = None) -> M.Publication:
    pub = _get(session, pub_id)
    _need(pub, "submitted")
    if outcome not in {"accepted", "rejected"}:
        raise PublicationError("bad_outcome", "The campaign's decision is either accepted or rejected.")
    when = _not_future(parse_time(decided_at), "decision time")
    if pub.submitted_at and when < pub.submitted_at:
        raise PublicationError("bad_time", "The decision time is before the time you submitted it.")
    if outcome == "rejected":
        if not (reason or "").strip():
            raise PublicationError("reason_required", "Write the reason the campaign gave for rejecting it.")
        if (resubmission or "unknown") not in {"yes", "no", "unknown"}:
            raise PublicationError("bad_value", "Resubmission is yes, no or unknown.")
        pub.rejection_reason, pub.marketplace_feedback, pub.resubmission = reason.strip()[:1000], ((feedback or "").strip()[:2000] or None), (resubmission or "unknown")
        data = {"reason": pub.rejection_reason, "feedback": pub.marketplace_feedback, "resubmission": pub.resubmission}
    else:
        ev, ap = _int("eligible_views", eligible_views), _int("approved_cents", approved_cents)
        if ev is not None and pub.public_views is not None and ev > pub.public_views:
            raise PublicationError("bad_number", "Eligible views cannot be more than public views.")
        data = {"eligible_views": ev, "approved_cents": ap, "marketplace_ref": (marketplace_ref or "").strip()[:200] or None, "cleared_rejection": pub.rejection_reason}
        if ev is not None:
            pub.eligible_views = ev
        if ap is not None:
            pub.approved_cents = ap
        if data["marketplace_ref"]:
            pub.marketplace_ref = data["marketplace_ref"]
        pub.rejection_reason = pub.marketplace_feedback = pub.resubmission = None             # a later acceptance supersedes an earlier rejection; the rejection stays in the history
    pub.state, pub.decided_at = outcome, when
    _event(session, pub, outcome, data, note)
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
    if pub.state in {"ready", "withdrawn"}:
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


def mark_paid(session, pub_id: str, settled_cents: int, settled_at=None, note: str = "", currency: str = "USD", payment_ref: str | None = None,
              gross_cents: int | None = None, fee_cents: int | None = None) -> M.Publication:
    pub = _get(session, pub_id)
    _need(pub, "accepted")
    cents = _int("settled_cents", settled_cents, allow_none=False)
    cur = (currency or "USD").strip()
    if not CURRENCY.match(cur):
        raise PublicationError("bad_value", "The currency is a three-letter code such as USD.")
    gross, fee = _int("gross_cents", gross_cents), _int("fee_cents", fee_cents)
    if gross is not None and gross < cents:
        raise PublicationError("bad_number", "The gross amount cannot be less than what you received.")
    when = _not_future(parse_time(settled_at), "payment date")
    if pub.posted_at and when < pub.posted_at:
        raise PublicationError("bad_time", "The payment date is before the clip was posted.")
    pub.settled_cents, pub.currency, pub.payment_ref, pub.gross_cents, pub.fee_cents = cents, cur.upper(), ((payment_ref or "").strip()[:200] or None), gross, fee
    pub.settled_at, pub.state = when, "paid"
    _event(session, pub, "paid", {"settled_cents": cents, "currency": pub.currency, "settled_at": iso_z(when), "payment_ref": pub.payment_ref, "gross_cents": gross, "fee_cents": fee}, note)
    session.flush()
    return pub


def withdraw(session, pub_id: str, reason: str) -> M.Publication:
    """The owner will not use this package (wrong clip, taken down, campaign ended). Accepted and paid records are history and cannot be withdrawn."""
    pub = _get(session, pub_id)
    _need(pub, "ready", "posted", "submitted", "rejected")
    if not (reason or "").strip():
        raise PublicationError("reason_required", "Say why you are withdrawing it. It stays in the history.")
    prev = pub.state
    pub.state = "withdrawn"
    session.get(M.PostingPackage, pub.package_id).status = "withdrawn"
    _event(session, pub, "withdrawn", {"from": prev}, reason.strip()[:300])
    session.flush()
    return pub


def set_minutes(session, pub_id: str, minutes) -> M.Publication:
    """One editable total of hands-on time for this publication (reviewing, revising, preparing, posting, submitting). NULL until entered."""
    pub = _get(session, pub_id)
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or minutes < 0 or minutes > MAX_MINUTES:
        raise PublicationError("bad_number", f"Minutes must be a number from 0 to {int(MAX_MINUTES):,}.")
    old = pub.hands_on_minutes
    pub.hands_on_minutes = float(minutes)
    _event(session, pub, "minutes", {"old": old, "new": float(minutes)})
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
    elif field == "submitted_url":
        value = _https(value, "submitted link")
    elif field in TIME_FIELDS:
        value = _not_future(parse_time(value, default_now=False), field.replace("_at", "") + " time")
        if field == "posted_at" and value and pub.submitted_at and value > pub.submitted_at:
            raise PublicationError("bad_time", "The posting time cannot be after the submission time.")
        if field == "submitted_at" and value and pub.posted_at and value < pub.posted_at:
            raise PublicationError("bad_time", "The submission time cannot be before the posting time.")
    elif field in INT_FIELDS:
        value = _int(field, value)
    elif field in TEXT_FIELDS:
        value = (str(value).strip() if value is not None else "") or None
    elif field == "state" and value not in STATES:
        raise PublicationError("bad_state", "Unknown state.")
    setattr(pub, field, value)
    if field == "posted_at" and value:
        pub.deadline_at = value + timedelta(minutes=pub.window_minutes) if pub.window_minutes else None       # the window recorded at posting, not today's requirements
    _event(session, pub, "correction", {"field": field, "old": old.isoformat() if isinstance(old, datetime) else old, "new": value.isoformat() if isinstance(value, datetime) else value}, reason.strip())
    session.flush()
    return pub


# ---------------------------------------------------------------------------------------------------------------------------- countdown
def _ceil_minutes(secs: int) -> int:
    return max(1, math.ceil(secs / 60))


def _plural(n: int) -> str:
    return f"{n} minute{'s' if n != 1 else ''}"


def countdown(pub: M.Publication, now: datetime | None = None) -> dict:
    """Computed from the stored posting time every time it is asked, never from a browser timer. Only a confirmed submission window gives a deadline; otherwise the owner is told to confirm it."""
    now = now.astimezone(timezone.utc).replace(tzinfo=None) if now and now.tzinfo else (now or _utcnow())
    base = {"deadline_at": iso_z(pub.deadline_at), "window_minutes": pub.window_minutes, "window_source": pub.window_source, "timing": None, "seconds_remaining": None, "message": ""}
    if pub.state in {"ready", "withdrawn"}:
        return {**base, "state": "not_started", "deadline_at": None}
    if not pub.deadline_at:
        return {**base, "state": "confirmation_needed", "timing": "unknown" if pub.state != "posted" else None,
                "message": "No submission window is confirmed for this campaign. Check the brief and confirm it in the campaign's requirements before relying on a deadline."}
    if pub.state != "posted":
        late = bool(pub.submitted_at and pub.submitted_at > pub.deadline_at)
        return {**base, "state": "late" if late else "met", "timing": "late" if late else "on_time", "message": "Submitted after the deadline." if late else "Submitted within the window."}
    secs = int((pub.deadline_at - now).total_seconds())
    if secs < 0:
        return {**base, "state": "overdue", "seconds_remaining": secs, "message": f"Submission overdue by {_plural(_ceil_minutes(-secs))}."}
    msg = f"Submission due in {secs} seconds." if secs < 60 else f"Submission due in {_plural(_ceil_minutes(secs))}."
    return {**base, "state": "due_soon" if secs <= DUE_SOON_S else "running", "seconds_remaining": secs, "message": msg}


# ---------------------------------------------------------------------------------------------------------------------------- estimate
def _usd_to_cents(x) -> int:
    return int((Decimal(str(x)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def estimate(session, pub_id: str) -> dict:
    """What the confirmed rules (the version this post was made under) would pay for the ELIGIBLE views entered. Public views are never used. Anything not confirmed is listed, and an
    estimate that rests on an assumption says so (precise = False). It is never approved or received money."""
    pub = _get(session, pub_id)
    pkg = session.get(M.PostingPackage, pub.package_id)
    f = _pinned_fields(session, pkg)
    unknown, assumptions = [], []
    rv = session.get(M.RequirementVersion, pkg.requirement_version_id) if pkg.requirement_version_id else None
    if rv:
        assumptions.append(f"Uses requirements version {rv.number}, the one this post was made under.")
    ev = pub.eligible_views
    if ev is None:
        unknown.append("Eligible views are not entered. Public views are not used: they can include views the campaign does not count.")
    rates = _confirmed(f, "platform_rates")
    plat = rates.get(pub.platform) if isinstance(rates, dict) else None
    rate = min_payout = max_payout = None
    up_to = False
    if isinstance(plat, dict) and plat.get("rate_per_1k_usd") is not None:
        rate, up_to = plat["rate_per_1k_usd"], bool(plat.get("up_to"))
        min_payout, max_payout = plat.get("min_payout_usd"), plat.get("max_payout_usd")
        assumptions.append(f"Uses the {pub.platform} platform-specific rate (${rate:g} per 1,000 views).")
    else:
        rate = _confirmed(f, "pay_rate_per_1k_usd")
        if rate is not None:
            assumptions.append(f"Uses the campaign-wide rate (${rate:g} per 1,000 views); no {pub.platform} platform-specific rate is confirmed.")
    if rate is None:
        unknown.append("The pay rate per 1,000 views is not confirmed for this campaign.")
    min_payout = min_payout if min_payout is not None else _confirmed(f, "min_payout_usd")
    max_payout = max_payout if max_payout is not None else _confirmed(f, "max_payout_usd")
    min_views = _confirmed(f, "min_views")
    out = {"cents": None, "precise": False, "assumptions": assumptions, "unknown": unknown, "currency": "USD", "basis": "eligible views x confirmed rate, within the confirmed thresholds and cap"}
    if unknown:
        return out
    precise = True
    if min_views is None:
        assumptions.append("No minimum qualifying views is confirmed, so none is applied."); precise = False
    elif ev < min_views:
        assumptions.append(f"Below the minimum qualifying views ({int(min_views):,}): no payout is expected.")
        return {**out, "cents": 0, "precise": True}
    gross = Decimal(ev) / 1000 * Decimal(str(rate))
    if min_payout is None:
        assumptions.append("No minimum payout is confirmed, so none is applied."); precise = False
    elif gross < Decimal(str(min_payout)):
        assumptions.append(f"Below the minimum payout (${float(min_payout):.2f}): treated as unpaid until it reaches that amount.")
        return {**out, "cents": 0, "precise": precise}
    if max_payout is None:
        assumptions.append("No maximum payout is confirmed, so no cap is applied."); precise = False
    elif gross > Decimal(str(max_payout)):
        gross = Decimal(str(max_payout)); assumptions.append(f"Capped at the maximum payout (${float(max_payout):.2f}).")
    if up_to:
        assumptions.append(f"The page advertises {pub.platform} as 'up to' ${rate:g} per 1,000 views, so this is an upper bound; the real rate may be lower."); precise = False
    pbc = (f.get("pay_by_country") or {}).get("value") if (f.get("pay_by_country") or {}).get("state") not in (None, "unknown") else None     # a caution applies even before the owner confirms it
    if pbc:
        assumptions.append(f"The campaign pays by viewer country ({pbc}). This assumes every eligible view comes from a paid country; views from other countries may not be paid."); precise = False
    assumptions.append("Before any marketplace fee: the amount you actually receive can be lower.")
    return {**out, "cents": _usd_to_cents(gross), "precise": precise}


def apply_estimate(session, pub_id: str) -> M.Publication:
    pub = _get(session, pub_id)
    if pub.state in {"ready", "withdrawn"}:
        raise PublicationError("wrong_state", "Record estimates after the clip has been posted.")
    e = estimate(session, pub_id)
    if e["cents"] is None:
        raise PublicationError("no_estimate", "No estimate yet: " + " ".join(e["unknown"]), unknown=e["unknown"])
    pub.estimated_cents = e["cents"]
    _event(session, pub, "estimate", {"cents": e["cents"], "precise": e["precise"], "assumptions": e["assumptions"]})
    session.flush()
    return pub


# ---------------------------------------------------------------------------------------------------------------------------- views and money
def submission_status(pub: M.Publication, c: dict | None = None) -> str:
    c = c or countdown(pub)
    if pub.state in {"ready", "withdrawn"}:
        return ""
    if pub.state == "posted":
        return {"confirmation_needed": "window_unknown", "overdue": "overdue"}.get(c["state"], "awaiting")
    return c["timing"] or "unknown"


def needs_attention(pub: M.Publication, cd: dict, pkg: M.PostingPackage) -> str | None:
    """One reason this needs the owner now, or None."""
    if pub.state == "posted" and cd["state"] == "overdue":
        return "Submission overdue"
    if pub.state == "posted" and cd["state"] == "due_soon":
        return "Submission due soon"
    if pub.state == "posted" and cd["state"] == "confirmation_needed":
        return "Submission window unknown: confirm it in the campaign"
    if pub.state == "ready" and pkg.needs_revalidation:
        return "Campaign requirements changed: revalidate before posting"
    if pub.state == "accepted":
        return "Accepted: record the money when it arrives"
    if pub.state == "rejected" and pub.resubmission != "no":
        return "Rejected: decide whether to resubmit"
    return None


def publication_dict(session, pub: M.Publication) -> dict:
    pkg = session.get(M.PostingPackage, pub.package_id)
    v = session.get(M.ClipVersion, pub.version_id)
    clip = session.get(M.Clip, pub.clip_id)
    camp = session.get(M.Campaign, pub.campaign_id)
    ap = approval_state(session, pub.version_id)
    cd = countdown(pub)
    return {"id": pub.id, "package_id": pub.package_id, "clip_id": pub.clip_id, "clip_code": clip.code, "version_id": pub.version_id, "version_number": v.number, "headline": v.headline,
            "campaign": {"id": camp.id, "name": camp.name, "url": camp.url}, "platform": pub.platform, "handle": pub.handle, "state": pub.state, "post_url": pub.post_url,
            "posted_at": iso_z(pub.posted_at), "submitted_at": iso_z(pub.submitted_at), "decided_at": iso_z(pub.decided_at), "rejection_reason": pub.rejection_reason,
            "public_views": pub.public_views, "eligible_views": pub.eligible_views, "estimated_cents": pub.estimated_cents, "approved_cents": pub.approved_cents,
            "settled_cents": pub.settled_cents, "settled_at": iso_z(pub.settled_at), "currency": pub.currency, "countdown": cd, "submission_status": submission_status(pub, cd),
            "final_caption": pub.final_caption, "notes": pub.notes, "submission_ref": pub.submission_ref, "submitted_url": pub.submitted_url, "evidence_notes": pub.evidence_notes,
            "marketplace_ref": pub.marketplace_ref, "marketplace_feedback": pub.marketplace_feedback, "resubmission": pub.resubmission, "payment_ref": pub.payment_ref,
            "gross_cents": pub.gross_cents, "fee_cents": pub.fee_cents, "hands_on_minutes": pub.hands_on_minutes, "is_test": ap["is_test"], "package_status": pkg.status,
            "needs_attention": needs_attention(pub, cd, pkg), "created_at": iso_z(pub.created_at),
            "events": [{"kind": e.kind, "at": iso_z(e.at), "data": json.loads(e.data_json or "{}"), "note": e.note} for e in events(session, pub.id)]}


def _sum(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) if vals else None


def money(session, campaign_id: str | None = None) -> dict:
    allp = [p for p in session.execute(select(M.Publication)).scalars() if (not campaign_id or p.campaign_id == campaign_id) and not approval_state(session, p.version_id)["is_test"]]
    pubs = [p for p in allp if p.state != "withdrawn"]
    q = lambda model: [r for r in session.execute(select(model)).scalars() if not campaign_id or r.campaign_id == campaign_id]
    costs = _sum([c.cents for c in q(M.CostEntry)]) or 0
    other_min = _sum([w.minutes for w in q(M.WorkLog)])
    pub_min = _sum([p.hands_on_minutes for p in pubs])
    total_min = _sum([other_min, pub_min])
    usd = [p for p in pubs if (p.currency or "USD") == "USD"]
    totals = {"public_views": _sum([p.public_views for p in pubs]), "eligible_views": _sum([p.eligible_views for p in pubs]), "estimated_cents": _sum([p.estimated_cents for p in pubs]),
              "approved_cents": _sum([p.approved_cents for p in pubs]), "settled_cents": _sum([p.settled_cents for p in usd])}
    others: dict[str, dict] = {}
    for p in pubs:
        if p.settled_cents is not None and (p.currency or "USD") != "USD":
            o = others.setdefault(p.currency, {"currency": p.currency, "settled_cents": 0, "publications": 0}); o["settled_cents"] += p.settled_cents; o["publications"] += 1
    realized = totals["settled_cents"] or 0
    profit = realized - costs
    n = lambda *st: sum(1 for p in pubs if p.state in st)
    accepted, rejected = n("accepted", "paid"), n("rejected")
    per_hour = lambda cents: round(cents / (total_min / 60)) if total_min else None
    return {"totals": totals, "realized_revenue_cents": realized, "costs_cents": costs, "profit_cents": profit, "active_minutes": total_min,
            "recorded_minutes_publications": pub_min, "recorded_minutes_other": other_min, "recorded_minutes_total": total_min,
            "profit_per_active_hour_cents": per_hour(profit), "revenue_per_recorded_hour_cents": per_hour(realized),
            "revenue_per_hour_note": "Received revenue divided by the hands-on minutes you recorded. It is not necessarily profit per hour: only the costs you entered are subtracted from profit, and unrecorded time and costs are not counted.",
            "other_currencies": sorted(others.values(), key=lambda o: o["currency"]),
            "publication_count": len(pubs), "posted_count": n("posted", "submitted", "accepted", "rejected", "paid"), "submitted_count": n("submitted", "accepted", "rejected", "paid"),
            "accepted_count": accepted, "rejected_count": rejected, "paid_count": n("paid"), "acceptance_rate": (accepted / (accepted + rejected)) if (accepted + rejected) else None,
            "funnel_scope": "Counts cover the publications recorded in this app, without test approvals and withdrawn ones. Acceptance rate = accepted ÷ decided (accepted + rejected); submissions still waiting are not counted.",
            "outstanding_accepted_cents": _sum([p.approved_cents for p in pubs if p.state == "accepted"]), "outstanding_accepted_count": n("accepted"),
            "by_state": {s: sum(1 for p in allp if p.state == s) for s in STATES},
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


# ---------------------------------------------------------------------------------------------------------------------------- csv
def _safe(v) -> str:
    """Text a spreadsheet would run as a formula (= + - @ or a leading tab/return) is stored with a leading apostrophe."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in {"=", "+", "-", "@", "\t", "\r"} else s


def _amount(cents) -> str | None:
    return None if cents is None else f"{cents / 100:.2f}"


CSV_COLUMNS = ["publication_id", "campaign_id", "campaign", "clip_id", "clip", "version_id", "version", "file_sha256", "package_id", "platform", "handle", "state", "post_url", "posted_at",
               "final_caption", "submission_window_minutes", "submission_deadline", "submitted_at", "submission_status", "submitted_url", "submission_ref", "evidence_notes", "decided_at",
               "marketplace_ref", "rejection_reason", "marketplace_feedback", "resubmission", "public_views", "eligible_views", "estimated_cents", "estimated_amount", "approved_cents",
               "approved_amount", "settled_cents", "settled_amount", "currency", "gross_cents", "fee_cents", "payment_ref", "settled_at", "hands_on_minutes", "notes", "test_record"]


def export_csv(session) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for p in session.execute(select(M.Publication).order_by(M.Publication.created_at, M.Publication.id)).scalars():
        d = publication_dict(session, p)
        pkg = session.get(M.PostingPackage, p.package_id)
        row = {"publication_id": p.id, "campaign_id": p.campaign_id, "campaign": d["campaign"]["name"], "clip_id": p.clip_id, "clip": d["clip_code"], "version_id": p.version_id, "version": d["version_number"],
               "file_sha256": pkg.file_sha256, "package_id": p.package_id, "platform": p.platform, "handle": p.handle, "state": p.state, "post_url": p.post_url, "posted_at": d["posted_at"],
               "final_caption": p.final_caption, "submission_window_minutes": p.window_minutes, "submission_deadline": iso_z(p.deadline_at), "submitted_at": d["submitted_at"],
               "submission_status": d["submission_status"], "submitted_url": p.submitted_url, "submission_ref": p.submission_ref, "evidence_notes": p.evidence_notes, "decided_at": d["decided_at"],
               "marketplace_ref": p.marketplace_ref, "rejection_reason": p.rejection_reason, "marketplace_feedback": p.marketplace_feedback, "resubmission": p.resubmission,
               "public_views": p.public_views, "eligible_views": p.eligible_views, "estimated_cents": p.estimated_cents, "estimated_amount": _amount(p.estimated_cents),
               "approved_cents": p.approved_cents, "approved_amount": _amount(p.approved_cents), "settled_cents": p.settled_cents, "settled_amount": _amount(p.settled_cents), "currency": p.currency,
               "gross_cents": p.gross_cents, "fee_cents": p.fee_cents, "payment_ref": p.payment_ref, "settled_at": d["settled_at"], "hands_on_minutes": p.hands_on_minutes, "notes": p.notes,
               "test_record": d["is_test"]}
        w.writerow([_safe(row[c]) for c in CSV_COLUMNS])
    return out.getvalue()
