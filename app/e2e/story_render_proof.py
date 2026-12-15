"""REAL Story Edit proof on an ISOLATED database (app/data-e2e-story): real local planning model, real engine, real files.
For each clip: plan -> render Version B (visuals only) -> render Version C (visuals + audio). Version A is the clip's existing clean version, untouched.
Nothing under runs/ is modified; the owner's data directory is never opened.
    app/.venv/Scripts/python.exe app/e2e/story_render_proof.py P03 P05        (add KEEP=1 to reuse the database and plans)
"""
from __future__ import annotations
import hashlib, json, os, shutil, sys, time
from pathlib import Path
APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
DATA = APP / "data-e2e-story"
sys.path[:0] = [str(APP), str(ROOT)]
os.environ.update(CLIPOPS_DATA_DIR=str(DATA), PYTHONIOENCODING="utf-8")
from backend.settings import Settings                                           # noqa: E402
from backend.db import make_engine, make_session_factory                         # noqa: E402
from backend.migrate import upgrade                                              # noqa: E402
from backend.importer import import_v35                                          # noqa: E402
from backend import models as M, services as S, assets as AST, story_edit as SE  # noqa: E402
from backend.worker import Worker                                                # noqa: E402

CODES = sys.argv[1:] or ["P03", "P05"]
OUT = APP / "e2e" / "story-render-proof.json"


def sha(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def drain(w: Worker, ses, limit_s: int = 1800):
    t = time.time()
    while time.time() - t < limit_s:
        ses.expire_all()
        if not w.tick():
            return
    raise SystemExit("worker did not finish in time")


def main():
    assert DATA.resolve() == (APP / "data-e2e-story").resolve()
    if DATA.exists() and not os.environ.get("KEEP"): shutil.rmtree(DATA)
    s = Settings(); upgrade(s)
    f = make_session_factory(make_engine(s))
    out = json.loads(OUT.read_text()) if os.environ.get("KEEP") and OUT.exists() else {"clips": {}}
    with f() as ses:
        if not ses.query(M.Clip).count():
            print("import:", import_v35(s, f, only=CODES), flush=True)
            print("assets:", AST.seed_existing(ses, s), flush=True)
            ses.commit()
    w = Worker(s, f)                                                           # the real local model (Ollama) and the real engine
    for code in CODES:
        with f() as ses:
            clip = ses.query(M.Clip).filter_by(code=code).one()
            a = ses.query(M.ClipVersion).filter_by(clip_id=clip.id, kind="import").one()                      # Version A: the clean original
            rec = out["clips"].setdefault(code, {"version_a": {"id": a.id, "sha256": a.sha256, "duration_s": a.duration_s, "headline": a.headline}})
            orig = Path(a.mp4_path); h0 = sha(orig)
            rec["original_sha256_before"] = h0
            job = S.enqueue_story_plan_job(ses, version_id=a.id); ses.commit()
            t0 = time.time(); drain(w, ses)
            ses.expire_all(); j = ses.get(M.Job, job.id)
            rec["plan_job"] = {"status": j.status, "seconds": round(time.time() - t0, 1), "result": json.loads(j.result_json or "{}"), "error": json.loads(j.error_json or "{}")}
            print(code, "plan job:", rec["plan_job"], flush=True)
            row = ses.query(M.StoryPlan).filter_by(clip_id=clip.id).order_by(M.StoryPlan.created_at.desc()).first()
            if not row: continue
            plan = json.loads(row.plan_json); rec["plan_id"] = row.id; rec["plan"] = plan
            print(json.dumps({"edits": [(e["edit_id"], e["technique_id"], e["start_s"], e["end_s"], e["evidence"]["quote"]) for e in plan["edits"]], "dropped": plan["dropped"], "audio": plan["audio"], "absence": plan["absence"]}, indent=1), flush=True)
            for variant in ("visuals", "visuals_audio"):
                try:
                    j = SE.render_from_plan(ses, s, row.id, variant); ses.commit()
                except SE.PlanError as e:
                    rec[variant] = {"refused": e.code, "message": e.message}; print(code, variant, "refused:", e.code, e.message, flush=True); continue
                t0 = time.time(); drain(w, ses)
                ses.expire_all(); jj = ses.get(M.Job, j.id)
                v = ses.query(M.ClipVersion).filter(M.ClipVersion.clip_id == clip.id).order_by(M.ClipVersion.number.desc()).first()   # the newest version is the one just rendered
                ok = jj.status == "succeeded" and v.id != a.id
                rec[variant] = {"job": jj.status, "seconds": round(time.time() - t0, 1), "error": json.loads(jj.error_json or "{}"),
                                "version_id": v.id if ok else None, "number": v.number if ok else None, "mp4": v.mp4_path if ok else None, "sha256": v.sha256 if ok else None,
                                "duration_s": v.duration_s if ok else None, "story_edit": (v.meta or {}).get("story_edit") if ok else None,
                                "checks": [(c.check_id, c.status) for c in S.latest_checks(ses, v.id)] if ok else None}
                print(code, variant, json.dumps({k: rec[variant][k] for k in ("job", "seconds", "version_id", "duration_s", "error")}), flush=True)
            rec["original_sha256_after"] = sha(orig)
            rec["original_unchanged"] = rec["original_sha256_after"] == h0
            print(code, "original unchanged:", rec["original_unchanged"], flush=True)
            OUT.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
