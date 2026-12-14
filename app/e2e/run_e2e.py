"""End-to-end run on an ISOLATED instance (own database and storage under app/data-e2e, port 8766). Real engine, real P05 clip, real render.
Starts the API and the worker as subprocesses it owns, runs the Playwright phases, restarts both between phases, and stops only what it started.
    app/.venv/Scripts/python.exe app/e2e/run_e2e.py
"""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
DATA = APP / "data-e2e"
PORT = 8766
PY = str(APP / ".venv" / "Scripts" / "python.exe")
ENV = {**os.environ, "CLIPOPS_DATA_DIR": str(DATA), "CLIPOPS_PORT": str(PORT), "PYTHONIOENCODING": "utf-8"}
procs: list[subprocess.Popen] = []


def start():
    log = open(APP / "e2e" / "server.log", "ab")
    w = subprocess.Popen([PY, "-m", "backend.worker"], cwd=APP, env=ENV, stdout=log, stderr=log)
    a = subprocess.Popen([PY, "-m", "uvicorn", "--factory", "backend.main:create_app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"], cwd=APP, env=ENV, stdout=log, stderr=log)
    procs.extend([w, a])
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=1); return
        except Exception:
            time.sleep(0.5)
    raise SystemExit("API did not start")


def stop():
    for p in procs:                                   # the venv python.exe is a launcher with a child interpreter: kill the whole tree this script started
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    for p in procs:
        try: p.wait(timeout=15)
        except subprocess.TimeoutExpired: pass
    procs.clear()


def node(phase: str) -> int:
    env = {**os.environ, "PWROOT": subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, shell=True).stdout.strip(), "E2E_PORT": str(PORT), "E2E_DATA": str(DATA)}
    return subprocess.run(["node", str(APP / "e2e" / "review-flow.cjs"), phase], cwd=APP / "e2e", env=env).returncode


def sha(p: Path) -> str: return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    assert DATA.resolve() == (APP / "data-e2e").resolve()
    if DATA.exists():
        shutil.rmtree(DATA)                          # this folder is created only by this script
    sys.path[:0] = [str(APP), str(ROOT)]
    os.environ.update(CLIPOPS_DATA_DIR=str(DATA), CLIPOPS_PORT=str(PORT))
    from backend.settings import Settings
    from backend.db import make_engine, make_session_factory
    from backend.migrate import upgrade
    from backend.importer import import_v35
    s = Settings(); upgrade(s)
    print("import:", import_v35(s, make_session_factory(make_engine(s)), only=["P05", "P06"]), flush=True)
    base = json.loads((APP / "baseline-2026-12-14.json").read_text())
    orig = {f["path"]: f["sha256"] for f in base["files"]}
    p05 = ROOT / "runs/v35/REVIEW/clips/P05.mp4"
    before = sha(p05)
    assert before == orig["runs/v35/REVIEW/clips/P05.mp4"], "baseline P05 hash changed before the test"
    rc = 1
    try:
        start()
        rc = node("phase1")
        if rc == 0:
            stop(); time.sleep(1); start()           # a real restart of API and worker
            rc = node("phase2")
    finally:
        stop()
    after = sha(p05)
    bad = [p for p, h in orig.items() if sha(ROOT / p) != h]
    print(f"original P05 sha256 before={before[:12]} after={after[:12]} unchanged={before == after}; baseline files changed: {bad}")
    return rc if (before == after and not bad) else 1


if __name__ == "__main__":
    sys.exit(main())
