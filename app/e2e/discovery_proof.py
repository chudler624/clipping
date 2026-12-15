"""UI-initiated production on an ISOLATED instance (app/data-e2e-discovery, port 8767). Real engine, real models, real Serhant footage; labelled an integration test.
Starts and stops only the API and worker it owns.   app/.venv/Scripts/python.exe app/e2e/production_proof.py"""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
DATA = APP / "data-e2e-discovery"; PORT = 8790
PY = str(APP / ".venv" / "Scripts" / "python.exe")
SRC = ROOT / "campaigns" / "serhant-insidedeal" / "source" / "idp-serhant-release-4k.mp4"
ENV = {**os.environ, "CLIPOPS_DATA_DIR": str(DATA), "CLIPOPS_PORT": str(PORT), "PYTHONIOENCODING": "utf-8"}
procs: list[subprocess.Popen] = []


def start():
    log = open(APP / "e2e" / "discovery-server.log", "ab")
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


def main() -> int:
    assert DATA.resolve() == (APP / "data-e2e-discovery").resolve()
    if DATA.exists(): shutil.rmtree(DATA)                 # created only by this script
    sys.path[:0] = [str(APP), str(ROOT)]
    os.environ.update(CLIPOPS_DATA_DIR=str(DATA), CLIPOPS_PORT=str(PORT))
    from backend.settings import Settings
    from backend.db import make_engine, make_session_factory
    from backend.migrate import upgrade
    from backend.importer import import_v35
    s = Settings(); upgrade(s)
    print("import:", import_v35(s, make_session_factory(make_engine(s)), only=["P05"], enqueue_verification=False), flush=True)   # creates the Serhant campaign record
    base = json.loads((APP / "baseline-2026-12-14.json").read_text()); orig = {f["path"]: f["sha256"] for f in base["files"]}
    src_before = sha(SRC)
    pwroot = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, shell=True).stdout.strip()
    rc = 1
    try:
        start()
        rc = subprocess.run(["node", str(APP / "e2e" / "discovery-flow.cjs")], cwd=APP / "e2e", env={**os.environ, "PWROOT": pwroot, "E2E_PORT": str(PORT), "E2E_DATA": str(DATA), "SOURCE_PATH": str(SRC)}).returncode
    finally:
        stop()
    bad = [p for p, h in orig.items() if sha(ROOT / p) != h]
    print(f"source footage unchanged={sha(SRC) == src_before}; baseline files changed: {bad}; exit={rc}")
    return rc if (sha(SRC) == src_before and not bad) else 1


if __name__ == "__main__":
    sys.exit(main())
