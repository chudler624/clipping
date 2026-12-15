"""Reads the structure of one public Content Rewards campaign page (text only), and keeps a dated history of what the page said.

Everything here is a fixed rule over untrusted text: it returns a value only when the page states it plainly, never infers, never follows or executes anything the page says. Written from a
live capture of a public listing taken once, on request, on 2026-12-15 (tests/fixtures/contentrewards_serhant_live_2026-12-15.txt). The page's layout can change: when a block is not
recognised the field is simply absent (unknown) and the owner can paste the brief instead."""
from __future__ import annotations
import hashlib, json, re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select
from . import models as M

PLATFORMS = ("TikTok", "Instagram", "YouTube")
STALE_AFTER = timedelta(days=3)
CLOSED_WORDS = ("ended", "closed", "paused", "complete", "finished", "full", "expired", "cancel")


def _usd(s: str) -> float:
    return float(s.replace(",", ""))


def _cents(s: str) -> int:
    return int((Decimal(s.replace(",", "")) * 100).to_integral_value())


def parse_listing(title: str, text: str) -> dict:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    t = " ".join(lines)
    out: dict = {"page_title": (title or "").strip() or None, "organizer": None, "title": None, "status": None, "category": None, "launched": None, "budget": None, "platforms": {}, "pay_by_country": None, "reference_files": None}
    summary = next((ln for ln in lines if " pays creators " in ln), None)
    if summary:
        out["organizer"] = summary.split(" pays creators ")[0].strip()[:80] or None
    if out["organizer"]:
        for i, ln in enumerate(lines):
            if ln == out["organizer"] and i + 1 < len(lines):
                out["title"] = lines[i + 1][:160]
                break
    m = re.search(r"Status:\s*([^.\n]{2,40})\.", t)
    if m:
        out["status"] = m.group(1).strip()
    m = re.search(r"\$([\d,]+(?:\.\d{1,2})?)\s+of\s+\$([\d,]+(?:\.\d{1,2})?)\s+budget left", t, re.I)
    if m:
        left, total = _cents(m.group(1)), _cents(m.group(2))
        out["budget"] = {"total_cents": total, "left_cents": left, "spent_cents": total - left}
    else:
        m = re.search(r"Budget\s*\$([\d,]+(?:\.\d{1,2})?)\s*/\s*\$([\d,]+(?:\.\d{1,2})?)", t)
        if m:
            spent, total = _cents(m.group(1)), _cents(m.group(2))
            out["budget"] = {"total_cents": total, "left_cents": total - spent, "spent_cents": spent}
    for i, ln in enumerate(lines):
        m = re.match(r"^Launched (.{2,40})$", ln)
        if m:
            out["launched"] = m.group(1)
            if i + 1 < len(lines) and len(lines[i + 1]) < 60 and not re.search(r"\d+\s*CPM|Join", lines[i + 1]):
                out["category"] = lines[i + 1]
            break
    for i, ln in enumerate(lines):
        if ln in PLATFORMS and i + 1 < len(lines) and lines[i + 1].startswith("Per 1K views"):
            block = lines[i + 1:i + 5]
            rate = re.match(r"Per 1K views\s*(Up to\s*)?\$([\d,]+(?:\.\d+)?)", block[0], re.I)
            if not rate:
                continue
            row = {"rate_per_1k_usd": _usd(rate.group(2)), "up_to": bool(rate.group(1)), "min_payout_usd": None, "max_payout_usd": None}
            for b in block[1:]:
                mm = re.match(r"Min payout\s*\$([\d,]+(?:\.\d+)?)", b, re.I)
                if mm: row["min_payout_usd"] = _usd(mm.group(1))
                mm = re.match(r"Max payout\s*\$([\d,]+(?:\.\d+)?)", b, re.I)
                if mm: row["max_payout_usd"] = _usd(mm.group(1))
            out["platforms"][ln] = row
    if "Pay by viewer country" in lines:
        paid, unpaid = [], []
        for ln in lines[lines.index("Pay by viewer country") + 1:]:
            if ln == "Budget":
                break
            m = re.match(r"^(?:\+\d+)?(Tier \d+)(.+?)\$(\d+(?:\.\d+)?)/1K$", ln)
            if m:
                paid.append({"tier": m.group(1), "countries": [c.strip() for c in m.group(2).split(",") if c.strip()], "rate_per_1k_usd": float(m.group(3))})
            elif ln.endswith("Not paid"):
                unpaid.append(ln[: -len("Not paid")].strip())
        if paid or unpaid:
            out["pay_by_country"] = {"paid": paid, "not_paid": unpaid}
    m = re.search(r"Reference materials\s*(\d+)\s*files?", t, re.I)
    if m:
        out["reference_files"] = {"count": int(m.group(1)), "visible": not re.search(r"visible once you join|join to unlock", t, re.I)}
    return out


def _all_equal(vals: list):
    vals = [v for v in vals if v is not None]
    return vals[0] if vals and all(v == vals[0] for v in vals) else None


def listing_fields(x: dict, state: str, source: str) -> dict:
    """Requirement fields from a parsed listing, only for what the page stated. A campaign-wide value is set only when every platform agrees."""
    out: dict = {}

    def put(k, v):
        out[k] = {"value": v, "state": state, "source": source}
    if x["platforms"]:
        put("platforms", list(x["platforms"]))
        put("platform_rates", {p: dict(r) for p, r in x["platforms"].items()})
        for key, field in (("rate_per_1k_usd", "pay_rate_per_1k_usd"), ("min_payout_usd", "min_payout_usd"), ("max_payout_usd", "max_payout_usd")):
            v = _all_equal([r[key] for r in x["platforms"].values()])
            if v is not None:
                put(field, v)
    if x["budget"]:
        put("budget_total_usd", x["budget"]["total_cents"] / 100)
        put("budget_left_usd", x["budget"]["left_cents"] / 100)
    if x["pay_by_country"]:
        put("pay_by_country", country_text(x["pay_by_country"]))
    return out


def country_text(pbc: dict) -> str:
    parts = [f"{p['tier']} ({', '.join(p['countries'])}) ${p['rate_per_1k_usd']:g} per 1,000 views" for p in pbc["paid"]]
    if pbc["not_paid"]:
        parts.append(", ".join(n.lower() for n in pbc["not_paid"]) + ": not paid")
    return "; ".join(parts)


def health(x: dict) -> list[str]:
    msgs = []
    st = (x.get("status") or "").lower()
    if st and "accepting" not in st and any(w in st for w in CLOSED_WORDS):
        msgs.append(f"The page says “{x['status']}”: the campaign is not accepting clips.")
    b = x.get("budget")
    if b and b["total_cents"] > 0 and b["left_cents"] <= 0:
        msgs.append("The page shows the budget is used up: a clip submitted now may not be paid.")
    elif b and b["total_cents"] > 0 and b["left_cents"] < b["total_cents"] * 0.1:
        msgs.append(f"Less than 10% of the budget is left (${b['left_cents'] / 100:,.2f}): payment for new clips is at risk.")
    return msgs


def _flat(x: dict) -> dict:
    f = {k: x.get(k) for k in ("organizer", "title", "status", "category")}
    for k, v in (x.get("budget") or {}).items():
        f["budget." + k] = v
    for p, r in (x.get("platforms") or {}).items():
        for k, v in r.items():
            f[f"platforms.{p}.{k}"] = v
    f["pay_by_country"] = country_text(x["pay_by_country"]) if x.get("pay_by_country") else None
    f["reference_files.count"] = (x.get("reference_files") or {}).get("count")
    return f


def diff(old: dict | None, new: dict) -> list[dict]:
    if not old:
        return []
    a, b = _flat(old), _flat(new)
    return [{"field": k, "old": a.get(k), "new": b.get(k)} for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]


# ---------------------------------------------------------------------------------------------------------------------------- history
def _naive_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def record(session, campaign_id: str, *, url: str, ok: bool, title: str = "", text: str = "", error_code: str | None = None, error: str | None = None) -> dict:
    """Insert one observation (success or failure). Returns the parsed listing, the changes against the last successful read, and the row id."""
    listing, changes = {}, []
    if ok:
        listing = parse_listing(title, text)
        prev = last_good(session, campaign_id)
        changes = diff(json.loads(prev.listing_json) if prev else None, listing)
    row = M.CampaignObservation(campaign_id=campaign_id, observed_at=_naive_now(), ok=ok, error_code=error_code, error=(error or None), source_url=url,
                                text_sha256=hashlib.sha256(text.encode()).hexdigest() if ok else None, listing_json=json.dumps(listing, sort_keys=True), diff_json=json.dumps(changes), page_text=text[:50_000] if ok else None)
    session.add(row)
    session.flush()
    return {"id": row.id, "listing": listing, "changes": changes}


def last_good(session, campaign_id: str):
    return session.execute(select(M.CampaignObservation).where(M.CampaignObservation.campaign_id == campaign_id, M.CampaignObservation.ok.is_(True)).order_by(M.CampaignObservation.id.desc())).scalars().first()


def _iso(d: datetime | None) -> str | None:
    return d.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if d else None


def observations(session, campaign_id: str, limit: int = 20) -> list[dict]:
    rows = session.execute(select(M.CampaignObservation).where(M.CampaignObservation.campaign_id == campaign_id).order_by(M.CampaignObservation.id.desc()).limit(limit)).scalars().all()
    return [{"id": r.id, "observed_at": _iso(r.observed_at), "ok": bool(r.ok), "error_code": r.error_code, "error": r.error, "source_url": r.source_url, "changes": json.loads(r.diff_json or "[]"),
             "listing": json.loads(r.listing_json or "{}")} for r in rows]


def latest(session, campaign_id: str) -> dict | None:
    """What the page last said, when, whether that is stale, and what the owner should notice. None when the page was never read."""
    good = last_good(session, campaign_id)
    last = session.execute(select(M.CampaignObservation).where(M.CampaignObservation.campaign_id == campaign_id).order_by(M.CampaignObservation.id.desc())).scalars().first()
    if not last:
        return None
    out = {"last_attempt": {"at": _iso(last.observed_at), "ok": bool(last.ok), "error_code": last.error_code, "error": last.error}, "observed_at": None, "listing": None, "status": None, "health": [], "stale": True, "stale_note": "The page has not been read successfully yet."}
    if good:
        x = json.loads(good.listing_json)
        age = _naive_now() - good.observed_at
        out.update(observed_at=_iso(good.observed_at), listing=x, status=x.get("status"), health=health(x), stale=age > STALE_AFTER,
                   stale_note=(f"Last read {age.days} days ago: the budget and status may have changed." if age > STALE_AFTER else ""), changes=json.loads(good.diff_json or "[]"))
    return out
