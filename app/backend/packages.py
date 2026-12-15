"""Posting packages: an approved, exact version file prepared for one platform account to be posted BY HAND. The app never posts, uploads or connects an account.

A package is pinned to the version, the approval, the file hash, the platform, the account handle and the requirement version it was made under. It never follows a newer
version or a changed brief; changed requirements only flag it for revalidation."""
from __future__ import annotations
import json, re
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from . import assets as AST, disclosure as D, models as M, requirements as R, watermark as WMK
from .services import audit, canon, new_id, sha256_file, approval_state, latest_checks

# The platform each engine profile's watermark/export is rendered for. Only these exports exist; a platform that is not here has NO file and is refused.
PROFILE_EXPORT = {"serhant-v35": "Instagram"}
PLATFORMS = ("Instagram", "TikTok", "YouTube")
HANDLE = re.compile(r"^@?[A-Za-z0-9._]{1,30}$")
MANUAL = {
    "manual.source_authorized": "I confirm the source footage is authorised for this campaign",
    "manual.account_eligible": "This account is eligible under the campaign's account rules",
    "manual.watermark_correct": "The watermark shows the correct platform and handle for where I am posting",
    "manual.caption_reviewed": "I read the caption and it says what I want to post",
}
DISCLOSURE_MANUAL = ("manual.disclosure_native", "manual.disclosure_spoken", "manual.disclosure_thumbnail")
DRAFT_MANUAL = "manual.draft_preapproval"
DRAFT_LABEL = "The campaign preapproved my draft before I posted (the campaign requires it)"
AUDIO_MANUAL = "manual.audio_choice"
AUDIO_MANUAL_LABEL = "I reviewed the audio handoff and will add or skip any in-app sound myself"
BLOCKING_STATUS = {"failed"}


class PackageError(Exception):
    def __init__(self, code: str, message: str, **detail):
        super().__init__(message)
        self.code, self.message, self.detail = code, message, detail


RUN_PROFILE = re.compile(r"^run_[0-9a-f]{10}$")


def export_platform(version: M.ClipVersion) -> str | None:
    return platform_for_profile((version.spec or {}).get("profile", ""))


def exports_to(version: M.ClipVersion, platform: str) -> bool:
    """A file with no watermark is not tied to a platform; a file with one is usable only where its own watermark is the right one."""
    wm = (version.spec or {}).get("watermark")
    if wm and wm.get("treatment") == "none":
        return True
    return export_platform(version) == platform


def platform_for_profile(prof: str) -> str | None:
    if RUN_PROFILE.match(prof):          # a production the app started: the engine's render path writes the Instagram-watermarked file
        return "Instagram"
    return PROFILE_EXPORT.get(prof)


def _latest_approval(session, version_id: str):
    from .services import _latest_approval as la
    return la(session, version_id)


def default_caption(session, clip: M.Clip, version: M.ClipVersion, platform: str) -> str:
    f = R.fields_of(R.current(session, clip.campaign_id))
    val = lambda k: (f.get(k) or {}).get("value")
    tags = val("required_hashtags") or []
    cta = (val("platform_ctas") or {}).get(platform, "")
    ch = D.current_choice(session, clip.campaign_id)
    parts = [f"{ch['text']} {version.headline}".strip() if ch.get("text") else version.headline.strip()]
    side = []
    if val("credit"):
        side.append(f"Credit: {val('credit')}")
    if cta:
        side.append(cta)
    if side:
        parts.append("\n".join(side))
    if tags:
        parts.append(" ".join(tags))
    return "\n\n".join(parts)


def _expected_caption_items(session, campaign_id: str):
    f = R.fields_of(R.current(session, campaign_id))
    conf = lambda k: f[k]["value"] if k in f and f[k]["state"] == "owner_confirmed" and f[k]["value"] is not None else None
    return conf("required_hashtags"), conf("credit"), conf("duration_min_s"), conf("duration_max_s")


def _record(session, pkg_id: str, rows: list[dict], rv_id: str | None):
    for r in rows:
        session.add(M.PackageCheck(package_id=pkg_id, check_id=r["id"], kind=r["kind"], status=r["status"], detail=r["detail"], requirement_version_id=rv_id))


def _record_root(version: M.ClipVersion) -> str:
    """Where the render's own subtitle record lives: its engine folder when it has one, otherwise the folder of the video."""
    return version.engine_dir if version.engine_dir and Path(version.engine_dir).is_dir() else version.mp4_path


def _disclosure_checks(session, pkg: M.PostingPackage, version: M.ClipVersion) -> list[dict]:
    """The disclosure plan applied to this exact file and caption. Measured (from the file's own subtitle record and the caption text) and chosen are kept separate from what only you can do by hand."""
    pl = D.plan(session, pkg.campaign_id, pkg.platform, version_path=_record_root(version), caption=pkg.caption)
    ch = pl["wording"]
    out = []
    if ch.get("text"):
        note = (" (this campaign's earlier project default; choose a wording on the campaign page to replace it)" if ch.get("legacy") else "")
        out.append({"id": "disclosure.wording", "kind": "technical", "status": "passed", "detail": f"Chosen wording: “{ch['text']}”{note}. Accepted by the Content Rewards guide."})
    else:
        out.append({"id": "disclosure.wording", "kind": "technical", "status": "failed", "detail": ch.get("why") or "No disclosure wording is chosen."})
    plat = [b for b in pl["blockers"] if "rules list" in b or "no disclosure instructions" in b]
    out.append({"id": "disclosure.platform_allowed", "kind": "technical", "status": "failed" if plat else "passed", "detail": plat[0] if plat else f"{pkg.platform} is allowed by the campaign's rules, or the rules name no platform."})
    cap = pl["caption_problem"]
    out.append({"id": "caption.disclosure_prefix", "kind": "technical", "status": "failed" if cap else "passed",
                "detail": ("The disclosure must be at the very top of the caption: " + cap + ".") if cap else f"The caption starts with “{ch['text']}”, before the headline and the hashtags."})
    baked = pl["overlay_in_file"]
    if baked is None:
        ov = next((c for c in latest_checks(session, version.id) if c.check_id == "disclosure.overlay"), None)
        out.append({"id": "video.disclosure_overlay", "kind": "technical", "status": {"pass": "passed", "fail": "failed", "warn": "requires_attention"}.get(ov.status, "unchecked") if ov else "unchecked",
                    "detail": (ov.detail if ov and ov.detail else "The on-screen disclosure was not measured; check it by eye in the exact file.")})
    else:
        probs = list(pl["overlay_problems"])
        if ch.get("text") and baked["text"] and ch["text"].lower() not in baked["text"].lower() and not any("shows" in x for x in probs):
            probs.append(f"The file shows “{baked['text']}”, not the chosen wording “{ch['text']}”.")
        probs = [x for x in probs if not (x.startswith("The file shows") and ch.get("text") and baked["text"] and ch["text"].lower() in baked["text"].lower())]
        lay = pl["overlay_layout"]
        out.append({"id": "video.disclosure_overlay", "kind": "technical", "status": "failed" if probs else "requires_attention" if lay else "passed",
                    "detail": " ".join(probs + lay) if (probs or lay) else f"The render's own subtitle record shows “{baked['text']}” from {baked['start_s']:.1f} s to {baked['end_s']:.1f} s. Read from that record, not measured from pixels."})
    return out


ENGINE_CHECKS = (("media.format", "Video format and integrity"), ("file.gate", "Final-file gate (container, timestamps, decode)"), ("duration.matches", "File duration matches the render report"),
                 ("engine.qa", "Engine QA (black frames, frozen video, silence)"))
_ENGINE_STATUS = {"pass": "passed", "fail": "failed", "warn": "requires_attention"}


def _integrity_rows(session, pkg: M.PostingPackage, version: M.ClipVersion) -> list[dict]:
    """Everything that must be true of THIS file at the moment of handoff: the bytes, the approval, the engine's own verification results and the library audio. Re-recorded each time the file is handed over."""
    p = Path(pkg.file_path)
    ok = p.is_file() and sha256_file(p) == pkg.file_sha256 == version.sha256
    out = [{"id": "file.hash_matches", "kind": "technical", "status": "passed" if ok else "failed",
            "detail": f"sha256 {pkg.file_sha256[:12]}… matches the approved file." if ok else "The file on disk no longer matches the approved version."}]
    a = approval_state(session, version.id)
    good = a["state"] == "approved" and a["sha256"] == version.sha256
    out.append({"id": "approval.exact_version", "kind": "technical", "status": "passed" if good else "failed",
                "detail": ("This exact file was approved." + (" (a test approval)" if a["is_test"] else "")) if good else ("This version is not approved." if a["state"] != "approved" else "The approval is for a different file than this one.")})
    latest = {c.check_id: c for c in latest_checks(session, version.id)}
    for cid, label in ENGINE_CHECKS:
        c = latest.get(cid)
        out.append({"id": f"verify.{cid}", "kind": "technical", "status": _ENGINE_STATUS.get(c.status, "unchecked") if c else "unchecked",
                    "detail": (c.detail or label) if c else f"{label}: not measured on this file."})
    out.append({"id": "verify.duration.actual", "kind": "technical", "status": "passed" if version.duration_s else "unchecked",
                "detail": f"The file is {version.duration_s:.1f} s long (recorded from the render)." if version.duration_s else "No duration is recorded for this file."})
    out.append({"id": "verify.av_sync", "kind": "technical", "status": "unknown",
                "detail": "There is no separate audio/video synchronisation measurement. The final-file gate checks container timestamps and decode, and engine QA checks frozen video and silence; play it once and listen."})
    ah = AST.audio_handoff(session, version, pkg.campaign_id)
    out.append({"id": "audio.assets_cleared", "kind": "technical", "status": "failed" if ah["blockers"] else "passed",
                "detail": ("Library media not cleared for posting: " + " | ".join(ah["blockers"])) if ah["blockers"] else ("No library music, effects or footage built into this file." if ah["mode"] == "dialogue_only" or not ah["baked"] else "Every library asset built into this file is cleared for this campaign and matches its recorded hash.")})
    return out


def _technical(session, pkg: M.PostingPackage, version: M.ClipVersion) -> list[dict]:
    tags, credit, dmin, dmax = _expected_caption_items(session, pkg.campaign_id)
    out = _integrity_rows(session, pkg, version)
    neutral = ((version.spec or {}).get("watermark") or {}).get("treatment") == "none"
    out.append({"id": "export.platform_matches", "kind": "technical", "status": "passed" if exports_to(version, pkg.platform) else "failed",
                "detail": ("This file carries no watermark, so it is not tied to one platform." if neutral else f"The file was rendered for {export_platform(version) or 'an unknown platform'}.")})
    checks_now = {c.check_id: {"status": c.status} for c in latest_checks(session, version.id)}
    vs = WMK.version_state(session, version, pkg.platform, checks_now)
    out.append({"id": "watermark.present", "kind": "technical", "status": "passed" if vs["ok"] else ("failed" if vs["blocks"] else "unknown"),
                "detail": f"{vs['label']}: {vs['detail']}", "watermark_state": vs["state"], "rule": vs["rule"], "rule_confirmed": vs["rule_confirmed"]})
    cap = pkg.caption or ""
    if tags is None:
        out.append({"id": "caption.required_hashtags", "kind": "technical", "status": "unknown", "detail": "No confirmed hashtag requirement for this campaign."})
    else:
        miss = [t for t in tags if t.lower() not in cap.lower()]
        out.append({"id": "caption.required_hashtags", "kind": "technical", "status": "failed" if miss else "passed", "detail": ("Missing: " + ", ".join(miss)) if miss else "All required hashtags are in the caption."})
    if credit is None:
        out.append({"id": "caption.credit", "kind": "technical", "status": "unknown", "detail": "No confirmed credit requirement for this campaign."})
    else:
        has = credit.lower() in cap.lower()
        out.append({"id": "caption.credit", "kind": "technical", "status": "passed" if has else "failed", "detail": "Credit present." if has else f"The caption does not credit {credit}."})
    out += _disclosure_checks(session, pkg, version)
    if dmin is None and dmax is None:
        out.append({"id": "campaign.duration", "kind": "technical", "status": "unknown", "detail": "The campaign states no length rule. Your own length preference is not a campaign rule."})
    else:
        d = version.duration_s
        bad = (dmin is not None and d < dmin) or (dmax is not None and d > dmax)
        out.append({"id": "campaign.duration", "kind": "technical", "status": "failed" if bad else "passed", "detail": f"{d:.1f} s against the confirmed range {dmin or 0}–{dmax or '∞'} s."})
    return out


def _disclosure_summary(session, campaign_id: str, platform: str) -> dict:
    ch = D.current_choice(session, campaign_id)
    return {"wording": ch.get("text"), "overlay": f"{ch.get('overlay_text')} (first {ch.get('overlay_seconds'):g} s)" if ch.get("text") else None, "caption_prefix": ch.get("text"), "guide": D.GUIDE_URL, "platform": platform}


def platform_options(session, version_id: str) -> list[dict]:
    """Every platform the app prepares packages for, with an honest answer about whether THIS file can go there. A platform with no export of this file is shown as unavailable and why."""
    v = session.get(M.ClipVersion, version_id)
    have = export_platform(v) if v else None
    out = []
    for plat in PLATFORMS:
        if exports_to(v, plat) if v else False:
            out.append({"platform": plat, "available": True, "reason": ""})
        else:
            out.append({"platform": plat, "available": False,
                        "reason": f"There is no {plat} export of this version: its file was rendered for {have or 'no known platform'} (that watermark). Rendering {plat} variants is not built, so it cannot be posted to {plat}."})
    return out


PREVIEW_FIELDS = ("required_hashtags", "credit", "platform_ctas", "disclosure_wording", "watermark_handles", "submission_window_minutes", "submission_method", "draft_preapproval_required",
                  "duration_min_s", "duration_max_s", "music_allowed", "account_eligibility", "pay_by_country")


def preview(session, version_id: str, platform: str) -> dict:
    """What preparing this version for one platform would use: whether a file exists for it, the suggested caption, and each campaign requirement with where it stands (confirmed, read but
    unconfirmed, or unknown). Creates nothing."""
    v = session.get(M.ClipVersion, version_id)
    if not v:
        raise PackageError("not_found", "No such version.")
    opt = next((o for o in platform_options(session, version_id) if o["platform"] == platform), None)
    if not opt:
        raise PackageError("unknown_platform", f"{platform!r} is not a platform this app prepares packages for.")
    clip = session.get(M.Clip, v.clip_id)
    camp = session.get(M.Campaign, clip.campaign_id)
    f = R.fields_of(R.current(session, clip.campaign_id))
    rows = []
    for k in PREVIEW_FIELDS:
        e = f.get(k) or {"value": None, "state": "unknown", "source": ""}
        val = e["value"]
        if isinstance(val, dict) and platform in val:
            val = val[platform]
        rows.append({"id": k, "label": R.FIELDS[k], "value": val, "state": e["state"], "source": e.get("source", "")})
    unconfirmed = [R.FIELDS[k] for k in R.IMPORTANT_UNKNOWNS if not (k in f and f[k].get("state") == "owner_confirmed" and f[k].get("value") is not None)]
    return {"version_id": version_id, "platform": platform, "available": opt["available"], "reason": opt["reason"], "caption": default_caption(session, clip, v, platform) if opt["available"] else None,
            "requirements": rows, "unconfirmed": unconfirmed, "campaign": {"id": camp.id, "name": camp.name, "url": camp.url}, "duration_s": v.duration_s}


def create_package(session, settings, *, version_id: str, platform: str, handle: str, caption: str | None = None, additional: bool = False, additional_reason: str = "") -> M.PostingPackage:
    v = session.get(M.ClipVersion, version_id)
    if not v:
        raise PackageError("not_found", "No such version.")
    if platform not in PLATFORMS:
        raise PackageError("unknown_platform", f"{platform!r} is not a platform this app prepares packages for.")
    a = approval_state(session, version_id)
    if a["state"] != "approved":
        raise PackageError("not_approved", "Only an approved version can be prepared for posting. Approve this exact version first.")
    h = (handle or "").strip()
    if not HANDLE.match(h):
        raise PackageError("bad_handle", "Enter the account handle you will post from, for example @mypage (letters, numbers, dots and underscores).")
    h = "@" + h.lstrip("@")
    if not exports_to(v, platform):
        raise PackageError("no_export", f"There is no {platform} export of this version: its file was rendered for {export_platform(v) or 'no known platform'} (that watermark). Rendering platform variants is not built, so no {platform} package can be made.")
    p = Path(v.mp4_path)
    if not p.is_file() or sha256_file(p) != v.sha256 or a["sha256"] != v.sha256:
        raise PackageError("file_changed", "The video file on disk no longer matches the approved version, so it cannot be packaged.")
    same = list(session.execute(select(M.PostingPackage).where(M.PostingPackage.version_id == version_id, M.PostingPackage.platform == platform, M.PostingPackage.handle == h,
                                                               M.PostingPackage.status == "ready")).scalars())
    sibling = session.execute(select(M.PostingPackage).where(M.PostingPackage.clip_id == v.clip_id, M.PostingPackage.platform == platform, M.PostingPackage.handle == h,
                                                             M.PostingPackage.status == "ready", M.PostingPackage.version_id != version_id)).scalars().first()
    copy_number = 1
    if same or sibling:
        if not additional:
            if same:
                raise PackageError("duplicate", f"A package for this version, {platform} and {h} already exists.", package_id=same[0].id)
            raise PackageError("duplicate_clip", f"Another version of this clip already has a package for {platform} and {h}. Posting the same clip twice to one account is usually a mistake. "
                               "Withdraw the earlier package if you are replacing it, or authorise an additional publication on purpose.", package_id=sibling.id)
        if len((additional_reason or "").strip()) < 10:
            raise PackageError("reason_required", "To post this more than once to the same account, say why (a few words), so the record shows it was on purpose.")
        copy_number = max([x.copy_number for x in same] or [1]) + (1 if same else 0)
        if not same and sibling:
            copy_number = 1
    clip = session.get(M.Clip, v.clip_id)
    rv = R.current(session, clip.campaign_id)
    ap = _latest_approval(session, version_id)
    text = (caption if caption is not None else default_caption(session, clip, v, platform)).strip()
    if not text or len(text) > 2200:
        raise PackageError("bad_caption", "The caption must be between 1 and 2,200 characters.")
    f = R.fields_of(rv)
    pkg = M.PostingPackage(id=new_id("pkg"), clip_id=clip.id, version_id=v.id, approval_id=ap.id, campaign_id=clip.campaign_id, requirement_version_id=rv.id if rv else None, platform=platform, handle=h,
                           file_path=str(p), file_sha256=v.sha256, caption=text, hashtags_json=json.dumps((f.get("required_hashtags") or {}).get("value") or []),
                           credit=(f.get("credit") or {}).get("value") or "", cta=((f.get("platform_ctas") or {}).get("value") or {}).get(platform, ""),
                           disclosure_json=json.dumps(_disclosure_summary(session, clip.campaign_id, platform)), copy_number=copy_number)
    session.add(pkg)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise PackageError("duplicate", f"A package for this version, {platform} and {h} already exists.")
    if additional and (same or sibling):
        audit(session, "package.additional_authorized", "package", pkg.id, {"version": v.id, "platform": platform, "handle": h, "copy_number": copy_number, "reason": additional_reason.strip()[:300]})
    _record(session, pkg.id, _technical(session, pkg, v), pkg.requirement_version_id)
    _record(session, pkg.id, [{"id": k, "kind": "manual", "status": "unchecked", "detail": label} for k, label in MANUAL.items()], pkg.requirement_version_id)
    audit(session, "package.created", "package", pkg.id, {"version": v.id, "platform": platform, "handle": h, "sha256": v.sha256, "requirement_version": pkg.requirement_version_id})
    session.flush()
    return pkg


def _draft_rule(session, pkg: M.PostingPackage):
    rv = session.get(M.RequirementVersion, pkg.requirement_version_id) if pkg.requirement_version_id else None
    f = (R.fields_of(rv)).get("draft_preapproval_required")
    return f["value"] if f and f.get("state") == "owner_confirmed" and isinstance(f.get("value"), bool) else None


def checks(session, package_id: str) -> list[dict]:
    pkg = session.get(M.PostingPackage, package_id)
    rows, seen = [], set()
    for c in session.execute(select(M.PackageCheck).where(M.PackageCheck.package_id == package_id).order_by(M.PackageCheck.id.desc())).scalars():
        if c.check_id in seen:
            continue
        seen.add(c.check_id)
        rows.append({"id": c.check_id, "kind": c.kind, "status": c.status, "detail": c.detail, "at": c.created_at.isoformat()})
    rows.reverse()
    ah = AST.audio_handoff(session, session.get(M.ClipVersion, pkg.version_id), pkg.campaign_id)
    if ah["needs_confirmation"] and AUDIO_MANUAL not in seen:
        rows.append({"id": AUDIO_MANUAL, "kind": "manual", "status": "unchecked", "detail": AUDIO_MANUAL_LABEL, "at": None})
    for cid, label in D.manual_labels(pkg.platform).items():
        if cid not in seen:
            rows.append({"id": cid, "kind": "manual", "status": "unchecked", "detail": label, "at": None})
    draft = _draft_rule(session, pkg)                                         # a pre-posting approval is a different thing from the submission window after posting
    if draft is True:
        if DRAFT_MANUAL not in seen:
            rows.append({"id": DRAFT_MANUAL, "kind": "manual", "status": "unchecked", "detail": DRAFT_LABEL, "at": None})
    elif draft is False:
        rows.append({"id": "campaign.draft_preapproval", "kind": "technical", "status": "not_applicable", "detail": "The campaign does not require its drafts to be preapproved (confirmed).", "at": None})
    else:
        rows.append({"id": "campaign.draft_preapproval", "kind": "technical", "status": "unknown", "detail": "Whether the campaign needs a draft preapproved before you post is not confirmed. Check the brief.", "at": None})
    rows.append({"id": "campaign.requirements_current", "kind": "technical", "status": "requires_attention" if pkg.needs_revalidation else "passed",
                 "detail": "The campaign's requirements changed after this package was made. Review them and revalidate." if pkg.needs_revalidation else "Made under the campaign's current requirements.", "at": None})
    return rows


def reverify(session, package_id: str) -> dict:
    """Re-hash the file against the approved version. Called whenever the file is handed over (play, copy, mark posted)."""
    pkg = session.get(M.PostingPackage, package_id)
    v = session.get(M.ClipVersion, pkg.version_id)
    p = Path(pkg.file_path)
    ok = p.is_file() and sha256_file(p) == pkg.file_sha256 == v.sha256
    msg = "The file matches the approved version." if ok else "The file on disk no longer matches the approved version. Do not post it."
    rows = _integrity_rows(session, pkg, v)
    _record(session, pkg.id, rows, pkg.requirement_version_id)
    audit(session, "package.reverified", "package", pkg.id, {"ok": ok})
    session.flush()
    return {"ok": ok, "message": msg}


def revalidate(session, package_id: str) -> M.PostingPackage:
    pkg = session.get(M.PostingPackage, package_id)
    v = session.get(M.ClipVersion, pkg.version_id)
    rv = R.current(session, pkg.campaign_id)
    pkg.requirement_version_id, pkg.needs_revalidation = (rv.id if rv else None), False
    _record(session, pkg.id, _technical(session, pkg, v), pkg.requirement_version_id)
    audit(session, "package.revalidated", "package", pkg.id, {"requirement_version": pkg.requirement_version_id})
    session.flush()
    return pkg


MANUAL_STATUSES = ("owner_confirmed", "failed", "not_applicable", "unchecked")


def _manual_ids(pkg: M.PostingPackage) -> set[str]:
    return {*MANUAL, AUDIO_MANUAL, DRAFT_MANUAL, *DISCLOSURE_MANUAL}


def set_manual(session, package_id: str, check_id: str, status: str = "owner_confirmed", note: str = "") -> None:
    """The owner's own checks. Only the owner can say a requirement is met (owner_confirmed), failed, or does not apply; the app never fills these in. A failure or a
    'not applicable' needs a note, so the record says why."""
    pkg = session.get(M.PostingPackage, package_id)
    if check_id not in _manual_ids(pkg):
        raise PackageError("not_manual", "Only the owner's manual checks can be set by hand; measured checks come from the file.")
    if status not in MANUAL_STATUSES:
        raise PackageError("bad_status", "A manual check is confirmed, failed, not applicable, or reset to not checked.")
    note = (note or "").strip()
    if status in {"failed", "not_applicable"} and not note:
        raise PackageError("reason_required", "Say why (for example what the brief says), so the record explains it.")
    label = MANUAL.get(check_id) or D.manual_labels(pkg.platform).get(check_id) or (DRAFT_LABEL if check_id == DRAFT_MANUAL else AUDIO_MANUAL_LABEL)
    _record(session, pkg.id, [{"id": check_id, "kind": "manual", "status": status, "detail": (note or label)[:300]}], pkg.requirement_version_id)
    audit(session, "package.manual_check", "package", pkg.id, {"check": check_id, "status": status, "note": note[:300]})
    session.flush()


def confirm_manual(session, package_id: str, check_id: str, note: str = "") -> None:
    set_manual(session, package_id, check_id, "owner_confirmed", note)


def _publication_state(session, package_id: str) -> str | None:
    pub = session.execute(select(M.Publication).where(M.Publication.package_id == package_id)).scalars().first()
    return pub.state if pub else None


def update_caption(session, package_id: str, caption: str, reason: str = "") -> M.PostingPackage:
    """Edit the suggested caption before posting. The old text, the new text and the reason are kept; the caption checks run again on the new text and the owner must read it again."""
    pkg = session.get(M.PostingPackage, package_id)
    if pkg.status != "ready" or _publication_state(session, package_id) not in {None, "ready"}:
        raise PackageError("locked", "This package has already been posted or withdrawn, so its caption can no longer change. The caption you actually posted is recorded on the publication.")
    text = (caption or "").strip()
    if not text or len(text) > 2200:
        raise PackageError("bad_caption", "The caption must be between 1 and 2,200 characters.")
    if text == pkg.caption:
        return pkg
    audit(session, "package.caption_updated", "package", pkg.id, {"old": pkg.caption, "new": text, "reason": (reason or "").strip()[:300]})
    pkg.caption = text
    v = session.get(M.ClipVersion, pkg.version_id)
    _record(session, pkg.id, _technical(session, pkg, v), pkg.requirement_version_id)
    _record(session, pkg.id, [{"id": "manual.caption_reviewed", "kind": "manual", "status": "unchecked", "detail": MANUAL["manual.caption_reviewed"]}], pkg.requirement_version_id)
    session.flush()
    return pkg


def caption_history(session, package_id: str) -> list[dict]:
    out = []
    for e in session.execute(select(M.AuditEvent).where(M.AuditEvent.action == "package.caption_updated", M.AuditEvent.subject_id == package_id).order_by(M.AuditEvent.id)).scalars():
        d = json.loads(e.data_json or "{}")
        out.append({"at": e.ts.isoformat(), "old": d.get("old"), "new": d.get("new"), "reason": d.get("reason", "")})
    return out


def readiness(session, package_id: str) -> dict:
    pkg = session.get(M.PostingPackage, package_id)
    rows = checks(session, package_id)
    blockers = [f"{r['id']}: {r['detail']}" for r in rows if (r["kind"] == "technical" and (r["status"] in BLOCKING_STATUS or (r["id"] == "campaign.requirements_current" and r["status"] == "requires_attention")))
                or (r["kind"] == "manual" and r["status"] == "failed")]
    if pkg.status != "ready":
        blockers.append(f"The package is {pkg.status}.")
    return {"ready": not blockers, "blockers": blockers, "to_confirm": [r["id"] for r in rows if r["kind"] == "manual" and r["status"] == "unchecked"],
            "unknown": [r["id"] for r in rows if r["status"] in {"unknown", "unchecked"} and r["kind"] == "technical"]}


def posting_instructions(session, package_id: str) -> str:
    """Plain steps for posting this exact file by hand, built only from this package and the requirements it was made under. What the campaign has not confirmed is listed as not confirmed."""
    pkg = session.get(M.PostingPackage, package_id)
    camp = session.get(M.Campaign, pkg.campaign_id)
    rv = session.get(M.RequirementVersion, pkg.requirement_version_id) if pkg.requirement_version_id else None
    f = R.fields_of(rv)
    conf = lambda k: f[k]["value"] if k in f and f[k].get("state") == "owner_confirmed" and f[k].get("value") is not None else None
    lines = [f"Post this video by hand on {pkg.platform}, from the account {pkg.handle}. This app does not post, upload or submit anything for you.", "",
             f"1. Save the exact file (sha256 {pkg.file_sha256[:16]}…). The app re-checks it each time you open or download it.",
             f"2. Post it from {pkg.handle} on {pkg.platform}. Use the caption below, or edit it and record what you actually posted.",
             "3. Copy the link to your live post and paste it into this package, with the time you actually posted it.", "", "Caption:", pkg.caption, ""]
    req = []
    if conf("required_hashtags"):
        req.append("Required hashtags: " + " ".join(conf("required_hashtags")))
    if conf("credit"):
        req.append(f"Required credit: {conf('credit')}")
    cta = (conf("platform_ctas") or {}).get(pkg.platform) if isinstance(conf("platform_ctas"), dict) else None
    if cta:
        req.append(f"Call to action for {pkg.platform}: {cta}")
    if conf("watermark_handles") and isinstance(conf("watermark_handles"), dict) and conf("watermark_handles").get(pkg.platform):
        req.append(f"Watermark handle for {pkg.platform}: {conf('watermark_handles')[pkg.platform]}")
    if req:
        lines += ["Confirmed campaign requirements:"] + [f"- {x}" for x in req] + [""]
    disc = json.loads(pkg.disclosure_json or "{}")
    if disc.get("wording"):
        lines += [f"Paid-promotion disclosure: “{disc['wording']}” on screen and at the start of the caption. Set the platform's paid-partnership control yourself where it is offered.", ""]
    window = conf("submission_window_minutes")
    if window:
        src = (f["submission_window_minutes"].get("source") or "the campaign's requirements")
        lines.append(f"Submission: submit the post link to the marketplace within {window:g} minutes of posting (from: {src}). The countdown starts from the posting time you record, not before.")
    else:
        lines.append("Submission: the submission window is not confirmed for this campaign. Check the brief; the app will not start a deadline until you confirm one.")
    if conf("submission_method"):
        lines.append(f"How to submit: {conf('submission_method')}")
    if conf("draft_preapproval_required") is True:
        lines.append("Draft preapproval: the campaign requires your draft to be preapproved BEFORE you post. This is separate from the submission window after posting.")
    missing = [R.FIELDS[k] for k in R.IMPORTANT_UNKNOWNS if not (k in f and f[k].get("state") == "owner_confirmed" and f[k].get("value") is not None)]
    if missing:
        lines += ["", "Not confirmed for this campaign (do not assume): " + "; ".join(missing) + "."]
    if camp and camp.url:
        lines += ["", f"Campaign page: {camp.url}"]
    return "\n".join(lines)


def package_dict(session, pkg: M.PostingPackage) -> dict:
    v = session.get(M.ClipVersion, pkg.version_id)
    clip = session.get(M.Clip, pkg.clip_id)
    ap = approval_state(session, pkg.version_id)
    return {"id": pkg.id, "clip_id": pkg.clip_id, "clip_code": clip.code, "version_id": pkg.version_id, "version_number": v.number, "headline": v.headline, "duration_s": v.duration_s,
            "platform": pkg.platform, "handle": pkg.handle, "caption": pkg.caption, "hashtags": json.loads(pkg.hashtags_json or "[]"), "credit": pkg.credit, "cta": pkg.cta,
            "disclosure": json.loads(pkg.disclosure_json or "{}"), "file_sha256": pkg.file_sha256, "status": pkg.status, "needs_revalidation": bool(pkg.needs_revalidation),
            "requirement_version_id": pkg.requirement_version_id, "approval_is_test": ap["is_test"], "media_url": f"/media/packages/{pkg.id}", "created_at": pkg.created_at.isoformat(),
            "checks": checks(session, pkg.id), "readiness": readiness(session, pkg.id), "campaign_id": pkg.campaign_id,
            "audio": AST.audio_handoff(session, v, pkg.campaign_id),
            "disclosure_plan": D.plan(session, pkg.campaign_id, pkg.platform, version_path=_record_root(v), caption=pkg.caption),
            "copy_number": pkg.copy_number, "caption_history": caption_history(session, pkg.id), "instructions": posting_instructions(session, pkg.id),
            "campaign": {"id": pkg.campaign_id, "name": (session.get(M.Campaign, pkg.campaign_id).name), "url": session.get(M.Campaign, pkg.campaign_id).url}}
