"""Workflows A, B, D, E on an ISOLATED instance (app/data-e2e-ops, port 8768). Real engine and local models. Starts/stops only its own processes.
    app/.venv/Scripts/python.exe app/e2e/ops_proof.py"""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
DATA = APP / "data-e2e-ops"; PORT = 8768
PY = str(APP / ".venv" / "Scripts" / "python.exe")
ENV = {**os.environ, "CLIPOPS_DATA_DIR": str(DATA), "CLIPOPS_PORT": str(PORT), "PYTHONIOENCODING": "utf-8"}
procs: list[subprocess.Popen] = []


def start():
    log = open(APP / "e2e" / "ops-server.log", "ab")
    procs.append(subprocess.Popen([PY, "-m", "backend.worker"], cwd=APP, env=ENV, stdout=log, stderr=log))
    procs.append(subprocess.Popen([PY, "-m", "uvicorn", "--factory", "backend.main:create_app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"], cwd=APP, env=ENV, stdout=log, stderr=log))
    for _ in range(60):
        try: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=1); return
        except Exception: time.sleep(0.5)
    raise SystemExit("API did not start")


def stop():
    """The venv's python.exe is a launcher that starts the real interpreter as a child, so terminate() alone leaves the child running: kill each whole process tree (only processes this script started)."""
    for p in procs:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    for p in procs:
        try: p.wait(timeout=20)
        except subprocess.TimeoutExpired: pass
    procs.clear()


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def node(phase: str, pwroot: str) -> int:
    return subprocess.run(["node", str(APP / "e2e" / "ops-flow.cjs"), phase], cwd=APP / "e2e", env={**os.environ, "PWROOT": pwroot, "E2E_PORT": str(PORT), "E2E_DATA": str(DATA)}).returncode


def main() -> int:
    assert DATA.resolve() == (APP / "data-e2e-ops").resolve()
    if DATA.exists(): shutil.rmtree(DATA)
    sys.path[:0] = [str(APP), str(ROOT)]
    os.environ.update(CLIPOPS_DATA_DIR=str(DATA), CLIPOPS_PORT=str(PORT))
    from backend.settings import Settings
    from backend.db import make_engine, make_session_factory
    from backend.migrate import upgrade
    from backend.importer import import_v35
    s = Settings(); upgrade(s)
    print("import:", import_v35(s, make_session_factory(make_engine(s)), only=["P05", "P06"]), flush=True)
    base = json.loads((APP / "baseline-2026-12-14.json").read_text()); orig = {f["path"]: f["sha256"] for f in base["files"]}
    pwroot = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, shell=True).stdout.strip()
    rc = 1
    try:
        start(); rc = node("main", pwroot)
        stop(); time.sleep(1); start()                   # a real restart of API and worker
        rc2 = node("after", pwroot); rc = rc or rc2
    finally:
        stop()
    bad = [p for p, h in orig.items() if sha(ROOT / p) != h]
    print(f"baseline files changed: {bad}; exit={rc}")
    return rc if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
