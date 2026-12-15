"""Campaign intake from a pasted marketplace link or a pasted brief.

Basis for the one permitted retrieval (checked 2026-12-14): contentrewards.com/robots.txt allows /c/campaigns/ for all agents (it disallows /api/ and some account pages, which this
module never touches) and the Creator terms of service do not mention crawling or restrict viewing a public campaign page. The retrieval is a single owner-triggered GET of the
public page the owner pasted, exactly like opening it in a browser: no login, no cookies, no private endpoints, no crawling, no media download, no retries. If it fails or the page has
no readable text, the owner pastes the brief instead. Everything retrieved or pasted is untrusted DATA: it is stored as text and never executed or followed as instructions."""
from __future__ import annotations
import html, ipaddress, re, socket, ssl
from html.parser import HTMLParser
from http.client import HTTPSConnection
from urllib.parse import urljoin, urlsplit
from sqlalchemy import select
from . import campaigns as CA, listing as LS, models as M, requirements as R
from .services import audit

ALLOWED = {"contentrewards.com": "Content Rewards", "www.contentrewards.com": "Content Rewards"}
PATH = re.compile(r"^/c/campaigns/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/?$", re.I)
MAX_BYTES, TIMEOUT, MAX_REDIRECTS, MAX_BRIEF = 1_000_000, 10, 3, 50_000
FALLBACK = " You can paste the brief text instead."


class IntakeError(Exception):
    def __init__(self, message: str, code: str = "intake"):
        super().__init__(message)
        self.message, self.code = message, code


def parse_url(url: str) -> tuple[str, str]:
    u = (url or "").strip()
    p = urlsplit(u)
    if p.scheme != "https" or p.username or p.password or (p.port not in (None, 443)):
        raise IntakeError("Only plain https links on a supported marketplace are accepted." + FALLBACK, "bad_url")
    host = (p.hostname or "").lower()
    if host not in ALLOWED:
        raise IntakeError(f"{host or 'That address'} is not a supported marketplace. Supported: contentrewards.com." + FALLBACK, "bad_url")
    m = PATH.match(p.path)
    if not m:
        raise IntakeError("That is not a campaign page. The link should look like contentrewards.com/c/campaigns/<id>." + FALLBACK, "bad_url")
    return ALLOWED[host], m.group(1).lower()


def canonical(marketplace_id: str) -> str:
    return f"https://contentrewards.com/c/campaigns/{marketplace_id}"


def _public_ip(host: str) -> None:
    for fam, *_x, sa in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(sa[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise IntakeError("That address resolves to a private network, so it was not contacted.", "private_address")


def default_fetcher(url: str, timeout: int, max_bytes: int):
    """One GET, no redirects followed, no cookies, size-limited. The caller validates every redirect target itself."""
    p = urlsplit(url)
    _public_ip(p.hostname)
    conn = HTTPSConnection(p.hostname, 443, timeout=timeout, context=ssl.create_default_context())
    try:
        conn.request("GET", p.path + (("?" + p.query) if p.query else ""), headers={"User-Agent": "clip-operations-local/1.0 (owner-triggered, single request)", "Accept": "text/html"})
        r = conn.getresponse()
        body = r.read(max_bytes + 1)
        return r.status, {k.lower(): v for k, v in r.getheaders()}, body
    finally:
        conn.close()


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.title, self._in_title = [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "template", "svg", "head"} and tag != "head":
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "tr"}:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "template", "svg"} and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.out.append(data)


def html_to_text(raw: str) -> tuple[str, str]:
    p = _Text()
    p.feed(raw)
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(p.out))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return re.sub(r"\s+", " ", html.unescape(p.title)).strip(), text


def fetch_public(url: str, fetcher=default_fetcher) -> tuple[str, str]:
    current = url
    for _hop in range(MAX_REDIRECTS + 1):
        parse_url(current)
        try:
            status, headers, body = fetcher(current, TIMEOUT, MAX_BYTES)
        except IntakeError:
            raise
        except (OSError, TimeoutError, ssl.SSLError) as e:
            raise IntakeError(f"The page could not be reached ({type(e).__name__})." + FALLBACK, "unreachable")
        if status in (301, 302, 303, 307, 308):
            target = urljoin(current, headers.get("location", ""))
            try:
                parse_url(target)
            except IntakeError:
                raise IntakeError("The page redirected somewhere that is not an allowed campaign page, so it was not followed." + FALLBACK, "bad_redirect")
            if target == current:
                raise IntakeError("The page redirected to itself." + FALLBACK, "bad_redirect")
            current = target
            continue
        if status != 200:
            raise IntakeError(f"The marketplace answered with status {status}." + FALLBACK, "http_status")
        if "text/html" not in headers.get("content-type", ""):
            raise IntakeError("The page is not an HTML page." + FALLBACK, "bad_content")
        if len(body) > MAX_BYTES:
            raise IntakeError("The page is larger than the size limit." + FALLBACK, "too_large")
        title, text = html_to_text(body.decode("utf-8", errors="replace"))
        if len(text) < 40:
            raise IntakeError("The page has no readable text for the app (it may need JavaScript or a login)." + FALLBACK, "empty")
        return title, text[:MAX_BRIEF]
    raise IntakeError("The page redirected too many times." + FALLBACK, "bad_redirect")


# ---------------------------------------------------------------------------------------------------------------------------- extraction
_USD = r"\$\s?(\d[\d,]*(?:\.\d+)?)"


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def extract_fields(text: str, state: str, source: str) -> dict:
    """Conservative rules only: a value is returned only when the text states it plainly. Nothing is inferred."""
    t = re.sub(r"\s+", " ", text)
    out: dict = {}

    def put(field, value):
        out[field] = {"value": value, "state": state, "source": source}
    m = re.search(_USD + r"\s*(?:per|/)\s*1,?000(?:\s+(?:valid\s+)?views)?", t, re.I)
    if m: put("pay_rate_per_1k_usd", _num(m.group(1)))
    m = re.search(r"(?:max(?:imum)?\s+payout|payout\s+cap)[^$\d]{0,40}" + _USD, t, re.I)       # never "up to $X": that is a rate ceiling, not a payout cap
    if m: put("max_payout_usd", _num(m.group(1)))
    m = re.search(r"min(?:imum)?(?:\s+qualifying|\s+valid)?\s+views[^\d]{0,15}(\d[\d,]*)|min(?:imum)?\s+(?:of\s+)?(\d[\d,]*)\s+(?:qualifying\s+|valid\s+)?views", t, re.I)
    if m: put("min_views", int(_num(m.group(1) or m.group(2))))
    m = re.search(r"min(?:imum)?(?:\s+qualifying)?\s+payout[^$\d]{0,20}" + _USD, t, re.I)
    if m: put("min_payout_usd", _num(m.group(1)))
    m = re.search(r"min(?:imum)?\s+engagement(?:\s+rate)?[^\d]{0,15}(\d+(?:\.\d+)?)\s*%", t, re.I)
    if m: put("min_engagement_pct", _num(m.group(1)))
    m = re.search(r"(?:total\s+)?budget[^$\d]{0,20}" + _USD + r"(?:\s*/\s*" + _USD + r")?", t, re.I)
    if m: put("budget_total_usd", _num(m.group(2) or m.group(1)))      # "$ 75,226 / $100,000" is spent / total
    tags = list(dict.fromkeys(re.findall(r"#[A-Za-z][A-Za-z0-9_]{1,40}", t)))
    if tags and re.search(r"(?:caption|hashtag)", t, re.I): put("required_hashtags", tags)
    m = re.search(r"within\s+(\d{1,4})\s*(minutes?|mins?|hours?|hrs?)\s+(?:of|after)\s+(?:posting|publishing|you post)", t, re.I)
    if m:
        n = int(m.group(1)); put("submission_window_minutes", n * 60 if m.group(2).lower().startswith("h") else n)
    plats = [p for p in ("TikTok", "Instagram", "YouTube") if re.search(p, t, re.I)]
    if plats: put("platforms", plats)
    return out


# ---------------------------------------------------------------------------------------------------------------------------- operations
def _find_existing(session, marketplace_id: str):
    for c in session.execute(select(M.Campaign).where(M.Campaign.url.is_not(None))).scalars():
        try:
            if parse_url(c.url)[1] == marketplace_id:
                return c
        except IntakeError:
            continue
    return None


def import_url(session, url: str, fetcher=default_fetcher) -> dict:
    marketplace, mid = parse_url(url)
    existing = _find_existing(session, mid)
    if existing:
        return {"campaign_id": existing.id, "existing": True, "conflicts": []}
    title, text = fetch_public(canonical(mid), fetcher)
    name = re.sub(r"\s*[|\-–]\s*Content Rewards\s*$", "", title).strip() or f"Campaign {mid[:8]}"
    c = M.Campaign(id="cmp_" + mid[:10].replace("-", ""), key=f"contentrewards-{mid[:8]}", name=name[:120], marketplace=marketplace, platforms_json="[]", url=canonical(mid), notes="Imported from the public campaign page; values are unconfirmed until you confirm them.")
    session.add(c)
    session.flush()
    src = f"public campaign page, read by the app on {_today()}"
    obs = LS.record(session, c.id, url=canonical(mid), ok=True, title=title, text=text)
    fields = {**extract_fields(text, "public_listing", src), **LS.listing_fields(obs["listing"], "public_listing", src)}
    rv, conflicts = R.add_version(session, c.id, fields, actor="import", brief_text=text, reason="first import of the public page")
    audit(session, "campaign.imported", "campaign", c.id, {"marketplace": marketplace, "external_id": mid})
    return {"campaign_id": c.id, "existing": False, "conflicts": conflicts, "fields": len(fields), "observation_id": obs["id"]}


def refresh(session, campaign_id: str, fetcher=default_fetcher) -> dict:
    """One owner-triggered read of the campaign's public page. The attempt is recorded either way. Confirmed values are never overwritten (they are reported as conflicts) and the owner's
    pasted brief is kept: the page text is stored in the observation, not over the brief."""
    c = session.get(M.Campaign, campaign_id)
    if not c or not c.url:
        raise IntakeError("This campaign has no recorded marketplace link to refresh from. Paste the updated brief instead.", "no_url")
    _m, mid = parse_url(c.url)
    try:
        title, text = fetch_public(canonical(mid), fetcher)
    except IntakeError as e:
        o = LS.record(session, c.id, url=canonical(mid), ok=False, error_code=e.code, error=e.message)
        audit(session, "campaign.refresh_failed", "campaign", c.id, {"code": e.code})
        return {"ok": False, "campaign_id": c.id, "error_code": e.code, "message": e.message, "observation_id": o["id"], "changes": [], "requirement_changes": [], "conflicts": [], "health": []}
    src = f"public campaign page, re-read by the app on {_today()}"
    obs = LS.record(session, c.id, url=canonical(mid), ok=True, title=title, text=text)
    fields = {**extract_fields(text, "public_listing", src), **LS.listing_fields(obs["listing"], "public_listing", src)}
    prev = R.current(session, c.id)
    before, was = (prev.number if prev else 0), (R.fields_of(prev) if prev else {})
    rv, conflicts = R.add_version(session, c.id, fields, actor="refresh", brief_text=None, reason="owner-triggered refresh of the public page")
    now_f = R.fields_of(rv)
    changed = [{"field": k, "old": (was.get(k) or {}).get("value"), "new": v["value"], "state": v["state"]} for k, v in now_f.items() if k in fields and (was.get(k) or {}).get("value") != v["value"]]
    audit(session, "campaign.refreshed", "campaign", c.id, {"version": rv.number, "conflicts": conflicts, "changes": [x["field"] for x in obs["changes"]]})
    return {"ok": True, "campaign_id": c.id, "version": rv.number, "new_version": rv.number != before, "conflicts": conflicts, "changes": obs["changes"], "requirement_changes": changed, "observation_id": obs["id"], "health": LS.health(obs["listing"])}


def paste_brief(session, campaign_id: str, text: str) -> dict:
    t = (text or "").strip()
    if not t:
        raise IntakeError("Paste the brief text first.", "empty")
    if len(t) > MAX_BRIEF:
        raise IntakeError(f"That is longer than {MAX_BRIEF:,} characters. Paste the rules section only.", "too_long")
    if not session.get(M.Campaign, campaign_id):
        raise IntakeError("No such campaign.", "not_found")
    from . import sourcing
    fields = sourcing.extract_rules(t, "extracted", f"brief pasted by the owner on {_today()}; read by rules, not yet confirmed")
    rv, conflicts = R.add_version(session, campaign_id, fields, actor="import", brief_text=t, reason="owner pasted the brief")
    audit(session, "campaign.brief_pasted", "campaign", campaign_id, {"version": rv.number, "fields": len(fields)})
    return {"campaign_id": campaign_id, "version": rv.number, "conflicts": conflicts, "fields": sorted(fields)}


def create_manual(session, name: str, marketplace: str | None, url: str | None, brief: str | None) -> dict:
    nm = re.sub(r"\s+", " ", name or "").strip()
    if not nm or len(nm) > 120:
        raise IntakeError("Give the campaign a name (up to 120 characters).", "bad_name")
    link = CA.validate_link(url) if url else None
    base = re.sub(r"[^a-z0-9]+", "-", nm.lower()).strip("-")[:40] or "campaign"
    key, n = base, 1
    while session.execute(select(M.Campaign).where(M.Campaign.key == key)).first():
        n += 1
        key = f"{base}-{n}"
    c = M.Campaign(id="cmp_" + key.replace("-", "")[:20] + (str(n) if n > 1 else ""), key=key, name=nm, marketplace=(marketplace or "").strip()[:60] or None, platforms_json="[]", url=link, notes="Added by hand.")
    session.add(c)
    session.flush()
    if brief and brief.strip():
        paste_brief(session, c.id, brief)
    audit(session, "campaign.created", "campaign", c.id, {"manual": True})
    return {"campaign_id": c.id}


def _today() -> str:
    from datetime import date
    return date.today().isoformat()
