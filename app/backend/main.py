from __future__ import annotations
import asyncio, json, sys
from pathlib import Path
from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from . import campaigns as CA, library as LIB, models as M, services as S
from .db import make_engine, make_session_factory
from .migrate import upgrade
from .security import COOKIE, SecurityMiddleware, load_or_create_token
from .settings import PROJECT_ROOT, Settings

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))     # clipcore (stdlib-only library) for headline grounding and text checks


class CommentIn(BaseModel):
    version_id: str
    t_start: float
    t_end: float | None = None
    body: str = Field(min_length=1, max_length=2000)


class RevisionIn(BaseModel):
    base_version_id: str
    instruction: str = Field(max_length=2000)
    comment_ids: list[str] = []
    anchor_t: float | None = None


class HeadlineRequestIn(BaseModel):
    direction: str = Field(default="", max_length=120)
    version_id: str | None = None


class HeadlineChoiceIn(BaseModel):
    option_id: str | None = None
    text: str | None = Field(default=None, max_length=120)
    base_version_id: str | None = None


class CampaignUrlIn(BaseModel):
    url: str = Field(max_length=500)


class DecisionIn(BaseModel):
    decision: str
    acknowledged: list[str] = []
    note: str = Field(default="", max_length=1000)
    is_test: bool = False


def create_app(settings: Settings | None = None, extra_hosts: tuple[str, ...] = ()) -> FastAPI:
    settings = settings or Settings()
    upgrade(settings)
    engine = make_engine(settings)
    factory = make_session_factory(engine)
    token = load_or_create_token(settings)
    with factory() as _s:
        if CA.backfill_links(_s):
            _s.commit()
    app = FastAPI(title="Clip operations", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SecurityMiddleware, settings=settings, token=token, extra_hosts=extra_hosts)
    app.state.settings, app.state.factory, app.state.token = settings, factory, token

    def db():
        s = factory()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    @app.exception_handler(S.ApprovalBlocked)
    async def _ab(_, e): return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=409)

    @app.exception_handler(S.RevisionError)
    async def _re(_, e): return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=404 if e.code == "not_found" else 409)

    # ---------------------------------------------------------------- serialisation
    def version_dict(s, v: M.ClipVersion) -> dict:
        rows = S.latest_checks(s, v.id)
        spec, meta = v.spec, v.meta
        sents = S.transcript(s, s.get(M.Clip, v.clip_id).source_id) if False else None
        return {"id": v.id, "number": v.number, "kind": v.kind, "parent_version_id": v.parent_version_id, "headline": v.headline, "duration_s": v.duration_s,
                "source_start": v.source_start, "source_end": v.source_end, "start_k": spec["start_k"], "end_k": spec["end_k"], "sha256": v.sha256, "bytes": v.bytes,
                "created_at": v.created_at.isoformat(), "media_url": f"/media/versions/{v.id}", "approval": S.approval_state(s, v.id), "summary": S.check_summary(rows),
                "operations": meta.get("operations", []), "review_flags": meta.get("review_flags", []), "change_note": meta.get("change_note", ""),
                "first_line": (meta.get("plan") or {}).get("first_line"), "last_line": (meta.get("plan") or {}).get("last_line"), "revision_id": meta.get("revision_id"),
                "preset": spec.get("preset")}

    def check_dict(r: M.CheckResult) -> dict:
        return {"id": r.check_id, "title": r.title, "severity": r.severity, "status": r.status, "detail": r.detail, "evidence": json.loads(r.evidence_json or "{}")}

    def revision_dict(s, r: M.RevisionRequest) -> dict:
        job = s.get(M.Job, r.job_id) if r.job_id else None
        return {"id": r.id, "base_version_id": r.base_version_id, "instruction": r.instruction, "status": r.status, "interpreter": r.interpreter,
                "interpretation": json.loads(r.interpretation_json) if r.interpretation_json else None, "result_version_id": r.result_version_id,
                "error": json.loads(r.error_json) if r.error_json else None, "created_at": r.created_at.isoformat(),
                "job": job_dict(s, job, events=True) if job else None, "headline_set": _revision_headline_set(s, r)}

    def _revision_headline_set(s, r: M.RevisionRequest):
        interp = json.loads(r.interpretation_json) if r.interpretation_json else {}
        sid = ((interp.get("pending") or [{}])[0]).get("set_id")
        if not sid:
            return None
        return next((x for x in S.headline_sets(s, r.clip_id) if x["id"] == sid), None)

    def job_dict(s, j: M.Job, events: bool = False) -> dict:
        d = {"id": j.id, "kind": j.kind, "status": j.status, "resource": j.resource, "attempts": j.attempts, "subject_type": j.subject_type, "subject_id": j.subject_id,
             "created_at": j.created_at.isoformat(), "started_at": j.started_at.isoformat() if j.started_at else None,
             "finished_at": j.finished_at.isoformat() if j.finished_at else None, "error": json.loads(j.error_json) if j.error_json else None}
        if events:
            evs = s.execute(select(M.JobEvent).where(M.JobEvent.job_id == j.id).order_by(M.JobEvent.id)).scalars().all()
            d["events"] = [{"ts": e.ts.isoformat(), "kind": e.kind, "data": json.loads(e.data_json or "{}")} for e in evs][-40:]
            stage = next((e for e in reversed(evs) if e.kind in {"stage", "engine_progress"}), None)
            d["stage"] = json.loads(stage.data_json).get("stage") if stage else None
        return d

    def clip_state(s, clip: M.Clip) -> dict:
        cur = S.current_version(s, clip.id)
        rev = s.execute(select(M.RevisionRequest).where(M.RevisionRequest.clip_id == clip.id).order_by(M.RevisionRequest.created_at.desc())).scalars().first()
        ap = S.approval_state(s, cur.id)
        state = ap["state"] if ap["state"] != "undecided" else "needs_review"
        active = rev if rev and rev.status in {"queued", "running"} else None
        if active:
            state = "revising"
        return {"state": state, "current": cur, "approval": ap, "active_revision_id": active.id if active else None, "latest_revision_status": rev.status if rev else None}

    # ---------------------------------------------------------------- auth + health
    @app.get("/api/health")
    def health(): return {"ok": True}

    @app.get("/auth/{t}")
    def auth(t: str):
        import hmac
        if not hmac.compare_digest(t, token):
            return JSONResponse({"error": {"code": "bad_token", "message": "That link is not valid."}}, status_code=403)
        r = RedirectResponse("/", status_code=303)
        r.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/", max_age=60 * 60 * 24 * 30)
        return r

    @app.get("/api/session")
    def session_info():
        return {"authenticated": True, "owner_prefs": settings.owner_prefs, "external_ai_enabled": settings.external_ai_enabled,
                "interpreter": settings.interpreter_model or "rules", "data_dir": str(settings.data_dir)}

    # ---------------------------------------------------------------- reads
    @app.get("/api/clips")
    def clips(s=Depends(db)):
        out = []
        for c in s.execute(select(M.Clip).order_by(M.Clip.code)).scalars():
            st = clip_state(s, c)
            cur = st["current"]
            out.append({"id": c.id, "code": c.code, "role": c.role, "campaign_id": c.campaign_id, "headline": cur.headline, "duration_s": cur.duration_s,
                        "version_number": cur.number, "version_count": len(c.versions), "state": st["state"], "summary": S.check_summary(S.latest_checks(s, cur.id)),
                        "current_version_id": cur.id, "approval_is_test": st["approval"]["is_test"], "thumb": f"/media/versions/{cur.id}"})
        order = {"revising": 0, "needs_review": 1, "deferred": 2, "rejected": 3, "approved": 4}
        out.sort(key=lambda x: (order.get(x["state"], 9), x["code"]))
        return {"clips": out}

    @app.get("/api/clips/{clip_id}")
    def clip_detail(clip_id: str, s=Depends(db)):
        c = s.get(M.Clip, clip_id)
        if not c:
            return JSONResponse({"error": {"code": "not_found", "message": "No such clip."}}, status_code=404)
        st = clip_state(s, c)
        camp = s.get(M.Campaign, c.campaign_id)
        sents = S.transcript(s, c.source_id)
        cur = st["current"]
        lo, hi = max(min(v.spec["start_k"] for v in c.versions) - 3, 0), min(max(v.spec["end_k"] for v in c.versions) + 3, len(sents) - 1)
        revs = s.execute(select(M.RevisionRequest).where(M.RevisionRequest.clip_id == clip_id).order_by(M.RevisionRequest.created_at.desc())).scalars().all()
        return {"clip": {"id": c.id, "code": c.code, "role": c.role, "note": c.note, "state": st["state"], "current_version_id": cur.id, "campaign": {"id": camp.id, "name": camp.name, "marketplace": camp.marketplace, "url": camp.url}},
                "versions": [version_dict(s, v) for v in c.versions],
                "checks": {v.id: [check_dict(r) for r in S.latest_checks(s, v.id)] for v in c.versions},
                "comments": [{"id": x.id, "version_id": x.version_id, "t_start": x.t_start, "t_end": x.t_end, "body": x.body, "created_at": x.created_at.isoformat()} for x in S.list_comments(s, clip_id)],
                "revisions": [revision_dict(s, r) for r in revs],
                "transcript": sents[lo:hi + 1], "owner_prefs": settings.owner_prefs, "headlines": S.headline_sets(s, clip_id),
                "headline_job": next((job_dict(s, j) for j in s.execute(select(M.Job).where(M.Job.kind == "headlines", M.Job.subject_id == clip_id, M.Job.status.in_(["queued", "running"]))).scalars()), None)}

    @app.get("/api/library")
    def library(status: str | None = None, q: str | None = None, campaign: str | None = None, s=Depends(db)):
        return LIB.library(s, status=status, q=q, campaign_id=campaign)

    @app.get("/api/campaigns")
    def campaigns(s=Depends(db)):
        return {"campaigns": [CA.campaign_dict(s, c) for c in s.execute(select(M.Campaign).order_by(M.Campaign.name)).scalars()]}

    @app.put("/api/campaigns/{campaign_id}/url")
    def campaign_url(campaign_id: str, body: CampaignUrlIn, s=Depends(db)):
        try:
            c = CA.set_link(s, campaign_id, body.url)
        except LookupError:
            return JSONResponse({"error": {"code": "not_found", "message": "No such campaign."}}, status_code=404)
        except CA.LinkError as e:
            return JSONResponse({"error": {"code": "bad_link", "message": str(e)}}, status_code=400)
        return CA.campaign_dict(s, c)

    @app.get("/api/today")
    def today(s=Depends(db)):
        counts: dict = {}
        for c in s.execute(select(M.Clip)).scalars():
            k = clip_state(s, c)["state"]
            counts[k] = counts.get(k, 0) + 1
        jobs = s.execute(select(M.Job).where(M.Job.status.in_(["queued", "running"])).order_by(M.Job.created_at)).scalars().all()
        failed = s.execute(select(M.Job).where(M.Job.status == "failed").order_by(M.Job.finished_at.desc()).limit(5)).scalars().all()
        return {"counts": counts, "total_clips": sum(counts.values()), "owner_approved": S.owner_approved_count(s), "active_jobs": [job_dict(s, j, events=True) for j in jobs],
                "recent_failures": [job_dict(s, j) for j in failed],
                "campaigns": [{"id": c.id, "name": c.name, "marketplace": c.marketplace, "platforms": json.loads(c.platforms_json or "[]"), "clips": s.execute(select(func.count()).select_from(M.Clip).where(M.Clip.campaign_id == c.id)).scalar()}
                              for c in s.execute(select(M.Campaign)).scalars()]}

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str, s=Depends(db)):
        j = s.get(M.Job, job_id)
        return job_dict(s, j, events=True) if j else JSONResponse({"error": {"code": "not_found", "message": "No such job."}}, status_code=404)

    # ---------------------------------------------------------------- writes
    @app.post("/api/clips/{clip_id}/comments", status_code=201)
    def add_comment(clip_id: str, body: CommentIn, s=Depends(db)):
        c = S.add_comment(s, clip_id, body.version_id, body.t_start, body.t_end, body.body)
        return {"id": c.id}

    @app.post("/api/clips/{clip_id}/revisions", status_code=201)
    def create_revision(clip_id: str, body: RevisionIn, s=Depends(db)):
        r = S.create_revision(s, settings, clip_id=clip_id, base_version_id=body.base_version_id, instruction=body.instruction, comment_ids=body.comment_ids, anchor_t=body.anchor_t)
        s.flush()
        return revision_dict(s, r)

    @app.post("/api/revisions/{rev_id}/confirm", status_code=202)
    def confirm(rev_id: str, s=Depends(db)):
        job = S.confirm_revision(s, settings, rev_id)
        s.flush()
        return job_dict(s, job, events=True)

    @app.post("/api/revisions/{rev_id}/cancel")
    def cancel(rev_id: str, s=Depends(db)):
        r = s.get(M.RevisionRequest, rev_id)
        if not r or r.status not in {"awaiting_confirmation", "needs_clarification", "unsupported"}:
            raise S.RevisionError("not_cancellable", "Only a request that has not been rendered can be discarded.")
        r.status = "cancelled"
        S.audit(s, "revision.cancelled", "clip", r.clip_id, {"revision_id": r.id})
        return {"ok": True}

    @app.post("/api/clips/{clip_id}/headlines", status_code=202)
    def request_headlines(clip_id: str, body: HeadlineRequestIn, s=Depends(db)):
        if not s.get(M.Clip, clip_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such clip."}}, status_code=404)
        j = S.enqueue_headline_job(s, clip_id=clip_id, direction=body.direction, version_id=body.version_id)
        s.flush()
        return job_dict(s, j)

    @app.post("/api/clips/{clip_id}/headline-revision", status_code=201)
    def headline_revision(clip_id: str, body: HeadlineChoiceIn, s=Depends(db)):
        if not body.base_version_id:
            raise S.RevisionError("bad_request", "base_version_id is required")
        r = S.create_revision_from_headline(s, settings, clip_id=clip_id, base_version_id=body.base_version_id, option_id=body.option_id, text=body.text)
        s.flush()
        return revision_dict(s, r)

    @app.post("/api/revisions/{rev_id}/headline", status_code=200)
    def choose_headline(rev_id: str, body: HeadlineChoiceIn, s=Depends(db)):
        r = S.choose_headline(s, settings, rev_id, option_id=body.option_id, text=body.text)
        s.flush()
        return revision_dict(s, r)

    @app.post("/api/versions/{version_id}/decision", status_code=201)
    def decision(version_id: str, body: DecisionIn, s=Depends(db)):
        a = S.decide(s, settings, version_id, body.decision, acknowledged=body.acknowledged, note=body.note, is_test=body.is_test)
        return {"id": a.id, "state": S.approval_state(s, version_id)}

    @app.post("/api/versions/{version_id}/verify", status_code=202)
    def verify(version_id: str, s=Depends(db)):
        v = s.get(M.ClipVersion, version_id)
        if not v:
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        j = S.enqueue_job(s, kind="verify_version", resource="cpu", key=f"verify:{v.id}:{v.sha256[:12]}:{S.new_id('n')}", subject=("version", v.id), payload={"version_id": v.id})
        s.flush()
        return job_dict(s, j)

    # ---------------------------------------------------------------- media (allow-listed, range-capable)
    @app.get("/media/versions/{version_id}")
    def media(version_id: str, s=Depends(db)):
        v = s.get(M.ClipVersion, version_id)
        if not v:
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        p = Path(v.mp4_path).resolve()
        if p.suffix.lower() != ".mp4" or not any(p.is_relative_to(r) for r in settings.media_roots()) or not p.is_file():
            return JSONResponse({"error": {"code": "not_found", "message": "That file is not available."}}, status_code=404)
        return FileResponse(p, media_type="video/mp4", headers={"Cache-Control": "private, max-age=3600", "Content-Disposition": f'inline; filename="{v.id}.mp4"'})

    # ---------------------------------------------------------------- live updates
    def signature() -> str:
        with factory() as s:
            j = s.execute(select(func.max(M.JobEvent.id))).scalar() or 0
            a = s.execute(select(func.max(M.AuditEvent.id))).scalar() or 0
            return f"{j}.{a}"

    @app.get("/api/stream")
    async def stream(request: Request):
        async def gen():
            last = None
            ticks = 0
            while not await request.is_disconnected():
                sig = await run_in_threadpool(signature)
                if sig != last:
                    last = sig
                    yield f"event: change\ndata: {json.dumps({'sig': sig})}\n\n"
                elif ticks % 20 == 0:
                    yield ": keepalive\n\n"
                ticks += 1
                await asyncio.sleep(0.75)
        return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ---------------------------------------------------------------- frontend
    dist = settings.frontend_dir
    if dist.exists():
        @app.get("/{path:path}")
        def spa(path: str):
            if path.startswith(("api/", "media/")):
                return JSONResponse({"error": {"code": "not_found", "message": "No such endpoint."}}, status_code=404)
            f = (dist / path).resolve()
            if path and f.is_file() and f.is_relative_to(dist.resolve()):
                return FileResponse(f)
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-store"})
    return app
