"""Domain rules: versions, checks, approvals, revisions and the job lifecycle. All state changes go through here; the API and worker stay thin."""
from __future__ import annotations
import hashlib, json, secrets
from datetime import timedelta
from pathlib import Path
from sqlalchemy import select, text, func, literal_column
from . import interpret as I, models as M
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
def normalized_spec(spec: dict) -> dict:
    return {"start_k": spec["start_k"], "end_k": spec["end_k"], "payoff_k": spec.get("payoff_k"), "headline": spec["headline"], "emphasis": list(spec.get("emphasis", []))}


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


def create_revision(session, settings: Settings, *, clip_id: str, base_version_id: str, instruction: str, comment_ids=(), anchor_t: float | None = None) -> M.RevisionRequest:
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
    interp = I.interpret_rules(instruction, base_spec=spec, sents=sents, aliases=_aliases(session, clip.source_id), prefs=settings.owner_prefs, clip_start_k=spec["start_k"],
                               anchor_t=anchor_t, base_plan_start=base.source_start)
    interp["target"] = {"clip_id": clip_id, "code": clip.code, "base_version_id": base_version_id, "base_version_number": base.number}
    status = {"ready": "awaiting_confirmation", "needs_clarification": "needs_clarification", "unsupported": "unsupported"}[interp["status"]]
    r = M.RevisionRequest(id=new_id("rev"), clip_id=clip_id, base_version_id=base_version_id, instruction=instruction, comment_ids_json=json.dumps(list(comment_ids)),
                          interpretation_json=canon(interp), interpreter=interp["interpreter"], status=status)
    session.add(r)
    session.flush()
    for o in interp["operations"]:
        session.add(M.FeedbackEvent(revision_id=r.id, clip_id=clip_id, campaign_id=clip.campaign_id, scope="clip", category=o["op"], supported=True, text=o.get("source", "")[:300]))
    for u in interp["unsupported"]:
        session.add(M.FeedbackEvent(revision_id=r.id, clip_id=clip_id, campaign_id=clip.campaign_id, scope="clip", category="unsupported:" + u["topic"], supported=False, text=u["text"][:300]))
    audit(session, "revision.requested", "clip", clip_id, {"revision_id": r.id, "status": status})
    session.flush()
    return r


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
    re = I.interpretation_from_operations([{"op": o["op"], "args": o["args"], "source": o.get("source", "")} for o in interp["operations"]], instruction=r.instruction,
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
            if rid and (rev := session.get(M.RevisionRequest, rid)):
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
        r.status, r.error_json, r.completed_at = "failed", canon(error), now()
    session.add(M.JobEvent(job_id=job_id, kind="failed", data_json=canon(error)))
    audit(session, "job.failed", "job", job_id, error)


def succeed_job(session, job_id: str, result: dict, version_id: str | None) -> None:
    j = session.get(M.Job, job_id)
    j.status, j.result_json, j.finished_at, j.lease_owner = "succeeded", canon(result), now(), None
    for r in _revisions_of(session, j):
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
                r.status = "queued"
        else:
            fail_job(session, j.id, {"code": "interrupted", "message": "The job was interrupted more than once and was not retried again.", "stage": "unknown"})
    return n
