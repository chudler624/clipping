"""Watermark rule, asset, render treatment and per-version verification, kept apart from every other question.

A campaign's watermark rule is a requirement field (``watermark_rule``) like any other: it has a provenance state and a source, and an import or refresh can never overwrite what the
owner confirmed. This module only READS requirement versions to decide, per platform:

  required     the campaign says a watermark must be on the video
  optional     the campaign (or the owner) explicitly says it is not required
  prohibited   the campaign says logos or watermarks must not be added
  unknown      nothing, or nothing reliable, was said (a failed or missing extraction is never "optional")
  conflict     two statements disagree and the owner has not resolved it

Having a watermark file proves nothing about the rule, and lacking one does not make a watermark prohibited. The rule, the asset, the rendered file and the approval are separate facts.

The render treatment follows the rule: ``mark`` only when a watermark is required AND its asset exists; every other case renders a genuinely clean file (the compositing step is
omitted, not hidden). Whether a file may be PUBLISHED is decided later by ``version_state`` + the Ready-to-Post checks, never by the renderer."""
from __future__ import annotations
import json, re
from pathlib import Path
from sqlalchemy import select
from . import models as M, requirements as R
from .settings import PROJECT_ROOT

RULE_STATES = ("required", "optional", "prohibited")
EVIDENCE_KEYS = ("state", "scope", "excerpt", "source", "method", "observed_at", "extracted", "confirmed_at")
SERHANT_KEY = "serhant-insidedeal"
SERHANT_SPEC = PROJECT_ROOT / "config" / "campaigns" / "serhant-insidedeal.json"
DEFAULT_PLATFORM = "Instagram"           # the engine's export platform for production renders

LABELS = {
    "required_asset": "Watermark required — asset available", "required_missing": "Watermark needed", "optional": "Watermark optional",
    "prohibited": "No watermark permitted", "unknown": "Check watermark rules", "conflict": "Check watermark rules",
}


# ---------------------------------------------------------------------------------------------------------------------------- reading the rule
def clean_rule(raw) -> dict:
    """Validate a stored/submitted rule value: {default, platforms{platform: state}, evidence[...]}. Unknown states are refused, never guessed."""
    if not isinstance(raw, dict):
        raise ValueError("the watermark rule must be an object")
    out = {"default": None, "platforms": {}, "evidence": []}
    d = raw.get("default")
    if d is not None:
        if d not in RULE_STATES:
            raise ValueError(f"watermark rule must be one of {RULE_STATES}, not {d!r}")
        out["default"] = d
    for p, s in (raw.get("platforms") or {}).items():
        if s not in RULE_STATES:
            raise ValueError(f"watermark rule for {p} must be one of {RULE_STATES}, not {s!r}")
        out["platforms"][str(p)[:30]] = s
    for e in (raw.get("evidence") or [])[:20]:
        if not isinstance(e, dict) or e.get("state") not in RULE_STATES:
            raise ValueError("each piece of watermark evidence needs a state of required, optional or prohibited")
        out["evidence"].append({k: (e.get(k) if k != "excerpt" else str(e.get(k) or "")[:600]) for k in EVIDENCE_KEYS if k in e})
    if out["default"] is None and not out["platforms"]:
        raise ValueError("state the watermark rule for at least one platform or as the campaign default")
    return out


def _brief_excerpt(brief_text: str | None) -> str | None:
    if not brief_text:
        return None
    m = re.search(r"(?im)^#+\s*watermarks?\s*\n(.{0,400})", brief_text, re.S)
    return " ".join(m.group(1).split())[:300] if m else None


def _legacy_evidence(session, campaign_id: str) -> list[dict]:
    """Statements already held in older requirement fields. A confirmed per-platform watermark handle is the owner's transcription of the brief's watermark section (Serhant);
    a stated 'logos not allowed' is a prohibition. The renderer's historical default is NOT evidence."""
    rv = R.current(session, campaign_id)
    f = R.fields_of(rv)
    ev = []
    wh = f.get("watermark_handles")
    if wh and wh.get("state") == "owner_confirmed" and isinstance(wh.get("value"), dict) and wh["value"]:
        ev.append({"state": "required", "scope": "all", "confirmed": True, "extracted": False, "method": "owner transcription of the brief", "source": wh.get("source", ""),
                   "excerpt": _brief_excerpt(rv.brief_text if rv else None) or f"Confirmed watermark handles: {', '.join(f'{k} {v}' for k, v in wh['value'].items())}",
                   "observed_at": wh.get("at")})
    lg = f.get("logos_allowed")
    if lg and lg.get("state") != "unknown" and lg.get("value") is False:
        ev.append({"state": "prohibited", "scope": "all", "confirmed": lg["state"] == "owner_confirmed", "extracted": lg["state"] in ("extracted", "public_listing"),
                   "method": "read from the campaign text" if lg["state"] != "owner_confirmed" else "owner confirmed", "source": lg.get("source", ""),
                   "excerpt": "Logos are not allowed on the video (campaign rule as read).", "observed_at": lg.get("at")})
    return ev


def rule_field(session, campaign_id: str) -> dict | None:
    f = R.fields_of(R.current(session, campaign_id)).get("watermark_rule")
    return f if f and f.get("state") != "unknown" and isinstance(f.get("value"), dict) else None


def effective(session, campaign_id: str, platform: str | None = None) -> dict:
    """The watermark rule that applies to ``platform`` (or campaign-wide when None), with its provenance. Never raises; says 'unknown' honestly."""
    fld = rule_field(session, campaign_id)
    evidence, state, confirmed, conflicts, source = [], "unknown", False, [], ""
    if fld:
        v = fld["value"]
        s = (v.get("platforms") or {}).get(platform) if platform else None
        s = s or v.get("default")
        if platform is None and not s:                      # campaign-wide view of a per-platform rule
            vals = set((v.get("platforms") or {}).values())
            s = next(iter(vals)) if len(vals) == 1 else None
            if len(vals) > 1:
                conflicts.append({"kind": "platforms_differ", "detail": "The rule differs by platform: " + ", ".join(f"{k}: {x}" for k, x in v["platforms"].items())})
        evidence = [{**e, "confirmed": fld["state"] == "owner_confirmed"} for e in v.get("evidence", [])]
        source = fld.get("source", "")
        if s:
            if fld["state"] == "owner_confirmed":
                state, confirmed = s, True
            elif s == "optional" and fld["state"] == "extracted":
                state = "unknown"                           # a guess that watermarks are optional is never enough to allow publishing
            else:
                state, confirmed = s, False
        if not confirmed:                                   # observed (not owner-confirmed) evidence that disagrees makes a conflict the owner must resolve
            seen = {e["state"] for e in v.get("evidence", []) if e.get("scope") in (None, "all", platform)}
            if len(seen | ({state} if state != "unknown" else set())) > 1:
                state = "conflict"
                conflicts.append({"kind": "evidence_disagrees", "detail": "Statements about the watermark disagree: " + ", ".join(sorted(seen))})
    else:
        ev = _legacy_evidence(session, campaign_id)
        scoped = [e for e in ev if e.get("scope") in (None, "all", platform)]
        evidence = scoped
        owner = [e for e in scoped if e.get("confirmed")]
        pick = owner or scoped
        kinds = {e["state"] for e in pick}
        if len(kinds) > 1:
            state = "conflict"
            conflicts.append({"kind": "evidence_disagrees", "detail": "One statement says a watermark is required, another says logos are not allowed."})
        elif kinds:
            state, confirmed = next(iter(kinds)), bool(owner)
            source = pick[0].get("source", "")
    cur = R.current(session, campaign_id)
    return {"state": state, "confirmed": confirmed, "platform": platform, "scope": platform or "all", "evidence": evidence, "conflicts": conflicts, "source": source,
            "requirement_version": cur.number if cur else None, "explicit": bool(fld) or bool(evidence)}


# ---------------------------------------------------------------------------------------------------------------------------- assets
def assets(session, campaign_id: str) -> dict:
    """{platform: {available, path, sha256, ...}} from the campaign's own confirmed files (Serhant: its spec). Existence on disk is checked every time."""
    c = session.get(M.Campaign, campaign_id)
    out: dict[str, dict] = {}
    if c and c.key == SERHANT_KEY and SERHANT_SPEC.exists():
        spec = json.loads(SERHANT_SPEC.read_text(encoding="utf-8"))
        for plat, info in (spec.get("watermark", {}).get("files") or {}).items():
            p = PROJECT_ROOT / info.get("converted_png", "")
            out[plat] = {"platform": plat, "path": str(p), "available": p.is_file(), "sha256": info.get("sha256"), "label": info.get("campaign_label"), "built_in": True,
                         "text_in_image": info.get("text_in_image")}
    wf = R.confirmed(session, campaign_id, "watermark_files")
    if isinstance(wf, dict):
        for plat, path in wf.items():
            if isinstance(path, str) and plat not in out:
                p = Path(path)
                out[plat] = {"platform": plat, "path": str(p), "available": p.is_file() and p.suffix.lower() == ".png", "sha256": _sha(p) if p.is_file() else None, "built_in": False}
    return out


def _sha(p: Path) -> str:
    from .services import sha256_file
    return sha256_file(p)


def asset_for(session, campaign_id: str, platform: str) -> dict:
    a = assets(session, campaign_id).get(platform)
    if a:
        return a
    return {"platform": platform, "path": None, "available": False, "sha256": None, "built_in": False}


# ---------------------------------------------------------------------------------------------------------------------------- status shown to the owner
def status(session, campaign_id: str, platform: str | None = None) -> dict:
    """What the Campaigns page, the Production page and Review show for this campaign/platform."""
    eff = effective(session, campaign_id, platform)
    asset = asset_for(session, campaign_id, platform or DEFAULT_PLATFORM)
    st = eff["state"]
    if st == "required":
        label = LABELS["required_asset"] if asset["available"] else LABELS["required_missing"]
        blocks_publication = not asset["available"]
    elif st == "optional":
        label, blocks_publication = LABELS["optional"], False
    elif st == "prohibited":
        label, blocks_publication = LABELS["prohibited"], False
    else:
        label, blocks_publication = LABELS["unknown"], True
    all_assets = assets(session, campaign_id)
    return {**eff, "label": label, "asset": asset, "assets": list(all_assets.values()), "blocks_publication": blocks_publication, "needs_check": st in ("unknown", "conflict")}


# ---------------------------------------------------------------------------------------------------------------------------- render treatment
def render_treatment(session, campaign_id: str, platform: str = DEFAULT_PLATFORM) -> dict:
    """What the renderer is told. ``mark`` needs a required rule AND an existing asset for that platform; everything else is a clean render with the reason recorded."""
    st = status(session, campaign_id, platform)
    base = {"platform": platform, "rule": st["state"], "rule_confirmed": st["confirmed"], "requirement_version": st["requirement_version"], "label": st["label"]}
    if st["state"] == "required" and st["asset"]["available"]:
        return {**base, "treatment": "mark", "asset_path": st["asset"]["path"], "asset_sha256": st["asset"]["sha256"],
                "reason": f"A watermark is required for {platform} and its asset exists."}
    why = {"required": f"A watermark is required for {platform} but no asset is registered: a clean draft was rendered and the watermark still has to be added.",
           "optional": "The watermark is optional for this campaign, so it was left off.", "prohibited": "The campaign does not permit a watermark, so none was added.",
           "unknown": "The watermark rule is not known, so a clean draft was rendered; check the rule before treating it as campaign-ready.",
           "conflict": "The campaign's watermark statements disagree, so a clean draft was rendered; resolve the conflict before treating it as campaign-ready."}[st["state"]]
    return {**base, "treatment": "none", "reason": why}


def spec_block(t: dict) -> dict | None:
    """The part of a version's render specification that records the watermark treatment. A historical mark render carries no block (its identity and hash are unchanged)."""
    if t["treatment"] == "none":
        return {"treatment": "none"}
    return {"treatment": "mark", "platform": t["platform"], "asset_sha256": t["asset_sha256"], "file": t["asset_path"]}


# ---------------------------------------------------------------------------------------------------------------------------- per-version verification
def version_treatment(version: M.ClipVersion) -> dict:
    """The treatment a file was actually rendered with, read from its own specification. No block = rendered by the historical path, which always composited the platform mark."""
    wm = (version.spec or {}).get("watermark")
    if not wm:
        return {"treatment": "mark", "legacy": True, "platform": None}
    return dict(wm)


def version_state(session, version: M.ClipVersion, platform: str | None = None, checks: dict | None = None) -> dict:
    """One of: expected_present, expected_absent, not_selected, unresolved, incorrect_asset, wrong_platform, inconclusive (plus intentionally_prohibited shown with expected_absent).
    ``ok`` True/False says whether the file satisfies the rule for this destination; ``blocks`` says whether that stops Ready to Post. Nothing here is a technical render failure."""
    clip = session.get(M.Clip, version.clip_id)
    t = version_treatment(version)
    plat = platform or t.get("platform") or DEFAULT_PLATFORM
    rule = effective(session, clip.campaign_id, plat)
    chk = (checks or {}).get("watermark.present") or {}
    rendered_for = t.get("platform") or (_legacy_platform(version))
    present = chk.get("status") == "pass"
    nm = chk.get("status") in ("not_applicable",)
    out = {"rule": rule["state"], "rule_confirmed": rule["confirmed"], "treatment": t["treatment"], "platform": plat, "rendered_for": rendered_for}
    if rule["state"] in ("unknown", "conflict"):
        return {**out, "state": "unresolved", "ok": False, "blocks": True, "label": LABELS["unknown"],
                "detail": "The campaign's watermark rule is not settled (" + ("statements disagree" if rule["state"] == "conflict" else "not stated or not confirmed") + "). The draft is fine to review locally; it is not campaign-ready until the rule is confirmed."}
    if rule["state"] == "prohibited":
        if t["treatment"] == "mark":
            return {**out, "state": "expected_absent", "ok": False, "blocks": True, "label": "Watermark present but not permitted",
                    "detail": "This file has an added watermark and the campaign does not permit one. Render a clean version."}
        return {**out, "state": "expected_absent", "ok": True, "blocks": False, "label": LABELS["prohibited"],
                "detail": "No watermark was added (the render omitted the compositing step). Branding that is part of the source footage itself is a separate matter."}
    if rule["state"] == "optional":
        if t["treatment"] == "none":
            return {**out, "state": "not_selected", "ok": True, "blocks": False, "label": LABELS["optional"], "detail": "A watermark is optional for this campaign and none was added."}
        return {**out, "state": "expected_present", "ok": bool(present) or nm, "blocks": False, "label": "Optional watermark applied", "detail": "An optional watermark was added."}
    # required
    if t["treatment"] == "none":
        return {**out, "state": "expected_present", "ok": False, "blocks": True, "label": LABELS["required_missing"],
                "detail": "The campaign requires a watermark and this draft has none. Add the watermark (a new version is rendered) before it can be posted."}
    if rendered_for and rendered_for != plat:
        return {**out, "state": "wrong_platform", "ok": False, "blocks": True, "label": "Wrong platform's watermark",
                "detail": f"This file carries the {rendered_for} watermark; {plat} needs its own. Fine to review; it cannot be posted to {plat}."}
    want = asset_for(session, clip.campaign_id, plat)
    if t.get("asset_sha256") and want.get("sha256") and t["asset_sha256"] != want["sha256"]:
        return {**out, "state": "incorrect_asset", "ok": False, "blocks": True, "label": "Incorrect watermark asset",
                "detail": "The watermark in this file is not the campaign's current confirmed asset."}
    if not present:
        return {**out, "state": "inconclusive", "ok": False, "blocks": True, "label": "Watermark not confirmed in the file",
                "detail": "The measurement did not find the watermark throughout the file." if chk else "The watermark has not been measured on this file."}
    return {**out, "state": "expected_present", "ok": True, "blocks": False, "label": LABELS["required_asset"], "detail": "The required watermark was measured on this exact file."}


def _legacy_platform(version: M.ClipVersion) -> str | None:
    from .packages import platform_for_profile
    return platform_for_profile((version.spec or {}).get("profile", ""))


# ---------------------------------------------------------------------------------------------------------------------------- changing the rule (owner)
def set_rule(session, campaign_id: str, rule: dict, *, state: str, source: str, actor: str = "owner"):
    """Record the rule as a new requirement version (provenance state = owner_confirmed, extracted, public_listing ...). Never edits an older version."""
    v = clean_rule(rule)
    if state not in R.STATES or state == "unknown":
        raise ValueError("the rule's provenance must be owner_confirmed, extracted, public_listing or owner_preference")
    return R.add_version(session, campaign_id, {"watermark_rule": {"value": v, "state": state, "source": (source or "")[:400]}}, actor=actor, reason="watermark rule")


def associate_asset(session, campaign_id: str, platform: str, path: str, *, actor: str = "owner"):
    p = Path((path or "").strip().strip('"'))
    if not p.is_absolute() or not p.is_file() or p.suffix.lower() != ".png":
        raise ValueError("Enter the full path of an existing PNG file (a transparent PNG of the watermark).")
    cur = R.confirmed(session, campaign_id, "watermark_files") or {}
    files = {**cur, platform: str(p.resolve())}
    return R.add_version(session, campaign_id, {"watermark_files": {"value": files, "state": "owner_confirmed", "source": f"owner registered the {platform} watermark image"}},
                         actor=actor, reason="watermark asset")


# ---------------------------------------------------------------------------------------------------------------------------- Review card and revisions
def disclosure_state(session, version: M.ClipVersion) -> dict:
    """Is the paid-promotion wording settled, and does THIS file carry it? Independent of the watermark. Wording is never invented."""
    from . import disclosure as D
    clip = session.get(M.Clip, version.clip_id)
    ch = D.current_choice(session, clip.campaign_id)
    d = (version.spec or {}).get("disclosure")
    if not ch.get("text"):
        return {"state": "unresolved", "label": "Disclosure confirmation needed", "blocks": True,
                "detail": "No paid-promotion wording is chosen for this campaign and the brief does not state one, so the draft shows none. Choose the wording; a new version is rendered with it."}
    if d is not None and d.get("overlay_text") != ch.get("overlay_text"):
        return {"state": "needs_render", "label": "Disclosure confirmation needed", "blocks": True,
                "detail": f"The wording “{ch['overlay_text']}” is chosen but this file was rendered " + ("without any on-screen disclosure." if d.get("overlay_text") is None else f"with “{d['overlay_text']}”.") + " Render a new version."}
    return {"state": "chosen", "label": "Disclosure wording chosen", "blocks": False, "detail": f"Wording: {ch['text']}. The on-screen overlay is added by the render; check it in the player."}


def review_card(session, version: M.ClipVersion, platform: str | None = None) -> dict:
    """Everything Review shows about the watermark and disclosure of one rendered draft, read from the real record of that file."""
    from .services import latest_checks
    checks = {c.check_id: {"status": c.status, "detail": c.detail} for c in latest_checks(session, version.id)}
    t = version_treatment(version)
    vs = version_state(session, version, platform, checks)
    ev = json.loads(next((c.evidence_json for c in latest_checks(session, version.id) if c.check_id == "watermark.present"), "{}") or "{}") if checks.get("watermark.present") else {}
    return {"treatment": t["treatment"], "legacy": bool(t.get("legacy")), "rendered_for": vs.get("rendered_for"), "destination": vs["platform"], "rule": vs["rule"], "rule_confirmed": vs["rule_confirmed"],
            "state": vs["state"], "ok": vs["ok"], "blocks_ready_to_post": vs["blocks"], "label": vs["label"], "detail": vs["detail"], "measurement": checks.get("watermark.present"),
            "proof": {"video_md5_final": ev.get("video_md5_final"), "video_md5_engine_render": ev.get("video_md5_engine_render")} if t["treatment"] == "none" else None,
            "disclosure": disclosure_state(session, version)}


class RevisionRefused(Exception):
    def __init__(self, code: str, message: str, **detail):
        super().__init__(message)
        self.code, self.message, self.detail = code, message, detail


def revise(session, version_id: str, treatment: str = "follow_rule", platform: str = DEFAULT_PLATFORM):
    """Queue a NEW version of a clip with a different watermark treatment (add, remove, replace or correct). The approved file is never touched and nothing is inherited:
    the new version needs its own checks, assessment and approval. 'follow_rule' applies the campaign's current rule."""
    from . import services as S
    base = session.get(M.ClipVersion, version_id)
    if not base:
        raise RevisionRefused("not_found", "No such version.")
    clip = session.get(M.Clip, base.clip_id)
    if S.current_version(session, clip.id).id != base.id:
        raise RevisionRefused("stale", "A newer version exists; start from the latest version.")
    rule = effective(session, clip.campaign_id, platform)
    if treatment == "follow_rule":
        t = render_treatment(session, clip.campaign_id, platform)
    elif treatment == "none":
        t = {"treatment": "none", "platform": platform}
    elif treatment == "mark":
        if rule["state"] == "prohibited":
            raise RevisionRefused("prohibited", "The campaign does not permit a watermark, so none can be added.")
        a = asset_for(session, clip.campaign_id, platform)
        if not a["available"]:
            raise RevisionRefused("no_asset", f"No {platform} watermark image is registered for this campaign. Add the PNG first.")
        t = {"treatment": "mark", "platform": platform, "asset_path": a["path"], "asset_sha256": a["sha256"]}
    else:
        raise RevisionRefused("bad_treatment", "treatment must be follow_rule, mark or none")
    cur = version_treatment(base)
    same = cur["treatment"] == t["treatment"] and (t["treatment"] == "none" or (cur.get("platform") in (None, t["platform"]) and (cur.get("legacy") or cur.get("asset_sha256") == t.get("asset_sha256"))))
    if same:
        raise RevisionRefused("no_change", "This version already has that watermark treatment.")
    full = base.spec
    spec = {**S.normalized_spec(full), "watermark": spec_block(t)}
    return _queue(session, base, full, spec, "watermark", {"treatment": t["treatment"], "platform": platform}, f"Watermark {'added' if t['treatment'] == 'mark' else 'removed'} for {platform} (rule: {rule['state']}).")


def revise_disclosure(session, version_id: str):
    """Queue a NEW version carrying the campaign's currently chosen disclosure wording (or none when none is chosen)."""
    from . import services as S, disclosure as D
    base = session.get(M.ClipVersion, version_id)
    if not base:
        raise RevisionRefused("not_found", "No such version.")
    clip = session.get(M.Clip, base.clip_id)
    ch = D.current_choice(session, clip.campaign_id)
    if not ch.get("text"):
        raise RevisionRefused("no_wording", "No disclosure wording is chosen yet; the app will not guess one.")
    if ch.get("legacy"):
        raise RevisionRefused("legacy_wording", "This campaign still uses the earlier project default; choose a wording first.")
    full = base.spec
    block = {"overlay_text": ch["overlay_text"], "overlay_seconds": float(ch["overlay_seconds"])}
    if full.get("disclosure") == block:
        raise RevisionRefused("no_change", "This version already carries that disclosure.")
    spec = {**S.normalized_spec(full), "disclosure": block}
    return _queue(session, base, full, spec, "disclosure", block, f"Disclosure wording “{ch['overlay_text']}” rendered for {ch['overlay_seconds']:g} s.")


def _queue(session, base, full, spec, what, args, note):
    from . import services as S
    h = S.spec_hash(full["profile"], full["preset"], spec)
    ex = session.execute(select(M.ClipVersion).where(M.ClipVersion.clip_id == base.clip_id, M.ClipVersion.spec_hash == h)).scalar_one_or_none()
    if ex:
        raise RevisionRefused("exists", f"An identical version already exists (v{ex.number}).", version_id=ex.id)
    vid = S.new_id("ver")
    job = S.enqueue_job(session, kind="render_revision", resource="gpu", key=f"{what}:{base.clip_id}:{h}", subject=("clip", base.clip_id),
                        payload={"version_id": vid, "clip_id": base.clip_id, "base_version_id": base.id, "profile": full["profile"], "preset": full["preset"], "spec": spec, "kind": "revision",
                                 "operations": [], "headline_options": False, "change_note": note})
    S.audit(session, f"{what}.revision_queued", "clip", base.clip_id, {"job_id": job.id, "spec_hash": h, "base_version": base.id, "args": args})
    return {"job_id": job.id, "version_id": vid, "note": note}
