"""Content-operations proof on an ISOLATED instance (app/data-e2e-co, port 8777) serving the NEW build (frontend/dist-co).
Starts and stops only the processes it starts; never touches the owner's instance (8765) or its data.
    app/.venv/Scripts/python.exe app/e2e/content_ops_proof.py            # Ready to post workflow (Checkpoint D)
    app/.venv/Scripts/python.exe app/e2e/content_ops_proof.py intake     # Campaign intake workflow (Checkpoint F)"""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
DATA = APP / "data-e2e-co"; PORT = 8777
FLOW = sys.argv[1] if len(sys.argv) > 1 else "ready"
PY = str(APP / ".venv" / "Scripts" / "python.exe")
ENV = {**os.environ, "CLIPOPS_DATA_DIR": str(DATA), "CLIPOPS_PORT": str(PORT), "CLIPOPS_FRONTEND_DIR": str(APP / "frontend" / "dist-co"), "PYTHONIOENCODING": "utf-8"}
procs: list[subprocess.Popen] = []


def start():
    log = open(APP / "e2e" / "co-server.log", "ab")
    procs.append(subprocess.Popen([PY, "-m", "backend.worker"], cwd=APP, env=ENV, stdout=log, stderr=log))
    target = ["co_server:create", "--app-dir", str(APP / "e2e")] if FLOW == "intake" else ["backend.main:create_app"]       # the intake proof serves a LOCAL fixture page, never the network
    procs.append(subprocess.Popen([PY, "-m", "uvicorn", "--factory", *target, "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"], cwd=APP, env=ENV, stdout=log, stderr=log))
    for _ in range(80):
        try: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=1); return
        except Exception: time.sleep(0.5)
    raise SystemExit("API did not start")


def stop():
    """The venv python.exe is a launcher with a child interpreter: kill each whole tree (only processes this script started)."""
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
    return subprocess.run(["node", str(APP / "e2e" / "content-ops-flow.cjs"), FLOW, phase], cwd=APP / "e2e", env={**os.environ, "PWROOT": pwroot, "E2E_PORT": str(PORT), "E2E_DATA": str(DATA)}).returncode


def main() -> int:
    assert DATA.resolve() == (APP / "data-e2e-co").resolve()
    if DATA.exists(): shutil.rmtree(DATA)
    sys.path[:0] = [str(APP), str(ROOT)]
    os.environ.update(CLIPOPS_DATA_DIR=str(DATA), CLIPOPS_PORT=str(PORT))
    from sqlalchemy import select
    from backend.settings import Settings
    from backend.db import make_engine, make_session_factory, session_scope
    from backend.migrate import upgrade
    from backend.importer import import_v35
    from backend import models as M
    s = Settings(); upgrade(s)
    fac = make_session_factory(make_engine(s))
    print("import:", import_v35(s, fac, only=["P05"]), flush=True)
    with session_scope(fac) as ss:
        v = ss.execute(select(M.ClipVersion)).scalars().first(); mp4, recorded = Path(v.mp4_path), v.sha256
    if FLOW == "intake":
        fx = (ROOT / "app" / "tests" / "fixtures" / "contentrewards_serhant_live_2026-12-15.txt").read_text(encoding="utf-8")
        title, body = fx.split("\n", 1)
        (DATA / "fixture-page.html").write_text(f"<html><head><title>{title}</title></head><body>" + "".join(f"<div>{ln}</div>" for ln in body.strip().splitlines()) + "</body></html>", encoding="utf-8")
        (DATA / "fixture-mode.txt").write_text("ok")
    pwroot = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, shell=True).stdout.strip()
    rc = 1
    try:
        start(); rc = node("main", pwroot)
        stop(); time.sleep(1); start()                   # a real restart of API and worker
        rc2 = node("after", pwroot); rc = rc or rc2
    finally:
        stop()
    same = sha(mp4) == recorded
    print(f"original MP4 hash unchanged: {same}; exit={rc}")
    return rc if same else 1


if __name__ == "__main__":
    sys.exit(main())
