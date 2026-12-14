"""Campaigns: the original marketplace link, backfill from repository metadata, and (later) intake, requirements and refresh."""
from __future__ import annotations
import json, re
from urllib.parse import urlsplit
from sqlalchemy import func, select
from . import models as M
from .settings import PROJECT_ROOT

_HOST = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$", re.I)
KNOWN_CAMPAIGN_METADATA = {"serhant-insidedeal": PROJECT_ROOT / "campaigns" / "serhant-insidedeal" / "manifest" / "campaign.json",
                           "higgsfield-20vc": PROJECT_ROOT / "campaigns" / "higgsfield-20vc" / "manifest" / "campaign.json"}


class LinkError(ValueError):
    pass


def validate_link(url: str) -> str:
    """A link the app will render as 'Open campaign' (new tab, noopener). Only plain http(s) links to a named host; no credentials, no scripts, no control characters."""
    u = (url or "").strip()
    if not u or len(u) > 500 or re.search(r"[\x00-\x20\x7f]", u):
        raise LinkError("That is not a valid link: it is empty, too long or contains spaces or control characters.")
    p = urlsplit(u)
    if p.scheme not in {"http", "https"}:
        raise LinkError("Only http and https links can be opened.")
    if p.username or p.password or "@" in (p.netloc or ""):
        raise LinkError("Links with a username or password are not accepted.")
    host = (p.hostname or "").lower()
    if not host or not _HOST.match(host):
        raise LinkError("The link needs a web address such as contentrewards.com.")
    return u


def set_link(session, campaign_id: str, url: str) -> M.Campaign:
    c = session.get(M.Campaign, campaign_id)
    if not c:
        raise LookupError("no such campaign")
    c.url = validate_link(url)
    session.add(M.AuditEvent(action="campaign.link_set", subject_type="campaign", subject_id=c.id, data_json=json.dumps({"url": c.url})))
    return c


def backfill_links(session) -> int:
    """Fill a missing link from the repository's own campaign metadata (verified by the earlier research); a campaign with no such record stays empty."""
    n = 0
    for c in session.execute(select(M.Campaign).where(M.Campaign.url.is_(None))).scalars():
        f = KNOWN_CAMPAIGN_METADATA.get(c.key)
        if f and f.exists():
            try:
                u = json.loads(f.read_text(encoding="utf-8")).get("url")
                if u:
                    c.url = validate_link(u)
                    n += 1
            except (OSError, ValueError, LinkError):
                continue
    return n


def campaign_dict(session, c: M.Campaign) -> dict:
    clips = session.execute(select(func.count()).select_from(M.Clip).where(M.Clip.campaign_id == c.id)).scalar()
    return {"id": c.id, "key": c.key, "name": c.name, "marketplace": c.marketplace, "platforms": json.loads(c.platforms_json or "[]"), "url": c.url, "clips": clips, "notes": c.notes or ""}
