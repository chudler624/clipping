"""Campaign intake from pasted links, and source leads.

What a pasted link IS decides what the app does with it:
  campaign_page   a marketplace campaign page (contentrewards.com/c/campaigns/<id>)   -> read once, publicly, like a browser would; shows rules, pay, channels
  brief_page      a campaign's own requirements page (reachclipping.com/<name>)       -> read once, publicly; the rules live here
  channel         a creator's channel or profile                                      -> a LEAD: a place to find footage, never footage itself
  video           one exact video on a platform                                       -> a CANDIDATE: checked through the platform's public oEmbed, never downloaded here
  direct_asset    a direct link to a media file                                       -> can be fetched once, only after the owner says the campaign supplied it
  shared_file     a drive or share link (login or click-through needed)               -> the owner downloads it; the app does not touch it
Nothing here logs in, uses cookies or tokens, joins anything, scrapes a platform, or downloads from a platform that does not offer downloads. Everything read is untrusted DATA.
A source is never authorised by this module: that is the owner's statement, recorded separately."""
from __future__ import annotations
import hashlib, html, json, re, ssl
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit
from sqlalchemy import select
from . import campaigns as CA, intake as IN, listing as LS, models as M, requirements as R
from .services import audit, new_id

PAGE_HOSTS = {"contentrewards.com": "campaign_page", "www.contentrewards.com": "campaign_page", "reachclipping.com": "brief_page", "www.reachclipping.com": "brief_page"}
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
CR_ID = re.compile(r"^/c/campaigns/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/?$", re.I)
MAX_ASSET_BYTES = 6 * 1024 ** 3
OEMBED_HOST = "www.youtube.com"


def _clean(url: str) -> str:
    return re.sub(r"[)\].,;\"']+$", "", (url or "").strip().replace("&amp;", "&"))


def classify(url: str) -> dict:
    """What kind of link this is. Pure: no network."""
    u = _clean(url)
    p = urlsplit(u)
    out = {"url": u, "kind": "unknown", "platform": None, "ok": False}
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password or re.search(r"[\x00-\x20\x7f]", u):
        out["problem"] = "That is not a plain web link."
        return out
    host, path = p.hostname.lower(), p.path or "/"
    segs = [x for x in path.split("/") if x]
    out["ok"] = True
    if host in PAGE_HOSTS:
        if PAGE_HOSTS[host] == "campaign_page":
            m = CR_ID.match(path)
            if m:
                return {**out, "kind": "campaign_page", "platform": "Content Rewards", "marketplace_id": m.group(1).lower(), "url": f"https://contentrewards.com/c/campaigns/{m.group(1).lower()}"}
            return {**out, "kind": "unknown", "problem": "That Content Rewards link is not a campaign page (it should look like contentrewards.com/c/campaigns/<id>)."}
        if len(segs) == 1:
            return {**out, "kind": "brief_page", "platform": "Reach", "slug": segs[0], "url": f"https://reachclipping.com/{segs[0]}"}
        return {**out, "kind": "unknown", "problem": "That reachclipping.com link is not a campaign requirements page (it should look like reachclipping.com/<name>)."}
    if host in YT_HOSTS:
        if host == "youtu.be" and segs:
            return {**out, "kind": "video", "platform": "YouTube", "video_id": segs[0][:11], "url": f"https://www.youtube.com/watch?v={segs[0][:11]}"}
        if path == "/watch" and parse_qs(p.query).get("v"):
            vid = parse_qs(p.query)["v"][0][:11]
            return {**out, "kind": "video", "platform": "YouTube", "video_id": vid, "url": f"https://www.youtube.com/watch?v={vid}"}
        if segs and segs[0] in ("shorts", "live", "embed") and len(segs) > 1:
            return {**out, "kind": "video", "platform": "YouTube", "video_id": segs[1][:11], "url": f"https://www.youtube.com/watch?v={segs[1][:11]}"}
        if segs and (segs[0].startswith("@") or segs[0] in ("channel", "c", "user")):
            handle = segs[0] if segs[0].startswith("@") else "/".join(segs[:2])
            base = f"https://www.youtube.com/{handle}"
            return {**out, "kind": "channel", "platform": "YouTube", "handle": handle, "url": base}
        return {**out, "kind": "unknown", "platform": "YouTube", "problem": "That YouTube link is not a channel or a single video."}
    if host in ("kick.com", "www.kick.com"):
        if len(segs) == 1:
            return {**out, "kind": "channel", "platform": "Kick", "handle": segs[0], "url": f"https://kick.com/{segs[0]}"}
        return {**out, "kind": "video", "platform": "Kick"}
    if host in ("instagram.com", "www.instagram.com"):
        if segs and segs[0] in ("reel", "reels", "p", "tv") and len(segs) > 1:
            return {**out, "kind": "video", "platform": "Instagram", "url": f"https://www.instagram.com/{segs[0]}/{segs[1]}/"}
        if segs:
            return {**out, "kind": "channel", "platform": "Instagram", "handle": segs[0], "url": f"https://www.instagram.com/{segs[0]}/"}
    if host in ("tiktok.com", "www.tiktok.com", "vm.tiktok.com"):
        if len(segs) >= 3 and segs[1] == "video":
            return {**out, "kind": "video", "platform": "TikTok", "url": f"https://www.tiktok.com/{segs[0]}/video/{segs[2]}"}
        if segs and segs[0].startswith("@"):
            return {**out, "kind": "channel", "platform": "TikTok", "handle": segs[0], "url": f"https://www.tiktok.com/{segs[0]}"}
    if host in ("drive.google.com", "docs.google.com", "dropbox.com", "www.dropbox.com", "mega.nz", "we.tl", "onedrive.live.com", "1drv.ms"):
        return {**out, "kind": "shared_file", "platform": host}
    if path.lower().endswith(VIDEO_EXT):
        return {**out, "kind": "direct_asset", "platform": host, "filename": segs[-1] if segs else ""}
    return {**out, "kind": "unknown", "platform": host, "problem": "The app does not recognise that link as a campaign page, a requirements page, a channel, a video or a media file."}


def links_in(text: str) -> list[str]:
    seen, out = set(), []
    for m in re.finditer(r"https?://[^\s<>\"'\\]+", text or ""):
        u = _clean(m.group(0))
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


# ---------------------------------------------------------------------------------------------------------------------------- reading a public page
def read_page(url: str, fetcher=IN.default_fetcher, hosts: dict | None = None) -> dict:
    """One owner-triggered GET of a public page on an allowed host. Never raises: returns {state, ...}. state: ok | not_allowed | unreachable | gated | not_found | empty | http_error."""
    hosts = hosts or PAGE_HOSTS
    cur = url
    for _hop in range(IN.MAX_REDIRECTS + 1):
        p = urlsplit(cur)
        if p.scheme != "https" or (p.hostname or "").lower() not in hosts or p.username or p.password:
            return {"state": "not_allowed", "detail": f"{p.hostname or 'That address'} is not on the list of pages the app reads automatically."}
        try:
            status, headers, body = fetcher(cur, IN.TIMEOUT, IN.MAX_BYTES)
        except IN.IntakeError as e:
            return {"state": "unreachable", "detail": e.message}
        except (OSError, TimeoutError, ssl.SSLError) as e:
            return {"state": "unreachable", "detail": f"The page could not be reached ({type(e).__name__}). Nothing was lost: try again, or paste the text."}
        if status in (301, 302, 303, 307, 308):
            nxt = urljoin(cur, headers.get("location", ""))
            if (urlsplit(nxt).hostname or "").lower() not in hosts or nxt == cur:
                return {"state": "gated", "detail": "The page redirected somewhere that is not a public page the app may read (probably a sign-in)."}
            cur = nxt
            continue
        if status in (401, 403):
            return {"state": "gated", "detail": f"The site answered {status}: the page needs a login or blocks automated reading. The app does not sign in or work around that."}
        if status == 404:
            return {"state": "not_found", "detail": "The site says that page does not exist."}
        if status != 200:
            return {"state": "http_error", "detail": f"The site answered status {status}."}
        if "text/html" not in headers.get("content-type", ""):
            return {"state": "empty", "detail": "That link is not a web page."}
        raw = body.decode("utf-8", errors="replace")
        title, text = IN.html_to_text(raw)
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", raw, re.S | re.I)
        h1 = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h1.group(1)))).strip() if h1 else ""
        if len(text) < 80:
            return {"state": "empty", "detail": "The page has no readable text for the app (it may need JavaScript or a login)."}
        return {"state": "ok", "url": cur, "title": title, "h1": h1, "text": text[:IN.MAX_BRIEF], "raw": raw}
    return {"state": "gated", "detail": "The page redirected too many times."}


# ---------------------------------------------------------------------------------------------------------------------------- rules from a brief
def _sentences(text: str) -> list[str]:
    t = re.sub(r"[ \t]+", " ", text)
    parts = re.split(r"(?<=[.!?])\s+|\n+", t)
    return [x.strip() for x in parts if x.strip()]


def extract_rules(text: str, state: str, source: str) -> dict:
    """The rules a brief states plainly. Each value is returned only when a sentence says it; the sentence is kept as the evidence."""
    out = IN.extract_fields(text, state, source)
    S = _sentences(text)

    def put(field, value, evidence=None):
        out[field] = {"value": value, "state": state, "source": source + (f' | "{evidence[:160]}"' if evidence else "")}
    for s in S:
        low = s.lower()
        m = re.search(r"hashtags?:?\s*((?:#\w+(?:\s*(?:,|and|&)?\s*)?)+)", s, re.I)
        if m and re.search(r"caption|use the hashtag|must (?:use|include)", low):
            tags = re.findall(r"#\w+", m.group(1))
            if tags:
                put("required_hashtags", tags, s)
        if re.search(r"logos? of any kind (?:are|is) not allowed|no logos", low):
            put("logos_allowed", False, s)
        if re.search(r"ai[- ]generated", low) and re.search(r"remov|ban|not allowed|prohibit|cannot|never|no ai", low):
            put("ai_generated_allowed", False, s)
        if re.search(r"content may be sourced from|may be sourced from|source[sd]? from", low):
            put("source_scope", s, s)
        if re.search(r"submitted videos must feature|must feature", low):
            put("must_feature", s, s)
        if re.search(r"native english|english[- ]speaking", low) and re.search(r"\d+\s*%", s):
            put("audience_rule", s, s)
        if re.search(r"thumbnail", low) and re.search(r"not allowed|no |cannot|may not", low):
            put("thumbnail_rules", s, s)
        m = re.search(r"min(?:imum)? views? \(?(?:mvr)?\)?\s*:?\s*([\d,]{3,})", s, re.I) or re.search(r"minimum view requirement \(([\d,]+) views\)", s, re.I)
        if m:
            put("min_views", int(m.group(1).replace(",", "")), s)
    m = re.search(r"Min Views \(MVR\)\s*([\d,]+)", text)
    if m and "min_views" not in out:
        put("min_views", int(m.group(1).replace(",", "")), "Min Views (MVR)")
    plats = re.search(r"can only be posted on ([^.]+)\.", text, re.I)
    if plats:
        found = [n for n, rx in (("TikTok", r"tiktok"), ("Instagram", r"instagram"), ("YouTube", r"youtube")) if re.search(rx, plats.group(1), re.I)]
        if found:
            put("platforms", found, plats.group(0))
    prohibited = []
    checks = (("AI-generated content", r"ai[- ]generated"), ("Logos of any kind", r"logos of any kind"), ("Botting or manipulating views or engagement", r"botting|manipulated"),
              ("Portraying the creator in a negative light", r"negative light"), ("Hate farming / false negative narratives", r"hate farm"),
              ("Japanese captions or descriptions", r"japanese captions"), ("Repetitive or non-matching thumbnails", r"non content matching thumbnails|repetitive"))
    for label, rx in checks:
        if re.search(rx, text, re.I):
            prohibited.append(label)
    if prohibited:
        put("prohibited", prohibited, "the brief's requirement list")
    return out


def channels_in(text: str) -> list[dict]:
    """Channel / profile links a page lists (the places the campaign says to clip from). Video links and file links are not channels."""
    out, seen = [], set()
    for u in links_in(text):
        c = classify(u)
        if c["kind"] == "channel" and c["url"] not in seen:
            seen.add(c["url"])
            out.append(c)
    return out


def other_creators_clips(raw: str) -> int:
    """Marketplace pages show OTHER clippers' finished clips as examples. They are third-party work, never source footage: counted so the app can say so."""
    return len(set(re.findall(r"cdn\.contentrewards\.com/downloaded-videos/[0-9a-f-]+/[\w-]+\.mp4", raw or "")))


def brief_link_suggestion(raw: str, name: str) -> str | None:
    """A requirements-page link the campaign page itself points to for THIS campaign (never guessed): a reachclipping.com/<slug> link whose slug appears in the campaign name."""
    toks = {t.lower() for t in re.findall(r"[A-Za-z0-9]{3,}", name or "")}
    for u in links_in(raw or ""):
        c = classify(u)
        if c["kind"] == "brief_page" and c["slug"].lower() in toks:
            return c["url"]
    return None


# ---------------------------------------------------------------------------------------------------------------------------- the intake operation
def _name_from(page_title: str, h1: str, fallback: str) -> str:
    for cand in (h1, re.sub(r"\s*[—–|\-]\s*Reach Campaign\s*$", "", page_title or ""), ):
        cand = (cand or "").strip()
        if cand and len(cand) <= 120:
            return cand
    return fallback


SEO_NAME = re.compile(r"(Views Before Fees|^Reach Clipping Campaign\b|\|\s*Content Rewards\s*$)", re.I)


def _auto_name(current: str, page_titles: list[str]) -> bool:
    """True when a campaign's saved name is a page's search-engine title (an earlier import's guess), never a name the owner typed."""
    cur = (current or "").strip()
    return bool(cur) and (cur in {t.strip() for t in page_titles if t} or bool(SEO_NAME.search(cur)))


def _fresh_key(session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "campaign"
    key, n = base, 1
    while session.execute(select(M.Campaign).where(M.Campaign.key == key)).first():
        n += 1
        key = f"{base}-{n}"
    return key


def _add_lead(session, campaign_id: str, c: dict, found_in: str, *, kind=None, status="lead", eligibility="unknown", label=None, detail=None) -> M.SourceLead:
    url = c["url"]
    row = session.execute(select(M.SourceLead).where(M.SourceLead.campaign_id == campaign_id, M.SourceLead.url == url)).scalars().first()
    if row:
        return row
    row = M.SourceLead(id=new_id("lead"), campaign_id=campaign_id, kind=kind or c["kind"], platform=c.get("platform"), url=url, label=label or c.get("handle") or url, status=status,
                       eligibility=eligibility, detail_json=json.dumps(detail or {}), found_in=found_in)
    session.add(row)
    session.flush()
    return row


def intake(session, *, campaign_url: str = "", requirements_url: str = "", source_url: str = "", brief_text: str = "", fetcher=IN.default_fetcher) -> dict:
    """Save a campaign from up to three pasted links and/or pasted text, and report what was found. The campaign is saved whatever is found: a gated or unreadable page never loses it."""
    found = {"campaign_page": None, "brief_page": None, "channels": [], "videos": [], "assets": [], "shared": [], "problems": []}
    given = [(label, (v or "").strip()) for label, v in (("campaign_url", campaign_url), ("requirements_url", requirements_url), ("source_url", source_url)) if (v or "").strip()]
    if not given and not (brief_text or "").strip():
        raise IN.IntakeError("Paste the campaign link, the requirements link, or the brief text.", "empty")
    for label, v in given:
        c = classify(v)
        if not c["ok"] or c["kind"] == "unknown":
            found["problems"].append({"url": v, "message": c.get("problem") or "Not recognised."})
            continue
        slot = {"campaign_page": "campaign_page", "brief_page": "brief_page"}.get(c["kind"])
        if slot:
            if found[slot]:
                found["problems"].append({"url": v, "message": f"Two {slot.replace('_', ' ')} links were pasted; the first one is used."})
            else:
                found[slot] = c
        elif c["kind"] == "channel":
            found["channels"].append(c)
        elif c["kind"] == "video":
            found["videos"].append(c)
        elif c["kind"] == "direct_asset":
            found["assets"].append(c)
        elif c["kind"] == "shared_file":
            found["shared"].append(c)
    reads = {}
    known = IN._find_existing(session, found["campaign_page"]["marketplace_id"]) if found["campaign_page"] and found["campaign_page"].get("marketplace_id") else None
    for slot in ("campaign_page", "brief_page"):
        if found[slot]:
            if slot == "campaign_page" and known:
                continue                      # already tracked: no request is made for a link we know; the owner's "Read the public page again" does that on purpose
            reads[slot] = read_page(found[slot]["url"], fetcher)
    cp, bp = reads.get("campaign_page"), reads.get("brief_page")
    suggestion = None
    if cp and cp["state"] == "ok" and not found["brief_page"]:
        nm = cp.get("h1") or cp.get("title") or ""
        suggestion = brief_link_suggestion(cp.get("raw", ""), nm)
    # the campaign row: merge into an existing one with the same marketplace id or brief link, else create
    existing = None
    mid = found["campaign_page"].get("marketplace_id") if found["campaign_page"] else None
    if mid:
        existing = IN._find_existing(session, mid)
    if not existing and found["brief_page"]:
        for c in session.execute(select(M.Campaign).where(M.Campaign.notes.like("%" + found["brief_page"]["url"] + "%"))).scalars():
            existing = c
            break
    name = LS.parse_listing(cp.get("title", ""), cp["text"])["title"] if cp and cp["state"] == "ok" else None      # a marketplace page's own heading beats its search-engine title
    for rd in ((bp, cp) if not name else ()):
        if rd and rd["state"] == "ok":
            name = _name_from(rd.get("title", ""), rd.get("h1", ""), "")
            if name:
                break
    if not name:
        name = (f"Campaign {mid[:8]}" if mid else (found["brief_page"]["slug"] if found["brief_page"] else "New campaign"))
    created = False
    if existing:
        camp = existing
    else:
        key = _fresh_key(session, name)
        camp = M.Campaign(id="cmp_" + (mid[:10].replace("-", "") if mid else key.replace("-", "")[:20]), key=key, name=name[:120], marketplace="Content Rewards" if mid else ("Reach" if found["brief_page"] else None),
                          platforms_json="[]", url=found["campaign_page"]["url"] if found["campaign_page"] else None,
                          notes="Added from pasted links." + (f" Requirements page: {found['brief_page']['url']}" if found["brief_page"] else ""))
        if session.get(M.Campaign, camp.id):
            camp.id = new_id("cmp")
        session.add(camp)
        session.flush()
        created = True
    if existing and not existing.url and found["campaign_page"]:
        existing.url = found["campaign_page"]["url"]
    if existing and name and existing.name != name and _auto_name(existing.name, [rd.get("title", "") for rd in (cp, bp) if rd]):
        audit(session, "campaign.renamed", "campaign", existing.id, {"from": existing.name, "to": name, "why": "the earlier name was a page's search-engine title, not the campaign's own heading"})
        existing.name = name[:120]
    today = IN._today()
    texts = []
    if cp and cp["state"] == "ok":
        texts.append(("public_listing", f"public campaign page, read by the app on {today}", cp["text"]))
    if bp and bp["state"] == "ok":
        texts.append(("extracted", f"requirements page {found['brief_page']['url']}, read by the app on {today}; not yet confirmed", bp["text"]))
    if (brief_text or "").strip():
        texts.append(("extracted", f"brief pasted by the owner on {today}; read by rules, not yet confirmed", brief_text.strip()[:IN.MAX_BRIEF]))
    fields, brief_all, conflicts = {}, [], []
    for state, source, text in texts:
        for k, v in extract_rules(text, state, source).items():
            if k not in fields or (state != "public_listing" and fields[k]["state"] == "public_listing"):
                fields[k] = v
        brief_all.append(text)
    ref = None
    if cp and cp["state"] == "ok":
        m = re.search(r"Reference materials\s*(\d+)\s*files?", cp["text"], re.I)
        ref = {"count": int(m.group(1)), "visible": not re.search(r"visible once you join|join to unlock", cp["text"], re.I)} if m else None
        # the pay table on a marketplace page is the truth for budget: "$ 75,226 / $100,000" is spent / total, not a total of 75,226
        b = re.search(r"\$\s?([\d,]+(?:\.\d+)?)\s*/\s*\$\s?([\d,]+(?:\.\d+)?)", cp["text"]) or re.search(r"\$\s?([\d,]+(?:\.\d+)?)\s*of\s*\$\s?([\d,]+(?:\.\d+)?)\s*budget left", cp["text"], re.I)
        if b:
            tot = float(b.group(2).replace(",", ""))
            left = None
            lm = re.search(r"\$\s?([\d,]+(?:\.\d+)?)\s*(?:still up for grabs|of\s*\$[\d,.]+\s*budget left)", cp["text"], re.I)
            if lm:
                left = float(lm.group(1).replace(",", ""))
            fields["budget_total_usd"] = {"value": tot, "state": "public_listing", "source": f"public campaign page, read by the app on {today}"}
            if left is not None:
                fields["budget_left_usd"] = {"value": left, "state": "public_listing", "source": f"public campaign page, read by the app on {today} (changes quickly)"}
    chans = list(found["channels"])
    for state, source, text in texts:
        for c in channels_in(text):
            if c["url"] not in {x["url"] for x in chans}:
                chans.append(c)
    # pay/page text carries "Content to clip" channel links; the raw page may carry more (anchors)
    for rd in (bp,):
        if rd and rd["state"] == "ok":
            for u in links_in(rd["raw"]):
                c = classify(u)
                if c["kind"] == "channel" and c["platform"] in ("YouTube", "Kick") and c["url"] not in {x["url"] for x in chans}:
                    chans.append(c)
    listed = [c for c in chans if c["platform"] in ("YouTube", "Kick", "TikTok", "Instagram")]
    if listed and "source_links" not in fields:
        fields["source_links"] = {"value": [c["url"] for c in listed], "state": "extracted", "source": f"channels the campaign page(s) list as the content to clip, read by the app on {today}"}
    if cp and found["campaign_page"] and found["campaign_page"].get("marketplace_id"):          # keep a dated record of what the public page said (and of a failed read)
        if cp["state"] == "ok":
            obs = LS.record(session, camp.id, url=found["campaign_page"]["url"], ok=True, title=cp.get("title", ""), text=cp["text"])
            for k, v in LS.listing_fields(obs["listing"], "public_listing", f"public campaign page, read by the app on {today}").items():
                if k not in fields or fields[k]["state"] == "public_listing":
                    fields[k] = v
        else:
            LS.record(session, camp.id, url=found["campaign_page"]["url"], ok=False, error_code=cp["state"], error=cp.get("detail", ""))
    if fields:
        rv, conflicts = R.add_version(session, camp.id, fields, actor="import", brief_text="\n\n".join(brief_all) if brief_all else None, reason="intake from pasted links")
    third = other_creators_clips(cp.get("raw", "")) if cp and cp["state"] == "ok" else 0
    for c in listed:
        _add_lead(session, camp.id, c, "campaign page" if cp and cp["state"] == "ok" else "pasted", eligibility="listed_channel" if c in listed else "unknown")
    leads_added = []
    for v in found["videos"]:
        leads_added.append(add_video(session, camp.id, v, fetcher=fetcher, found_in="pasted"))
    for a in found["assets"]:
        leads_added.append(_add_lead(session, camp.id, a, "pasted", status="candidate", eligibility="unknown", label=a.get("filename")))
    for sh in found["shared"]:
        leads_added.append(_add_lead(session, camp.id, sh, "pasted", status="needs_file", eligibility="unknown", label=sh["platform"] + " file"))
    if third:
        session.add(M.AuditEvent(actor="import", action="intake.third_party_clips_seen", subject_type="campaign", subject_id=camp.id, data_json=json.dumps({"count": third})))
    report = build_report(session, camp, pages={k: ({"url": found[k]["url"], "state": v["state"], "detail": v.get("detail", "")} if v else None) for k, v in (("campaign_page", cp), ("brief_page", bp))},
                          requested={"campaign_page": bool(found["campaign_page"]), "brief_page": bool(found["brief_page"]), "pasted_text": bool((brief_text or "").strip())},
                          suggestion=suggestion, third_party=third, reference=ref, conflicts=conflicts, problems=found["problems"])
    session.add(M.CampaignIntake(id=new_id("itk"), campaign_id=camp.id, report_json=json.dumps(report, default=str)))
    audit(session, "campaign.intake", "campaign", camp.id, {"created": created, "pages": {k: (v or {}).get("state") for k, v in reads.items()}})
    session.flush()
    return {"campaign_id": camp.id, "created": created, "existing": not created, "report": report}


# ---------------------------------------------------------------------------------------------------------------------------- video and asset leads
def oembed(video_url: str, fetcher=IN.default_fetcher) -> dict:
    """YouTube's public oEmbed answers with the title and the channel of one exact video. It is an official public endpoint; nothing is downloaded."""
    q = "https://www.youtube.com/oembed?format=json&url=" + re.sub(r"[^A-Za-z0-9:/._?=&%-]", "", video_url)
    rd = read_json(q, fetcher, {OEMBED_HOST})
    return rd


def read_json(url: str, fetcher, hosts) -> dict:
    p = urlsplit(url)
    if p.scheme != "https" or (p.hostname or "").lower() not in hosts:
        return {"state": "not_allowed"}
    try:
        status, headers, body = fetcher(url, IN.TIMEOUT, 200_000)
    except (OSError, TimeoutError, ssl.SSLError, IN.IntakeError) as e:
        return {"state": "unreachable", "detail": f"{type(e).__name__}"}
    if status == 404 or status == 400:
        return {"state": "not_found", "detail": "The platform says there is no public video at that address."}
    if status in (401, 403):
        return {"state": "gated", "detail": "The video is private, restricted or not offered publicly."}
    if status != 200:
        return {"state": "http_error", "detail": f"status {status}"}
    try:
        return {"state": "ok", "data": json.loads(body.decode("utf-8", errors="replace"))}
    except ValueError:
        return {"state": "empty"}


def _handle_of(author_url: str) -> str:
    segs = [x for x in urlsplit(author_url or "").path.split("/") if x]
    return (segs[0] if segs else "").lower()


def add_video(session, campaign_id: str, c: dict, *, fetcher=IN.default_fetcher, found_in="pasted") -> M.SourceLead:
    """A specific video link becomes a candidate. For YouTube its public oEmbed tells which channel posted it, so the app can say whether it is on a channel the campaign lists."""
    detail, label, eligibility, status = {}, c["url"], "unverified", "needs_file"
    if c.get("platform") == "YouTube":
        r = oembed(c["url"], fetcher)
        if r["state"] == "ok":
            d = r["data"]
            label = d.get("title") or label
            detail = {"title": d.get("title"), "channel": d.get("author_name"), "channel_url": d.get("author_url"), "thumbnail_url": d.get("thumbnail_url"), "checked": "YouTube public oEmbed"}
            listed = {_handle_of(l.url) for l in session.execute(select(M.SourceLead).where(M.SourceLead.campaign_id == campaign_id, M.SourceLead.kind == "channel")).scalars()}
            eligibility = "listed_channel" if _handle_of(d.get("author_url", "")) in listed and listed else "not_listed"
        else:
            detail = {"lookup": r["state"], "note": r.get("detail", "")}
    row = _add_lead(session, campaign_id, c, found_in, kind="video", status=status, eligibility=eligibility, label=label[:200], detail=detail)
    return row


def add_lead_url(session, campaign_id: str, url: str, fetcher=IN.default_fetcher) -> M.SourceLead:
    if not session.get(M.Campaign, campaign_id):
        raise IN.IntakeError("No such campaign.", "not_found")
    c = classify(url)
    if not c["ok"] or c["kind"] in ("unknown", "campaign_page", "brief_page"):
        raise IN.IntakeError(c.get("problem") or "That link is not a channel, a video or a media file. Paste the exact video link, or a direct link to a media file.", "bad_link")
    if c["kind"] == "video":
        return add_video(session, campaign_id, c, fetcher=fetcher)
    if c["kind"] == "channel":
        return _add_lead(session, campaign_id, c, "pasted", eligibility="unknown")
    if c["kind"] == "direct_asset":
        return _add_lead(session, campaign_id, c, "pasted", status="candidate", label=c.get("filename"))
    return _add_lead(session, campaign_id, c, "pasted", status="needs_file", label=c["platform"] + " file")


def acquire_direct_asset(session, settings, lead_id: str, confirm_campaign_supplied: bool, stream=None, prober=None) -> M.Source:
    """Fetch ONE direct media link, once, after the owner states the campaign supplied it for clipping. https only, public addresses only, size-capped, hashed. The result is registered
    as a source that is NOT authorised: the owner's authorisation note is a separate step."""
    from . import production as PR
    lead = session.get(M.SourceLead, lead_id)
    if not lead or lead.kind != "direct_asset":
        raise IN.IntakeError("That lead is not a direct media link.", "bad_lead")
    if not confirm_campaign_supplied:
        raise IN.IntakeError("Confirm that the campaign supplied this file for clipping before the app fetches it.", "confirm_required")
    p = urlsplit(lead.url)
    if p.scheme != "https":
        raise IN.IntakeError("Only https links are fetched.", "bad_url")
    if stream is None:
        stream = _default_stream
    dest_dir = settings.data_dir / "sources" / lead.id
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(p.path).name) or "asset.mp4"
    dest = dest_dir / name
    try:
        info = stream(lead.url, dest, MAX_ASSET_BYTES)
    except IN.IntakeError:
        raise
    except Exception as e:
        raise IN.IntakeError(f"The file could not be fetched ({type(e).__name__}). Nothing was saved.", "fetch_failed")
    kw = {"prober": prober} if prober else {}
    src = PR.register_source(session, lead.campaign_id, str(dest), title=lead.label or name, origin_url=lead.url, **kw)
    lead.status, lead.source_id, lead.eligibility = "acquired", src.id, "campaign_supplied"
    lead.detail_json = json.dumps({**json.loads(lead.detail_json or "{}"), "fetched": info, "owner_confirmed_campaign_supplied": True})
    audit(session, "source.lead_fetched", "source_lead", lead.id, {"url": lead.url, "bytes": info.get("bytes"), "sha256": info.get("sha256")})
    session.flush()
    return src


def _default_stream(url: str, dest: Path, cap: int) -> dict:
    """One GET, no redirects, public addresses only, video content only, size-capped. Written to a temp name and moved only when complete."""
    from http.client import HTTPSConnection
    p = urlsplit(url)
    IN._public_ip(p.hostname)
    conn = HTTPSConnection(p.hostname, 443, timeout=30, context=ssl.create_default_context())
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        conn.request("GET", p.path + (("?" + p.query) if p.query else ""), headers={"User-Agent": "clip-operations-local/1.0 (owner-triggered, single request)"})
        r = conn.getresponse()
        if r.status != 200:
            raise IN.IntakeError(f"The server answered status {r.status}; nothing was saved.", "http_status")
        ctype = r.getheader("content-type", "")
        if not (ctype.startswith("video/") or ctype in ("application/octet-stream", "binary/octet-stream")):
            raise IN.IntakeError("The link did not serve a video file.", "bad_content")
        h, n = hashlib.sha256(), 0
        with open(tmp, "wb") as f:
            for chunk in iter(lambda: r.read(1 << 20), b""):
                n += len(chunk)
                if n > cap:
                    raise IN.IntakeError("The file is larger than the size limit; nothing was saved.", "too_large")
                h.update(chunk)
                f.write(chunk)
        tmp.replace(dest)
        return {"bytes": n, "sha256": h.hexdigest(), "content_type": ctype}
    finally:
        conn.close()
        if tmp.exists():
            tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------------------------------------------------------------------- report
def lead_dict(l: M.SourceLead) -> dict:
    return {"id": l.id, "kind": l.kind, "platform": l.platform, "url": l.url, "label": l.label, "status": l.status, "eligibility": l.eligibility, "detail": json.loads(l.detail_json or "{}"),
            "found_in": l.found_in, "source_id": l.source_id}


def build_report(session, camp: M.Campaign, *, pages=None, requested=None, suggestion=None, third_party=0, reference=None, conflicts=None, problems=None) -> dict:
    leads = [lead_dict(l) for l in session.execute(select(M.SourceLead).where(M.SourceLead.campaign_id == camp.id).order_by(M.SourceLead.created_at, M.SourceLead.id)).scalars()]
    srcs = list(session.execute(select(M.Source).where(M.Source.campaign_id == camp.id)).scalars())
    summ = R.summary(session, camp.id)
    rows = {r["field"]: r for r in summ["rows"]}
    rules = []
    labels = {"logos_allowed": "Logos", "ai_generated_allowed": "AI-generated content", "required_hashtags": "Required hashtags", "source_scope": "What may be clipped", "must_feature": "Must feature",
              "min_views": "Minimum qualifying views", "platforms": "Platforms", "audience_rule": "Audience", "thumbnail_rules": "Thumbnails", "prohibited": "Not allowed",
              "submission_window_minutes": "Submit within (minutes of posting)", "pay_rate_per_1k_usd": "Pay per 1,000 views (USD)", "max_payout_usd": "Maximum payout (USD)", "min_payout_usd": "Minimum payout (USD)",
              "budget_total_usd": "Budget (USD)", "budget_left_usd": "Budget left (USD)"}
    for k, lab in labels.items():
        r = rows.get(k)
        if r and r["state"] != "unknown" and r["value"] is not None:
            v = r["value"]
            if k == "logos_allowed":
                v = "Not allowed" if v is False else "Allowed"
            if k == "ai_generated_allowed":
                v = "Not allowed" if v is False else "Allowed"
            rules.append({"field": k, "label": lab, "value": v, "state": r["state"], "source": r["source"]})
    brief_ok = bool((pages or {}).get("brief_page") and pages["brief_page"]["state"] == "ok") or bool(requested and requested.get("pasted_text"))
    prev_ok = bool(summ["has_brief"])
    # the smallest next action, in the order the owner has to do things
    has_file = any(s for s in srcs)
    authorised = any(s.authorized for s in srcs)
    channels = [l for l in leads if l["kind"] == "channel"]
    videos = [l for l in leads if l["kind"] in ("video", "direct_asset", "shared_file") and l["status"] != "acquired"]
    if not (brief_ok or prev_ok):
        nxt = {"code": "paste_requirements", "text": "The rules could not be read. Paste the requirements link, or paste the brief text, and the campaign's rules will be filled in."}
    elif not has_file and not videos and channels:
        nxt = {"code": "paste_video", "text": "Paste one exact video link from a listed channel (or choose a file you are authorised to use). A channel is where to look; it is not a video the app can produce from."}
    elif not has_file and videos:
        d = videos[0]
        if d["kind"] == "direct_asset":
            nxt = {"code": "fetch_asset", "text": "This is a direct media link. If the campaign supplied it for clipping, confirm that and the app fetches it once."}
        else:
            nxt = {"code": "provide_file", "text": "The app does not download from video platforms or drive links. Save a copy you are permitted to use, then enter its file path here."}
    elif not has_file:
        nxt = {"code": "paste_video", "text": "Paste one exact video link, a direct media link, or the path of a file you are authorised to use."}
    elif not authorised:
        nxt = {"code": "authorise", "text": "A file is registered but not confirmed as authorised. Say where it came from and why it is authorised for this campaign."}
    else:
        nxt = {"code": "ready", "text": "Source is registered and authorised. Check readiness, then start production."}
    return {"campaign": {"id": camp.id, "name": camp.name, "url": camp.url}, "pages": pages or {}, "requested": requested or {}, "suggest_requirements_url": suggestion,
            "rules": rules, "requirement_version": summ["version"], "leads": leads, "sources": [{"id": s.id, "title": s.title, "authorized": bool(s.authorized)} for s in srcs],
            "third_party_clips_seen": third_party, "reference_materials": reference, "conflicts": conflicts or [], "problems": problems or [], "next": nxt,
            "notes": ["Pages are read once, publicly, like opening them in a browser. The app never signs in, joins a campaign, uses cookies, or downloads from a video platform."]
                     + ([f"{third_party} finished clips by other creators appear on the campaign page as examples. They are their work, not source footage, and are never used."] if third_party else [])
                     + (["The campaign's reference materials are visible only after joining, so the app cannot see them. If they include source footage, download it yourself with the site's own button and enter its path here."] if reference and not reference["visible"] else [])}


def latest_report(session, campaign_id: str) -> dict | None:
    camp = session.get(M.Campaign, campaign_id)
    if not camp:
        return None
    row = session.execute(select(M.CampaignIntake).where(M.CampaignIntake.campaign_id == campaign_id).order_by(M.CampaignIntake.created_at.desc(), M.CampaignIntake.id.desc())).scalars().first()
    base = json.loads(row.report_json) if row else {}
    live = build_report(session, camp, pages=base.get("pages"), requested=base.get("requested"), suggestion=base.get("suggest_requirements_url"), third_party=base.get("third_party_clips_seen", 0),
                        reference=base.get("reference_materials"), conflicts=base.get("conflicts"), problems=base.get("problems"))
    live["at"] = row.created_at.isoformat() if row else None
    live["has_intake"] = bool(row)
    return live
