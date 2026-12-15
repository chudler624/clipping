"""Second step of the P03 comparison on the SAME isolated database (app/data-e2e-story): the model chose no music for P03's plan, so Version C needs an audio choice that is
NOT the model's. This script derives a new plan from the model's plan (same edits, same target version) and adds one instrumental bed chosen by the operator (the engineer),
labelled planner.kind = "operator". The derived plan is a new insert-only row; the model's plan is unchanged. Then it renders Version C (pictures + audio).
    app/.venv/Scripts/python.exe app/e2e/story_render_proof_audio.py P03 "Interview bed pad" """
from __future__ import annotations
import json, os, sys, time
from pathlib import Path
APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
DATA = APP / "data-e2e-story"
sys.path[:0] = [str(APP), str(ROOT)]
os.environ.update(CLIPOPS_DATA_DIR=str(DATA), PYTHONIOENCODING="utf-8")
from backend.settings import Settings                                            # noqa: E402
from backend.db import make_engine, make_session_factory                         # noqa: E402
from backend import models as M, services as S, story_edit as SE                 # noqa: E402
from backend.worker import Worker                                                # noqa: E402

OUT = APP / "e2e" / "story-render-proof.json"


def main(code: str, music_title: str):
    s = Settings(); f = make_session_factory(make_engine(s)); w = Worker(s, f)
    out = json.loads(OUT.read_text(encoding="utf-8")); rec = out["clips"][code]
    with f() as ses:
        clip = ses.query(M.Clip).filter_by(code=code).one()
        a = ses.query(M.ClipVersion).filter_by(clip_id=clip.id, kind="import").one()
        base = ses.get(M.StoryPlan, rec["plan_id"]); plan = json.loads(base.plan_json)
        assert plan["edits"], "the model plan must have visual edits"
        lib = SE.library_for_planner(ses, s, clip.campaign_id)
        pick = next(m for m in lib["music"] if m["title"] == music_title)
        why = "Chosen by the operator (not the model) so that Version C differs from Version B only by a quiet, ducked instrumental bed: calm, neutral, under the speaker."
        audio, notes = SE.audio_plan(ses, s, clip.campaign_id, plan["edits"], pick["asset_id"], [], why)
        plan2 = {**plan, "audio": audio, "absence": None, "planner": {"kind": "operator", "derived_from_plan": base.id, "model_plan_planner": plan["planner"], "audio_chosen_by": "operator"},
                 "dropped": plan["dropped"] + [{"technique_id": "audio", "quote": "", "reason": n} for n in notes]}
        plan2["validation"] = SE.validate_plan(plan2, a, SE.load_cues(a), SE.CAT.load())
        assert plan2["validation"]["ok"], plan2["validation"]
        row = SE.store_plan(ses, clip.id, plan2); ses.commit()
        job = SE.render_from_plan(ses, s, row.id, "visuals_audio"); ses.commit(); jid = job.id
        t0 = time.time()
        while w.tick(): ses.expire_all()
        ses.expire_all(); jj = ses.get(M.Job, jid)
        v = ses.query(M.ClipVersion).filter(M.ClipVersion.clip_id == clip.id).order_by(M.ClipVersion.number.desc()).first()
        ok = jj.status == "succeeded"
        rec["visuals_audio"] = {"job": jj.status, "seconds": round(time.time() - t0, 1), "error": json.loads(jj.error_json or "{}"), "version_id": v.id if ok else None, "number": v.number if ok else None,
                                "mp4": v.mp4_path if ok else None, "sha256": v.sha256 if ok else None, "duration_s": v.duration_s if ok else None, "story_edit": (v.meta or {}).get("story_edit") if ok else None,
                                "checks": [(c.check_id, c.status) for c in S.latest_checks(ses, v.id)] if ok else None, "plan_id": row.id, "audio_chosen_by": "operator"}
        print(json.dumps({k: rec["visuals_audio"][k] for k in ("job", "seconds", "version_id", "duration_s", "error")}), flush=True)
    OUT.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
