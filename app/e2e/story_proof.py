"""Story Edit browser workflows on an ISOLATED instance (app/data-e2e-story-ui, port 8769). The database is a COPY of the owner's (real clips and decisions, never written back);
media are read from the real runs. Phases are added per stage. Real local model. Starts/stops only its own processes.
    app/.venv/Scripts/python.exe app/e2e/story_proof.py b"""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
PHASE = sys.argv[1] if len(sys.argv) > 1 else "b"
DATA = APP / ("data-e2e-story" if PHASE.startswith("d") else "data-e2e-story-ui"); PORT = 8769          # phase d runs on the proof database itself (the real A/B/C renders)
PY = str(APP / ".venv" / "Scripts" / "python.exe")
ENV = {**os.environ, "CLIPOPS_DATA_DIR": str(DATA), "CLIPOPS_PORT": str(PORT), "PYTHONIOENCODING": "utf-8"}
procs: list[subprocess.Popen] = []


def start():
    log = open(APP / "e2e" / "story-server.log", "ab")
    procs.append(subprocess.Popen([PY, "-m", "backend.worker"], cwd=APP, env=ENV, stdout=log, stderr=log))
    procs.append(subprocess.Popen([PY, "-m", "uvicorn", "--factory", "backend.main:create_app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"], cwd=APP, env=ENV, stdout=log, stderr=log))
    for _ in range(60):
        try: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=1); return
        except Exception: time.sleep(0.5)
    raise SystemExit("API did not start")


def stop():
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


def fresh_copy():
    assert DATA.resolve() == (APP / "data-e2e-story-ui").resolve()
    if DATA.exists(): shutil.rmtree(DATA)
    DATA.mkdir()
    for f in (APP / "data").glob("clipops.sqlite3*"): shutil.copy2(f, DATA / f.name)
    if (APP / "data" / "versions").exists(): shutil.copytree(APP / "data" / "versions", DATA / "versions")     # revision versions the owner made live here (small); originals are never touched
    if (APP / "data" / "auth").exists(): shutil.copytree(APP / "data" / "auth", DATA / "auth")
    sys.path[:0] = [str(APP), str(ROOT)]
    os.environ.update(CLIPOPS_DATA_DIR=str(DATA), CLIPOPS_PORT=str(PORT))
    from backend.settings import Settings
    from backend.migrate import upgrade
    s = Settings(); upgrade(s)
    import sqlite3
    con = sqlite3.connect(DATA / "clipops.sqlite3")                 # the COPY points at its own copy of the owner's revision files (media are served only from the data directory)
    old = str(APP / "data" / "versions")
    con.execute("update clip_version set mp4_path = ? || substr(mp4_path, ?), engine_dir = case when engine_dir is null then null else ? || substr(engine_dir, ?) end where mp4_path like ?",
                (str(DATA / "versions"), len(old) + 1, str(DATA / "versions"), len(old) + 1, old + "%"))
    con.commit(); con.close()
    return s


def inject_blocked(s):
    """TEST RECORD (labelled): a mandatory watermark failure on a COPY of clip P07's check run, so the blocked group can be shown. Never done to the owner's data."""
    from backend import models as M, services as S
    from backend.db import make_engine, make_session_factory
    fac = make_session_factory(make_engine(s))
    with fac() as se:
        v = se.query(M.ClipVersion).filter(M.ClipVersion.clip_id == "clp_p07").one()
        rows = S.latest_checks(se, v.id)
        checks = [{"id": r.check_id, "title": r.title, "severity": r.severity, "status": ("fail" if r.check_id == "watermark.present" else r.status), "detail": ("TEST RECORD: injected failure" if r.check_id == "watermark.present" else r.detail), "evidence": json.loads(r.evidence_json)} for r in rows]
        S.record_checks(se, v.id, checks, sha256=v.sha256); se.commit()


def node(flow: str, phase: str, pwroot: str) -> int:
    return subprocess.run(["node", str(APP / "e2e" / flow), phase], cwd=APP / "e2e", env={**os.environ, "PWROOT": pwroot, "E2E_PORT": str(PORT), "E2E_DATA": str(DATA)}).returncode


def main(phase: str) -> int:
    if phase.startswith("d"):
        sys.path[:0] = [str(APP), str(ROOT)]; os.environ.update(CLIPOPS_DATA_DIR=str(DATA), CLIPOPS_PORT=str(PORT))
        from backend.settings import Settings
        from backend.migrate import upgrade
        s = Settings(); upgrade(s)
    else:
        s = fresh_copy()
    base = json.loads((APP / "baseline-2026-12-14.json").read_text()); orig = {f["path"]: f["sha256"] for f in base["files"]}
    # hashes of every clip file the copy points at, before and after
    import sqlite3
    con = sqlite3.connect(DATA / "clipops.sqlite3"); files = {r[0]: r[1] for r in con.execute("select mp4_path, sha256 from clip_version")}; con.close()
    approvals_before = sqlite3.connect(f"file:{(APP / 'data' / 'clipops.sqlite3').as_posix()}?mode=ro", uri=True).execute("select count(*) from approval").fetchone()[0]
    if phase == "b": inject_blocked(s)
    pwroot = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, shell=True).stdout.strip()
    rc = 1
    try:
        start(); rc = node("story-flow.cjs", phase, pwroot)
        if phase in ("b", "c", "d"):
            stop(); time.sleep(1); start(); rc2 = node("story-flow.cjs", phase + "_after", pwroot); rc = rc or rc2
    finally:
        stop()
    bad = [p for p, h in orig.items() if sha(ROOT / p) != h]
    changed = [p for p, h in files.items() if Path(p).exists() and sha(Path(p)) != h]
    approvals_after = sqlite3.connect(f"file:{(APP / 'data' / 'clipops.sqlite3').as_posix()}?mode=ro", uri=True).execute("select count(*) from approval").fetchone()[0]
    print(f"baseline files changed: {bad}; clip files changed: {changed}; owner approvals {approvals_before}->{approvals_after}; exit={rc}")
    return rc if not bad and not changed and approvals_before == approvals_after else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "b"))
