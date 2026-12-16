from __future__ import annotations
from datetime import datetime, timezone
import asyncio, json, re, sys
from pathlib import Path
from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from . import discovery as DSC, visual_draft as VDR, watermark as WMK, activity as ACT, listing as LS, disclosure as DS, sourcing as SRC, assessments as AS, assets as AST, story_catalog as SCAT, story_edit as SE, story_prefs as PF, story_verify as SV, scoring as SC, campaigns as CA, intake as IN, library as LIB, models as M, packages as PK, production as PR, publications as PB, requirements as RQ, services as S
from . import music_import as MI, meta_downloads as MD
from .db import make_engine, make_session_factory
from .migrate import upgrade
from .security import COOKIE, SecurityMiddleware, load_or_create_token
from .settings import PROJECT_ROOT, Settings

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))     # clipcore (stdlib-only library) for headline grounding and text checks


class AssetIn(BaseModel):
    type: str
    title: str = Field(max_length=160)
    path: str = Field(max_length=500)
    creator: str | None = None
    source_url: str | None = None
    origin: str = "third_party"
    creation_method: str | None = None
    license_name: str | None = None
    license_source: str | None = None
    license_evidence: str | None = None
    commercial_use: str | None = None
    sync_permission: str | None = None
    modification_permission: str | None = None
    attribution_required: str | None = None
    attribution_text: str | None = None
    has_lyrics: str | None = None
    platform_scope: str | None = None
    expires_at: str | None = None
    mood: str | None = None
    purposes: list[str] = []
    notes: str = ""


class BackgroundMusicIn(BaseModel):
    asset_id: str = Field(min_length=1, max_length=120)


class StoryManualIn(BaseModel):
    answer: dict
    note: str = Field(default="", max_length=200)


class StoryReviseIn(BaseModel):
    instruction: str = Field(default="", max_length=600)
    operations: list[dict] = Field(default_factory=list, max_length=12)
    preview: bool = False


class PrefConfirmIn(BaseModel):
    scope: str
    scope_key: str = Field(default="", max_length=80)
    value: float | bool | None = None


class PrefCreateIn(BaseModel):
    kind: str
    value: float | bool
    scope: str
    scope_key: str = Field(default="", max_length=80)


class CategoryIn(BaseModel):
    category: str = Field(max_length=60)


class StoryRenderIn(BaseModel):
    variant: str = Field(pattern="^(visuals|audio|visuals_audio)$")


class AssetPatchIn(BaseModel):
    model_config = {"extra": "allow"}


class ArchiveIn(BaseModel):
    archived: bool = True
    reason: str = Field(default="", max_length=300)


class ClearanceIn(BaseModel):
    campaign_id: str
    status: str
    evidence: str = Field(default="", max_length=1000)


class TrendIn(BaseModel):
    title: str = Field(max_length=200)
    artist: str | None = None
    url: str | None = Field(default=None, max_length=500)
    platform: str | None = None
    date_spotted: str | None = None
    date_checked: str | None = None
    mood: str | None = None
    suggested_use: str | None = None
    evidence_kind: str | None = None
    evidence_note: str | None = None
    popularity_evidence: str | None = None
    owner_note: str | None = None
    rights_status: str | None = None
    campaign_ids: list[str] = []
    notes: str = ""


class TrendPatchIn(BaseModel):
    model_config = {"extra": "allow"}


class AudioRefIn(BaseModel):
    trend_id: str
    treatment: str
    note: str = Field(default="", max_length=500)


class CommentIn(BaseModel):
    version_id: str
    t_start: float
    t_end: float | None = None
    body: str = Field(min_length=1, max_length=2000)


class OwnerCheckIn(BaseModel):
    caption_accuracy: str
    intelligibility: str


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


class SourceIn(BaseModel):
    path: str = Field(max_length=500)
    title: str = Field(default="", max_length=160)
    origin_url: str | None = Field(default=None, max_length=500)


class AuthorizeIn(BaseModel):
    note: str = Field(max_length=600)


class ProductionIn(BaseModel):
    source_id: str
    target_count: int = 3
    duration_min_s: float | None = None
    duration_max_s: float | None = None
    direction: str = Field(default="", max_length=300)
    headline_options: bool = True
    label: str = Field(default="", max_length=60)
    edit_mode: str = "clean"
    story_visuals: bool = True
    story_audio: bool = True
    include_near_misses: bool = True
    near_miss_max: int = 6
    editorial: str = "local"                          # "claude" = the owner's Claude Code session chooses the clips (needs share_transcript); "local" = the engine's own planner
    share_transcript: dict | None = None             # {"confirmed": true, "basis": "..."}: required for editorial=claude
    brand: str | None = None


class FeedbackIn(BaseModel):
    scope: str
    category: str = Field(max_length=40)
    text: str = Field(max_length=1500)
    clip_id: str | None = None
    campaign_id: str | None = None


class ImportIn(BaseModel):
    url: str = Field(max_length=500)


class DismissIn(BaseModel):
    reason: str = Field(default="", max_length=200)


class IntakeIn(BaseModel):
    campaign_url: str = Field(default="", max_length=500)
    requirements_url: str = Field(default="", max_length=500)
    source_url: str = Field(default="", max_length=500)
    brief_text: str = Field(default="", max_length=60000)


class LeadIn(BaseModel):
    url: str = Field(max_length=500)


class AcquireIn(BaseModel):
    confirm_campaign_supplied: bool = False


class LeadFileIn(BaseModel):
    path: str = Field(max_length=500)


class ManualCampaignIn(BaseModel):
    name: str = Field(max_length=120)
    marketplace: str | None = Field(default=None, max_length=60)
    url: str | None = Field(default=None, max_length=500)
    brief: str | None = Field(default=None, max_length=60000)


class BriefIn(BaseModel):
    text: str = Field(max_length=60000)


class PackageIn(BaseModel):
    platform: str
    handle: str = Field(max_length=60)
    caption: str | None = Field(default=None, max_length=2200)
    additional: bool = False
    additional_reason: str = Field(default="", max_length=300)


class ManualCheckIn(BaseModel):
    status: str = "owner_confirmed"
    note: str = Field(default="", max_length=300)


class CaptionIn(BaseModel):
    caption: str = Field(max_length=2200)
    reason: str = Field(default="", max_length=300)


class WithdrawIn(BaseModel):
    reason: str = Field(max_length=300)


class MinutesIn(BaseModel):
    minutes: float


class NoteIn(BaseModel):
    note: str = Field(default="", max_length=300)


class PostedIn(BaseModel):
    post_url: str = Field(max_length=500)
    posted_at: str | None = None
    note: str = Field(default="", max_length=300)
    final_caption: str | None = Field(default=None, max_length=2200)


class SubmittedIn(BaseModel):
    submitted_at: str | None = None
    note: str = Field(default="", max_length=300)
    reference: str | None = Field(default=None, max_length=200)
    submitted_url: str | None = Field(default=None, max_length=500)
    evidence: str | None = Field(default=None, max_length=2000)


class OutcomeIn(BaseModel):
    outcome: str
    reason: str = Field(default="", max_length=1000)
    note: str = Field(default="", max_length=300)
    decided_at: str | None = None
    eligible_views: int | None = None
    approved_cents: int | None = None
    marketplace_ref: str | None = Field(default=None, max_length=200)
    feedback: str | None = Field(default=None, max_length=2000)
    resubmission: str | None = None


class MetricsIn(BaseModel):
    public_views: int | None = None
    eligible_views: int | None = None
    estimated_cents: int | None = None
    approved_cents: int | None = None


class PaidIn(BaseModel):
    settled_cents: int
    settled_at: str | None = None
    note: str = Field(default="", max_length=300)
    currency: str = Field(default="USD", max_length=3)
    payment_ref: str | None = Field(default=None, max_length=200)
    gross_cents: int | None = None
    fee_cents: int | None = None


class CorrectionIn(BaseModel):
    field: str
    value: str | int | None = None
    reason: str = Field(max_length=500)


class CostIn(BaseModel):
    campaign_id: str | None = None
    kind: str = Field(max_length=40)
    cents: int
    note: str = Field(default="", max_length=300)


class WorkIn(BaseModel):
    campaign_id: str | None = None
    clip_id: str | None = None
    activity: str = Field(max_length=60)
    minutes: float
    note: str = Field(default="", max_length=300)


class ManualDraftIn(BaseModel):
    source_id: str
    start_s: float
    end_s: float
    hook: str = Field(max_length=120)
    hook_end_s: float = 2.6
    label: str = Field(default="", max_length=80)


class WatermarkRuleIn(BaseModel):
    default: str | None = None
    platforms: dict[str, str] = Field(default_factory=dict)
    state: str = "owner_confirmed"
    source: str = Field(default="", max_length=400)
    excerpt: str = Field(default="", max_length=600)


class WatermarkAssetIn(BaseModel):
    platform: str = Field(max_length=30)
    path: str = Field(max_length=500)


class WatermarkRevisionIn(BaseModel):
    treatment: str = "follow_rule"
    platform: str = "Instagram"


class DisclosureIn(BaseModel):
    wording: str = Field(max_length=40)
    partner: str = Field(default="", max_length=60)
    overlay_seconds: float = 5.0


class RequirementIn(BaseModel):
    value: object = None
    state: str
    source: str = Field(default="owner", max_length=200)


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
        CA.backfill_links(_s)
        for _c in _s.execute(select(M.Campaign)).scalars().all():
            RQ.seed_reference(_s, _c.id)                                        # only the Serhant reference campaign is seeded, from the owner's brief
        _s.commit()
    app = FastAPI(title="Clip operations", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SecurityMiddleware, settings=settings, token=token, extra_hosts=extra_hosts)
    app.state.settings, app.state.factory, app.state.token = settings, factory, token
    app.state.fetcher = IN.default_fetcher
    app.state.prober = PR.probe
    app.state.installed_models = lambda: None          # None: ask Ollama; tests inject a list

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

    @app.exception_handler(IN.IntakeError)
    async def _ie(_, e): return JSONResponse({"error": {"code": e.code, "message": e.message}}, status_code=404 if e.code == "not_found" else 400)

    @app.exception_handler(PR.ProductionError)
    async def _pr(_, e): return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=404 if e.code == "not_found" else 409 if e.code in {"not_ready", "already_running", "wrong_state"} else 400)

    @app.exception_handler(CA.LinkError)
    async def _le(_, e): return JSONResponse({"error": {"code": "bad_link", "message": str(e)}}, status_code=400)

    @app.exception_handler(PK.PackageError)
    async def _pe(_, e): return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=404 if e.code == "not_found" else 409)

    @app.exception_handler(AST.AssetError)
    async def _ae(_, e): return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=404 if e.code == "not_found" else 409 if e.code in {"asset_blocked", "asset_not_cleared"} else 400)

    @app.exception_handler(PB.PublicationError)
    async def _pu(_, e): return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=404 if e.code == "not_found" else 409 if e.code in {"wrong_state", "file_changed", "not_ready", "manual_checks_pending"} else 400)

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
                "preset": spec.get("preset"), "story": story_summary(meta, s, v.id), "watermark": WMK.review_card(s, v),
                "provenance": meta.get("provenance"), "recommendations": meta.get("advisory"), "editorial_notes": meta.get("editorial_notes"), "render_wall_s": meta.get("render_wall_s")}

    def story_summary(meta: dict, s=None, version_id: str | None = None):
        se = meta.get("story_edit")
        if not se:
            return None
        ver = se.get("verification")
        if ver is None and s is not None and version_id:                     # the frame check is recorded with the version's own assessment, never copied from another version
            a = AS.latest(s, version_id)
            ver = json.loads(a.flags_json or "{}").get("edit_verification") if a else None
        se = {**se, "verification": ver, "applied_edits": SV.annotate(se.get("applied_edits", []), ver)}
        return {"plan_id": se.get("plan_id"), "variant": se.get("variant"), "catalog_version": se.get("catalog_version"), "applied_edits": se.get("applied_edits", []), "music_used": se.get("music_used", []),
                "sfx_used": se.get("sfx_used", []), "audio_measurement": se.get("audio_measurement"), "rights_log": se.get("rights_log", []), "verification": se.get("verification")}

    def check_dict(r: M.CheckResult) -> dict:
        return {"id": r.check_id, "title": r.title, "severity": r.severity, "status": r.status, "detail": r.detail, "evidence": json.loads(r.evidence_json or "{}")}

    LIST_KEYS = ("operations", "unsupported", "questions", "issues", "pending", "changes", "warnings", "blockers", "preserved", "notes")

    def _interp(r: M.RevisionRequest):
        """Interpretations stored by older builds lack lists the current screens expect; fill them (nothing stored is changed)."""
        d = json.loads(r.interpretation_json) if r.interpretation_json else None
        if isinstance(d, dict):
            for k in LIST_KEYS:
                if not isinstance(d.get(k), list):
                    d[k] = []
        return d

    def revision_dict(s, r: M.RevisionRequest) -> dict:
        job = s.get(M.Job, r.job_id) if r.job_id else None
        return {"id": r.id, "base_version_id": r.base_version_id, "instruction": r.instruction, "status": r.status, "interpreter": r.interpreter,
                "interpretation": _interp(r), "result_version_id": r.result_version_id,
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
    def build_info() -> dict:
        """Which code and which front-end this process is serving: lets a deployment prove it is on the intended build."""
        import re, subprocess
        info: dict = {"commit": None, "frontend_assets": [], "db_revision": None}
        try:
            info["commit"] = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=5).stdout.strip() or None
        except Exception:
            pass
        try:
            html = (settings.frontend_dir / "index.html").read_text(encoding="utf-8")
            info["frontend_assets"] = sorted(set(re.findall(r"assets/([\w.\-]+\.(?:js|css))", html)))
        except OSError:
            pass
        try:
            with engine.connect() as c:
                info["db_revision"] = c.exec_driver_sql("select version_num from alembic_version").scalar()
        except Exception:
            pass
        return info
    BUILD = build_info()                                         # read once at start-up: it describes what was loaded, not what is on disk now

    @app.get("/api/health")
    def health(): return {"ok": True, "build": BUILD}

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
    SORTS = ("score_desc", "score_asc", "newest", "oldest", "campaign", "recently_revised", "unscored", "attention")

    def clip_row(s, c: M.Clip) -> dict:
        st = clip_state(s, c)
        cur = st["current"]
        summary = S.check_summary(S.latest_checks(s, cur.id))
        rows = S.latest_checks(s, cur.id)
        mand = [{"id": r.check_id, "title": r.title, "detail": r.detail} for r in rows if r.severity == "mandatory" and r.status == "fail"]
        asm = AS.view(AS.latest(s, cur.id), detail=False)
        flags = [r.check_id for r in rows if r.severity == "advisory" and r.status == "warn"]
        return {"id": c.id, "code": c.code, "role": c.role, "campaign_id": c.campaign_id, "headline": cur.headline, "duration_s": cur.duration_s,
                "version_number": cur.number, "version_count": len(c.versions), "state": st["state"], "summary": summary,
                "current_version_id": cur.id, "approval_is_test": st["approval"]["is_test"], "thumb": f"/media/versions/{cur.id}",
                "assessment": asm, "blocked": bool(mand), "blocked_reasons": mand, "creative_flags": flags, "created_at": c.created_at.isoformat() if c.created_at else "",
                "revised_at": cur.created_at.isoformat() if cur.number > 1 else None}

    def sort_clips(out: list[dict], sort: str) -> list[dict]:
        if sort == "score_asc":
            return sorted(out, key=lambda x: (x["blocked"], x["assessment"] is None, (x["assessment"] or {}).get("awarded", 0), x["code"]))
        if sort == "newest":
            return sorted(out, key=lambda x: x["created_at"], reverse=True)
        if sort == "oldest":
            return sorted(out, key=lambda x: x["created_at"])
        if sort == "campaign":
            return sorted(out, key=lambda x: (x["campaign_id"], AS.rank_key(x)))
        if sort == "recently_revised":
            return sorted(out, key=lambda x: x["revised_at"] or "", reverse=True)
        if sort == "unscored":
            return sorted(out, key=lambda x: (x["assessment"] is not None, x["code"]))
        if sort == "attention":                                    # blocked first, then provisional / flagged, so what needs a person is on top
            return sorted(out, key=lambda x: (not x["blocked"], -len(x["creative_flags"]), x["assessment"] is not None and x["assessment"]["status"] == "complete", x["code"]))
        return sorted(out, key=AS.rank_key)                          # score_desc: reviewable by points, then unscored, then blocked (all visible)

    @app.get("/api/clips")
    def clips(sort: str = "score_desc", s=Depends(db)):
        out = [clip_row(s, c) for c in s.execute(select(M.Clip).order_by(M.Clip.code)).scalars() if c.versions]   # a production clip whose first render has not finished is not reviewable
        sort = sort if sort in SORTS else "score_desc"
        return {"clips": sort_clips(out, sort), "sort": sort, "sorts": list(SORTS), "rubric_version": SC.RUBRIC_VERSION,
                "policy": "Ranked by points earned out of 100. Points that could not be assessed count as 0 for ordering only. Clips without a score follow; clips blocked by a mandatory check are listed last and cannot be posted."}

    @app.get("/api/versions/{version_id}/assessment")
    def version_assessment(version_id: str, s=Depends(db)):
        v = s.get(M.ClipVersion, version_id)
        if not v:
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        hist = [AS.view(a, detail=False) for a in AS.history(s, v.clip_id) if a.version_id == version_id]
        return {"assessment": AS.view(AS.latest(s, version_id)), "history": hist, "rubric": {k: {"label": lab, "max": sum(m for _, _, m, _ in asp)} for k, (lab, asp) in SC.RUBRIC.items()},
                "disclaimer": "An editorial score helps you decide what to review first. It does not predict views, virality, revenue or acceptance, and it never overrides a mandatory check."}

    @app.post("/api/versions/{version_id}/assess")
    def assess_version(version_id: str, s=Depends(db)):
        if not s.get(M.ClipVersion, version_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        j = S.enqueue_assessment_job(s, version_id=version_id); s.commit()
        return {"job_id": j.id}

    @app.post("/api/assessments/assess-all")
    def assess_all(s=Depends(db)):
        """Owner action: score every clip's current version that has no assessment yet (local model, $0)."""
        n = 0
        for c in s.execute(select(M.Clip)).scalars():
            cur = S.current_version(s, c.id) if c.versions else None
            if cur and not AS.latest(s, cur.id):
                S.enqueue_assessment_job(s, version_id=cur.id); n += 1
        s.commit()
        return {"queued": n}

    @app.post("/api/versions/{version_id}/owner-check")
    def owner_check(version_id: str, body: OwnerCheckIn, s=Depends(db)):
        try:
            a = AS.record_owner_check(s, settings, version_id, body.caption_accuracy, body.intelligibility)
        except ValueError as e:
            return JSONResponse({"error": {"code": "invalid", "message": str(e)}}, status_code=400)
        s.commit()
        return {"assessment": AS.view(a)}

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
                "assessments": {v.id: AS.view(AS.latest(s, v.id)) for v in c.versions}, "assessment_history": [AS.view(a, detail=False) for a in AS.history(s, c.id)],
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

    # ---------------------------------------------------------------- feedback (recorded and counted; nothing changes automatically)
    @app.post("/api/feedback", status_code=201)
    def add_feedback(body: FeedbackIn, s=Depends(db)):
        text = body.text.strip()
        if not text or body.scope not in {"clip", "campaign", "general"}:
            return JSONResponse({"error": {"code": "bad_feedback", "message": "Write what you would like changed, and choose what it is about."}}, status_code=400)
        if body.clip_id and not s.get(M.Clip, body.clip_id) or body.campaign_id and not s.get(M.Campaign, body.campaign_id):
            return JSONResponse({"error": {"code": "not_found", "message": "That clip or campaign does not exist."}}, status_code=404)
        e = M.FeedbackEvent(clip_id=body.clip_id, campaign_id=body.campaign_id, scope=body.scope, category=re.sub(r"[^a-z_:]", "", body.category.lower())[:40] or "other", supported=True, text=text)
        s.add(e); s.flush()
        return {"id": e.id}

    @app.get("/api/feedback")
    def feedback(s=Depends(db)):
        rows = s.execute(select(M.FeedbackEvent).order_by(M.FeedbackEvent.id.desc()).limit(200)).scalars().all()
        counts: dict = {}
        for r in rows: counts[r.category] = counts.get(r.category, 0) + 1
        return {"counts": counts, "items": [{"id": r.id, "scope": r.scope, "category": r.category, "text": r.text, "clip_id": r.clip_id, "campaign_id": r.campaign_id, "supported": r.supported, "created_at": r.created_at.isoformat()} for r in rows[:30]],
                "note": "Feedback is recorded and counted so recurring requests are visible. It does not change how the app behaves by itself."}

    # ---------------------------------------------------------------- sources and production
    def no_campaign(): return JSONResponse({"error": {"code": "not_found", "message": "No such campaign."}}, status_code=404)

    @app.get("/api/campaigns/{campaign_id}/sources")
    def list_sources(campaign_id: str, s=Depends(db)):
        if not s.get(M.Campaign, campaign_id): return no_campaign()
        return {"sources": [PR.source_dict(x) for x in s.execute(select(M.Source).where(M.Source.campaign_id == campaign_id).order_by(M.Source.id)).scalars()]}

    @app.post("/api/campaigns/{campaign_id}/sources", status_code=201)
    def add_source(campaign_id: str, body: SourceIn, s=Depends(db)):
        return PR.source_dict(PR.register_source(s, campaign_id, body.path, title=body.title, origin_url=body.origin_url, prober=app.state.prober))

    @app.post("/api/sources/{source_id}/authorize")
    def authorize(source_id: str, body: AuthorizeIn, s=Depends(db)):
        return PR.source_dict(PR.authorize_source(s, source_id, body.note))

    @app.get("/api/campaigns/{campaign_id}/production-readiness")
    def production_readiness(campaign_id: str, source_id: str | None = None, editorial: str = "local", s=Depends(db)):
        if not s.get(M.Campaign, campaign_id): return no_campaign()
        return PR.readiness(s, settings, campaign_id, source_id, installed_models=app.state.installed_models(), editorial="claude" if editorial == "claude" else "local")

    @app.post("/api/campaigns/{campaign_id}/productions", status_code=201)
    def start_production(campaign_id: str, body: ProductionIn, s=Depends(db)):
        cfg = body.model_dump(exclude={"source_id"}, exclude_none=True)
        run = PR.start(s, settings, campaign_id, body.source_id, cfg, installed_models=app.state.installed_models())
        s.flush()
        return PR.run_view(s, run)

    @app.get("/api/productions")
    def list_productions(campaign_id: str | None = None, s=Depends(db)):
        q = select(M.ProductionRun).order_by(M.ProductionRun.created_at.desc())
        if campaign_id: q = q.where(M.ProductionRun.campaign_id == campaign_id)
        return {"runs": [PR.run_view(s, r) for r in s.execute(q.limit(50)).scalars()]}

    @app.get("/api/productions/{run_id}")
    def get_production(run_id: str, s=Depends(db)):
        r = s.get(M.ProductionRun, run_id)
        if not r: return JSONResponse({"error": {"code": "not_found", "message": "No such production."}}, status_code=404)
        return PR.run_view(s, r)

    @app.post("/api/productions/{run_id}/cancel")
    def cancel_production(run_id: str, s=Depends(db)):
        return PR.run_view(s, PR.cancel(s, run_id))

    @app.post("/api/productions/{run_id}/editorial/reuse")
    def reuse_editorial(run_id: str, s=Depends(db)):
        from . import editorial as EL
        r = EL.reuse(s, settings, run_id)
        s.flush()
        return {**r, "production": PR.run_view(s, s.get(M.ProductionRun, run_id))}

    @app.post("/api/productions/{run_id}/editorial/use-local")
    def use_local_editorial(run_id: str, s=Depends(db)):
        PR.use_local_editorial(s, run_id)
        s.flush()
        return PR.run_view(s, s.get(M.ProductionRun, run_id))

    @app.post("/api/productions/{run_id}/resume")
    def resume_production(run_id: str, s=Depends(db)):
        PR.resume(s, run_id)
        s.flush()
        return PR.run_view(s, s.get(M.ProductionRun, run_id))

    # ---------------------------------------------------------------- requirements
    @app.post("/api/campaigns/import", status_code=201)
    def import_campaign(body: ImportIn, s=Depends(db)):
        return IN.import_url(s, body.url, fetcher=app.state.fetcher)

    @app.post("/api/campaigns/intake", status_code=201)
    def intake_campaign(body: IntakeIn, s=Depends(db)):
        """Two pasted links (the campaign page and its requirements page) are enough to save a campaign and show its rules and source leads. Nothing here signs in, joins or downloads."""
        return SRC.intake(s, campaign_url=body.campaign_url, requirements_url=body.requirements_url, source_url=body.source_url, brief_text=body.brief_text, fetcher=app.state.fetcher)

    @app.get("/api/campaigns/{campaign_id}/intake")
    def campaign_intake(campaign_id: str, s=Depends(db)):
        r = SRC.latest_report(s, campaign_id)
        if r is not None:
            return r
        return {"report": None} if s.get(M.Campaign, campaign_id) else no_campaign()          # a campaign added another way has no report yet: not an error

    @app.post("/api/campaigns/{campaign_id}/source-leads", status_code=201)
    def add_source_lead(campaign_id: str, body: LeadIn, s=Depends(db)):
        lead = SRC.add_lead_url(s, campaign_id, body.url, fetcher=app.state.fetcher)
        s.flush()
        return {"lead": SRC.lead_dict(lead), "report": SRC.latest_report(s, campaign_id)}

    @app.post("/api/source-leads/{lead_id}/acquire", status_code=201)
    def acquire_lead(lead_id: str, body: AcquireIn, s=Depends(db)):
        src = SRC.acquire_direct_asset(s, settings, lead_id, body.confirm_campaign_supplied, stream=getattr(app.state, "asset_stream", None), prober=app.state.prober)
        return PR.source_dict(src)

    @app.post("/api/source-leads/{lead_id}/register-file", status_code=201)
    def lead_register_file(lead_id: str, body: LeadFileIn, s=Depends(db)):
        lead = s.get(M.SourceLead, lead_id)
        if not lead:
            return JSONResponse({"error": {"code": "not_found", "message": "No such lead."}}, status_code=404)
        src = PR.register_source(s, lead.campaign_id, body.path, title=lead.label or "", origin_url=lead.url, prober=app.state.prober)
        lead.status, lead.source_id = "acquired", src.id
        s.flush()
        return PR.source_dict(src)

    @app.post("/api/campaigns", status_code=201)
    def create_campaign(body: ManualCampaignIn, s=Depends(db)):
        return IN.create_manual(s, body.name, body.marketplace, body.url, body.brief)

    @app.post("/api/campaigns/{campaign_id}/refresh")
    def refresh_campaign(campaign_id: str, s=Depends(db)):
        if not s.get(M.Campaign, campaign_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such campaign."}}, status_code=404)
        return IN.refresh(s, campaign_id, fetcher=app.state.fetcher)

    @app.get("/api/campaigns/{campaign_id}/activity")
    def campaign_activity(campaign_id: str, s=Depends(db)):
        if not s.get(M.Campaign, campaign_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such campaign."}}, status_code=404)
        return {**ACT.campaign_activity(s, campaign_id), "history": LS.observations(s, campaign_id, 10)}

    @app.post("/api/campaigns/{campaign_id}/standard-window")
    def standard_window(campaign_id: str, s=Depends(db)):
        """The owner applies the documented Content Rewards standard submission window (docs/content-ops/content-rewards-policy.md). Saved as owner-confirmed with that source; nothing is assumed otherwise."""
        c = s.get(M.Campaign, campaign_id)
        if not c:
            return JSONResponse({"error": {"code": "not_found", "message": "No such campaign."}}, status_code=404)
        if (c.marketplace or "") != "Content Rewards" and "contentrewards.com" not in (c.url or ""):
            return JSONResponse({"error": {"code": "not_content_rewards", "message": "The documented standard window applies to Content Rewards campaigns only. Confirm this campaign's own rule instead."}}, status_code=409)
        RQ.add_version(s, campaign_id, {"submission_window_minutes": {"value": RQ.STANDARD_WINDOW_MINUTES, "state": "owner_confirmed", "source": RQ.STANDARD_WINDOW_SOURCE}}, actor="owner", reason="owner applied the documented Content Rewards standard submission window")
        return RQ.summary(s, campaign_id)

    @app.post("/api/campaigns/{campaign_id}/brief")
    def paste_brief(campaign_id: str, body: BriefIn, s=Depends(db)):
        return IN.paste_brief(s, campaign_id, body.text)

    @app.get("/api/campaigns/{campaign_id}/requirements")
    def requirements(campaign_id: str, s=Depends(db)):
        if not s.get(M.Campaign, campaign_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such campaign."}}, status_code=404)
        return RQ.summary(s, campaign_id)

    @app.put("/api/campaigns/{campaign_id}/requirements/{field}")
    def set_requirement(campaign_id: str, field: str, body: RequirementIn, s=Depends(db)):
        if not s.get(M.Campaign, campaign_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such campaign."}}, status_code=404)
        if body.state not in {"owner_confirmed", "owner_preference", "unknown"}:
            return JSONResponse({"error": {"code": "bad_state", "message": "You can mark a value confirmed, a preference or unknown."}}, status_code=400)
        try:
            RQ.add_version(s, campaign_id, {field: {"value": body.value if body.state != "unknown" else None, "state": body.state, "source": body.source or "owner"}}, actor="owner", reason=f"owner set {field}")
        except ValueError as e:
            return JSONResponse({"error": {"code": "bad_field", "message": str(e)}}, status_code=400)
        return RQ.summary(s, campaign_id)

    @app.get("/api/campaigns/{campaign_id}/disclosure")
    def disclosure_plan(campaign_id: str, platform: str = "", s=Depends(db)):
        """What this campaign needs on each platform, kept apart: overlay, caption, native setting, conditional spoken and thumbnail. Reading only."""
        if not s.get(M.Campaign, campaign_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such campaign."}}, status_code=404)
        plats = [platform] if platform else list(PK.PLATFORMS)
        return {"choice": DS.current_choice(s, campaign_id), "wordings": {k: {"label": v["label"], "needs_partner": v["needs_partner"], "guide": v["guide"]} for k, v in DS.WORDINGS.items()},
                "not_accepted": DS.NOT_ACCEPTED, "guide_url": DS.GUIDE_URL, "source": DS.GUIDE_NOTE, "overlay_seconds": {"min": DS.MIN_OVERLAY_S, "max": DS.MAX_OVERLAY_S, "default": DS.DEFAULT_OVERLAY_S},
                "plans": {p: DS.plan(s, campaign_id, p) for p in plats}}

    @app.put("/api/campaigns/{campaign_id}/disclosure")
    def set_disclosure(campaign_id: str, body: DisclosureIn, s=Depends(db)):
        """Record the owner's wording choice as a new requirement version. Only the guide's accepted wordings are saved; the app never guesses a partner name."""
        if not s.get(M.Campaign, campaign_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such campaign."}}, status_code=404)
        try:
            RQ.add_version(s, campaign_id, {"disclosure_wording": {"value": {"wording": body.wording, "partner": body.partner, "overlay_seconds": body.overlay_seconds}, "state": "owner_confirmed", "source": "owner choice (Content Rewards guide, section 6.1)"}},
                           actor="owner", reason="owner chose the paid-promotion wording")
        except ValueError as e:
            return JSONResponse({"error": {"code": "bad_wording", "message": str(e)}}, status_code=400)
        return disclosure_plan(campaign_id, "", s)

    # ---------------------------------------------------------------- watermark rule, asset, revisions (a watermark is optional unless the campaign requires it)
    def watermark_view(s, campaign_id: str) -> dict:
        stat = {p: WMK.status(s, campaign_id, p) for p in PK.PLATFORMS}
        base = WMK.status(s, campaign_id, None)
        fld = WMK.rule_field(s, campaign_id)
        return {"campaign": WMK.status(s, campaign_id, WMK.DEFAULT_PLATFORM), "overall": base, "platforms": stat, "stored_rule": fld, "warnings": PR.publication_warnings(s, campaign_id),
                "states": list(WMK.RULE_STATES), "labels": WMK.LABELS, "disclosure": {"choice": DS.current_choice(s, campaign_id)}}

    @app.post("/api/campaigns/{campaign_id}/manual-drafts", status_code=202)
    def manual_draft(campaign_id: str, body: ManualDraftIn, s=Depends(db)):
        """Queue a clearly labelled manual-range draft (for footage with no speech). The range is the owner's choice, never automatic discovery."""
        try:
            return VDR.queue(s, settings, campaign_id, body.source_id, body.start_s, body.end_s, body.hook, body.hook_end_s, body.label)
        except VDR.DraftError as e:
            return JSONResponse({"error": {"code": e.code, "message": e.message}}, status_code=404 if e.code == "not_found" else 400)

    @app.get("/api/campaigns/{campaign_id}/watermark")
    def watermark_get(campaign_id: str, s=Depends(db)):
        if not s.get(M.Campaign, campaign_id): return no_campaign()
        return watermark_view(s, campaign_id)

    @app.put("/api/campaigns/{campaign_id}/watermark-rule")
    def watermark_set_rule(campaign_id: str, body: WatermarkRuleIn, s=Depends(db)):
        """The owner states or corrects the rule (provenance owner_confirmed). It is a new requirement version; older versions and approved files are untouched."""
        if not s.get(M.Campaign, campaign_id): return no_campaign()
        ev = [{"state": body.default or next(iter(body.platforms.values()), "optional"), "scope": "all", "excerpt": body.excerpt, "source": body.source or "owner", "method": "owner",
               "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "extracted": False}] if body.excerpt else []
        try:
            WMK.set_rule(s, campaign_id, {"default": body.default, "platforms": body.platforms, "evidence": ev}, state=body.state, source=body.source or "owner confirmed against the campaign brief")
        except ValueError as e:
            return JSONResponse({"error": {"code": "bad_rule", "message": str(e)}}, status_code=400)
        return watermark_view(s, campaign_id)

    @app.post("/api/campaigns/{campaign_id}/watermark-asset", status_code=201)
    def watermark_set_asset(campaign_id: str, body: WatermarkAssetIn, s=Depends(db)):
        if not s.get(M.Campaign, campaign_id): return no_campaign()
        if body.platform not in PK.PLATFORMS:
            return JSONResponse({"error": {"code": "bad_platform", "message": f"platform must be one of {list(PK.PLATFORMS)}"}}, status_code=400)
        try:
            WMK.associate_asset(s, campaign_id, body.platform, body.path)
        except ValueError as e:
            return JSONResponse({"error": {"code": "bad_asset", "message": str(e)}}, status_code=400)
        return watermark_view(s, campaign_id)

    @app.post("/api/versions/{version_id}/watermark-revision", status_code=202)
    def watermark_revision(version_id: str, body: WatermarkRevisionIn, s=Depends(db)):
        """Queue a NEW version with the watermark added, removed or corrected. Nothing is approved or inherited."""
        try:
            return WMK.revise(s, version_id, body.treatment, body.platform)
        except WMK.RevisionRefused as e:
            return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=404 if e.code == "not_found" else 409)

    @app.post("/api/versions/{version_id}/disclosure-revision", status_code=202)
    def disclosure_revision(version_id: str, s=Depends(db)):
        try:
            return WMK.revise_disclosure(s, version_id)
        except WMK.RevisionRefused as e:
            return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=404 if e.code == "not_found" else 409)

    # ---------------------------------------------------------------- publishing: packages, publications, money
    def publish_view(s) -> dict:
        approved = []
        pk_versions = {p.version_id for p in s.execute(select(M.PostingPackage).where(M.PostingPackage.status == "ready")).scalars()}
        for v in s.execute(select(M.ClipVersion).order_by(M.ClipVersion.created_at)).scalars():
            a = S.approval_state(s, v.id)
            if a["state"] == "approved":
                clip = s.get(M.Clip, v.clip_id)
                camp = s.get(M.Campaign, clip.campaign_id)
                approved.append({"version_id": v.id, "clip_id": clip.id, "clip_code": clip.code, "number": v.number, "headline": v.headline, "duration_s": v.duration_s, "is_test": a["is_test"],
                                 "export_platform": PK.export_platform(v), "has_package": v.id in pk_versions, "media_url": f"/media/versions/{v.id}", "campaign_id": clip.campaign_id,
                                 "campaign_name": camp.name if camp else None, "platforms": PK.platform_options(s, v.id)})
        pubs = [PB.publication_dict(s, p) for p in s.execute(select(M.Publication).order_by(M.Publication.created_at.desc())).scalars()]
        pkgs = {p.id: PK.package_dict(s, p) for p in s.execute(select(M.PostingPackage).where(M.PostingPackage.status == "ready")).scalars()}
        return {"approved": approved, "publications": pubs, "packages": pkgs, "summary": publish_summary(pubs, approved)}

    def publish_summary(pubs: list[dict], approved: list[dict]) -> dict:
        """What needs the owner, computed from the stored records: nothing here is a browser timer or an invented figure."""
        n = lambda st: sum(1 for p in pubs if p["state"] == st)
        attention = [{"publication_id": p["id"], "clip_code": p["clip_code"], "platform": p["platform"], "state": p["state"], "reason": p["needs_attention"]} for p in pubs if p["needs_attention"]]
        order = {"Submission overdue": 0, "Submission due soon": 1}
        attention.sort(key=lambda a: order.get(a["reason"], 2))
        return {"to_prepare": sum(1 for a in approved if not a["has_package"]), "ready": n("ready"), "posted": n("posted"), "submitted": n("submitted"), "accepted": n("accepted"), "rejected": n("rejected"),
                "paid": n("paid"), "withdrawn": n("withdrawn"), "overdue": sum(1 for p in pubs if p["state"] == "posted" and p["countdown"]["state"] == "overdue"),
                "due_soon": sum(1 for p in pubs if p["state"] == "posted" and p["countdown"]["state"] == "due_soon"),
                "window_unknown": sum(1 for p in pubs if p["state"] == "posted" and p["countdown"]["state"] == "confirmation_needed"),
                "outstanding_approved_cents": sum(p["approved_cents"] or 0 for p in pubs if p["state"] == "accepted" and not p["is_test"]), "attention": attention}

    @app.get("/api/publish")
    def publish(s=Depends(db)): return publish_view(s)

    @app.post("/api/versions/{version_id}/packages", status_code=201)
    def make_package(version_id: str, body: PackageIn, s=Depends(db)):
        p = PK.create_package(s, settings, version_id=version_id, platform=body.platform, handle=body.handle, caption=body.caption, additional=body.additional, additional_reason=body.additional_reason)
        PB.open_for_package(s, p.id)
        s.flush()
        return PK.package_dict(s, p)

    @app.post("/api/packages/{package_id}/checks/{check_id}/confirm")
    def confirm_check(package_id: str, check_id: str, body: NoteIn, s=Depends(db)):
        if not s.get(M.PostingPackage, package_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such package."}}, status_code=404)
        PK.confirm_manual(s, package_id, check_id, body.note)
        return PK.package_dict(s, s.get(M.PostingPackage, package_id))

    @app.post("/api/packages/{package_id}/checks/{check_id}/set")
    def set_check(package_id: str, check_id: str, body: ManualCheckIn, s=Depends(db)):
        if not s.get(M.PostingPackage, package_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such package."}}, status_code=404)
        PK.set_manual(s, package_id, check_id, body.status, body.note)
        return PK.package_dict(s, s.get(M.PostingPackage, package_id))

    @app.put("/api/packages/{package_id}/caption")
    def edit_caption(package_id: str, body: CaptionIn, s=Depends(db)):
        if not s.get(M.PostingPackage, package_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such package."}}, status_code=404)
        return PK.package_dict(s, PK.update_caption(s, package_id, body.caption, body.reason))

    @app.get("/api/versions/{version_id}/platforms")
    def version_platforms(version_id: str, s=Depends(db)):
        if not s.get(M.ClipVersion, version_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        return {"platforms": PK.platform_options(s, version_id)}

    @app.get("/api/versions/{version_id}/package-preview")
    def package_preview(version_id: str, platform: str = "Instagram", s=Depends(db)): return PK.preview(s, version_id, platform)

    @app.post("/api/packages/{package_id}/revalidate")
    def revalidate(package_id: str, s=Depends(db)):
        if not s.get(M.PostingPackage, package_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such package."}}, status_code=404)
        return PK.package_dict(s, PK.revalidate(s, package_id))

    @app.post("/api/packages/{package_id}/reverify")
    def reverify(package_id: str, s=Depends(db)):
        if not s.get(M.PostingPackage, package_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such package."}}, status_code=404)
        PK.reverify(s, package_id)
        return PK.package_dict(s, s.get(M.PostingPackage, package_id))

    @app.get("/media/packages/{package_id}")
    def package_media(package_id: str, s=Depends(db)):
        pkg = s.get(M.PostingPackage, package_id)
        if not pkg:
            return JSONResponse({"error": {"code": "not_found", "message": "No such package."}}, status_code=404)
        r = PK.reverify(s, package_id)                                              # the file is re-hashed every time it is handed over
        s.commit()
        p = Path(pkg.file_path).resolve()
        if not r["ok"] or p.suffix.lower() != ".mp4" or not any(p.is_relative_to(x) for x in settings.media_roots()):
            return JSONResponse({"error": {"code": "file_changed", "message": r["message"]}}, status_code=409)
        return FileResponse(p, media_type="video/mp4", headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="{pkg.platform.lower()}-{pkg.version_id}.mp4"'})

    def pub_out(s, pub): s.flush(); return PB.publication_dict(s, pub)

    @app.post("/api/publications/{pub_id}/posted")
    def pub_posted(pub_id: str, body: PostedIn, s=Depends(db)): return pub_out(s, PB.mark_posted(s, pub_id, body.post_url, body.posted_at, body.note, body.final_caption))

    @app.post("/api/publications/{pub_id}/submitted")
    def pub_submitted(pub_id: str, body: SubmittedIn, s=Depends(db)): return pub_out(s, PB.mark_submitted(s, pub_id, body.submitted_at, body.note, body.reference, body.submitted_url, body.evidence))

    @app.post("/api/publications/{pub_id}/outcome")
    def pub_outcome(pub_id: str, body: OutcomeIn, s=Depends(db)):
        return pub_out(s, PB.decide(s, pub_id, body.outcome, body.reason, body.note, body.decided_at, body.eligible_views, body.approved_cents, body.marketplace_ref, body.feedback, body.resubmission))

    @app.post("/api/publications/{pub_id}/metrics")
    def pub_metrics(pub_id: str, body: MetricsIn, s=Depends(db)): return pub_out(s, PB.record_metrics(s, pub_id, **body.model_dump()))

    @app.post("/api/publications/{pub_id}/paid")
    def pub_paid(pub_id: str, body: PaidIn, s=Depends(db)):
        return pub_out(s, PB.mark_paid(s, pub_id, body.settled_cents, body.settled_at, body.note, body.currency, body.payment_ref, body.gross_cents, body.fee_cents))

    @app.post("/api/publications/{pub_id}/withdraw")
    def pub_withdraw(pub_id: str, body: WithdrawIn, s=Depends(db)): return pub_out(s, PB.withdraw(s, pub_id, body.reason))

    @app.post("/api/publications/{pub_id}/minutes")
    def pub_minutes(pub_id: str, body: MinutesIn, s=Depends(db)): return pub_out(s, PB.set_minutes(s, pub_id, body.minutes))

    @app.get("/api/publications/{pub_id}/estimate")
    def pub_estimate(pub_id: str, s=Depends(db)):
        if not s.get(M.Publication, pub_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such publication."}}, status_code=404)
        return PB.estimate(s, pub_id)

    @app.post("/api/publications/{pub_id}/estimate")
    def pub_apply_estimate(pub_id: str, s=Depends(db)): return pub_out(s, PB.apply_estimate(s, pub_id))

    @app.post("/api/publications/{pub_id}/correction")
    def pub_correct(pub_id: str, body: CorrectionIn, s=Depends(db)): return pub_out(s, PB.correct(s, pub_id, body.field, body.value, body.reason))

    @app.get("/api/money")
    def money(campaign: str | None = None, s=Depends(db)):
        m = PB.money(s, campaign)
        m["costs"] = [{"id": c.id, "campaign_id": c.campaign_id, "kind": c.kind, "cents": c.cents, "note": c.note, "at": c.at.isoformat()} for c in s.execute(select(M.CostEntry).order_by(M.CostEntry.at.desc())).scalars()]
        m["work"] = [{"id": w.id, "campaign_id": w.campaign_id, "activity": w.activity, "minutes": w.minutes, "note": w.note, "at": w.at.isoformat()} for w in s.execute(select(M.WorkLog).order_by(M.WorkLog.at.desc()).limit(50)).scalars()]
        return m

    @app.post("/api/costs", status_code=201)
    def add_cost(body: CostIn, s=Depends(db)):
        c = PB.add_cost(s, body.campaign_id, body.kind, body.cents, body.note)
        return {"id": c.id}

    @app.post("/api/work", status_code=201)
    def add_work(body: WorkIn, s=Depends(db)):
        w = PB.add_work(s, body.campaign_id, body.activity, body.minutes, body.note, body.clip_id)
        return {"id": w.id}

    @app.get("/api/export/publications.csv")
    def export_csv(s=Depends(db)):
        from fastapi.responses import Response
        return Response(PB.export_csv(s), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="publications.csv"', "Cache-Control": "no-store"})

    # ---------------------------------------------------------------- promising campaigns (cache-only reads; refresh runs in the background and never blocks a page)
    def _start_discovery(force: bool = False) -> dict:
        import threading
        with factory() as s0:
            DSC.ensure_status_rows(s0); s0.commit()
            if DSC.is_running(s0):
                return {"started": False, "reason": "A check is already running."}
        sync = getattr(app.state, "discovery_sync", False)

        def work():
            with factory() as s1:
                try:
                    DSC.refresh(s1, fetcher=app.state.fetcher, force=force)
                except Exception as e:                       # a bug must show as 'could not check', never as an empty list
                    s1.rollback()
                    row = s1.get(M.MarketplaceStatus, "content_rewards")
                    if row:
                        row.status, row.error = "failed", f"{type(e).__name__}: {e}"[:300]
                        s1.commit()
        if sync:
            work()
        else:
            threading.Thread(target=work, name="discovery-refresh", daemon=True).start()
        return {"started": True}

    @app.get("/api/promising")
    def promising(include_dismissed: bool = False, s=Depends(db)):
        auto = False
        if settings.auto_discovery and DSC.needs_auto_refresh(s):
            s.commit()
            auto = _start_discovery().get("started", False)
        out = DSC.promising(s, include_dismissed=include_dismissed)
        out["auto_refresh_started"] = auto
        return out

    @app.post("/api/promising/refresh", status_code=202)
    def promising_refresh(s=Depends(db)):
        """Owner-triggered. The list page is not requested again within ten minutes of the last attempt; the saved result is shown instead."""
        DSC.ensure_status_rows(s)
        row = s.get(M.MarketplaceStatus, "content_rewards")
        if row.last_attempt_at and row.status in ("checked", "no_open") and DSC._now() - row.last_attempt_at < DSC.LIST_MIN_INTERVAL:
            return {"started": False, "reason": f"Checked {int((DSC._now() - row.last_attempt_at).total_seconds() // 60)} min ago; the marketplace is not asked again within {int(DSC.LIST_MIN_INTERVAL.total_seconds() // 60)} minutes."}
        s.commit()
        return _start_discovery()

    def _opp(fn, *a, **k):
        try:
            return fn(*a, **k)
        except KeyError:
            raise IN.IntakeError("That opportunity does not exist.", "not_found")

    @app.get("/api/promising/{opportunity_id}")
    def promising_inspect(opportunity_id: str, s=Depends(db)):
        return _opp(DSC.inspect, s, opportunity_id)

    @app.post("/api/promising/{opportunity_id}/dismiss")
    def promising_dismiss(opportunity_id: str, body: DismissIn, s=Depends(db)):
        return _opp(DSC.dismiss, s, opportunity_id, body.reason)

    @app.post("/api/promising/{opportunity_id}/restore")
    def promising_restore(opportunity_id: str, s=Depends(db)):
        return _opp(DSC.restore, s, opportunity_id)

    @app.post("/api/promising/{opportunity_id}/import", status_code=201)
    def promising_import(opportunity_id: str, s=Depends(db)):
        """Brings the campaign into Campaigns through the same intake as a pasted link. It reads that one public page; it never joins, signs in or submits anything."""
        return _opp(DSC.import_opportunity, s, opportunity_id, app.state.fetcher)

    @app.get("/api/today")
    def today(s=Depends(db)):
        counts: dict = {}
        for c in s.execute(select(M.Clip)).scalars():
            if not c.versions:
                continue
            k = clip_state(s, c)["state"]
            counts[k] = counts.get(k, 0) + 1
        jobs = s.execute(select(M.Job).where(M.Job.status.in_(["queued", "running"])).order_by(M.Job.created_at)).scalars().all()
        failed = s.execute(select(M.Job).where(M.Job.status == "failed").order_by(M.Job.finished_at.desc()).limit(5)).scalars().all()
        pubs = s.execute(select(M.Publication)).scalars().all()
        pipeline = {k: sum(1 for p in pubs if p.state == k) for k in ("ready", "posted", "submitted", "accepted", "rejected", "paid")}
        cds = [PB.countdown(p) for p in pubs if p.state in {"posted", "submitted"}]
        pipeline["overdue"] = sum(1 for c in cds if c["state"] == "overdue")
        runs = s.execute(select(M.ProductionRun).where(M.ProductionRun.status.in_(["queued", "running"])).order_by(M.ProductionRun.created_at)).scalars().all()
        pv = publish_view(s)
        to_confirm = []
        for c in s.execute(select(M.Campaign)).scalars():
            rq = RQ.summary(s, c.id)
            unconf = [r["label"] for r in rq["rows"] if r["state"] in {"public_listing", "extracted"} and r["value"] is not None]
            if rq["version"] is None or unconf or rq["missing"]:
                to_confirm.append({"id": c.id, "name": c.name, "no_requirements": rq["version"] is None, "unconfirmed": len(unconf), "missing": rq["missing"]})
        return {"counts": counts, "total_clips": sum(counts.values()), "owner_approved": S.owner_approved_count(s), "active_jobs": [job_dict(s, j, events=True) for j in jobs],
                "publish": {**pv["summary"], "campaigns_to_confirm": to_confirm}, "pipeline": pipeline, "productions": [PR.run_view(s, r) for r in runs],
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



    @app.get("/media/versions/{version_id}/download")
    def private_download(version_id: str, s=Depends(db)):
        """A private copy of exactly this version for your own review. The file is re-hashed against the version's recorded SHA-256 first (409 if it differs) and the name says it is not for posting.
        This is separate from the Ready to Post export, which stays the only post-ready path."""
        v = s.get(M.ClipVersion, version_id)
        if not v:
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        p = Path(v.mp4_path).resolve()
        if p.suffix.lower() != ".mp4" or not any(p.is_relative_to(r) for r in settings.media_roots()) or not p.is_file():
            return JSONResponse({"error": {"code": "not_found", "message": "That file is not available."}}, status_code=404)
        if S.sha256_file(p) != v.sha256:
            return JSONResponse({"error": {"code": "file_changed", "message": "The file's hash no longer matches the recorded version, so it was not handed over."}}, status_code=409)
        clip = s.get(M.Clip, v.clip_id)
        S.audit(s, "version.private_download", "version", v.id, {"sha256": v.sha256, "approval": S.approval_state(s, v.id)["state"]})
        return FileResponse(p, media_type="video/mp4", headers={"Cache-Control": "no-store", "X-Content-SHA256": v.sha256,
                                                                "Content-Disposition": f'attachment; filename="{clip.code}-v{v.number}-{v.id}-PRIVATE-NOT-FOR-POSTING.mp4"'})

    # ---------------------------------------------------------------- story edit
    @app.get("/api/story/catalog")
    def story_catalog():
        return SCAT.load()

    @app.post("/api/versions/{version_id}/story-plans", status_code=202)
    def propose_story_plan(version_id: str, s=Depends(db)):
        if not s.get(M.ClipVersion, version_id):
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        return job_dict(s, S.enqueue_story_plan_job(s, version_id=version_id))

    @app.post("/api/versions/{version_id}/broll-plan", status_code=202)
    def propose_broll_plan(version_id: str, s=Depends(db)):
        v = s.get(M.ClipVersion, version_id)
        if not v:
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        if (v.spec or {}).get("story"):
            return JSONResponse({"error": {"code": "already_story", "message": "B-roll is planned from the clean version, not on top of a Story Edit version."}}, status_code=409)
        return job_dict(s, S.enqueue_broll_plan_job(s, version_id=version_id))

    @app.exception_handler(SE.PlanError)
    async def story_plan_error(_, e):
        return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=404 if e.code == "not_found" else 409)

    def music_base(s, version_id: str):
        version = s.get(M.ClipVersion, version_id)
        if version is None:
            raise SE.PlanError("not_found", "No such version.")
        viewed = version
        visited = set()
        while (version.spec or {}).get("story"):
            if version.id in visited:
                raise SE.PlanError("no_clean_base", "No clean source version is available.")
            visited.add(version.id)
            version = s.get(M.ClipVersion, version.parent_version_id) if version.parent_version_id else None
            if not version or version.clip_id != viewed.clip_id:
                raise SE.PlanError("no_clean_base", "No clean source version is available.")
        return version

    @app.get("/api/versions/{version_id}/background-music")
    def background_music_choices(version_id: str, s=Depends(db)):
        v = music_base(s, version_id)
        clip = s.get(M.Clip, v.clip_id)
        platform = PK.export_platform(v)
        tracks = []
        for row in SE.library_for_planner(s, settings, clip.campaign_id)["music"]:
            a = s.get(M.Asset, row["asset_id"])
            if not AST.platform_problem(a, platform) and AST.current_clearance(s, a.id, clip.campaign_id)["status"] != "prohibited":
                tracks.append({**row, "creator": a.creator, "media_url": "/media/assets/" + a.id})
        return {"base_version_id": v.id, "base_number": v.number, "platform": platform, "tracks": tracks}

    @app.post("/api/versions/{version_id}/background-music", status_code=202)
    def render_background_music(version_id: str, body: BackgroundMusicIn, s=Depends(db)):
        v = music_base(s, version_id)
        clip = s.get(M.Clip, v.clip_id)
        a = AST.require_renderable(s, settings, body.asset_id, clip.campaign_id, purpose="preview")
        if a.type != "music" or a.has_lyrics != "no":
            raise AST.AssetError("asset_blocked", "Choose an instrumental music track from the library.")
        if problem := AST.platform_problem(a, PK.export_platform(v)):
            raise AST.AssetError("asset_platform_blocked", problem + ".")
        if AST.current_clearance(s, a.id, clip.campaign_id)["status"] == "prohibited":
            raise AST.AssetError("asset_blocked", "This campaign prohibits this track, so a campaign preview may not use it.")
        reason = f"Selected by you: {a.title}"
        plan = SE.propose_manual(s, settings, v, {"edits": [], "music_asset_id": a.id, "music_why": reason}, note=reason)
        # An explicit choice overrides a general preference like silence or a default bed.
        plan["audio"], notes = SE.audio_plan(s, settings, clip.campaign_id, [], a.id, [], reason)
        if not plan["audio"]["music"]:
            raise AST.AssetError("asset_blocked", "; ".join(notes) or "This track cannot be previewed.")
        plan["absence"] = None
        prior = s.execute(select(M.StoryPlan).where(M.StoryPlan.base_version_id == v.id)).scalars().all()
        row = next((p for p in prior if json.loads(p.plan_json).get("planner", {}).get("note") == reason
                    and json.loads(p.plan_json).get("audio") == plan["audio"] and not json.loads(p.plan_json).get("edits")), None)
        if row is None:
            row = SE.store_plan(s, v.clip_id, plan)
        try:
            j = SE.render_from_plan(s, settings, row.id, "audio")
        except SE.PlanError as error:
            if error.code == "exists":
                return {"status": "succeeded", "version_id": error.detail.get("version_id"), "plan_id": row.id}
            raise
        data = json.loads(j.input_json)
        return {"status": j.status, "job_id": j.id, "version_id": data["version_id"], "plan_id": row.id}

    @app.post("/api/versions/{version_id}/story-plans/manual", status_code=201)
    def manual_story_plan(version_id: str, body: StoryManualIn, s=Depends(db)):
        """A plan written by a person: the same placement, grounding and rights checks as a model's plan, recorded as operator-made."""
        v = s.get(M.ClipVersion, version_id)
        if not v:
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        try:
            plan = SE.propose_manual(s, settings, v, body.answer, body.note)
        except SE.PlanError as e:
            return JSONResponse({"error": {"code": e.code, "message": e.message}}, status_code=409)
        row = SE.store_plan(s, v.clip_id, plan)
        s.commit()
        return SE.plan_view(row)

    @app.get("/api/clips/{clip_id}/story-plans")
    def list_story_plans(clip_id: str, s=Depends(db)):
        rows = s.execute(select(M.StoryPlan).where(M.StoryPlan.clip_id == clip_id).order_by(M.StoryPlan.created_at.desc(), M.StoryPlan.id.desc())).scalars().all()
        job = next((job_dict(s, j) for j in s.execute(select(M.Job).where(M.Job.kind.in_(["story_plan", "broll_plan"]), M.Job.subject_id == clip_id, M.Job.status.in_(["queued", "running"]))).scalars()), None)
        renders = []
        for j in s.execute(select(M.Job).where(M.Job.kind == "render_revision", M.Job.subject_id == clip_id).order_by(M.Job.created_at.desc()).limit(30)).scalars():
            pl = json.loads(j.input_json or "{}")
            if pl.get("kind") == "story_edit":
                renders.append({**job_dict(s, j), "plan_id": pl.get("plan_id"), "variant": pl.get("variant"), "version_id": pl.get("version_id")})
        cat = s.get(M.ClipCategory, clip_id)
        clip = s.get(M.Clip, clip_id)
        return {"plans": [SE.plan_view(r) for r in rows], "job": job, "renders": renders[:10], "category": cat.category if cat else None,
                "preferences": PF.effective(s, clip.campaign_id if clip else None, cat.category if cat else None, None)}

    @app.post("/api/story-plans/{plan_id}/render", status_code=202)
    def render_story_plan(plan_id: str, body: StoryRenderIn, s=Depends(db)):
        try:
            return job_dict(s, SE.render_from_plan(s, settings, plan_id, body.variant))
        except SE.PlanError as e:
            return JSONResponse({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, status_code=404 if e.code == "not_found" else 409)

    @app.post("/api/story-plans/{plan_id}/revise")
    def revise_story_plan(plan_id: str, body: StoryReviseIn, s=Depends(db)):
        """The owner's change requests -> validated operations -> a NEW plan (or a preview). Not rendered, not approved."""
        try:
            return SE.revise_plan(s, settings, plan_id, body.instruction, body.operations, body.preview)
        except SE.PlanError as e:
            return JSONResponse({"error": {"code": e.code, "message": e.message}}, status_code=404 if e.code == "not_found" else 409)

    @app.get("/api/story-preferences")
    def story_preferences(s=Depends(db)):
        rows = s.execute(select(M.StoryPreference).order_by(M.StoryPreference.created_at.desc(), M.StoryPreference.id.desc())).scalars().all()
        return {"preferences": [PF.view(r) for r in rows], "scopes": list(PF.SCOPES), "kinds": {k: PF.LABEL[k] for k in PF.KINDS}, "version": PF.set_version(PF.confirmed(s)),
                "note": "A proposal changes nothing until you confirm it with a scope. Confirmed preferences only change the defaults of NEW plans."}

    @app.post("/api/story-preferences", status_code=201)
    def create_story_preference(body: PrefCreateIn, s=Depends(db)):
        return PF.view(PF.create(s, body.kind, body.value, body.scope, body.scope_key))

    @app.post("/api/story-preferences/{pref_id}/confirm")
    def confirm_story_preference(pref_id: str, body: PrefConfirmIn, s=Depends(db)):
        return PF.view(PF.confirm(s, pref_id, body.scope, body.scope_key, body.value))

    @app.post("/api/story-preferences/{pref_id}/decline")
    def decline_story_preference(pref_id: str, s=Depends(db)):
        return PF.view(PF.decline(s, pref_id))

    @app.post("/api/story-preferences/{pref_id}/retire")
    def retire_story_preference(pref_id: str, s=Depends(db)):
        return PF.view(PF.retire(s, pref_id))

    @app.put("/api/clips/{clip_id}/category")
    def set_clip_category(clip_id: str, body: CategoryIn, s=Depends(db)):
        return {"clip_id": clip_id, "category": PF.set_category(s, clip_id, body.category).category}

    @app.exception_handler(PF.PrefError)
    async def _pf(_, e): return JSONResponse({"error": {"code": e.code, "message": e.message}}, status_code=404 if e.code == "not_found" else 409 if e.code in {"not_proposed", "not_confirmed"} else 422)

    # ---------------------------------------------------------------- asset library and trend references
    meta_watch = MD.DownloadWatch()

    @app.post("/api/assets/meta-download-watch/start")
    def start_meta_watch(kind: str = "music"):
        return meta_watch.start(kind)

    @app.post("/api/assets/meta-download-watch/poll")
    def poll_meta_watch(token: str, s=Depends(db)):
        return meta_watch.scan(s, settings, token)

    @app.delete("/api/assets/{asset_id}")
    def remove_library_asset(asset_id: str, s=Depends(db)):
        a = AST.remove_from_library(s, asset_id)
        return {"removed": True, "id": a.id, "file_preserved": True}

    @app.get("/api/assets")
    def list_assets(q: str | None = None, type: str | None = None, mood: str | None = None, purpose: str | None = None, rights: str | None = None, campaign_id: str | None = None,
                    platform: str | None = None, archived: str = "hide", s=Depends(db)):
        rows = AST.search(s, settings, q=q, type=type, mood=mood, purpose=purpose, rights=rights, campaign_id=campaign_id, platform=platform, archived=archived if archived in ("hide", "only", "include") else "hide")
        return {"assets": rows, "count": len(rows), "archived_count": len(AST.search(s, settings, archived="only")), "note": "Rights are evaluated per campaign. 'Local preview only' assets may be heard in experiments but cannot go to Ready to Post."}

    @app.post("/api/assets", status_code=201)
    def add_asset(body: AssetIn, s=Depends(db)):
        d = body.model_dump()
        a, created = AST.register_asset(s, settings, type=d.pop("type"), title=d.pop("title"), path=d.pop("path"), **d)
        return {"created": created, "asset": AST.asset_dict(s, settings, a, detail=True)}

    @app.post("/api/assets/import-meta-track", status_code=201)
    async def import_meta_track(request: Request, s=Depends(db)):
        root = settings.data_dir / "assets"
        root.mkdir(parents=True, exist_ok=True)
        async with MI.stage_upload(request, root) as (meta, staged, duration):
            return MI.register_track(s, settings, meta, staged, duration)

    @app.post("/api/assets/seed")
    def seed_assets(s=Depends(db)):
        a, b = AST.seed_existing(s, settings), AST.seed_broll(s, settings)
        return {"added": a["added"] + b["added"], "skipped": a["skipped"] + b["skipped"], "problems": a["problems"] + b["problems"], "audio": a, "footage": b}

    @app.get("/api/assets/{asset_id}")
    def get_asset(asset_id: str, campaign_id: str | None = None, s=Depends(db)):
        a = s.get(M.Asset, asset_id)
        if not a:
            raise AST.AssetError("not_found", "No such asset.")
        d = AST.asset_dict(s, settings, a, campaign_id, detail=True)
        d["by_campaign"] = [{"campaign_id": c.id, "campaign": c.name, "rights": AST.evaluate(a, AST.current_clearance(s, a.id, c.id), settings)} for c in s.execute(select(M.Campaign)).scalars()]
        return d

    @app.patch("/api/assets/{asset_id}")
    def patch_asset(asset_id: str, body: AssetPatchIn, s=Depends(db)):
        a = AST.update_asset(s, asset_id, body.model_dump())
        return AST.asset_dict(s, settings, a, detail=True)

    @app.post("/api/assets/{asset_id}/clearance")
    def clear_asset(asset_id: str, body: ClearanceIn, s=Depends(db)):
        AST.set_clearance(s, asset_id, body.campaign_id, body.status, body.evidence)
        return AST.asset_dict(s, settings, s.get(M.Asset, asset_id), body.campaign_id, detail=True)

    @app.post("/api/assets/{asset_id}/archive")
    def archive_asset(asset_id: str, body: ArchiveIn, s=Depends(db)):
        a = AST.set_archived(s, asset_id, body.archived, body.reason)
        return AST.asset_dict(s, settings, a, detail=True)

    @app.post("/api/assets/{asset_id}/verify")
    def verify_asset(asset_id: str, s=Depends(db)):
        if not s.get(M.Asset, asset_id):
            raise AST.AssetError("not_found", "No such asset.")
        return AST.verify_asset(s, settings, asset_id)

    @app.get("/api/assets/{asset_id}/rights-check")
    def rights_check(asset_id: str, campaign_id: str | None = None, purpose: str = "preview", s=Depends(db)):
        """What would happen if this asset were used? Raises the same error a render would."""
        AST.require_renderable(s, settings, asset_id, campaign_id, purpose=purpose)
        return {"allowed": True, "purpose": purpose}

    @app.get("/media/assets/{asset_id}")
    def asset_media(asset_id: str, s=Depends(db)):
        a = s.get(M.Asset, asset_id)
        if not a:
            return JSONResponse({"error": {"code": "not_found", "message": "No such asset."}}, status_code=404)
        p = AST.resolve_path(a).resolve()
        if not p.is_file() or not any(p.is_relative_to(r) for r in AST.media_roots(settings)):
            return JSONResponse({"error": {"code": "not_found", "message": "That file is not available."}}, status_code=404)
        mt = {"mp3": "audio/mpeg", "wav": "audio/wav", "m4a": "audio/mp4", "ogg": "audio/ogg", "flac": "audio/flac", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm"}.get(p.suffix.lstrip(".").lower())
        if not mt:
            return JSONResponse({"error": {"code": "not_found", "message": "That file type is not previewable."}}, status_code=404)
        return FileResponse(p, media_type=mt, headers={"Cache-Control": "private, max-age=600"})

    @app.get("/api/trends")
    def list_trends(q: str | None = None, mood: str | None = None, evidence_kind: str | None = None, campaign_id: str | None = None, s=Depends(db)):
        return {"trends": AST.search_trends(s, q=q, mood=mood, evidence_kind=evidence_kind, campaign_id=campaign_id), "evidence_kinds": AST.EVIDENCE_LABEL}

    @app.post("/api/trends", status_code=201)
    def add_trend(body: TrendIn, s=Depends(db)):
        d = body.model_dump()
        return AST.trend_dict(AST.create_trend(s, title=d.pop("title"), **d))

    @app.patch("/api/trends/{trend_id}")
    def patch_trend(trend_id: str, body: TrendPatchIn, s=Depends(db)):
        return AST.trend_dict(AST.update_trend(s, trend_id, body.model_dump()))

    @app.post("/api/versions/{version_id}/audio-references", status_code=201)
    def add_audio_reference(version_id: str, body: AudioRefIn, s=Depends(db)):
        AST.attach_audio_reference(s, version_id, body.trend_id, body.treatment, body.note)
        v = s.get(M.ClipVersion, version_id)
        return AST.audio_handoff(s, v, s.get(M.Clip, v.clip_id).campaign_id, settings)

    @app.get("/api/versions/{version_id}/audio")
    def version_audio(version_id: str, s=Depends(db)):
        v = s.get(M.ClipVersion, version_id)
        if not v:
            return JSONResponse({"error": {"code": "not_found", "message": "No such version."}}, status_code=404)
        return AST.audio_handoff(s, v, s.get(M.Clip, v.clip_id).campaign_id, settings)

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
