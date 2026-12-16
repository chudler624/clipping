"""Background worker: a separate process that claims jobs, runs the engine adapter as a subprocess and registers results.

One process, one GPU job at a time (enforced by the claim query). A version is registered only after the adapter rendered AND
verified it; a crash or failure leaves the partial folder under data/failed/, never a half-finished version.
"""
from __future__ import annotations
import json, os, shutil, subprocess, sys, threading, time, uuid
from pathlib import Path
from sqlalchemy import select
from . import assessments as AS, assets as AST, broll_plan as BP, scoring as SC, story_edit as SE, headlines as HL, models as M, ollama as O, production as PR, services as S
from .db import make_engine, make_session_factory, session_scope
from .settings import Settings, PROJECT_ROOT, APP_DIR


class Worker:
    def __init__(self, settings: Settings, factory=None, ask=None, vision=None, indexer=None):
        self.vision, self.indexer = vision, indexer                # tests inject a fake vision model and shot finder
        self.ask = ask                                            # tests inject a fake model; None = the local Ollama client
        self.settings = settings
        self.factory = factory or make_session_factory(make_engine(settings))
        self.id = f"worker-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self.settings.ensure_dirs()

    # ---- adapter subprocess ---------------------------------------------------------------------------------------------------
    def run_adapter(self, command: str, request: dict, job_id: str, req_name: str) -> dict:
        """Run one adapter command; stream its JSON-line events into job_event rows; return the final result object."""
        req_path = self.settings.work_dir / f"{req_name}.json"
        req_path.write_text(json.dumps(request), encoding="utf-8")
        cmd = [*self.settings.adapter_command(), command, "--request", str(req_path), "--storage-root", str(self.settings.data_dir)]
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.Popen(cmd, cwd=APP_DIR, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=env)
        err_chunks: list[str] = []
        t = threading.Thread(target=lambda: err_chunks.append(proc.stderr.read()), daemon=True)
        t.start()
        final = None
        last_beat = 0.0
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("event") == "result":
                final = ev
                continue
            with session_scope(self.factory) as s:
                S.add_job_event(s, job_id, ev.get("event", "event"), {k: v for k, v in ev.items() if k != "event"})
                if time.monotonic() - last_beat > 5:
                    S.heartbeat(s, job_id, self.settings)
                    last_beat = time.monotonic()
        proc.wait()
        t.join(timeout=5)
        if final is None:
            return {"status": "failed", "error": {"code": "adapter_no_result", "message": ("".join(err_chunks))[-500:] or f"adapter exited with {proc.returncode}", "stage": "unknown"}}
        return final

    # ---- job handlers ---------------------------------------------------------------------------------------------------------
    def handle(self, job: M.Job) -> None:
        payload = json.loads(job.input_json)
        try:
            if job.kind == "render_revision":
                self.render_revision(job, payload)
            elif job.kind == "verify_version":
                self.verify_version(job, payload)
            elif job.kind == "headlines":
                self.headlines(job, payload)
            elif job.kind == "assess":
                self.assess(job, payload)
            elif job.kind == "story_plan":
                self.story_plan(job, payload)
            elif job.kind == "broll_plan":
                self.broll_plan(job, payload)
            elif job.kind == "produce_stage":
                self.produce_stage(job, payload)
            elif job.kind == "produce_import":
                self.produce_import(job, payload)
            elif job.kind == "produce_transcript":
                self.produce_transcript(job, payload)
            elif job.kind == "visual_draft":
                self.visual_draft(job, payload)
            else:
                raise RuntimeError(f"no handler for job kind {job.kind}")
        except Exception as e:     # an unexpected error is a failed job with the reason, not a dead worker
            with session_scope(self.factory) as s:
                S.fail_job(s, job.id, {"code": "worker_error", "message": f"{type(e).__name__}: {str(e)[-400:]}", "stage": "worker"})
        if payload.get("production_id"):
            with session_scope(self.factory) as s:
                j = s.get(M.Job, job.id)
                if j.status == "failed" and job.kind in {"produce_stage", "produce_import", "produce_transcript"}:
                    PR.fail_run(s, payload["production_id"], json.loads(j.error_json or "{}"))
                PR.finish_if_done(s, payload["production_id"])

    def visual_draft(self, job: M.Job, p: dict) -> None:
        """A manual-range draft with a text hook (footage with no speech for the automatic pipeline to work from). FFmpeg only; never approves or posts anything."""
        from . import visual_draft as VD
        try:
            res = VD.run_job(self.factory, self.settings, p)
        except VD.DraftError as e:
            self._quarantine(self.settings.versions_dir / p["version_id"], job.id)
            with session_scope(self.factory) as s:
                S.fail_job(s, job.id, {"code": e.code, "message": e.message, "stage": "visual_draft"})
            return
        with session_scope(self.factory) as s:
            S.succeed_job(s, job.id, res, res["version_id"])

    def produce_stage(self, job: M.Job, p: dict) -> None:
        """One stage of the discovery pipeline in the adapter subprocess (prepare | select | plan). Events and heartbeats keep the lease alive and show the real stage."""
        req = {"contract": "engine-adapter/1", "command": "produce-stage", "request_id": job.id, "profile": p["profile"], "stage": p["stage"], "n": p["n"], "batch": p["batch"], "max_eval": p["max_eval"]}
        res = self.run_adapter("produce-stage", req, job.id, f"{job.id}-{p['stage']}")
        if res.get("status") != "stage_done":
            with session_scope(self.factory) as s:
                S.fail_job(s, job.id, {**(res.get("error") or {"code": "stage_failed", "message": "the stage failed"}), "adapter_status": res.get("status")})
            return
        with session_scope(self.factory) as s:
            S.succeed_job(s, job.id, {k: v for k, v in res.items() if k != "clips"} | {"clips": len(res.get("clips", []))}, None)
            PR.stage_done(s, self.settings, p["production_id"], p["stage"], res)

    def _sentences(self, job: M.Job, p: dict):
        """Run the adapter's `sentences` command for the production's profile; None (and the job failed with the reason) when it did not produce a list."""
        out = self.settings.work_dir / f"{job.id}-sentences.json"
        cmd = [*self.settings.adapter_command(), "sentences", "--profile", p["profile"], "--out", str(out), "--storage-root", str(self.settings.data_dir)]
        r = subprocess.run(cmd, cwd=APP_DIR, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if r.returncode or not out.exists():
            with session_scope(self.factory) as s:
                S.fail_job(s, job.id, {"code": "sentences_failed", "message": (r.stdout or r.stderr)[-400:], "stage": p.get("stage", "import")})
            return None
        return json.loads(out.read_text(encoding="utf-8"))["sentences"]

    def produce_transcript(self, job: M.Job, p: dict) -> None:
        """Claude mode: store the source's sentence list, write the text-only evidence pack, and wait for the owner's Claude Code session. No clip exists yet and no model runs here."""
        from . import editorial as EL
        lines = self._sentences(job, p)
        if lines is None:
            return
        with session_scope(self.factory) as s:
            try:
                PR.store_transcript(s, p["production_id"], lines)
                info = EL.write_pack(s, self.settings, p["production_id"])
            except (PR.ProductionError, EL.EditorialError) as e:
                S.fail_job(s, job.id, {"code": e.code, "message": e.message, "stage": "transcript"})
                return
            run = s.get(M.ProductionRun, p["production_id"])
            run.status, run.stage = EL.AWAITING, "editorial"
            S.audit(s, "production.awaiting_editorial", "production", run.id, info)
            S.succeed_job(s, job.id, {"lines": len(lines), **info}, None)

    def produce_import(self, job: M.Job, p: dict) -> None:
        """Create clips from the plan (local engine) or from Claude's validated selection, and queue their renders."""
        if p.get("source") == "editorial":
            with session_scope(self.factory) as s:
                res = PR.register_editorial(s, self.settings, p["production_id"])
                S.succeed_job(s, job.id, {"clips": len(res["made"]), "skipped": len(res["skipped"])}, None)
            return
        lines = self._sentences(job, p)
        if lines is None:
            return
        with session_scope(self.factory) as s:
            res = PR.register_plan(s, self.settings, p["production_id"], lines)
            S.succeed_job(s, job.id, {"clips": len(res["made"]), "skipped": len(res["skipped"])}, None)

    def _quarantine(self, version_dir: Path, job_id: str) -> None:
        if version_dir.exists():
            dest = self.settings.failed_dir / f"{version_dir.name}__{job_id}__{int(time.time())}"
            shutil.move(str(version_dir), str(dest))

    def render_revision(self, job: M.Job, p: dict) -> None:
        version_dir = self.settings.versions_dir / p["version_id"]
        self._quarantine(version_dir, job.id)                      # a retry never reuses a partial folder
        spec_req = {k: p["spec"][k] for k in S.RENDER_SPEC_FIELDS if k in p["spec"]}
        rights_log: list[dict] = []
        if spec_req.get("story"):
            # rights are decided HERE, now (not when the plan was made): a revoked clearance or a changed file stops the render before it starts
            with session_scope(self.factory) as s:
                camp = s.get(M.Clip, p["clip_id"]).campaign_id
                try:
                    from .packages import platform_for_profile
                    spec_req["story"], rights_log = SE.resolve_story_for_render(
                        s, self.settings, spec_req["story"], camp, platform=platform_for_profile(p["profile"]))
                except AST.AssetError as e:
                    S.fail_job(s, job.id, {"code": e.code, "message": e.message, "stage": "rights"})
                    return
        req = {"contract": "engine-adapter/1", "command": "render-version", "request_id": job.id, "profile": p["profile"], "preset": p["preset"],
               "out_dir": str(version_dir), "spec": spec_req}
        res = self.run_adapter("render-version", req, job.id, f"{job.id}-render")
        if res.get("status") != "rendered":
            self._quarantine(version_dir, job.id)
            with session_scope(self.factory) as s:
                S.fail_job(s, job.id, {**(res.get("error") or {"code": "render_failed", "message": "render failed"}), "adapter_status": res.get("status")})
            return
        plan = res["plan"]
        with session_scope(self.factory) as s:
            S.add_job_event(s, job.id, "stage", {"stage": "verify"})
        ver_req = {"contract": "engine-adapter/1", "command": "verify-version", "request_id": job.id + "-v", "profile": p["profile"],
                   "mp4": str(version_dir / res["mp4"]), "engine_dir": str(version_dir / res["engine_dir"]), "out_file": str(version_dir / "verification.json"),
                   "expected": {"duration_s": res["duration_s"], "headline": res["headline"], "start_k": plan["start_k"], "end_k": plan["end_k"], "first_line": plan["first_line"],
                                "last_line": plan["last_line"], "plan_start": plan["start"], "plan_end": plan["end"],
                                "speech_clipped": plan.get("speech_clipped"), "caption_fixes": p["spec"].get("caption_fixes") or [], **({"watermark": p["spec"]["watermark"]} if p["spec"].get("watermark") else {}), **({"disclosure": p["spec"]["disclosure"]} if p["spec"].get("disclosure") is not None else {}), **({"discovery": p["discovery"]} if p.get("discovery") else {})},
                   "prefs": self.settings.owner_prefs}
        vres = self.run_adapter("verify-version", ver_req, job.id, f"{job.id}-verify")
        if vres.get("status") != "verified":
            self._quarantine(version_dir, job.id)
            with session_scope(self.factory) as s:
                S.fail_job(s, job.id, {**(vres.get("error") or {"code": "verify_failed", "message": "verification failed"}), "stage": "verify"})
            return
        with session_scope(self.factory) as s:
            base = s.get(M.ClipVersion, p["base_version_id"]) if p.get("base_version_id") else None
            st = spec_req.get("story") or {}
            if p.get("kind") == "story_edit" and base and (st.get("zooms") or st.get("graphics") or st.get("cutaways")) and res["sha256"] == base.sha256:
                # a Story Edit with pictures that produced the very same bytes as the original did nothing: never register it as a new version
                self._quarantine(version_dir, job.id)
                S.fail_job(s, job.id, {"code": "story_not_applied", "message": "The render is byte-identical to the original, so the Story Edit pictures were not applied. Nothing was registered.", "stage": "verify"})
                return
            try:
                v = S.register_version(s, clip_id=p["clip_id"], version_id=p["version_id"], kind=p.get("kind", "revision"), parent_version_id=p.get("base_version_id"), spec=p["spec"],
                                       preset=p["preset"], profile=p["profile"], mp4_path=str(version_dir / res["mp4"]), engine_dir=str(version_dir / res["engine_dir"]),
                                       sha256=res["sha256"], nbytes=res["bytes"], duration_s=res["duration_s"], source_start=plan["start"], source_end=plan["end"],
                                       meta={"plan": plan, "engine": res["engine"], "preset_sha256": res["preset_sha256"], "operations": p.get("operations", []),
                                             "revision_id": p.get("revision_id"), "base_version_number": base.number if base else None, "render_wall_s": res["wall_s"],
                                             "artifacts": res["artifacts"], "watermark": res.get("watermark"), "disclosure_render": res.get("disclosure"), "change_note": p.get("change_note", ""),
                                             **self._provenance_meta(p, base),
                                             **({"story_edit": {**res["story_edit"], "plan_id": p.get("plan_id"), "variant": p.get("variant"), "catalog_version": p.get("catalog_version"),
                                                                "applied_edits": p.get("applied_edits", []), "rights_log": rights_log, "preference_version": p.get("preference_version")}} if res.get("story_edit") else {})})
            except S.DuplicateVersion as d:
                S.fail_job(s, job.id, {"code": "duplicate_version", "message": f"already exists as {d.existing_id}", "stage": "register"})
                return
            S.record_checks(s, v.id, vres["checks"], sha256=res["sha256"])
            S.succeed_job(s, job.id, {"version_id": v.id, "summary": vres["summary"]}, v.id)
            S.enqueue_assessment_job(s, version_id=v.id, priority=20 if p.get("kind") == "production" else 0)     # every new version is assessed on its own (nothing inherited); a production's scoring waits until its renders are done, so the first draft is never delayed
            if p.get("headline_set"):                                                   # Claude's five validated options arrive with the clip (one request, not five); no local headline job
                S.store_headline_set(s, clip_id=p["clip_id"], version_id=v.id, direction="", result=p["headline_set"], job_id=job.id, revision_id=None)
            elif p.get("kind") == "production" and p.get("headline_options", True):
                S.enqueue_headline_job(s, clip_id=p["clip_id"], version_id=v.id)      # options are waiting when the owner opens the clip; nothing is rendered or approved
            if p.get("kind") == "production" and p.get("production_id"):
                cfg = json.loads(s.get(M.ProductionRun, p["production_id"]).config_json)
                if cfg.get("edit_mode") == "story":
                    var = "visuals_audio" if cfg.get("story_visuals", True) and cfg.get("story_audio", True) else "visuals" if cfg.get("story_visuals", True) else "audio"
                    S.enqueue_story_plan_job(s, version_id=v.id, production_id=p["production_id"], auto_variant=var)      # Story Edit production: the clean version stays; a Story version follows as a NEW version

    @staticmethod
    def _provenance_meta(p: dict, base) -> dict:
        """Provenance (which component chose and made this clip) and Claude's advisory recommendations. A revision inherits both from the version it revises and records what changed; it never
        claims anything new was chosen by a model."""
        out = {}
        prov = p.get("provenance")
        if prov is None and base is not None and (base.meta or {}).get("provenance"):
            prov = {**base.meta["provenance"], "revised_by": {"revision_id": p.get("revision_id"), "operations": p.get("operations", []), "kind": p.get("kind")}}
        if prov:
            out["provenance"] = prov
        adv = p.get("advisory") if p.get("advisory") is not None else ((base.meta or {}).get("advisory") if base is not None else None)
        if adv is not None:
            out["advisory"] = adv
        notes = p.get("assessment_notes") if p.get("assessment_notes") is not None else ((base.meta or {}).get("editorial_notes") if base is not None else None)
        if notes is not None:
            out["editorial_notes"] = notes
        return out

    def headlines(self, job: M.Job, p: dict) -> None:
        """Headline Intelligence job: the local model proposes, the deterministic checks decide, the options are stored. No video is rendered."""
        with session_scope(self.factory) as s:
            v = s.get(M.ClipVersion, p["version_id"])
            clip = s.get(M.Clip, p["clip_id"])
            spec = v.spec
            sents = S.transcript(s, clip.source_id)
            ctx = HL.build_context(sents, spec["start_k"], spec["end_k"], spec.get("payoff_k"))
            camp = s.get(M.Campaign, clip.campaign_id)
            note = camp.name if camp else ""
            earlier = [o.text for o in s.execute(select(M.HeadlineOption).where(M.HeadlineOption.clip_id == clip.id)).scalars()][-12:]
            current, aliases = v.headline, S._aliases(s, clip.source_id)
            S.add_job_event(s, job.id, "stage", {"stage": "writing headline options"})
        model = self.settings.headline_model
        if not model:
            result = {"status": "model_unavailable", "options": [], "rejected": [], "model": "", "payoff": "", "message": "No local headline model is configured, so no headlines were written."}
        else:
            ask = self.ask or (lambda system, user, **k: O.chat_json(k["model"], system, user, k["schema"], num_ctx=8192, num_predict=1100, temperature=k["temperature"], timeout=240))
            result = HL.generate(ask, ctx, current=current, aliases=aliases, model=model, direction=p.get("direction", ""), avoid=earlier, campaign_note=note)
            fb = self.settings.headline_fallback_model
            if result["status"] == "model_unavailable" and fb and fb != model:
                result = HL.generate(ask, ctx, current=current, aliases=aliases, model=fb, direction=p.get("direction", ""), avoid=earlier, campaign_note=note)
        with session_scope(self.factory) as s:
            hs = S.store_headline_set(s, clip_id=p["clip_id"], version_id=p["version_id"], direction=p.get("direction", ""), result=result, job_id=job.id, revision_id=p.get("revision_id"))
            S.succeed_job(s, job.id, {"set_id": hs.id, "status": result["status"], "options": len(result["options"])}, None)

    def story_plan(self, job: M.Job, p: dict) -> None:
        """Story Edit planner job: the local model suggests which moments deserve which technique; code places, grounds and validates every suggestion. No video is rendered."""
        model = self.settings.story_model
        with session_scope(self.factory) as s:
            S.add_job_event(s, job.id, "stage", {"stage": "planning edits"})
            v = s.get(M.ClipVersion, p["version_id"])
            if not model:
                S.fail_job(s, job.id, {"code": "no_model", "message": "No planning model is configured."})
                return
            chat = self.ask or (lambda m, system, user, schema, **k: O.chat_json(m, system, user, schema, **k))
            try:
                plan = SE.propose(s, self.settings, v, chat, model)
            except SE.PlanError as e:
                S.fail_job(s, job.id, {"code": e.code, "message": e.message})
                return
            except (O.ModelUnavailable, O.BadModelOutput) as e:
                S.fail_job(s, job.id, {"code": "model_failed", "message": f"The planning model did not give a usable answer: {e}"})
                return
            row = SE.store_plan(s, v.clip_id, plan)
            res = {"plan_id": row.id, "edits": len(plan["edits"]), "problems": len(plan["validation"]["problems"])}
            if p.get("auto_variant"):
                try:
                    rj = SE.render_from_plan(s, self.settings, row.id, p["auto_variant"])
                    pl = json.loads(rj.input_json); pl["production_id"] = p.get("production_id"); rj.input_json = S.canon(pl)
                    res["auto_render"] = {"variant": p["auto_variant"], "job_id": rj.id}
                except SE.PlanError as e:                   # an empty or invalid plan is a real outcome: the clip stays as it is and the reason is shown
                    res["auto_render"] = {"skipped": e.message}
            S.succeed_job(s, job.id, res, None)

    def broll_plan(self, job: M.Job, p: dict) -> None:
        """B-roll job: the app decides whether a picture helps each line, finds relevant cleared footage in the authorised recording and library, or an accurate graphic, or skips, and logs why. No video is rendered."""
        model, vmodel = self.settings.story_model, self.settings.vision_model
        with session_scope(self.factory) as s:
            S.add_job_event(s, job.id, "stage", {"stage": "deciding where a picture helps and finding it"})
            v = s.get(M.ClipVersion, p["version_id"])
            if not model:
                S.fail_job(s, job.id, {"code": "no_model", "message": "No planning model is configured."})
                return
            chat = self.ask or (lambda m, system, user, schema, **k: O.chat_json(m, system, user, schema, **k))
            vision = self.vision or (lambda m, img, prompt, schema: O.describe_image(m, img, prompt, schema))
            try:
                plan = BP.build(s, self.settings, v, chat, model, vision, vmodel, **({"indexer": self.indexer} if self.indexer else {}))
            except SE.PlanError as e:
                S.fail_job(s, job.id, {"code": e.code, "message": e.message})
                return
            except (O.ModelUnavailable, O.BadModelOutput) as e:
                S.fail_job(s, job.id, {"code": "model_failed", "message": f"The planning model did not give a usable answer: {e}"})
                return
            row = SE.store_plan(s, v.clip_id, plan)
            S.succeed_job(s, job.id, {"plan_id": row.id, "edits": len(plan["edits"]), "problems": len(plan["validation"]["problems"]), "broll": plan.get("broll_summary")}, None)

    def assess(self, job: M.Job, p: dict) -> None:
        """Editorial assessment of one exact version: rules measure what they can, the local model judges the rest (quotes verified), results are stored as a new row."""
        model = self.settings.assessment_model
        judge = None
        if model:
            chat = self.ask or (lambda m, system, user, schema, **k: O.chat_json(m, system, user, schema, **k))
            judge = SC.make_judge(model, chat)
        with session_scope(self.factory) as s:
            S.add_job_event(s, job.id, "stage", {"stage": "assessing the clip"})
            a = AS.assess_version(s, self.settings, p["version_id"], judge=judge)
            S.succeed_job(s, job.id, {"assessment_id": a.id, "status": a.status, "awarded": a.awarded, "coverage": a.coverage}, None)

    def verify_version(self, job: M.Job, p: dict) -> None:
        with session_scope(self.factory) as s:
            v = s.get(M.ClipVersion, p["version_id"])
            meta, spec, clip = v.meta, v.spec, s.get(M.Clip, v.clip_id)
            plan = meta.get("plan") or {}
            sents = S.transcript(s, clip.source_id)
            data = dict(mp4=v.mp4_path, engine_dir=v.engine_dir, sha=v.sha256, vid=v.id, dur=v.duration_s, headline=v.headline, spec=spec,
                        first=sents[spec["start_k"]]["text"], last=sents[spec["end_k"]]["text"], start=v.source_start, end=v.source_end, profile=spec["profile"], plan=plan)
        out_file = self.settings.work_dir / "verify" / f"{data['vid']}-{job.id}.json"
        req = {"contract": "engine-adapter/1", "command": "verify-version", "request_id": job.id, "profile": data["profile"], "mp4": data["mp4"], "engine_dir": data["engine_dir"],
               "out_file": str(out_file), "expected": {"duration_s": data["dur"], "headline": data["headline"], "start_k": data["spec"]["start_k"], "end_k": data["spec"]["end_k"],
                                                        "first_line": data["first"], "last_line": data["last"], "plan_start": data["start"], "plan_end": data["end"],
                                                        "speech_clipped": data["plan"].get("speech_clipped"), "caption_fixes": data["spec"].get("caption_fixes") or [],
                                    **({"watermark": data["spec"]["watermark"]} if data["spec"].get("watermark") else {}),
                                    **({"disclosure": data["spec"]["disclosure"]} if data["spec"].get("disclosure") is not None else {})},
               "prefs": self.settings.owner_prefs}
        res = self.run_adapter("verify-version", req, job.id, f"{job.id}-verify")
        if res.get("status") != "verified":
            with session_scope(self.factory) as s:
                S.fail_job(s, job.id, res.get("error") or {"code": "verify_failed", "message": "verification failed", "stage": "verify"})
            return
        if res["sha256"] != data["sha"]:
            with session_scope(self.factory) as s:
                S.fail_job(s, job.id, {"code": "file_changed", "message": "the file's hash differs from the registered version", "stage": "verify"})
            return
        with session_scope(self.factory) as s:
            S.record_checks(s, data["vid"], res["checks"], sha256=data["sha"])
            S.succeed_job(s, job.id, {"summary": res["summary"]}, None)

    # ---- loop -----------------------------------------------------------------------------------------------------------------
    def tick(self) -> bool:
        with session_scope(self.factory) as s:
            S.recover_interrupted(s, self.settings)
        with session_scope(self.factory) as s:
            job = S.claim_next_job(s, self.settings, self.id)
        if not job:
            return False
        self.handle(job)
        return True

    def run_forever(self, poll_s: float = 1.0) -> None:
        print(f"[{self.id}] worker started; data dir {self.settings.data_dir}", flush=True)
        while True:
            if not self.tick():
                time.sleep(poll_s)


def main() -> None:
    from .migrate import upgrade
    s = Settings()
    upgrade(s)
    Worker(s).run_forever()


if __name__ == "__main__":
    main()
