"""Rights-tracked asset library and manual trend references.

Principles (brief sections 9-13, 36): rights are explicit and default to UNKNOWN; the LICENCE and the CAMPAIGN are evaluated independently; an asset that exists locally is not
thereby authorised; a trend reference is not an asset and can never be rendered; hashes and rights are re-checked before use. Nothing here fetches, downloads or rips media.
"""
from __future__ import annotations
import hashlib, json, re, subprocess
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse
from sqlalchemy import select
from . import models as M, services as S
from .settings import PROJECT_ROOT, Settings

META_SOUND_ORIGIN = "meta_sound_collection"
REMOVED_FROM_LIBRARY = "[removed from library]"
META_DESTINATIONS = {"instagram", "facebook"}


def platform_problem(a, platform):
    if a.origin == META_SOUND_ORIGIN and (platform or "").strip().lower() not in META_DESTINATIONS:
        return "Meta Sound Collection permits only a known Instagram or Facebook destination"
    return None


ASSET_TYPES = ("music", "sfx", "photo", "broll", "graphic", "overlay", "reaction", "campaign_asset", "watermark")
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".flac", ".ogg"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".webm"}
YES_NO = ("yes", "no", "unknown")
CLEARANCE = ("cleared", "not_cleared", "unknown", "prohibited")
EVIDENCE_KINDS = ("verified_current", "owner_observed", "previously_observed", "stylistic", "unknown")
EVIDENCE_LABEL = {"verified_current": "Verified current trend evidence", "owner_observed": "Owner-observed recommendation", "previously_observed": "Previously observed trend",
                  "stylistic": "Similar stylistic feel (not the trend itself)", "unknown": "Popularity unknown"}
PLATFORM_HOSTS = ("instagram.com", "tiktok.com", "youtube.com", "youtu.be", "facebook.com")


class AssetError(Exception):
    def __init__(self, code: str, message: str, **detail):
        super().__init__(message); self.code, self.message, self.detail = code, message, detail


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def resolve_path(a: M.Asset, settings: Settings | None = None) -> Path:
    p = Path(a.file_path)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


def media_roots(settings: Settings) -> list[Path]:
    return [(PROJECT_ROOT / "assets").resolve(), (settings.data_dir / "assets").resolve()]


def ffprobe_duration(p: Path) -> float | None:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True, timeout=30)
        return round(float(r.stdout.strip()), 3)
    except Exception:
        return None


# ------------------------------------------------------------------------------------------------------------------- rights evaluation
def current_clearance(session, asset_id: str, campaign_id: str | None) -> dict:
    if not campaign_id:
        return {"status": "unknown", "evidence": "", "at": None}
    row = session.execute(select(M.AssetClearance).where(M.AssetClearance.asset_id == asset_id, M.AssetClearance.campaign_id == campaign_id)
                          .order_by(M.AssetClearance.created_at.desc(), M.AssetClearance.id.desc())).scalars().first()
    return {"status": row.status, "evidence": row.evidence, "at": row.created_at.isoformat()} if row else {"status": "unknown", "evidence": "", "at": None}


def evaluate(a: M.Asset, clearance: dict, settings: Settings | None = None, *, check_file: bool = True) -> dict:
    """What may be done with this asset for this campaign.
    render_allowed  - may be mixed into a LOCAL experiment (clearly labelled): the licence is known, evidenced, and permits synchronisation and modification, and the file is intact.
    publication_ok  - may remain in a version that goes to Ready to Post: render_allowed AND commercial use confirmed AND no unmet attribution AND not expired AND the owner confirmed
                      the record AND the campaign clearance is 'cleared'.
    An unknown licence blocks rendering outright; an unknown campaign permission only blocks publication."""
    lic, pub = [], []
    hash_ok = None
    if check_file:
        p = resolve_path(a, settings)
        if not p.is_file():
            lic.append("the file is missing")
            hash_ok = False
        else:
            hash_ok = sha256_file(p) == a.sha256
            if not hash_ok:
                lic.append("the file no longer matches its recorded hash")
    if not (a.license_name or "").strip():
        lic.append("the licence is not recorded")
    if not (a.license_evidence or "").strip() and a.origin != "original":
        lic.append("no licence evidence is retained")
    if a.origin == "original" and not (a.creation_method or "").strip():
        lic.append("an original asset needs its creation method recorded")
    if a.sync_permission != "yes":
        lic.append("synchronisation (use with video) is " + ("not permitted" if a.sync_permission == "no" else "not confirmed"))
    if a.modification_permission != "yes":
        lic.append("editing and modification is " + ("not permitted" if a.modification_permission == "no" else "not confirmed"))
    if a.expires_at:
        try:
            if date.fromisoformat(a.expires_at[:10]) < date.today():
                lic.append("the licence has expired")
        except ValueError:
            lic.append("the expiry date is unreadable")
    render_allowed = not lic
    if a.commercial_use != "yes":
        pub.append("commercial use is " + ("not permitted" if a.commercial_use == "no" else "not confirmed"))
    if a.attribution_required == "yes":
        pub.append("attribution is required and must be added to the post")
    elif a.attribution_required != "no":
        pub.append("whether attribution is required is not confirmed")
    if not a.owner_confirmed:
        pub.append("you have not confirmed this record")
    if a.use_scope != "publication":
        pub.append("marked for local experiments only")
    cs = clearance.get("status", "unknown")
    if cs == "prohibited":
        pub.append("the campaign prohibits it")
    elif cs == "not_cleared":
        pub.append("the campaign has not cleared it")
    elif cs != "cleared":
        pub.append("the campaign's permission is unknown")
    publication_ok = render_allowed and not pub
    state = ("blocked" if not render_allowed else "publication_ok" if publication_ok else "local_preview_only")
    return {"state": state, "render_allowed": render_allowed, "publication_ok": publication_ok, "hash_ok": hash_ok, "license_problems": lic, "publication_problems": pub, "campaign_status": cs,
            "label": {"blocked": "Cannot be used: licence not usable", "local_preview_only": "Local preview only: not cleared for posting", "publication_ok": "Cleared for this campaign"}[state]}


def require_renderable(session, settings: Settings, asset_id: str, campaign_id: str | None, *, purpose: str = "preview", allow_archived: bool = False) -> M.Asset:
    """Gate used before an asset is rendered into anything. purpose: preview (local experiment) or publication (a version that may be handed over)."""
    a = session.get(M.Asset, asset_id)
    if not a:
        raise AssetError("not_found", "No such asset.")
    if a.archived_at and not allow_archived:
        raise AssetError("asset_archived", "This asset is archived and is not offered for new edits" + (f" ({a.archive_reason})" if a.archive_reason else "") + ". Restore it first if you want it back.")
    ev = evaluate(a, current_clearance(session, asset_id, campaign_id), settings)
    if not ev["render_allowed"]:
        raise AssetError("asset_blocked", "This asset cannot be used: " + "; ".join(ev["license_problems"]) + ".", problems=ev["license_problems"])
    if purpose == "publication" and not ev["publication_ok"]:
        raise AssetError("asset_not_cleared", "This asset is not cleared for posting: " + "; ".join(ev["publication_problems"]) + ".", problems=ev["publication_problems"])
    return a


# ------------------------------------------------------------------------------------------------------------------------- registration
def _yn(v, field):
    v = "unknown" if v is None else ("yes" if v is True else "no" if v is False else str(v).lower())
    if v not in YES_NO:
        raise AssetError("invalid", f"{field} must be yes, no or unknown")
    return v


def register_asset(session, settings: Settings, *, type: str, title: str, path: str, **f) -> tuple[M.Asset, bool]:
    """Register a LOCAL file. Returns (asset, created). The same file (hash) is never registered twice. A platform page or audio reference is not an asset."""
    if type not in ASSET_TYPES:
        raise AssetError("invalid", f"asset type must be one of {', '.join(ASSET_TYPES)}")
    if not title.strip():
        raise AssetError("invalid", "give the asset a title")
    if re.match(r"^[a-z][a-z0-9+.-]*://", path or "", re.I):
        raise AssetError("not_a_file", "An asset must be a local file. A link to a platform page or sound is a trend reference, not renderable media. Register a file you are authorised to use.")
    su = f.get("source_url") or ""
    if su and any((urlparse(su).hostname or "").endswith(h) for h in PLATFORM_HOSTS) and not f.get("allow_platform_source"):
        raise AssetError("platform_source", "Media taken from a social platform page cannot be registered as an asset. Add it as a trend reference instead.")
    if f.get("origin") == META_SOUND_ORIGIN and not f.get("allow_platform_source"):
        raise AssetError("invalid", "Use the dedicated Meta Sound Collection import.")
    p = Path(path)
    if not p.is_file():
        raise AssetError("missing_file", f"No file at {path}.")
    ext = p.suffix.lower()
    allowed = AUDIO_EXT if type in ("music", "sfx") else IMAGE_EXT | VIDEO_EXT if type in ("photo", "graphic", "overlay", "watermark", "broll", "reaction", "campaign_asset") else set()
    if ext not in allowed:
        raise AssetError("bad_format", f"A {type} asset must be one of {', '.join(sorted(allowed))}.")
    h = sha256_file(p)
    dup = session.execute(select(M.Asset).where(M.Asset.sha256 == h)).scalars().first()
    if dup:
        return dup, False
    a = M.Asset(id=S.new_id("ast"), type=type, title=title.strip()[:160], file_path=str(p.resolve()), sha256=h, bytes=p.stat().st_size, format=ext.lstrip("."), duration_s=f.get("verified_duration") or (ffprobe_duration(p) if type in ("music", "sfx", "broll", "reaction") else None),
                creator=f.get("creator"), source_url=su or None, source_ref=f.get("source_ref"), acquired_at=f.get("acquired_at") or date.today().isoformat(), origin=f.get("origin", "third_party"),
                creation_method=f.get("creation_method"), license_name=f.get("license_name"), license_source=f.get("license_source"), license_evidence=f.get("license_evidence"),
                commercial_use=_yn(f.get("commercial_use"), "commercial_use"), sync_permission=_yn(f.get("sync_permission"), "sync_permission"),
                modification_permission=_yn(f.get("modification_permission"), "modification_permission"), attribution_required=_yn(f.get("attribution_required"), "attribution_required"),
                attribution_text=f.get("attribution_text"), has_lyrics=_yn(f.get("has_lyrics"), "has_lyrics"), platform_scope=f.get("platform_scope"), geo_restrictions=f.get("geo_restrictions"), campaign_restrictions=f.get("campaign_restrictions"),
                content_id_info=f.get("content_id_info"), expires_at=f.get("expires_at"), owner_confirmed=bool(f.get("owner_confirmed", False)), use_scope=f.get("use_scope", "experiment"),
                mood=f.get("mood"), purposes_json=json.dumps(f.get("purposes") or []), notes=f.get("notes") or "", last_verified_at=None)
    session.add(a)
    S.audit(session, "asset.registered", "asset", a.id, {"type": type, "sha256": h, "title": a.title})
    session.flush()
    return a, True


def set_clearance(session, asset_id: str, campaign_id: str, status: str, evidence: str = "") -> M.AssetClearance:
    if status not in CLEARANCE:
        raise AssetError("invalid", f"clearance must be one of {', '.join(CLEARANCE)}")
    if status == "cleared" and not (evidence or "").strip():
        raise AssetError("evidence_required", "Say where the campaign permits this asset (a brief line, a message, a rule) so the clearance can be audited.")
    if not session.get(M.Asset, asset_id) or not session.get(M.Campaign, campaign_id):
        raise AssetError("not_found", "No such asset or campaign.")
    c = M.AssetClearance(id=S.new_id("acl"), asset_id=asset_id, campaign_id=campaign_id, status=status, evidence=(evidence or "")[:1000])
    session.add(c)
    S.audit(session, "asset.clearance", "asset", asset_id, {"campaign_id": campaign_id, "status": status})
    session.flush()
    return c


def verify_asset(session, settings: Settings, asset_id: str) -> dict:
    a = session.get(M.Asset, asset_id)
    p = resolve_path(a, settings)
    ok = p.is_file() and sha256_file(p) == a.sha256
    if ok:
        a.last_verified_at = M.now()
    S.audit(session, "asset.verified", "asset", asset_id, {"hash_ok": ok})
    return {"hash_ok": ok, "checked": M.now().isoformat()}


def remove_from_library(session, asset_id: str) -> M.Asset:
    """Delete from the visible library; file and historical evidence are never touched."""
    a = session.get(M.Asset, asset_id)
    if not a:
        raise AssetError("not_found", "No such asset.")
    if a.archive_reason != REMOVED_FROM_LIBRARY:
        a.archived_at = M.now().isoformat(timespec="seconds")
        a.archive_reason = REMOVED_FROM_LIBRARY
        S.audit(session, "asset.removed_from_library", "asset", asset_id, {"sha256": a.sha256})
    return a


def set_archived(session, asset_id: str, archived: bool, reason: str = "") -> M.Asset:
    """Hide (or restore) an asset. Nothing is deleted: the file, its hash, its rights record, its clearances and every version that used it are kept."""
    a = session.get(M.Asset, asset_id)
    if not a:
        raise AssetError("not_found", "No such asset.")
    if a.archive_reason == REMOVED_FROM_LIBRARY:
        raise AssetError("asset_removed", "This item was deleted from the library and is kept only for history.")
    if archived:
        a.archived_at, a.archive_reason = M.now().isoformat(timespec="seconds"), (reason or "").strip()[:300]
    else:
        a.archived_at = a.archive_reason = None
    S.audit(session, "asset.archived" if archived else "asset.restored", "asset", asset_id, {"reason": (reason or "")[:300], "sha256": a.sha256})
    return a


def update_asset(session, asset_id: str, patch: dict) -> M.Asset:
    a = session.get(M.Asset, asset_id)
    if not a:
        raise AssetError("not_found", "No such asset.")
    ok = {"title", "creator", "license_name", "license_source", "license_evidence", "commercial_use", "sync_permission", "modification_permission", "attribution_required", "attribution_text", "has_lyrics", "platform_scope",
          "geo_restrictions", "campaign_restrictions", "content_id_info", "expires_at", "owner_confirmed", "use_scope", "mood", "notes"}
    for k, v in patch.items():
        if k in ok:
            if k in ("commercial_use", "sync_permission", "modification_permission", "attribution_required", "has_lyrics"):
                v = _yn(v, k)
            if k == "use_scope" and v not in ("experiment", "publication"):
                raise AssetError("invalid", "use_scope must be experiment or publication")
            setattr(a, k, v)
        elif k == "purposes":
            a.purposes_json = json.dumps(v or [])
    S.audit(session, "asset.updated", "asset", asset_id, {"fields": sorted(patch)})
    return a


# ------------------------------------------------------------------------------------------------------------------------------ search
def asset_dict(session, settings: Settings, a: M.Asset, campaign_id: str | None = None, detail: bool = False) -> dict:
    cl = current_clearance(session, a.id, campaign_id)
    ev = evaluate(a, cl, settings)
    d = {"id": a.id, "type": a.type, "title": a.title, "creator": a.creator, "mood": a.mood, "purposes": json.loads(a.purposes_json or "[]"), "duration_s": a.duration_s, "format": a.format, "origin": a.origin,
         "sha256": a.sha256, "license_name": a.license_name, "use_scope": a.use_scope, "owner_confirmed": a.owner_confirmed, "rights": ev, "clearance": cl,
         "archived": bool(a.archived_at), "archived_at": a.archived_at, "archive_reason": a.archive_reason,
         "media_url": f"/media/assets/{a.id}" if a.type in ("music", "sfx", "photo", "graphic", "overlay", "watermark", "broll", "reaction") else None,
         "campaign_id": campaign_id}
    if detail:
        d.update(source_url=a.source_url, source_ref=a.source_ref, acquired_at=a.acquired_at, file_path=a.file_path, bytes=a.bytes, creation_method=a.creation_method, license_source=a.license_source,
                 license_evidence=a.license_evidence, commercial_use=a.commercial_use, sync_permission=a.sync_permission, modification_permission=a.modification_permission,
                 attribution_required=a.attribution_required, attribution_text=a.attribution_text, has_lyrics=a.has_lyrics, platform_scope=a.platform_scope, geo_restrictions=a.geo_restrictions,
                 campaign_restrictions=a.campaign_restrictions, content_id_info=a.content_id_info, expires_at=a.expires_at, last_verified_at=a.last_verified_at.isoformat() if a.last_verified_at else None, notes=a.notes,
                 clearances=[{"campaign_id": c.campaign_id, "status": c.status, "evidence": c.evidence, "at": c.created_at.isoformat()} for c in session.execute(
                     select(M.AssetClearance).where(M.AssetClearance.asset_id == a.id).order_by(M.AssetClearance.created_at, M.AssetClearance.id)).scalars()])
    return d


def search(session, settings: Settings, *, q: str | None = None, type: str | None = None, mood: str | None = None, purpose: str | None = None, rights: str | None = None,
           campaign_id: str | None = None, platform: str | None = None, archived: str = "hide") -> list[dict]:
    """archived: 'hide' (default: archived assets are not browsed or recommended), 'only', or 'include'."""
    out = []
    for a in session.execute(select(M.Asset).order_by(M.Asset.type, M.Asset.title)).scalars():
        if a.archive_reason == REMOVED_FROM_LIBRARY: continue
        if archived == "hide" and a.archived_at: continue
        if archived == "only" and not a.archived_at: continue
        if type and a.type != type: continue
        if mood and (a.mood or "").lower() != mood.lower(): continue
        d = asset_dict(session, settings, a, campaign_id)
        if purpose and not any(purpose.lower() in x.lower() for x in d["purposes"]): continue
        if rights and d["rights"]["state"] != rights: continue
        if platform and a.platform_scope and platform.lower() not in a.platform_scope.lower(): continue
        if q:
            hay = " ".join([a.title or "", a.creator or "", a.mood or "", a.notes or "", " ".join(d["purposes"]), a.license_name or ""]).lower()
            if not all(t in hay for t in q.lower().split()): continue
        out.append(d)
    return out


# ----------------------------------------------------------------------------------------------------------------------------- seeding
def seed_existing(session, settings: Settings, rights_dir: Path | None = None) -> dict:
    """Register the project's existing audio files from their tracked rights records (idempotent by file hash). Originals keep their creation method; third-party tracks keep their licence text."""
    rights_dir = rights_dir or (PROJECT_ROOT / "config" / "audio" / "rights")
    added, skipped, problems = [], [], []
    for jf in sorted(rights_dir.glob("*.json")):
        rec = json.loads(jf.read_text(encoding="utf-8"))
        files = rec.get("files") or {rec["id"]: {"file": rec.get("file"), "type": "music", "mood": rec.get("mood"), "purposes": []}}
        for name, fr in files.items():
            rel = fr.get("file")
            p = PROJECT_ROOT / rel if rel else None
            if not p or not p.is_file():
                problems.append(f"{jf.name}:{name}: file missing ({rel})")
                continue
            if fr.get("sha256") and sha256_file(p) != fr["sha256"]:
                problems.append(f"{jf.name}:{name}: hash does not match the record")
                continue
            orig = "none: synthesised" in (rec.get("source_url") or "") or "this project" in (rec.get("creator") or "")
            ev = (rec.get("license") or "") + (" | " + rec["verification"] if rec.get("verification") else "") + (" | content-id: " + rec["content_id_risk"] if rec.get("content_id_risk") else "")
            try:
                a, created = register_asset(
                    session, settings, type=fr.get("type") or ("sfx" if "sfx" in (rel or "") else "music"), title=fr.get("title") or rec.get("asset_name") or name.replace("_", " ").capitalize(), path=str(p),
                    creator=rec.get("creator"), source_url=None if orig else rec.get("source_url"), source_ref=("generated by " + (rec.get("creator") or "")) if orig else rec.get("download_url"),
                    acquired_at=rec.get("acquired"), origin="original" if orig else "third_party", creation_method=(fr.get("description") or "FFmpeg lavfi synthesis") if orig else None,
                    license_name=("Original work of this project (no third-party material)" if orig else (rec.get("license") or "").split(" (")[0]), license_source=rec.get("source_url"), license_evidence=ev,
                    commercial_use=rec.get("commercial_use"), sync_permission=rec.get("synchronization_allowed"), modification_permission=rec.get("modification_allowed", rec.get("synchronization_allowed")),
                    attribution_required=rec.get("attribution_required"), has_lyrics=rec.get("has_lyrics"), content_id_info=rec.get("content_id_risk"), mood=((fr.get("mood") or rec.get("mood") or "").split(" (")[0].strip() or None), purposes=fr.get("purposes") or [],
                    notes=" ".join(x for x in [fr.get("description"), (rec.get("mood") if "(" in (rec.get("mood") or "") else None), rec.get("listening_note")] if x), use_scope="experiment")
            except AssetError as e:
                problems.append(f"{jf.name}:{name}: {e.message}")
                continue
            (added if created else skipped).append(a.id)
    session.flush()
    return {"added": len(added), "skipped": len(skipped), "problems": problems}


def seed_broll(session, settings: Settings, rights_dir: Path | None = None) -> dict:
    """Register the project's authorised source-footage shots from their tracked records (idempotent by file hash). A shot is a verbatim excerpt of campaign footage; the record keeps where it came from."""
    rights_dir = rights_dir or (PROJECT_ROOT / "config" / "broll" / "rights")
    added, skipped, problems = [], [], []
    for jf in sorted(rights_dir.glob("*.json")) if rights_dir.is_dir() else []:
        rec = json.loads(jf.read_text(encoding="utf-8"))
        for name, fr in (rec.get("files") or {}).items():
            p = PROJECT_ROOT / fr["file"]
            if not p.is_file():
                problems.append(f"{jf.name}:{name}: file missing ({fr['file']}); run scripts/make_serhant_shots.py")
                continue
            if fr.get("sha256") and sha256_file(p) != fr["sha256"]:
                problems.append(f"{jf.name}:{name}: hash does not match the record")
                continue
            src = rec.get("source") or {}
            tags = list(fr.get("tags") or []) + [f"focus_x:{fr['focus_x']}", f"subject:{fr.get('subject', '')}"]
            try:
                a, created = register_asset(
                    session, settings, type="broll", title=fr.get("title") or name, path=str(p), creator=rec.get("creator"), source_url=None,
                    source_ref=f"excerpt {fr['source_start_s']}-{fr['source_end_s']} s of {src.get('file')} (sha256 {str(src.get('sha256'))[:16]}…)", acquired_at=rec.get("created"), origin="campaign_footage",
                    creation_method="verbatim excerpt of the campaign-supplied episode, cut with FFmpeg", license_name="Campaign-provided episode footage", license_source=src.get("evidence"),
                    license_evidence=(rec.get("license") or "") + " | " + (rec.get("provenance") or ""), commercial_use=rec.get("commercial_use"), sync_permission=rec.get("synchronization_allowed"),
                    modification_permission=rec.get("modification_allowed"), attribution_required=rec.get("attribution_required"), attribution_text=rec.get("attribution_text"), has_lyrics=rec.get("has_lyrics"),
                    campaign_restrictions=rec.get("restrictions"), mood=None, purposes=tags, notes=(fr.get("scene") or "") + (" " + rec["restrictions"] if rec.get("restrictions") else ""), use_scope="experiment")
            except AssetError as e:
                problems.append(f"{jf.name}:{name}: {e.message}")
                continue
            (added if created else skipped).append(a.id)
    session.flush()
    return {"added": len(added), "skipped": len(skipped), "problems": problems}


# --------------------------------------------------------------------------------------------------------------------- trend references
def _date(v: str | None, field: str) -> str | None:
    if not v:
        return None
    try:
        return date.fromisoformat(v[:10]).isoformat()
    except ValueError:
        raise AssetError("invalid", f"{field} must be a date like 2026-12-14")


def create_trend(session, *, title: str, **f) -> M.TrendReference:
    if not (title or "").strip():
        raise AssetError("invalid", "give the track a title")
    url = (f.get("url") or "").strip()
    if url and not re.match(r"^https?://", url, re.I):
        raise AssetError("invalid", "the link must start with http:// or https://")
    ek = f.get("evidence_kind") or "unknown"
    if ek not in EVIDENCE_KINDS:
        raise AssetError("invalid", f"evidence kind must be one of {', '.join(EVIDENCE_KINDS)}")
    if ek == "verified_current" and not (f.get("evidence_note") or "").strip():
        raise AssetError("evidence_required", "Verified current evidence needs the source: where and when you saw it trending. A track you merely noticed is 'owner-observed'.")
    t = M.TrendReference(id=S.new_id("trd"), title=title.strip()[:200], artist=f.get("artist"), url=url or None, platform=f.get("platform") or "Instagram", date_spotted=_date(f.get("date_spotted"), "date spotted") or date.today().isoformat(),
                         date_checked=_date(f.get("date_checked"), "date checked"), mood=f.get("mood"), suggested_use=f.get("suggested_use"), evidence_kind=ek, evidence_note=f.get("evidence_note"),
                         popularity_evidence=f.get("popularity_evidence"), owner_note=f.get("owner_note"), rights_status=f.get("rights_status") or "unknown", campaign_ids_json=json.dumps(f.get("campaign_ids") or []),
                         notes=f.get("notes") or "")
    session.add(t)
    S.audit(session, "trend.created", "trend", t.id, {"title": t.title, "evidence_kind": ek})
    session.flush()
    return t


def update_trend(session, trend_id: str, patch: dict) -> M.TrendReference:
    t = session.get(M.TrendReference, trend_id)
    if not t:
        raise AssetError("not_found", "No such trend reference.")
    for k in ("title", "artist", "url", "platform", "mood", "suggested_use", "evidence_note", "popularity_evidence", "owner_note", "rights_status", "notes"):
        if k in patch:
            setattr(t, k, patch[k])
    if "evidence_kind" in patch:
        if patch["evidence_kind"] not in EVIDENCE_KINDS:
            raise AssetError("invalid", "unknown evidence kind")
        if patch["evidence_kind"] == "verified_current" and not (patch.get("evidence_note") or t.evidence_note or "").strip():
            raise AssetError("evidence_required", "Verified current evidence needs the source: where and when you saw it trending.")
        t.evidence_kind = patch["evidence_kind"]
    for k in ("date_spotted", "date_checked"):
        if k in patch:
            setattr(t, k, _date(patch[k], k))
    if "campaign_ids" in patch:
        t.campaign_ids_json = json.dumps(patch["campaign_ids"] or [])
    t.updated_at = M.now()
    S.audit(session, "trend.updated", "trend", trend_id, {"fields": sorted(patch)})
    return t


def trend_dict(t: M.TrendReference) -> dict:
    return {"id": t.id, "title": t.title, "artist": t.artist, "url": t.url, "platform": t.platform, "date_spotted": t.date_spotted, "date_checked": t.date_checked, "mood": t.mood,
            "suggested_use": t.suggested_use, "evidence_kind": t.evidence_kind, "evidence_label": EVIDENCE_LABEL[t.evidence_kind], "evidence_note": t.evidence_note,
            "popularity_evidence": t.popularity_evidence, "owner_note": t.owner_note, "rights_status": t.rights_status, "campaign_ids": json.loads(t.campaign_ids_json or "[]"), "notes": t.notes,
            "renderable": False, "created_at": t.created_at.isoformat(), "updated_at": t.updated_at.isoformat(),
            "note": "A reference only. No audio file exists or is downloaded, and it cannot be rendered into a video."}


def search_trends(session, *, q: str | None = None, mood: str | None = None, evidence_kind: str | None = None, campaign_id: str | None = None) -> list[dict]:
    out = []
    for t in session.execute(select(M.TrendReference).order_by(M.TrendReference.date_spotted.desc(), M.TrendReference.id)).scalars():
        if mood and (t.mood or "").lower() != mood.lower(): continue
        if evidence_kind and t.evidence_kind != evidence_kind: continue
        if campaign_id and campaign_id not in json.loads(t.campaign_ids_json or "[]"): continue
        if q and not all(w in " ".join([t.title or "", t.artist or "", t.mood or "", t.suggested_use or "", t.owner_note or "", t.notes or ""]).lower() for w in q.lower().split()): continue
        out.append(trend_dict(t))
    return out


def attach_audio_reference(session, version_id: str, trend_id: str, treatment: str, note: str = "") -> M.ClipAudioReference:
    if treatment not in ("suggested_manual", "reference_only"):
        raise AssetError("invalid", "treatment must be suggested_manual or reference_only")
    if not session.get(M.ClipVersion, version_id) or not session.get(M.TrendReference, trend_id):
        raise AssetError("not_found", "No such version or trend reference.")
    r = M.ClipAudioReference(id=S.new_id("car"), version_id=version_id, trend_id=trend_id, treatment=treatment, note=(note or "")[:500])
    session.add(r)
    S.audit(session, "audio_reference.attached", "version", version_id, {"trend_id": trend_id, "treatment": treatment})
    session.flush()
    return r


def audio_references(session, version_id: str) -> list[dict]:
    out = []
    for r in session.execute(select(M.ClipAudioReference).where(M.ClipAudioReference.version_id == version_id).order_by(M.ClipAudioReference.created_at, M.ClipAudioReference.id)).scalars():
        t = session.get(M.TrendReference, r.trend_id)
        out.append({"id": r.id, "treatment": r.treatment, "note": r.note, "trend": trend_dict(t)})
    return out


# ------------------------------------------------------------------------------------------------------------------- audio handoff (Ready to Post)
HANDOFF_LABEL = {
    "dialogue_only": "Dialogue only: no music or sound effects were added to this file.",
    "baked_in": "Library media built into this file (music, sound effects or footage)",
    "suggested_manual": "Suggested trending sound: add it yourself in the platform app",
    "reference_only": "Reference only: a style note, not something to add",
    "needs_rights_confirmation": "Rights need your confirmation",
    "not_cleared": "Not cleared for this campaign",
}


def baked_assets(version: M.ClipVersion) -> list[dict]:
    """Every library asset built into the file: music, sound effects AND footage cutaways. One asset used several ways is listed once. (This once read only music, so a footage cutaway or a sound effect slipped past the posting gate.)"""
    se = version.meta.get("story_edit") or {}
    out: dict[str, dict] = {}
    for key in ("music_used", "sfx_used", "rights_log"):
        rows = se.get(key) or []
        for m in rows if isinstance(rows, list) else []:
            if isinstance(m, dict) and m.get("asset_id") and m["asset_id"] not in out:
                out[m["asset_id"]] = m
    return list(out.values())


def audio_handoff(session, version: M.ClipVersion, campaign_id: str, settings: Settings | None = None) -> dict:
    """Everything the owner needs to know about this version's audio before posting, evaluated NOW (hashes and rights are re-read, not trusted from render time)."""
    baked = []
    for m in baked_assets(version):
        a = session.get(M.Asset, m["asset_id"])
        if not a:
            baked.append({"asset_id": m["asset_id"], "title": m.get("title", "unknown asset"), "state": "not_cleared", "problems": ["the asset record no longer exists"], "recorded_sha256": m.get("sha256")})
            continue
        from .packages import export_platform
        ev = evaluate(a, current_clearance(session, a.id, campaign_id), settings)
        scope_problem = platform_problem(a, export_platform(version))
        unchanged = (m.get("sha256") in (None, a.sha256))
        probs = list(ev["license_problems"]) + list(ev["publication_problems"]) + ([] if unchanged else ["the asset recorded at render time has a different hash than the library entry"])
        if scope_problem:
            probs.append(scope_problem)
        state = "baked_in" if (ev["publication_ok"] and unchanged and not scope_problem) else ("needs_rights_confirmation" if ev["render_allowed"] and ev["campaign_status"] == "unknown" and unchanged and not scope_problem else "not_cleared")
        baked.append({"asset_id": a.id, "title": a.title, "type": a.type, "state": state, "problems": probs if state != "baked_in" else [], "rights": ev, "recorded_sha256": m.get("sha256"),
                      "attribution_required": a.attribution_required, "attribution_text": a.attribution_text})
    refs = [{"id": r["id"], "treatment": r["treatment"], "state": r["treatment"], "note": r["note"], "trend": r["trend"]} for r in audio_references(session, version.id)]
    blockers = [f"{b['title']}: " + "; ".join(b["problems"]) for b in baked if b["state"] != "baked_in"]
    needs_confirm = bool(baked or any(r["treatment"] == "suggested_manual" for r in refs))
    if not baked and not refs:
        mode, text = "dialogue_only", HANDOFF_LABEL["dialogue_only"]
    else:
        mode, text = ("baked_in" if baked else "suggested_manual"), ""
        parts = []
        if baked:
            parts.append("Built into the file: " + ", ".join(b["title"] for b in baked) + ".")
        for r in refs:
            t = r["trend"]
            if r["treatment"] == "suggested_manual":
                parts.append(f"Suggested sound: \"{t['title']}\"" + (f" by {t['artist']}" if t["artist"] else "") + ". Not in this file. If you want it, open the platform app and add it from the app's own audio library while posting, only if your account and this campaign allow it. "
                             f"Evidence: {t['evidence_label']}" + (f" (spotted {t['date_spotted']})" if t["date_spotted"] else "") + ".")
            else:
                parts.append(f"Style reference only: \"{t['title']}\". It is not a sound to add.")
        text = " ".join(parts)
    return {"mode": mode, "label": HANDOFF_LABEL[mode], "instructions": text, "baked": baked, "references": refs, "blockers": blockers, "needs_confirmation": needs_confirm,
            "nothing_published": "This app adds no audio to the platform and publishes nothing; any in-app sound is added by you."}
