"""Continuation of production_proof.py on the SAME isolated instance (app/data-e2e-prod, port 8767): feeds ONE moment from the original frozen engine plan (runs/v33/serhant/plan.json, candidate 1, status ok)
into the app's register -> render -> verify -> headlines path, because the strict planner found no acceptable moment in the UI-started run. Labelled integration test. Only its own processes are stopped.
    app/.venv/Scripts/python.exe app/e2e/production_render_proof.py"""
from __future__ import annotations
import json, os, subprocess, sys, time, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
DATA = APP / "data-e2e-prod"; PORT = 8767
PY = str(APP / ".venv" / "Scripts" / "python.exe")
ENV = {**os.environ, "CLIPOPS_DATA_DIR": str(DATA), "CLIPOPS_PORT": str(PORT), "PYTHONIOENCODING": "utf-8"}
procs: list[subprocess.Popen] = []
sys.path[:0] = [str(APP), str(ROOT)]
os.environ.update(CLIPOPS_DATA_DIR=str(DATA), CLIPOPS_PORT=str(PORT))


def start():
    log = open(APP / "e2e" / "production-server.log", "ab")
    procs.append(subprocess.Popen([PY, "-m", "backend.worker"], cwd=APP, env=ENV, stdout=log, stderr=log))
    procs.append(subprocess.Popen([PY, "-m", "uvicorn", "--factory", "backend.main:create_app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"], cwd=APP, env=ENV, stdout=log, stderr=log))
    for _ in range(60):
        try: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=1); return
        except Exception: time.sleep(0.5)
    raise SystemExit("API did not start")


def stop():
    for p in procs: subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    procs.clear()


def main() -> int:
    from backend.settings import Settings
    from backend.db import make_engine, make_session_factory
    from backend import models as M, production as PR
    from backend.services import canon, enqueue_job
    from engine_adapter.produce import clips_from_plan
    s = Settings(); F = make_session_factory(make_engine(s))
    with F() as ses:
        run = ses.query(M.ProductionRun).order_by(M.ProductionRun.created_at.desc()).first()
        assert run and run.status in {"completed", "running"}, "the UI-started run must have finished first"
        res = json.loads(run.result_json or "{}")
        if not res.get("integration_test_note") or os.environ.get("REDO"):                 # first call: feed the moment in; a repeat call just restarts the servers and lets the interrupted jobs finish
            assert os.environ.get("REDO") or not (res.get("plan") or {}).get("clips"), "the UI-started run produced clips; this continuation is not needed"
            orig = json.loads((ROOT / "runs" / "v33" / "serhant" / "plan.json").read_text(encoding="utf-8"))
            res["plan"]["clips"] = clips_from_plan(orig)
            res["integration_test_note"] = "INTEGRATION TEST: no moment passed in this run, so the moment the original frozen engine run accepted (candidate 1, runs/v33/serhant/plan.json) was fed into the register -> render -> verify -> headlines path."
            run.result_json, run.status, run.stage, run.finished_at = canon(res), "running", "import", None
            enqueue_job(ses, kind="produce_import", resource="cpu", key=f"produce:{run.id}:import-continuation-{int(time.time())}", subject=("production", run.id),
                        payload={"production_id": run.id, "stage": "import", "profile": run.id, "n": 1, "batch": 4, "max_eval": 8}, priority=10)
        rid = run.id; ses.commit()
    pwroot = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, shell=True).stdout.strip()
    rc = 1
    try:
        start()
        rc = subprocess.run(["node", str(APP / "e2e" / "production-flow2.cjs")], cwd=APP / "e2e", env={**os.environ, "PWROOT": pwroot, "E2E_PORT": str(PORT), "E2E_DATA": str(DATA), "RUN_ID": rid}).returncode
    finally:
        stop()
    return rc


if __name__ == "__main__":
    sys.exit(main())
