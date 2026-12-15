"""Campaign requirements as immutable, provenance-tagged versions.

States (every field has one): public_listing (read from the public page), extracted (read from text by the app, not yet confirmed), owner_confirmed (the owner checked it
against the real brief), owner_preference (the owner's own preference, never a campaign rule), unknown (not stated anywhere). Imports and refreshes can add information and
report disagreements; they can never overwrite an owner-confirmed value or erase an earlier version."""
from __future__ import annotations
import hashlib, json
from datetime import datetime, timezone
from sqlalchemy import select
from . import models as M
from .settings import PROJECT_ROOT

STATES = ("public_listing", "extracted", "owner_confirmed", "owner_preference", "unknown")
FIELDS = {
    "pay_rate_per_1k_usd": "Pay per 1,000 valid views (USD)", "max_payout_usd": "Maximum payout per clip (USD)", "min_views": "Minimum qualifying views", "min_payout_usd": "Minimum payout (USD)",
    "min_engagement_pct": "Minimum engagement rate (%)", "engagement_formula": "How engagement is counted", "geo_requirement": "Audience country requirement",
    "prohibited": "Prohibited", "source_links": "Authorised source links", "watermark_handles": "Watermark handle per platform", "watermark_files": "Watermark image per platform (PNG paths)", "required_hashtags": "Required hashtags",
    "credit": "Credit line", "platform_ctas": "Platform call to action", "disclosure_policy": "Paid-promotion disclosure", "preserve_paid_promotion_disclosures": "Keep paid-promotion disclosures",
    "platforms": "Platforms", "account_eligibility": "Eligible accounts", "submission_method": "How to submit", "posts_must_stay_public": "Posts must stay public",
    "duration_min_s": "Minimum clip length (s)", "duration_max_s": "Maximum clip length (s)", "submission_window_minutes": "Submission window after posting (min)",
    "headline_required": "On-screen headline required", "music_allowed": "Music or sound effects allowed", "caption_style_required": "Caption style required",
    "budget_total_usd": "Campaign budget (USD)", "budget_left_usd": "Budget left (USD, as last seen)",
    "source_scope": "What may be clipped", "must_feature": "Videos must feature", "logos_allowed": "Logos allowed on the video", "ai_generated_allowed": "AI-generated content allowed",
    "audience_rule": "Audience rule", "thumbnail_rules": "Thumbnail rules",
    "disclosure_wording": "Paid-promotion wording (your choice)", "watermark_rule": "Watermark rule (required, optional or prohibited, per platform)",
    "platform_rates": "Rate and limits per platform", "pay_by_country": "Pay by viewer country", "draft_preapproval_required": "Draft must be preapproved before posting",
}
STANDARD_WINDOW_MINUTES = 30
STANDARD_WINDOW_SOURCE = ("Content Rewards standard submission window, stated by the owner (app/docs/content-ops/content-rewards-policy.md); the owner applied it to this campaign. "
                          "The app has not verified it against a Content Rewards document; a campaign's own brief overrides it.")
IMPORTANT_UNKNOWNS = ("duration_min_s", "duration_max_s", "submission_window_minutes", "headline_required", "music_allowed")


def _norm(v):
    """400 and 400.0 are the same value; compare numbers that way (stored forms are untouched)."""
    if isinstance(v, bool): return v
    if isinstance(v, float) and v.is_integer(): return int(v)
    if isinstance(v, dict): return {k: _norm(x) for k, x in v.items()}
    if isinstance(v, list): return [_norm(x) for x in v]
    return v


def _same(a, b) -> bool:
    return _canon(_norm(a)) == _canon(_norm(b))


def _canon(v) -> str:
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def current(session, campaign_id: str) -> M.RequirementVersion | None:
    return session.execute(select(M.RequirementVersion).where(M.RequirementVersion.campaign_id == campaign_id).order_by(M.RequirementVersion.number.desc())).scalars().first()


def fields_of(rv: M.RequirementVersion | None) -> dict:
    return json.loads(rv.fields_json) if rv else {}


def confirmed(session, campaign_id: str, field: str):
    f = fields_of(current(session, campaign_id)).get(field)
    return f["value"] if f and f["state"] == "owner_confirmed" and f["value"] is not None else None


def stated(session, campaign_id: str, field: str):
    """The value the campaign's rules state, in any provenance state except unknown (used only for restrictions: a rule read from the brief is applied even before the owner confirms it)."""
    f = fields_of(current(session, campaign_id)).get(field)
    return f["value"] if f and f.get("state") != "unknown" else None


def add_version(session, campaign_id: str, changes: dict, *, actor: str, brief_text: str | None = None, reason: str = ""):
    """Add a version holding the merged fields. actor is 'owner' (may change anything) or 'import' / 'refresh' (may not overwrite owner-confirmed or owner-preference values).
    Returns (version, conflicts). If nothing differs, no version is created and the current one is returned."""
    for k, v in changes.items():
        if k not in FIELDS:
            raise ValueError(f"unknown requirement field: {k}")
        if v.get("state") not in STATES:
            raise ValueError(f"unknown provenance state for {k}: {v.get('state')}")
        if k == "disclosure_wording" and v["state"] != "unknown":
            from . import disclosure as _D
            v["value"] = _D.validate_choice(v.get("value"))
    prev = current(session, campaign_id)
    merged = dict(fields_of(prev))
    conflicts, changed = [], False
    for k, v in changes.items():
        old = merged.get(k)
        if actor != "owner" and old and old["state"] in {"owner_confirmed", "owner_preference"}:
            if not _same(old["value"], v["value"]) and v["state"] != "unknown":
                conflicts.append({"field": k, "kept": old["value"], "observed": v["value"]})
            continue
        if old and _same(old["value"], v["value"]) and old["state"] == v["state"]:
            continue
        merged[k] = {"value": v["value"], "state": v["state"], "source": v.get("source", ""), "at": _now()}
        changed = True
    brief_changed = brief_text is not None and (not prev or hashlib.sha256(brief_text.encode()).hexdigest() != prev.brief_sha256)
    if prev and not changed and not brief_changed:
        return prev, conflicts
    number = (prev.number + 1) if prev else 1
    text = brief_text if brief_text is not None else (prev.brief_text if prev else None)
    rv = M.RequirementVersion(id=f"rqv_{hashlib.sha1((campaign_id + str(number)).encode()).hexdigest()[:10]}", campaign_id=campaign_id, number=number, fields_json=_canon(merged),
                              brief_text=text, brief_sha256=hashlib.sha256(text.encode()).hexdigest() if text else None, reason=reason)
    session.add(rv)
    session.add(M.AuditEvent(actor=actor, action="requirements.version", subject_type="campaign", subject_id=campaign_id, data_json=_canon({"number": number, "reason": reason, "conflicts": conflicts})))
    session.flush()
    if prev:
        flag_packages(session, campaign_id, rv)
    return rv, conflicts


def flag_packages(session, campaign_id: str, rv: M.RequirementVersion) -> int:
    """Packages made under an older requirement version are marked for revalidation. They are never edited, and nothing already posted is touched."""
    n = 0
    for p in session.execute(select(M.PostingPackage).where(M.PostingPackage.campaign_id == campaign_id, M.PostingPackage.status == "ready")).scalars():
        if p.requirement_version_id != rv.id and not p.needs_revalidation:
            p.needs_revalidation = True
            n += 1
    return n


def summary(session, campaign_id: str) -> dict:
    rv = current(session, campaign_id)
    f = fields_of(rv)
    rows = [{"field": k, "label": label, **(f.get(k) or {"value": None, "state": "unknown", "source": "", "at": None})} for k, label in FIELDS.items()]
    return {"version": rv.number if rv else None, "version_id": rv.id if rv else None, "rows": rows, "has_brief": bool(rv and rv.brief_text),
            "missing": [r["label"] for r in rows if r["field"] in IMPORTANT_UNKNOWNS and r["state"] == "unknown"], "created_at": rv.created_at.isoformat() if rv else None}


# ---------------------------------------------------------------------------------------------------------------------------- Serhant reference
SERHANT_BRIEF = PROJECT_ROOT / "campaigns" / "serhant-insidedeal" / "brief" / "official-brief-2026-12-14.md"
_BRIEF = "official brief 2026-12-14 (owner's transcription)"


def seed_reference(session, campaign_id: str):
    """The Serhant reference campaign: values the brief states, tagged owner_confirmed (the owner transcribed them); everything it does NOT state stays unknown."""
    c = session.get(M.Campaign, campaign_id)
    if not c or c.key != "serhant-insidedeal":
        return current(session, campaign_id)
    own = lambda v, src=_BRIEF: {"value": v, "state": "owner_confirmed", "source": src}
    unk = lambda note: {"value": None, "state": "unknown", "source": note}
    ch = {
        "pay_rate_per_1k_usd": own(1.25), "max_payout_usd": own(400), "min_views": own(2000), "min_payout_usd": own(2.5), "min_engagement_pct": own(0.8),
        "engagement_formula": own("(likes + comments) / views x 100; only likes and comments count"),
        "geo_requirement": own({"platform": "Instagram", "min_share_pct": 40, "countries": ["US", "CA", "AU", "UK"]}),
        "prohibited": own(["AI-generated footage", "purchased views or engagement", "bots", "paid boosts or promotions"]),
        "source_links": own(["https://youtu.be/5nNJtvwZYPo?si=lVneSFbS6445sB0k", "https://drive.google.com/file/d/1glTrGbI_bcBmnQ1nrG937jTjr_9hycmW/view?usp=drive_link"]),
        "watermark_handles": own({"Instagram": "@insidedealpodcast", "YouTube": "@InsideDealPodcast", "TikTok": "@insidedealhq"}),
        "required_hashtags": own(["#TheInsideDeal", "#SamSchneider"]), "credit": own("The Inside Deal"),
        "platform_ctas": own({"YouTube": "Watch the full Ryan Serhant episode on The Inside Deal's YouTube channel"}),
        "preserve_paid_promotion_disclosures": own(True),
        "disclosure_policy": {"value": "On-screen '#ad · paid promotion' for the first 3 seconds and the caption starts with #ad", "state": "owner_preference",
                              "source": "project default decision, not a campaign requirement (the brief only says to preserve applicable disclosures)"},
        "platforms": own(["TikTok", "Instagram", "YouTube"]),
        "account_eligibility": own("Podcast niche pages, entrepreneur niche pages and pages dedicated to The Inside Deal; no minimum follower count stated"),
        "submission_method": own("TikTok and YouTube: submit the post link through Content Rewards. Instagram: submit the Reel link through Content Rewards and upload a screen recording of the Reel with its analytics through the official form"),
        "posts_must_stay_public": own(True),
        "duration_min_s": unk("not stated in the brief"), "duration_max_s": unk("not stated in the brief"), "submission_window_minutes": unk("not stated in the brief"),
        "headline_required": unk("not stated in the brief"), "music_allowed": unk("neither permitted nor prohibited in the brief; absence of a prohibition is not clearance"),
        "caption_style_required": unk("not stated in the brief"),
        "budget_total_usd": {"value": 5000, "state": "public_listing", "source": "public campaign page, read 2026-12-13"},
        "budget_left_usd": {"value": 1661.02, "state": "public_listing", "source": "public campaign page, read 2026-12-13 (changes quickly; refresh to update)"},
    }
    text = SERHANT_BRIEF.read_text(encoding="utf-8") if SERHANT_BRIEF.exists() else None
    prev = current(session, campaign_id)
    if prev:
        return prev
    rv, _ = add_version(session, campaign_id, ch, actor="owner", brief_text=text, reason="reference campaign seeded from the owner's brief transcription")
    return rv
