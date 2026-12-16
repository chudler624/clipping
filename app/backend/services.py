"""Domain rules: versions, checks, approvals, revisions and the job lifecycle. All state changes go through here; the API and worker stay thin."""
from __future__ import annotations
import hashlib, json, secrets
from datetime import timedelta
from pathlib import Path
from sqlalchemy import select, text, func, literal_column
from . import headlines as HL, interpret as I, llm_interpret as LI, models as M
from .models import now
from .settings import Settings


class DuplicateVersion(Exception):
    def __init__(self, existing_id): super().__init__(f"a version with this edit specification already exists: {existing_id}"); self.existing_id = existing_id
class ApprovalBlocked(Exception):
    def __init__(self, code, message, **detail): super().__init__(message); self.code, self.message, self.detail = code, message, detail
class RevisionError(Exception):
    def __init__(self, code, message, **detail): super().__init__(message); self.code, self.message, self.detail = code, message, detail


def new_id(prefix: str) -> str: return f"{prefix}_{secrets.token_hex(5)}"
def canon(obj) -> str: return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def audit(session, action: str, subject_type: str | None = None, subject_id: str | None = None, data: dict | None = None, actor: str = "owner"):
    session.add(M.AuditEvent(actor=actor, action=action, subject_type=subject_type, subject_id=subject_id, data_json=json.dumps(data or {}, default=str)))


# ------------------------------------------------------------------ versions
OPTIONAL_SPEC = ("trim_start_s", "trim_end_s", "caption_fixes", "style", "story", "watermark", "disclosure", "manual_range")
RENDER_SPEC_FIELDS = ("start_k", "end_k", "payoff_k", "headline", "emphasis", *OPTIONAL_SPEC)


def normalized_spec(spec: dict) -> dict:
    """The fields that define a render. Optional fields appear only when set, so versions made before they existed keep their identity (and hash)."""
    out = {"start_k": spec["start_k"], "end_k": spec["end_k"], "payoff_k": spec.get("payoff_k"), "headline": spec["headline"], "emphasis": list(spec.get("emphasis", []))}
    for k in OPTIONAL_SPEC:
        if spec.get(k):
            out[k] = spec[k]
    return out


def spec_hash(profile: str, preset: str, spec: dict) -> str:
    return hashlib.sha256(canon({"profile": profile, "preset": preset, "spec": normalized_spec(spec)}).encode()).hexdigest()


def register_version(session, *, clip_id, version_id, kind, parent_version_id, spec, preset, profile, mp4_path, engine_dir, sha256, nbytes, duration_s,
                     source_start, source_end, meta) -> M.ClipVersion:
    h = spec_hash(profile, preset, spec)
    ex = session.execute(select(M.ClipVersion).where(M.ClipVersion.clip_id == clip_id, M.ClipVersion.spec_hash == h)).scalar_one_or_none()
    if ex:
        raise DuplicateVersion(ex.id)
    n = (session.execute(select(func.max(M.ClipVersion.number)).where(M.ClipVersion.clip_id == clip_id)).scalar() or 0) + 1
    full_spec = {**normalized_spec(spec), "profile": profile, "preset": preset}
    v = M.ClipVersion(id=version_id, clip_id=clip_id, number=n, parent_version_id=parent_version_id, kind=kind, spec_json=canon(full_spec), spec_hash=h,
                      mp4_path=str(mp4_path), engine_dir=str(engine_dir) if engine_dir else None, sha256=sha256, bytes=nbytes, duration_s=duration_s,
                      source_start=source_start, source_end=source_end, headline=spec["headline"], meta_json=canon(meta))
    session.add(v)
    session.flush()
    audit(session, "version.registered", "version", version_id, {"clip_id": clip_id, "number": n, "kind": kind, "sha256": sha256})
    return v


def current_version(session, clip_id: str) -> M.ClipVersion | None:
    return session.execute(select(M.ClipVersion).where(M.ClipVersion.clip_id == clip_id).order_by(M.ClipVersion.number.desc())).scalars().first()


def record_checks(session, version_id: str, checks: list[dict], sha256: str) -> str:
    run_id = new_id("run")
    for c in checks:
        session.add(M.CheckResult(version_id=version_id, run_id=run_id, check_id=c["id"], title=c["title"], severity=c["severity"], status=c["status"],
                                  detail=c.get("detail", ""), evidence_json=canon(c.get("evidence", {})), sha256=sha256))
    audit(session, "checks.recorded", "version", version_id, {"run_id": run_id, "failed": [c["id"] for c in checks if c["severity"] == "mandatory" and c["status"] == "fail"]})
    return run_id


def latest_checks(session, version_id: str) -> list[M.CheckResult]:
    last = session.execute(select(M.CheckResult).where(M.CheckResult.version_id == version_id).order_by(M.CheckResult.id.desc())).scalars().first()
    if not last:
        return []
    return list(session.execute(select(M.CheckResult).where(M.CheckResult.version_id == version_id, M.CheckResult.run_id == last.run_id).order_by(M.CheckResult.id)).scalars())


def check_summary(rows: list[M.CheckResult]) -> dict:
    if not rows:
        return {"verified": False, "mandatory_failed": None, "advisory_flags": None, "approvable": False}
    mand = [r.check_id for r in rows if r.severity == "mandatory" and r.status == "fail"]
    return {"verified": True, "mandatory_failed": len(mand), "advisory_flags": sum(1 for r in rows if r.severity == "advisory" and r.status == "warn"),
            "unchecked": sum(1 for r in rows if r.status == "unchecked"), "approvable": not mand}


# ------------------------------------------------------------------ approvals
def _latest_approval(session, version_id):
    return session.execute(select(M.Approval).where(M.Approval.version_id == version_id).order_by(M.Approval.decided_at.desc(), literal_column("rowid").desc())).scalars().first()


def decide(session, settings: Settings, version_id: str, decision: str, acknowledged=(), note: str = "", is_test: bool = False) -> M.Approval:
    if decision not in {"approve", "reject", "defer"}:
        raise ApprovalBlocked("bad_decision", "decision must be approve, reject or defer")
    v = session.get(M.ClipVersion, version_id)
    if not v:
        raise ApprovalBlocked("not_found", "no such version")
    ack = sorted(set(acknowledged))
    if decision == "approve":
        rows = latest_checks(session, version_id)
        if not rows or rows[0].sha256 != v.sha256:
            raise ApprovalBlocked("not_verified", "This version has not been verified. Run the technical checks first.")
        failed = [r.check_id for r in rows if r.severity == "mandatory" and r.status == "fail"]
        if failed:
            raise ApprovalBlocked("mandatory_failed", "A required check failed, so this version cannot be approved.", failed=failed)
        p = Path(v.mp4_path)
        if not p.exists() or sha256_file(p) != v.sha256:
            raise ApprovalBlocked("file_changed", "The video file on disk no longer matches this version. It cannot be approved.")
        required = [r.check_id for r in rows if r.severity == "advisory" and r.status == "warn"]
        missing = [c for c in required if c not in ack]
        if missing:
            raise ApprovalBlocked("acknowledgement_required", "Accept the flagged items to approve despite them.", required=missing)
    a = M.Approval(id=new_id("apr"), version_id=version_id, decision=decision, sha256=v.sha256, acknowledged_json=json.dumps(ack), note=note or "", is_test=bool(is_test))
    session.add(a)
    audit(session, f"version.{decision}", "version", version_id, {"sha256": v.sha256, "acknowledged": ack, "is_test": bool(is_test)})
    session.flush()
    return a


def approval_state(session, version_id: str) -> dict:
    a = _latest_approval(session, version_id)
    if not a:
        return {"state": "undecided", "is_test": False, "published": False, "acknowledged": [], "note": "", "decided_at": None, "sha256": None}
    return {"state": {"approve": "approved", "reject": "rejected", "defer": "deferred"}[a.decision], "is_test": bool(a.is_test), "published": False,
            "acknowledged": json.loads(a.acknowledged_json or "[]"), "note": a.note, "decided_at": a.decided_at.isoformat(), "sha256": a.sha256}


def owner_approved_count(session) -> int:
    n = 0
    for (vid,) in session.execute(select(M.ClipVersion.id)):
        st = approval_state(session, vid)
        if st["state"] == "approved" and not st["is_test"]:
            n += 1
    return n


# ------------------------------------------------------------------ comments
def add_comment(session, clip_id, version_id, t_start, t_end, body) -> M.Comment:
    v = session.get(M.ClipVersion, version_id)
    if not v or v.clip_id != clip_id:
        raise RevisionError("not_found", "that version does not belong to this clip")
    body = (body or "").strip()
    if not body or len(body) > 2000:
        raise RevisionError("bad_comment", "write between 1 and 2000 characters")
    if t_start is None or t_start < 0 or t_start > v.duration_s + 0.5 or (t_end is not None and (t_end < t_start or t_end > v.duration_s + 0.5)):
        raise RevisionError("bad_time", f"the time must be within this version's {v.duration_s:.1f} s")
    c = M.Comment(id=new_id("cmt"), clip_id=clip_id, version_id=version_id, t_start=float(t_start), t_end=None if t_end is None else float(t_end), body=body)
    session.add(c)
    audit(session, "comment.added", "clip", clip_id, {"version_id": version_id, "t": t_start})
    session.flush()
    return c


def list_comments(session, clip_id) -> list[M.Comment]:
    return list(session.execute(select(M.Comment).where(M.Comment.clip_id == clip_id).order_by(M.Comment.created_at, M.Comment.id)).scalars())


# ------------------------------------------------------------------ revisions
def transcript(session, source_id: str) -> list[dict]:
    rows = session.execute(select(M.TranscriptLine).where(M.TranscriptLine.source_id == source_id).order_by(M.TranscriptLine.k)).scalars()
    return [{"k": r.k, "start": r.start, "end": r.end, "speaker": r.speaker, "text": r.text} for r in rows]


def _aliases(session, source_id):
    return {}  # glossary spellings only matter for grounding names; the adapter's own check re-applies them before any render


STATUS_OF = {"ready": "awaiting_confirmation", "needs_clarification": "needs_clarification", "unsupported": "unsupported", "needs_choice": "needs_choice"}


def _context(session, clip: M.Clip, base: M.ClipVersion) -> dict:
    camp = session.get(M.Campaign, clip.campaign_id)
    prev = [r.instruction for r in session.execute(select(M.RevisionRequest).where(M.RevisionRequest.clip_id == clip.id, M.RevisionRequest.status.in_(["completed", "queued", "running"])).order_by(M.RevisionRequest.created_at)).scalars()]
    return {"duration_s": base.duration_s, "campaign": camp.name if camp else "", "previous": prev}


def _record_revision(session, clip, base, instruction, interp, comment_ids) -> M.RevisionRequest:
    interp["target"] = {"clip_id": clip.id, "code": clip.code, "base_version_id": base.id, "base_version_number": base.number}
    r = M.RevisionRequest(id=new_id("rev"), clip_id=clip.id, base_version_id=base.id, instruction=instruction, comment_ids_json=json.dumps(list(comment_ids)),
                          interpretation_json=canon(interp), interpreter=interp["interpreter"], status=STATUS_OF[interp["status"]])
    session.add(r)
    session.flush()
    for o in interp["operations"]:
        session.add(M.FeedbackEvent(revision_id=r.id, clip_id=clip.id, campaign_id=clip.campaign_id, scope="clip", category=o["op"], supported=True, text=o.get("source", "")[:300]))
    for p in interp.get("pending", []):
        session.add(M.FeedbackEvent(revision_id=r.id, clip_id=clip.id, campaign_id=clip.campaign_id, scope="clip", category="suggest_headline", supported=True, text=p.get("source", "")[:300]))
    for u in interp["unsupported"]:
        session.add(M.FeedbackEvent(revision_id=r.id, clip_id=clip.id, campaign_id=clip.campaign_id, scope="clip", category="unsupported:" + u["topic"], supported=False, text=u["text"][:300]))
    for i in interp.get("issues", []):
        if i["kind"] in {"unreadable", "ambiguous", "missing_context"}:
            session.add(M.FeedbackEvent(revision_id=r.id, clip_id=clip.id, campaign_id=clip.campaign_id, scope="clip", category="unresolved:" + i["kind"], supported=False, text=(i.get("clause") or i["text"])[:300]))
    audit(session, "revision.requested", "clip", clip.id, {"revision_id": r.id, "status": r.status})
    session.flush()
    return r


def create_revision(session, settings: Settings, *, clip_id: str, base_version_id: str, instruction: str, comment_ids=(), anchor_t: float | None = None, ask=None) -> M.RevisionRequest:
    clip = session.get(M.Clip, clip_id)
    base = session.get(M.ClipVersion, base_version_id)
    if not clip or not base or base.clip_id != clip_id:
        raise RevisionError("not_found", "unknown clip or version")
    if current_version(session, clip_id).id != base_version_id:
        raise RevisionError("not_latest", "Revise the latest version of the clip.")
    instruction = (instruction or "").strip()
    if len(instruction) > 2000:
        raise RevisionError("too_long", "keep the request under 2000 characters")
    sents = transcript(session, clip.source_id)
    spec = base.spec
    aliases = _aliases(session, clip.source_id)
    if not instruction:
        interp = I.interpret_rules("", base_spec=spec, sents=sents, aliases=aliases, prefs=settings.owner_prefs, clip_start_k=spec["start_k"])
    else:
        reading = I.read_rules(instruction, base_spec=spec, sents=sents, clip_start_k=spec["start_k"], anchor_t=anchor_t, base_plan_start=base.source_start)
        interpreter = "rules/2"
        if reading["residual"] and settings.interpreter_model:
            m = LI.read_residual(reading["residual"], model=settings.interpreter_model, base_spec=spec, sents=sents, context=_context(session, clip, base), ask=ask or LI.default_ask)
            reading["ops"] += m["ops"]
            reading["pending"] += m["pending"]
            reading["issues"] += m["issues"]
            reading["residual"] = []
            interpreter = f"rules/2+ollama:{settings.interpreter_model}"
        interp = I.build_result(reading, instruction=instruction, interpreter=interpreter, base_spec=spec, sents=sents, aliases=aliases, prefs=settings.owner_prefs, clip_start_k=spec["start_k"])
    r = _record_revision(session, clip, base, instruction, interp, comment_ids)
    if interp["status"] == "needs_choice":
        p = interp["pending"][0]
        job = enqueue_headline_job(session, clip_id=clip_id, direction=p.get("direction", ""), revision_id=r.id)
        r.job_id = job.id
        r.status = "generating_headlines"
    return r


def create_revision_from_headline(session, settings: Settings, *, clip_id: str, base_version_id: str, option_id: str | None = None, text: str | None = None) -> M.RevisionRequest:
    """Headline Studio: the owner chose (or typed) a headline. The choice becomes an ordinary revision the owner then confirms."""
    clip = session.get(M.Clip, clip_id)
    base = session.get(M.ClipVersion, base_version_id)
    if not clip or not base or base.clip_id != clip_id:
        raise RevisionError("not_found", "unknown clip or version")
    if current_version(session, clip_id).id != base_version_id:
        raise RevisionError("not_latest", "Revise the latest version of the clip.")
    opt = None
    if option_id:
        opt = session.get(M.HeadlineOption, option_id)
        if not opt or opt.clip_id != clip_id:
            raise RevisionError("not_found", "unknown headline option")
        text = opt.text
    text = (text or "").strip()
    if not text:
        raise RevisionError("empty", "Choose one of the options or type a headline.")
    sents = transcript(session, clip.source_id)
    ops = [{"op": "set_headline", "args": {"text": text}, "source": f"headline {'option' if opt else 'typed by you'}: {text}", "origin": "owner_choice"}]
    interp = I.interpretation_from_operations(ops, instruction=f'Use the headline "{text}"', interpreter="headline-studio", base_spec=base.spec, sents=sents,
                                              aliases=_aliases(session, clip.source_id), prefs=settings.owner_prefs, clip_start_k=base.spec["start_k"])
    r = _record_revision(session, clip, base, f'Use the headline "{text}"', interp, [])
    if opt:
        opt.selected_at, opt.selected_revision_id = now(), r.id
    return r


def choose_headline(session, settings: Settings, revision_id: str, option_id: str | None = None, text: str | None = None) -> M.RevisionRequest:
    r = session.get(M.RevisionRequest, revision_id)
    if not r:
        raise RevisionError("not_found", "unknown revision")
    if r.status not in {"needs_choice", "generating_headlines", "awaiting_confirmation"}:
        raise RevisionError("not_choosable", f"This request is '{r.status}'; there is no headline to choose.")
    clip, base = session.get(M.Clip, r.clip_id), session.get(M.ClipVersion, r.base_version_id)
    opt = None
    if option_id:
        opt = session.get(M.HeadlineOption, option_id)
        if not opt or opt.clip_id != r.clip_id:
            raise RevisionError("not_found", "unknown headline option")
        text = opt.text
    text = (text or "").strip()
    if not text:
        raise RevisionError("empty", "Choose one of the options or type a headline.")
    interp = json.loads(r.interpretation_json)
    new = I.apply_choice(interp, headline=text, base_spec=base.spec, sents=transcript(session, clip.source_id), aliases=_aliases(session, clip.source_id),
                         prefs=settings.owner_prefs, clip_start_k=base.spec["start_k"])
    new["target"] = interp.get("target", {})
    new["chosen_headline"] = {"text": text, "option_id": option_id}
    r.interpretation_json, r.status = canon(new), STATUS_OF[new["status"]]
    if opt:
        opt.selected_at, opt.selected_revision_id = now(), r.id
    audit(session, "revision.headline_chosen", "clip", r.clip_id, {"revision_id": r.id, "option_id": option_id, "text": text})
    session.flush()
    return r


# ------------------------------------------------------------------ headline options (Headline Intelligence)
def enqueue_headline_job(session, *, clip_id: str, direction: str = "", revision_id: str | None = None, version_id: str | None = None) -> M.Job:
    v = session.get(M.ClipVersion, version_id) if version_id else current_version(session, clip_id)
    return enqueue_job(session, kind="headlines", resource="gpu", key=f"headlines:{clip_id}:{new_id('h')}", subject=("clip", clip_id), max_attempts=1,
                       payload={"clip_id": clip_id, "version_id": v.id, "direction": (direction or "")[:120], "revision_id": revision_id})


def enqueue_assessment_job(session, *, version_id: str, priority: int = 0) -> M.Job:
    v = session.get(M.ClipVersion, version_id)
    return enqueue_job(session, kind="assess", resource="gpu", key=f"assess:{version_id}:{new_id('a')}", subject=("clip", v.clip_id), max_attempts=1, priority=priority, payload={"version_id": version_id})


def enqueue_story_plan_job(session, *, version_id: str, production_id: str | None = None, auto_variant: str | None = None) -> M.Job:
    """production_id/auto_variant are set only by a Story Edit production: the finished plan is then rendered as the permitted variant (still a new version; nothing is approved)."""
    v = session.get(M.ClipVersion, version_id)
    extra = {k: x for k, x in (("production_id", production_id), ("auto_variant", auto_variant)) if x}
    return enqueue_job(session, kind="story_plan", resource="gpu", key=f"story_plan:{version_id}:{new_id('p')}", subject=("clip", v.clip_id), max_attempts=1, priority=1, payload={"version_id": version_id, **extra})


def enqueue_broll_plan_job(session, *, version_id: str) -> M.Job:
    v = session.get(M.ClipVersion, version_id)
    return enqueue_job(session, kind="broll_plan", resource="gpu", key=f"broll_plan:{version_id}:{new_id('p')}", subject=("clip", v.clip_id), max_attempts=1, priority=1, payload={"version_id": version_id})


def store_headline_set(session, *, clip_id: str, version_id: str, direction: str, result: dict, job_id: str | None, revision_id: str | None) -> M.HeadlineSet:
    hs = M.HeadlineSet(id=new_id("hls"), clip_id=clip_id, version_id=version_id, direction=direction or "", model=result.get("model"), status=result["status"],
                       payoff=result.get("payoff", ""), message=result.get("message", ""), rejected_json=canon(result.get("rejected", [])), job_id=job_id, revision_id=revision_id)
    session.add(hs)
    session.flush()
    for i, o in enumerate(result.get("options", [])):
        session.add(M.HeadlineOption(id=new_id("hlo"), set_id=hs.id, clip_id=clip_id, position=i, text=o["text"], approach=o["approach"], evidence_json=canon(o["evidence"]),
                                     why=o.get("why", ""), readability=o["readability"], warnings_json=canon(o.get("warnings", [])), recommended=bool(o.get("recommended"))))
    audit(session, "headlines.generated", "clip", clip_id, {"set_id": hs.id, "status": result["status"], "n": len(result.get("options", [])), "model": result.get("model")})
    if revision_id and (rev := session.get(M.RevisionRequest, revision_id)):
        interp = json.loads(rev.interpretation_json)
        if interp.get("pending"):
            interp["pending"][0]["set_id"] = hs.id
        rev.interpretation_json = canon(interp)
        if rev.status == "generating_headlines":
            rev.status = "needs_choice"
    session.flush()
    return hs


def headline_sets(session, clip_id: str) -> list[dict]:
    """Every headline set for the clip, newest first, with each option's lifecycle: proposed -> selected -> rendered -> approved (derived from versions and approvals)."""
    versions = list(session.execute(select(M.ClipVersion).where(M.ClipVersion.clip_id == clip_id).order_by(M.ClipVersion.number)).scalars())
    out = []
    for hs in session.execute(select(M.HeadlineSet).where(M.HeadlineSet.clip_id == clip_id).order_by(M.HeadlineSet.created_at.desc(), M.HeadlineSet.id.desc())).scalars():
        opts = []
        for o in session.execute(select(M.HeadlineOption).where(M.HeadlineOption.set_id == hs.id).order_by(M.HeadlineOption.position)).scalars():
            rendered = [v for v in versions if v.headline.strip().lower() == o.text.strip().lower()]
            approved = [v.number for v in rendered if approval_state(session, v.id)["state"] == "approved"]
            state = "approved" if approved else "rendered" if rendered else "selected" if o.selected_at else "proposed"
            opts.append({"id": o.id, "text": o.text, "approach": o.approach, "evidence": json.loads(o.evidence_json or "[]"), "why": o.why, "readability": o.readability,
                         "warnings": json.loads(o.warnings_json or "[]"), "recommended": bool(o.recommended), "state": state,
                         "rendered_in": [v.number for v in rendered], "approved_in": approved})
        out.append({"id": hs.id, "status": hs.status, "model": hs.model, "direction": hs.direction, "payoff": hs.payoff, "message": hs.message, "created_at": hs.created_at.isoformat(),
                    "version_id": hs.version_id, "revision_id": hs.revision_id, "rejected": json.loads(hs.rejected_json or "[]"), "options": opts})
    return out


def confirm_revision(session, settings: Settings, revision_id: str) -> M.Job:
    r = session.get(M.RevisionRequest, revision_id)
    if not r:
        raise RevisionError("not_found", "unknown revision")
    if r.job_id and r.status in {"queued", "running", "completed"}:
        return session.get(M.Job, r.job_id)
    if r.status != "awaiting_confirmation":
        raise RevisionError("not_confirmable", f"This request is '{r.status}'; there is nothing to render.")
    interp = json.loads(r.interpretation_json)
    if interp.get("blockers"):
        raise RevisionError("blocked", "A blocking problem must be fixed first: " + interp["blockers"][0]["text"])
    clip = session.get(M.Clip, r.clip_id)
    base = session.get(M.ClipVersion, r.base_version_id)
    if current_version(session, r.clip_id).id != base.id:
        raise RevisionError("stale", "A newer version exists; make a new request from the latest version.")
    # re-validate from the stored operations: the request and the stored proposal must still agree
    re = I.interpretation_from_operations([{"op": o["op"], "args": o["args"], "source": o.get("source", ""), "origin": o.get("origin", "rules")} for o in interp["operations"]], instruction=r.instruction,
                                          interpreter=interp["interpreter"], base_spec=base.spec, sents=transcript(session, clip.source_id),
                                          aliases=_aliases(session, clip.source_id), prefs=settings.owner_prefs, clip_start_k=base.spec["start_k"])
    if re["status"] != "ready" or re["proposed_spec"] != interp["proposed_spec"]:
        raise RevisionError("stale", "The proposal no longer validates; make a new request.")
    spec = re["proposed_spec"]
    full = base.spec
    h = spec_hash(full["profile"], full["preset"], spec)
    existing = session.execute(select(M.ClipVersion).where(M.ClipVersion.clip_id == r.clip_id, M.ClipVersion.spec_hash == h)).scalar_one_or_none()
    if existing:
        if existing.id == base.id:
            raise RevisionError("no_change", "That request would not change the clip.")
        r.status, r.result_version_id, r.spec_hash, r.confirmed_at, r.completed_at = "completed", existing.id, h, now(), now()
        raise RevisionError("exists", f"An identical version already exists (v{existing.number}).", version_id=existing.id)
    version_id = new_id("ver")
    job = enqueue_job(session, kind="render_revision", resource="gpu", key=f"render:{r.clip_id}:{h}", subject=("clip", r.clip_id),
                      payload={"version_id": version_id, "clip_id": r.clip_id, "revision_id": r.id, "base_version_id": base.id, "profile": full["profile"], "preset": full["preset"],
                               "spec": spec, "expected": re["expected"], "operations": re["operations"]})
    r.status, r.job_id, r.spec_hash, r.confirmed_at = "queued", job.id, h, now()
    audit(session, "revision.confirmed", "clip", r.clip_id, {"revision_id": r.id, "job_id": job.id, "spec_hash": h})
    session.flush()
    return job


# ------------------------------------------------------------------ jobs
def enqueue_job(session, *, kind, resource, key, subject, payload, priority=0, max_attempts=None) -> M.Job:
    ex = session.execute(select(M.Job).where(M.Job.idempotency_key == key)).scalar_one_or_none()
    if ex:
        return ex
    j = M.Job(id=new_id("job"), kind=kind, status="queued", idempotency_key=key, subject_type=subject[0], subject_id=subject[1], resource=resource, priority=priority,
              input_json=canon(payload), max_attempts=max_attempts or 2)
    session.add(j)
    session.add(M.JobEvent(job_id=j.id, kind="queued", data_json="{}"))
    session.flush()
    return j


def claim_next_job(session, settings: Settings, worker_id: str) -> M.Job | None:
    cands = session.execute(select(M.Job.id, M.Job.resource).where(M.Job.status == "queued").order_by(M.Job.priority, M.Job.created_at, M.Job.id)).all()
    expires = now() + timedelta(seconds=settings.lease_seconds)
    for jid, resource in cands:
        res = session.execute(text(
            "UPDATE job SET status='running', attempts=attempts+1, lease_owner=:w, lease_expires_at=:e, started_at=:n WHERE id=:id AND status='queued' AND ("
            " (resource='gpu' AND NOT EXISTS (SELECT 1 FROM job WHERE status='running' AND resource='gpu'))"
            " OR (resource!='gpu' AND (SELECT count(*) FROM job WHERE status='running' AND resource!='gpu') < 2))"),
            {"w": worker_id, "e": expires.isoformat(sep=" "), "n": now().isoformat(sep=" "), "id": jid})
        if res.rowcount == 1:
            session.expire_all()
            j = session.get(M.Job, jid)
            session.add(M.JobEvent(job_id=jid, kind="started", data_json=canon({"attempt": j.attempts, "worker": worker_id})))
            rid = json.loads(j.input_json).get("revision_id")
            if rid and j.kind == "render_revision" and (rev := session.get(M.RevisionRequest, rid)):
                rev.status = "running"
            session.flush()
            return j
    return None


def heartbeat(session, job_id: str, settings: Settings) -> None:
    session.execute(text("UPDATE job SET lease_expires_at=:e WHERE id=:id AND status='running'"), {"e": (now() + timedelta(seconds=settings.lease_seconds)).isoformat(sep=" "), "id": job_id})


def add_job_event(session, job_id: str, kind: str, data: dict | None = None) -> None:
    session.add(M.JobEvent(job_id=job_id, kind=kind, data_json=canon(data or {})))


def _revisions_of(session, job: M.Job):
    return list(session.execute(select(M.RevisionRequest).where(M.RevisionRequest.job_id == job.id)).scalars())


def fail_job(session, job_id: str, error: dict) -> None:
    j = session.get(M.Job, job_id)
    j.status, j.error_json, j.finished_at, j.lease_owner = "failed", canon(error), now(), None
    for r in _revisions_of(session, j):
        if j.kind == "render_revision":
            r.status, r.error_json, r.completed_at = "failed", canon(error), now()
        elif j.kind == "headlines" and r.status == "generating_headlines":
            r.status = "needs_choice"                  # the owner can still type a headline or ask again
            interp = json.loads(r.interpretation_json)
            interp.setdefault("issues", []).append(I._issue("model_unavailable", "Headline options could not be written: " + error.get("message", "the job failed"), clause=""))
            r.interpretation_json = canon(interp)
    session.add(M.JobEvent(job_id=job_id, kind="failed", data_json=canon(error)))
    audit(session, "job.failed", "job", job_id, error)


def succeed_job(session, job_id: str, result: dict, version_id: str | None) -> None:
    j = session.get(M.Job, job_id)
    j.status, j.result_json, j.finished_at, j.lease_owner = "succeeded", canon(result), now(), None
    for r in _revisions_of(session, j):
        if j.kind == "render_revision":
            r.status, r.result_version_id, r.completed_at = "completed", version_id, now()
    session.add(M.JobEvent(job_id=job_id, kind="succeeded", data_json=canon({"version_id": version_id})))


def recover_interrupted(session, settings: Settings) -> int:
    n = 0
    for j in session.execute(select(M.Job).where(M.Job.status == "running", M.Job.lease_expires_at < now())).scalars().all():
        n += 1
        session.add(M.JobEvent(job_id=j.id, kind="interrupted", data_json=canon({"attempt": j.attempts, "worker": j.lease_owner})))
        if j.attempts < j.max_attempts:
            j.status, j.lease_owner, j.lease_expires_at = "queued", None, None
            for r in _revisions_of(session, j):
                if j.kind == "render_revision":
                    r.status = "queued"
        else:
            fail_job(session, j.id, {"code": "interrupted", "message": "The job was interrupted more than once and was not retried again.", "stage": "unknown"})
    return n


# ------------------------------------------------------------------ library: one persistent inventory built from the authoritative records
OPEN_REVISION = {"awaiting_confirmation", "needs_choice", "needs_clarification", "generating_headlines", "unsupported"}


def review_status(session, clip: M.Clip) -> dict:
    """The clip's review state, derived (never stored) from versions, approvals and revision requests."""
    cur = current_version(session, clip.id)
    ap = approval_state(session, cur.id)
    revs = list(session.execute(select(M.RevisionRequest).where(M.RevisionRequest.clip_id == clip.id).order_by(M.RevisionRequest.created_at.desc())).scalars())
    active = next((r for r in revs if r.status in {"queued", "running"}), None)
    open_ = next((r for r in revs if r.status in OPEN_REVISION and r.base_version_id == cur.id), None)
    if active:
        state = "revision_in_progress"
    elif open_ and ap["state"] != "approved":
        state = "revision_requested"
    elif ap["state"] == "approved":
        state = "approved"
    elif ap["state"] in {"rejected", "deferred"}:
        state = ap["state"]
    elif cur.number > 1:
        state = "revised"
    else:
        state = "awaiting_review"
    return {"state": state, "current": cur, "approval": ap, "active_revision_id": active.id if active else None, "open_revision_id": open_.id if open_ else None}


def approved_versions(session, clip_id: str) -> list[dict]:
    out = []
    for v in session.execute(select(M.ClipVersion).where(M.ClipVersion.clip_id == clip_id).order_by(M.ClipVersion.number)).scalars():
        a = approval_state(session, v.id)
        if a["state"] == "approved":
            out.append({"version_id": v.id, "number": v.number, "is_test": a["is_test"], "decided_at": a["decided_at"], "sha256": v.sha256})
    return out
