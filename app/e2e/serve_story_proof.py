"""Open the Stage D proof in the real app, on an ISOLATED copy (app/data-e2e-story, port 8769), so the owner can review the Story Edit versions (A clean, B pictures, C pictures + audio)
for P03 and P05 without touching the owner's data (app/data, port 8765). Prints the one-time sign-in link. Ctrl+C stops only the two processes this script started.
    app/.venv/Scripts/python.exe app/e2e/serve_story_proof.py"""
from __future__ import annotations
import os, subprocess, sys, time, urllib.request
from pathlib import Path
APP = Path(__file__).resolve().parents[1]
DATA = APP / "data-e2e-story"; PORT = 8769
PY = str(APP / ".venv" / "Scripts" / "python.exe")
ENV = {**os.environ, "CLIPOPS_DATA_DIR": str(DATA), "CLIPOPS_PORT": str(PORT), "PYTHONIOENCODING": "utf-8"}
assert (DATA / "clipops.sqlite3").exists(), "run story_render_proof.py first"
log = open(APP / "e2e" / "story-serve.log", "ab")
procs = [subprocess.Popen([PY, "-m", "backend.worker"], cwd=APP, env=ENV, stdout=log, stderr=log),
         subprocess.Popen([PY, "-m", "uvicorn", "--factory", "backend.main:create_app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"], cwd=APP, env=ENV, stdout=log, stderr=log)]
try:
    for _ in range(60):
        try: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=1); break
        except Exception: time.sleep(0.5)
    token = (DATA / "auth" / "session-token").read_text().strip()
    print(f"Story Edit proof (isolated copy, never your real data): http://127.0.0.1:{PORT}/auth/{token}\nOpen Review > P03 or P05 > the Story tab. Ctrl+C to stop.", flush=True)
    while True: time.sleep(3600)
except KeyboardInterrupt:
    pass
finally:
    for p in procs: subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
