"""Assess the REAL Serhant clips with the real local model, on an isolated COPY of the owner database (the owner's data is never written).
Usage: score_real.py [model]   -> prints a table and writes eval/story-edit/assessments-<model>.json"""
import json, shutil, sys, time
from pathlib import Path
APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP)); sys.path.insert(0, str(APP.parent))
from backend import assessments as AS, models as M, ollama as O, scoring as SC, services as S
from backend.db import make_engine, make_session_factory
from backend.migrate import upgrade
from backend.settings import Settings

model = sys.argv[1] if len(sys.argv) > 1 else "qwen3.5:9b"
dst = APP / "data-e2e-story"
if dst.exists():
    shutil.rmtree(dst)
dst.mkdir()
for f in (APP / "data").glob("clipops.sqlite3*"):
    if not f.name.endswith(".bak"):
        shutil.copy2(f, dst / f.name)
st = Settings(data_dir=dst, assessment_model=model)
upgrade(st)
fac = make_session_factory(make_engine(st))
judge = SC.make_judge(model, O.chat_json)
rows = []
with fac() as s:
    for v in s.query(M.ClipVersion).order_by(M.ClipVersion.clip_id, M.ClipVersion.number).all():
        c = s.get(M.Clip, v.clip_id)
        t0 = time.time()
        a = AS.assess_version(s, st, v.id, judge=judge); s.commit()
        view = AS.view(a)
        ap = S.approval_state(s, v.id)
        rows.append({"code": c.code, "version": v.number, "version_id": v.id, "sha": v.sha256[:10], "headline": v.headline, "owner_state": ap["state"], "awarded": a.awarded, "coverage": a.coverage,
                     "status": a.status, "seconds": round(time.time() - t0, 1), "criteria": view["criteria"], "missing": view["missing"], "flags": view["flags"]})
        print(f"{c.code} v{v.number} {ap['state']:9} {a.awarded:5.1f}/{a.assessed_max:.0f} cov={a.coverage:.2f} {a.status} {rows[-1]['seconds']}s", flush=True)
out = APP / "eval" / "story-edit"; out.mkdir(parents=True, exist_ok=True)
(out / f"assessments-{model.replace(':', '_')}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
