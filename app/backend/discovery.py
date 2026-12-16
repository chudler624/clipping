"""Promising Campaigns: real, conservative discovery of paid clipping campaigns from marketplaces' PUBLIC listings, with explainable ranking.

Rules this module keeps (set by the owner's instructions, 2026-12-15):
- Only official/permitted public retrieval: one GET of a public listing page, no sign-in, no cookies, no private endpoints, no crawling, no bypassing anything, no joining or submitting. A marketplace whose
  terms forbid automated collection, whose list is only reachable through a disallowed endpoint, or that could not be identified is NOT retrieved: it is shown as manual / restricted / unsupported with the reason.
- Everything read from a page is untrusted DATA: parsed by fixed rules, stored as text, never followed or executed.
- Unknown stays unknown. Nothing is estimated: no earnings, no probabilities. The ranking explains itself component by component and says what it could not assess.
- 'confirmed open' needs the campaign's own page to say so; a card on a discovery page is only 'listed'.
- Marketplace research (below) is dated and stored with each marketplace's status so the Today page can show what was checked and why a marketplace is or is not retrieved."""
from __future__ import annotations
import html, json, re, time, urllib.parse
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from . import intake as IN, listing as LS, models as M
from .services import audit, new_id

PARSER_VERSION = "cr-discover-1"
RESEARCHED = "2026-12-15"
UA_NOTE = "clip-operations-local/1.0 (owner-triggered; at most one list page and a few detail pages per refresh)"
LIST_MIN_INTERVAL = timedelta(minutes=10)         # a manual refresh inside this window shows the cached result instead of asking again
AUTO_REFRESH_AFTER = timedelta(hours=6)            # the Today page refreshes in the background only when the data is older than this
VERIFY_TTL = timedelta(hours=6)
MAX_DETAIL_PER_REFRESH = 8
DETAIL_GAP_S = 1.5
STALE_AFTER = timedelta(days=2)

# ------------------------------------------------------------------------------------------------------------------------------- research (dated; every claim was read on RESEARCHED)
RESEARCH = {
    "content_rewards": {
        "name": "Content Rewards", "support": "automated", "site": "https://contentrewards.com", "paid_clipping": True,
        "method": "Permitted public listing retrieval: one GET of https://contentrewards.com/c/discover (server-rendered cards + JSON-LD list), then the campaign's own public page for the shortlist.",
        "api": "No public API documented; robots.txt disallows /api/, which this app never touches.",
        "public_feed": "https://contentrewards.com/c/discover (public, server-rendered); detail pages https://contentrewards.com/c/campaigns/<uuid>",
        "auth": "None for public pages. Joining and submitting need an account and are never done here.",
        "terms": "Creator Terms (updated 2026-11-17) contain no prohibition on viewing or reading public pages; robots.txt (read 2026-12-15) allows / except /api/ and listed account paths.",
        "playwright": "Not needed: the pages are server-rendered.", "link_stability": "Campaign links are UUID-based and permanent; a closed campaign keeps its page.",
        "limits": f"{MAX_DETAIL_PER_REFRESH} detail pages and one list page per refresh, {DETAIL_GAP_S} s apart, no retries, list not re-requested within {int(LIST_MIN_INTERVAL.total_seconds() // 60)} minutes."},
    "whop": {
        "name": "Whop", "support": "unsupported", "site": "https://whop.com", "paid_clipping": True,
        "method": "No retrieval. Whop's clipping marketplace is Content Rewards (its Creator Terms say payouts are withdrawn through Whop); those campaigns are read from Content Rewards, so nothing is listed twice.",
        "api": "Whop has an official API that needs an API key (not available here, so not used).", "public_feed": "None found: whop.com's home page exposes no campaign directory (read 2026-12-15).",
        "auth": "API key / sign-in required for anything beyond marketing pages.", "terms": "robots.txt (2026-12-15) allows / except /api/, /dashboard/ and account paths.",
        "playwright": "Not used: no public campaign page to render.", "link_stability": "n/a", "limits": "none (no retrieval)"},
    "vyro": {
        "name": "Vyro", "support": "restricted", "site": "https://vyro.com", "paid_clipping": True,
        "method": "Not retrieved automatically. Vyro's Terms (https://vyro.com/terms, section on prohibited conduct) and Creator Terms forbid \"data mining, scraping, AI/LLM-training or other unauthorized data collection\". "
                  "Its public page https://vyro.com/campaigns can be browsed by hand.",
        "api": "No public API found.", "public_feed": "https://vyro.com/campaigns (public, for people)", "auth": "Account needed to join.",
        "terms": "Automated collection prohibited (read 2026-12-15).", "playwright": "Not used: the terms forbid automated collection.", "link_stability": "Slug-based links; not verified.", "limits": "none (no retrieval)",
        "manual_url": "https://vyro.com/campaigns"},
    "clipster": {
        "name": "Clipster", "support": "manual", "site": "https://www.clipster.com", "paid_clipping": True,
        "method": "Not retrieved automatically. The Discover page (https://www.clipster.com/discover) arrives without any campaigns; its list is loaded from /api, which robots.txt disallows for automated clients, and no public feed or API was found.",
        "api": "None public (robots.txt disallows /api).", "public_feed": "None found.", "auth": "Account needed to join.", "terms": "robots.txt (2026-12-15): /api, /auth, /earnings disallowed. The site-terms page was not located, so no automated reading is attempted.",
        "playwright": "Not used: rendering the page would only fetch the disallowed /api list.", "link_stability": "Unknown.", "limits": "none (no retrieval)", "manual_url": "https://www.clipster.com/discover"},
    "clipping_culture": {
        "name": "Clipping Culture", "support": "unsupported", "site": "https://clippingculture.com", "paid_clipping": True,
        "method": "No separate feed. Clipping Culture is a managed clipping agency (clippingculture.com); its marketing pages describe past campaigns and are not an open-campaign list. Its open campaigns appear on Content Rewards under the brand name and are read there.",
        "api": "None found.", "public_feed": "None found.", "auth": "Inquiry-based for brands.", "terms": "robots.txt (2026-12-15) disallows only /studio/ and /inquire.",
        "playwright": "Not used.", "link_stability": "n/a", "limits": "none (no retrieval)"},
    "mainstage": {
        "name": "Mainstage", "support": "unsupported", "site": None, "paid_clipping": None,
        "method": "Not identified. A web search (2026-12-15) found only a third-party project page describing a performance-UGC platform called Mainstage; no official site was verified, and mainstage.com is an unrelated entertainment-technology company. Nothing was retrieved.",
        "api": "unknown", "public_feed": "unknown", "auth": "unknown", "terms": "unknown", "playwright": "Not used.", "link_stability": "unknown", "limits": "none (no retrieval)"},
    "stride": {
        "name": "Stride", "support": "unsupported", "site": None, "paid_clipping": None,
        "method": "Not identified. A web search (2026-12-15) found no clipping marketplace called Stride; stride.co is a parked domain and getstride.com is a DNA-testing company. Nothing was retrieved.",
        "api": "unknown", "public_feed": "unknown", "auth": "unknown", "terms": "unknown", "playwright": "Not used.", "link_stability": "unknown", "limits": "none (no retrieval)"},
}
ORDER = ["content_rewards", "whop", "vyro", "clipster", "clipping_culture", "mainstage", "stride"]
SUPPORT_LABEL = {"automated": "Automatic public retrieval", "manual": "Manual only", "restricted": "Not retrieved: terms forbid automated collection", "unsupported": "Not supported"}


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(d: datetime | None) -> str | None:
    return d.isoformat(timespec="seconds") + "Z" if d else None


# ------------------------------------------------------------------------------------------------------------------------------- Content Rewards adapter
CR_LIST_URL = "https://contentrewards.com/c/discover"
_ANCHOR = re.compile(r'<a\b[^>]*href="/c/campaigns/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"[^>]*>(.*?)</a>', re.S | re.I)
_BIDI = re.compile(r"[⁦-⁩‎‏]")


def _money(tok: str) -> int | None:
    """'$2.5K' -> 250000 cents; '$233' -> 23300; None when it is not a plain amount."""
    m = re.fullmatch(r"\$([\d,]+(?:\.\d+)?)\s*([KkMm]?)", _BIDI.sub("", tok).strip())
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    v *= {"": 1, "k": 1e3, "m": 1e6}[m.group(2).lower()]
    return int(round(v * 100))


def _age_days(tok: str) -> float | None:
    m = re.fullmatch(r"(\d+)\s*(h|d|w|mo|y)", tok.strip().lower())
    if not m:
        return None
    return int(m.group(1)) * {"h": 1 / 24, "d": 1, "w": 7, "mo": 30, "y": 365}[m.group(2)]


def parse_cr_discover(raw: str) -> list[dict]:
    """Cards from the public Discover page. A field is filled only when the card states it in the expected place; otherwise it is absent (unknown). Names also come from the page's own JSON-LD list."""
    names = {}
    for m in re.finditer(r'\\"name\\":\\"(.*?)\\",\\"url\\":\\"https://contentrewards.com/c/campaigns/([0-9a-f\-]{36})\\"', raw):
        names[m.group(2)] = html.unescape(re.sub(r"\\+u([0-9a-fA-F]{4})", lambda x: chr(int(x.group(1), 16)), m.group(1)))
    best: dict[str, list[str]] = {}
    for m in _ANCHOR.finditer(raw):
        toks = [x.strip() for x in re.sub(r"<[^>]+>", "\n", html.unescape(m.group(2))).split("\n") if x.strip()]
        if len(toks) > len(best.get(m.group(1).lower(), [])):
            best[m.group(1).lower()] = toks
    out = []
    for cid, toks in best.items():
        c = {"external_id": cid, "url": IN.canonical(cid), "name": None, "brand": None, "fields": {}, "card_tokens": toks[:14]}
        if "·" in toks and 0 < toks.index("·") < len(toks) - 2:
            i = toks.index("·")
            c["brand"], age, title = toks[i - 1], toks[i + 1], toks[i + 2]
            c["name"] = title
            c["fields"]["age_text"], c["fields"]["age_days"] = age, _age_days(age)
            rest = toks[i + 3:]
            if len(rest) >= 3 and rest[1] == "/" and _money(rest[0]) is not None and _money(rest[2]) is not None:
                spent, total = _money(rest[0]), _money(rest[2])
                c["fields"].update(budget_spent_cents=spent, budget_total_cents=total, budget_remaining_cents=max(0, total - spent))
            for j, t in enumerate(rest):
                if j + 1 < len(rest) and rest[j + 1] == "/1K" and "$" in t:
                    clean = _BIDI.sub("", t).replace("\u2013", "-").replace("\u2014", "-")
                    nums = [_money("$" + x) for x in re.findall(r"[\d.,]*\d", clean)]
                    if nums and all(n is not None for n in nums) and len(nums) <= 2 and re.fullmatch(r"\$[\d.,]+(?:\s*-\s*\$?[\d.,]+)?", clean):
                        c["fields"].update(rate_low_cents=min(nums), rate_high_cents=max(nums), rate_text=(clean.replace("-", " to ") if len(nums) == 2 else clean) + " per 1,000 views")
            pool = [_money(_BIDI.sub("", t).replace(" pool", "")) for t in rest if _BIDI.sub("", t).endswith(" pool")]
            if pool and pool[0] is not None:
                c["fields"]["pool_text"] = f"${pool[0] // 100:,} pool (no per-view rate on the card)"
        c["name"] = c["name"] or names.get(cid)
        if c["name"]:
            out.append(c)
    have = {c["external_id"] for c in out}
    for cid, name in names.items():                       # a card that is only an overlay link: the page's own list still names it, so it is shown with every other field unknown
        if cid not in have:
            out.append({"external_id": cid, "url": IN.canonical(cid), "name": name, "brand": None, "fields": {}, "card_tokens": []})
    return out


def page_ids(raw: str) -> set[str]:
    return {m.group(1).lower() for m in _ANCHOR.finditer(raw)}


def cr_detail(cid: str, fetcher) -> dict:
    """The campaign's own public page, read by the same one-GET reader the intake uses, parsed by the existing listing parser."""
    title, text = IN.fetch_public(IN.canonical(cid), fetcher)
    return {"title": title, "listing": LS.parse_listing(title, text), "text_len": len(text)}


# ------------------------------------------------------------------------------------------------------------------------------- ranking (explainable; nothing invented)
INTEREST = {                     # the owner's stated interests; matched on word starts only (so "show" does not match "slideshows")
    "business/entrepreneurship": r"\b(business|entrepreneur\w*|startups?|founders?|ceo|invest\w*|financ\w*|wealth|real estate|sales|marketing|career|economy|brokerage)",
    "technology/AI": r"\b(tech\w*|ai|artificial intelligence|software|gadgets?|phones?|smartphones?|galaxy|samsung|foldable|robots?|chips?|crypto|cyber\w*|coding|programming)\b",
    "podcast/interview": r"\b(podcasts?|interviews?|conversations?|keynote|panel|lecture|fireside|episode)",
    "informational": r"\b(education\w*|learn\w*|explain\w*|science|news|documentar\w*|informational|how to|reviews?|demos?|product|tutorial\w*|facts?)",
}


def interest_fit(o: dict) -> tuple[int, list[str]]:
    text = " ".join(str(x or "") for x in (o.get("name"), o.get("brand"), o.get("category"))).lower()
    hits = [k for k, rx in INTEREST.items() if re.search(rx, text)]
    return min(30, 15 * len(hits)) if hits else 0, hits


def rank(o: dict) -> dict:
    """0-100 over only what could be assessed. Components: interest fit (owner's stated interests), payout rate, budget headroom, freshness, requirement clarity (needs the detail page).
    Each component states its evidence; what could not be assessed is listed and NOT scored. This is a priority for human attention, not a prediction of earnings or approval."""
    f = o.get("fields") or {}
    comps, unknown = [], ["deadline (the listing does not show one: check the campaign page)"]
    pts, hits = interest_fit(o)
    if hits or o.get("category"):
        comps.append({"key": "interest", "label": "Fits your interests", "points": pts, "max": 30, "short": "fits your interests (" + ", ".join(hits) + ")" if hits else "", "evidence": ("matches: " + ", ".join(hits)) if hits else f"category \"{o.get('category')}\" does not match business, entrepreneurship, technology, AI, podcasts, interviews or informational content"})
    else:
        unknown.append("subject fit (the name does not say; its category is read from its own page)")
    if f.get("rate_high_cents") is not None:
        r = f["rate_high_cents"] / 100
        comps.append({"key": "rate", "label": "Rate per 1,000 views", "points": round(min(25, r / 2.0 * 25), 1), "max": 25, "short": f"pays {f.get('rate_text')}", "evidence": f"{f.get('rate_text')} (a $2 rate scores full marks)"})
    else:
        unknown.append("payout rate")
    if f.get("budget_remaining_cents") is not None:
        rem = f["budget_remaining_cents"] / 100
        comps.append({"key": "budget", "label": "Budget left", "points": 0 if rem < 100 else round(min(20, 20 * (rem / 5000) ** 0.5), 1), "max": 20, "short": f"${rem:,.0f} of ${f.get('budget_total_cents', 0) / 100:,.0f} budget left", "evidence": f"${rem:,.0f} left of ${f.get('budget_total_cents', 0) / 100:,.0f} as shown (sublinear: $5,000 left scores full marks)"})
    else:
        unknown.append("budget left")
    if f.get("age_days") is not None:
        a = f["age_days"]
        comps.append({"key": "freshness", "label": "Recently listed", "points": 10 if a <= 7 else 6 if a <= 30 else 2, "max": 10, "short": f"listed about {f.get('age_text')} ago", "evidence": f"listed about {f.get('age_text')} ago"})
    else:
        unknown.append("listing age")
    d = o.get("detail") or {}
    if d:
        known = sum(1 for k in ("platforms", "min_payout_usd", "max_payout_usd") if d.get(k))
        comps.append({"key": "clarity", "label": "Requirements readable on its page", "points": known * 5, "max": 15, "short": "its requirements are readable on its page", "evidence": f"{known} of platforms / minimum payout / maximum payout stated"})
        unknown += [label + " (not stated on the page)" for k, label in (("platforms", "platforms"), ("max_payout_usd", "maximum payout"), ("min_payout_usd", "minimum payout")) if not d.get(k)]
        unknown += ["minimum views, source material and editing workload (the app does not read these)"]
    else:
        unknown += ["platforms", "minimum views", "maximum payout", "source material", "editing and workload"]
    got, mx = sum(c["points"] for c in comps), sum(c["max"] for c in comps)
    why = [c["short"] for c in comps if c["points"] >= 0.6 * c["max"] and c.get("short")][:3]
    return {"score": round(got / mx * 100, 1) if mx else None, "points": round(got, 1), "assessed_max": mx, "coverage": round(mx / 100, 2), "components": comps, "unknowns": sorted(set(unknown)),
            "why": ("; ".join(why)).capitalize() + "." if why else "No strong signal on what could be read.", "note": "A priority for your attention over what could be read, not a prediction of views, earnings or approval."}


# ------------------------------------------------------------------------------------------------------------------------------- service
def ensure_status_rows(session) -> None:
    for key in ORDER:
        r = RESEARCH[key]
        row = session.get(M.MarketplaceStatus, key)
        if not row:
            session.add(M.MarketplaceStatus(marketplace=key, name=r["name"], support=r["support"], status="unchecked", method=r["method"][:300], research_json=json.dumps({**r, "researched": RESEARCHED})))
        else:
            row.name, row.support, row.research_json = r["name"], r["support"], json.dumps({**r, "researched": RESEARCHED})
    session.flush()


def _canon_url(u: str) -> str:
    p = urllib.parse.urlsplit(u)
    return urllib.parse.urlunsplit(("https", p.netloc.lower().removeprefix("www."), p.path.rstrip("/"), "", ""))


def _imported(session, cid: str) -> str | None:
    c = IN._find_existing(session, cid)
    return c.id if c else None


def refresh(session, *, fetcher=IN.default_fetcher, list_html: str | None = None, force: bool = False, sleep=time.sleep) -> dict:
    """One conservative refresh of every marketplace that supports it (today: Content Rewards). Never raises for a marketplace failure: it is recorded and shown. Returns a run record."""
    ensure_status_rows(session)
    row = session.get(M.MarketplaceStatus, "content_rewards")
    now = _now()
    if not force and row.last_attempt_at and now - row.last_attempt_at < LIST_MIN_INTERVAL and row.status in ("checked", "no_open"):
        return {"skipped": True, "reason": f"Checked {int((now - row.last_attempt_at).total_seconds() // 60)} min ago; the list is not requested again within {int(LIST_MIN_INTERVAL.total_seconds() // 60)} minutes."}
    row.status, row.last_attempt_at, row.error = "checking", now, None
    session.commit()
    run = {"marketplace": "content_rewards", "method": RESEARCH["content_rewards"]["method"], "started_at": iso(now), "listed": 0, "new": 0, "detail_read": 0, "confirmed_open": 0, "excluded": [], "failures": [], "displayed": 0}
    try:
        raw = list_html
        if raw is None:
            status, headers, body = fetcher(CR_LIST_URL, 20, 3_000_000)
            if status != 200 or "text/html" not in headers.get("content-type", ""):
                raise IN.IntakeError(f"The marketplace answered with status {status}.", "http_status")
            if len(body) > 3_000_000:
                raise IN.IntakeError("The list page is larger than the size limit.", "too_large")
            raw = body.decode("utf-8", errors="replace")
        cards = parse_cr_discover(raw)
        if not cards:
            raise IN.IntakeError("The list page was read but no campaign cards could be recognised (its layout may have changed).", "no_cards")
    except (IN.IntakeError, OSError, TimeoutError) as e:
        row = session.get(M.MarketplaceStatus, "content_rewards")
        row.status, row.error = "failed", (getattr(e, "message", None) or f"{type(e).__name__}: {e}")[:300]
        run["failures"].append({"stage": "list", "error": row.error})
        row.run_json = json.dumps(run)
        session.commit()
        return run
    run["listed"] = len(cards)
    for miss in sorted(page_ids(raw) - {c["external_id"] for c in cards}):
        run["excluded"].append({"id": miss, "name": None, "reason": "its card on the list page could not be read (layout not recognised), so it is not shown"})
    seen = set()
    for c in cards:
        cid = c["external_id"]
        seen.add(cid)
        o = session.execute(select(M.Opportunity).where(M.Opportunity.marketplace == "content_rewards", M.Opportunity.external_id == cid)).scalar_one_or_none()
        f = c["fields"]
        if not o:
            o = M.Opportunity(id=new_id("opp"), marketplace="content_rewards", external_id=cid, url=_canon_url(c["url"]), name=c["name"][:160], first_discovered_at=now)
            session.add(o)
            run["new"] += 1
        o.name, o.brand, o.last_seen_at, o.last_checked_at = c["name"][:160], (c["brand"] or "")[:120] or None, now, now
        old = json.loads(o.fields_json or "{}")
        conflicts = [{"field": k, "was": old.get(k), "now": v} for k, v in f.items() if k in old and old.get(k) != v and k.startswith(("rate", "budget_total"))]
        o.fields_json = json.dumps({**old, **f})
        o.conflicts_json = json.dumps(conflicts)
        o.provenance_json = json.dumps({**json.loads(o.provenance_json or "{}"), "list": {"url": CR_LIST_URL, "read_at": iso(now), "parser": PARSER_VERSION, "method": "public listing retrieval"}})
        rem = f.get("budget_remaining_cents")
        if rem is not None and rem <= 0:
            o.availability, o.verification_status = "exhausted", "exhausted"
            run["excluded"].append({"id": cid, "name": o.name, "reason": "the listed budget is used up"})
        elif o.verification_status in ("listed", "exhausted", "closed", "unreachable") and not json.loads(o.fields_json).get("detail"):
            o.availability = "unresolved"
            o.verification_status = "listed"
        o.imported_campaign_id = _imported(session, cid) or o.imported_campaign_id
    for o in session.execute(select(M.Opportunity).where(M.Opportunity.marketplace == "content_rewards")).scalars():
        if o.external_id not in seen and o.availability != "closed":
            o.availability, o.verification_status = "unresolved", "listed"      # no longer on the list: not proof it closed; the next detail read decides
    session.flush()
    # shortlist for detail reading: best preliminary rank, not verified recently, not dismissed, not exhausted
    cand = []
    for o in session.execute(select(M.Opportunity).where(M.Opportunity.marketplace == "content_rewards", M.Opportunity.external_id.in_(seen), M.Opportunity.dismissed_at.is_(None))).scalars():
        if o.availability == "exhausted" or (o.last_verified_at and now - o.last_verified_at < VERIFY_TTL):
            continue
        cand.append((rank({"name": o.name, "brand": o.brand, "category": o.category, "fields": json.loads(o.fields_json)})["score"] or 0, o))
    cand.sort(key=lambda t: -t[0])
    for n, (_score, o) in enumerate(cand[:MAX_DETAIL_PER_REFRESH]):
        if n:
            sleep(DETAIL_GAP_S)
        try:
            d = cr_detail(o.external_id, fetcher)
        except (IN.IntakeError, OSError, TimeoutError) as e:
            o.verification_status, o.last_checked_at = "unreachable", _now()
            run["failures"].append({"stage": "detail", "id": o.external_id, "name": o.name, "error": (getattr(e, "message", None) or str(e))[:200]})
            continue
        run["detail_read"] += 1
        apply_detail(o, d["listing"], d["title"])
        if o.availability == "confirmed_open":
            run["confirmed_open"] += 1
        elif o.availability in ("closed", "exhausted"):
            run["excluded"].append({"id": o.external_id, "name": o.name, "reason": "its own page says it is not accepting clips" if o.availability == "closed" else "its own page shows the budget is used up"})
    for o in session.execute(select(M.Opportunity).where(M.Opportunity.marketplace == "content_rewards")).scalars():
        o.score_json = json.dumps(rank(opp_dict(o)))
    row = session.get(M.MarketplaceStatus, "content_rewards")
    open_n = session.execute(select(M.Opportunity).where(M.Opportunity.marketplace == "content_rewards", M.Opportunity.availability.in_(("confirmed_open", "unresolved")), M.Opportunity.last_seen_at == now)).scalars().all()
    row.last_success_at, row.listed, row.verified_open = now, len(cards), sum(1 for o in open_n if o.availability == "confirmed_open")
    row.status = "checked" if open_n else "no_open"
    run["displayed"] = len(open_n)
    run["finished_at"] = iso(_now())
    row.run_json = json.dumps(run)
    audit(session, "discovery.refreshed", "marketplace", "content_rewards", {k: run[k] for k in ("listed", "new", "detail_read", "confirmed_open")})
    session.commit()
    return run


def apply_detail(o: M.Opportunity, listing: dict, title: str) -> None:
    """Merge a campaign page's own statements into the opportunity. Availability becomes confirmed_open only when the page says it is accepting clips and its budget is not used up."""
    now = _now()
    f = json.loads(o.fields_json or "{}")
    status = (listing.get("status") or "").strip()
    health = LS.health(listing)
    plats = listing.get("platforms") or {}
    detail = {"status_text": status or None, "platforms": list(plats) or None, "platform_rates": plats or None, "category": listing.get("category"), "organizer": listing.get("organizer"), "launched": listing.get("launched"),
              "min_payout_usd": next((r["min_payout_usd"] for r in plats.values() if r.get("min_payout_usd") is not None), None),
              "max_payout_usd": next((r["max_payout_usd"] for r in plats.values() if r.get("max_payout_usd") is not None), None), "health": health,
              "reference_files": listing.get("reference_files"), "pay_by_country": listing.get("pay_by_country") and LS.country_text(listing["pay_by_country"])}
    b = listing.get("budget")
    if b:
        old_total = f.get("budget_total_cents")
        if old_total is not None and old_total != b["total_cents"]:
            o.conflicts_json = json.dumps(json.loads(o.conflicts_json or "[]") + [{"field": "budget_total", "was": old_total, "now": b["total_cents"], "note": "the list card and the campaign page disagree"}])
        f.update(budget_total_cents=b["total_cents"], budget_remaining_cents=b["left_cents"], budget_spent_cents=b["spent_cents"], budget_verified_on_page=True)
    f["detail"] = {k: v for k, v in detail.items() if v is not None}
    o.fields_json = json.dumps(f)
    o.category = listing.get("category") or o.category
    low = status.lower()
    accepting = "accepting" in low
    closed = bool(low) and not accepting and any(w in low for w in LS.CLOSED_WORDS)
    exhausted = bool(b) and b["total_cents"] > 0 and b["left_cents"] <= 0
    if closed:
        o.availability = o.verification_status = "closed"
    elif exhausted:
        o.availability = o.verification_status = "exhausted"
    elif accepting:
        o.availability, o.verification_status = "confirmed_open", "detail_read"
    else:
        o.availability, o.verification_status = "unresolved", "detail_read"
    prov = json.loads(o.provenance_json or "{}")
    prov["detail"] = {"url": IN.canonical(o.external_id), "read_at": iso(now), "method": "public campaign page", "title": title[:160]}
    o.provenance_json = json.dumps(prov)
    o.last_verified_at = o.last_checked_at = now
    unk = []
    for k, label in (("platforms", "platforms"), ("max_payout_usd", "maximum payout"), ("min_payout_usd", "minimum payout")):
        if not f["detail"].get(k):
            unk.append(label + " not stated on the page")
    if not f["detail"].get("status_text"):
        unk.append("the page did not state whether it is accepting clips")
    o.unknowns_json = json.dumps(unk)


def opp_dict(o: M.Opportunity) -> dict:
    f = json.loads(o.fields_json or "{}")
    return {"id": o.id, "marketplace": o.marketplace, "external_id": o.external_id, "url": o.url, "name": o.name, "brand": o.brand, "category": o.category, "fields": f, "detail": f.get("detail"),
            "availability": o.availability, "verification_status": o.verification_status, "first_discovered_at": iso(o.first_discovered_at), "last_seen_at": iso(o.last_seen_at),
            "last_checked_at": iso(o.last_checked_at), "last_verified_at": iso(o.last_verified_at), "provenance": json.loads(o.provenance_json or "{}"), "unknowns": json.loads(o.unknowns_json or "[]"),
            "conflicts": json.loads(o.conflicts_json or "[]"), "dismissed_at": iso(o.dismissed_at), "dismiss_reason": o.dismiss_reason, "imported_campaign_id": o.imported_campaign_id}


def freshness(last_success: datetime | None) -> str:
    if not last_success:
        return "never"
    return "stale" if _now() - last_success > STALE_AFTER else "fresh"


def promising(session, *, limit: int = 12, include_dismissed: bool = False) -> dict:
    """What the Today page shows. Reads only the cache (never the network), so Today never waits on a marketplace."""
    ensure_status_rows(session)
    rows = list(session.execute(select(M.Opportunity)).scalars())
    out, dismissed = [], []
    for o in rows:
        d = opp_dict(o)
        d["rank"] = rank(d)                                  # always from the current rules and the saved values, never a stale stored score
        if o.availability in ("closed", "exhausted"):
            continue
        (dismissed if o.dismissed_at else out).append(d)
    out.sort(key=lambda d: (d["availability"] != "confirmed_open", -(d["rank"].get("score") or 0)))
    markets = []
    for key in ORDER:
        m = session.get(M.MarketplaceStatus, key)
        res = json.loads(m.research_json or "{}")
        listed = sum(1 for o in rows if o.marketplace == key)
        status = m.status
        if m.support == "automated" and m.last_success_at and status in ("checked", "no_open") and freshness(m.last_success_at) == "stale":
            status = "stale"
        markets.append({"marketplace": key, "name": m.name, "support": m.support, "support_label": SUPPORT_LABEL[m.support], "status": status, "status_note": _status_note(m, status, listed),
                        "last_attempt_at": iso(m.last_attempt_at), "last_success_at": iso(m.last_success_at), "freshness": freshness(m.last_success_at), "listed": m.listed, "verified_open": m.verified_open,
                        "error": m.error, "manual_url": res.get("manual_url"), "site": res.get("site"), "research": {k: res.get(k) for k in ("method", "api", "public_feed", "auth", "terms", "playwright", "link_stability", "limits", "researched")},
                        "run": json.loads(m.run_json or "{}")})
    return {"opportunities": out[:limit], "total": len(out), "dismissed": dismissed if include_dismissed else [], "dismissed_count": len(dismissed), "marketplaces": markets,
            "now": iso(_now()), "note": "Ranked by an explainable score over what could be read. Nothing here is a promise of earnings; unknowns are listed on each card."}


def _status_note(m: M.MarketplaceStatus, status: str, listed: int) -> str:
    if m.support == "restricted":
        return "Not checked automatically: its terms forbid automated collection. Browse it by hand."
    if m.support == "manual":
        return "Not checked automatically: no permitted public feed. Browse it by hand."
    if m.support == "unsupported":
        return "No retrieval: " + ("covered through Content Rewards." if m.marketplace in ("whop", "clipping_culture") else "this marketplace could not be identified.")
    return {"unchecked": "Not checked yet.", "checking": "Checking now…", "failed": f"Could not check: {m.error or 'unknown error'}. Showing the last saved results.", "no_open": "Checked: no open campaigns found.",
            "checked": f"Checked: {m.listed} listed, {m.verified_open} confirmed open on their own pages.", "stale": "The saved results are old; refresh to update."}.get(status, status)


def dismiss(session, opportunity_id: str, reason: str = "") -> dict:
    o = session.get(M.Opportunity, opportunity_id)
    if not o:
        raise KeyError(opportunity_id)
    o.dismissed_at, o.dismiss_reason = _now(), (reason or "")[:200] or None
    audit(session, "discovery.dismissed", "opportunity", o.id, {"reason": o.dismiss_reason})
    return opp_dict(o)


def restore(session, opportunity_id: str) -> dict:
    o = session.get(M.Opportunity, opportunity_id)
    if not o:
        raise KeyError(opportunity_id)
    o.dismissed_at, o.dismiss_reason = None, None
    audit(session, "discovery.restored", "opportunity", o.id, {})
    return opp_dict(o)


def import_opportunity(session, opportunity_id: str, fetcher=IN.default_fetcher) -> dict:
    """Import into Campaigns through the existing intake (one read of the campaign's public page). It never joins, submits, signs in or contacts anyone."""
    o = session.get(M.Opportunity, opportunity_id)
    if not o:
        raise KeyError(opportunity_id)
    r = IN.import_url(session, o.url, fetcher)
    o.imported_campaign_id = r["campaign_id"]
    audit(session, "discovery.imported", "opportunity", o.id, {"campaign_id": r["campaign_id"], "existing": r.get("existing")})
    return r


def inspect(session, opportunity_id: str) -> dict:
    o = session.get(M.Opportunity, opportunity_id)
    if not o:
        raise KeyError(opportunity_id)
    d = opp_dict(o)
    d["rank"] = rank(d)
    d["marketplace_research"] = RESEARCH.get(o.marketplace, {})
    return d


RUNNING_GRACE = timedelta(minutes=5)


def is_running(session) -> bool:
    row = session.get(M.MarketplaceStatus, "content_rewards")
    return bool(row and row.status == "checking" and row.last_attempt_at and _now() - row.last_attempt_at < RUNNING_GRACE)


def needs_auto_refresh(session) -> bool:
    """True only when the saved data is older than AUTO_REFRESH_AFTER (or was never fetched) and nothing is running. A failed attempt is not retried automatically for the same window."""
    ensure_status_rows(session)
    row = session.get(M.MarketplaceStatus, "content_rewards")
    if is_running(session):
        return False
    last = row.last_attempt_at
    return last is None or _now() - last > AUTO_REFRESH_AFTER
