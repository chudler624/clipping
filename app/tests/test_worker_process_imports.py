"""The worker runs as its own process (python -m backend.worker, cwd = app/). Found by the real-engine production run: it could not import the project's clipcore library, so every headline job failed there
while all in-process tests passed (they add the project root to sys.path themselves)."""
import os, subprocess, sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]


def test_worker_process_can_import_what_headline_and_interpreter_jobs_need():
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    code = "import backend.worker, backend.headlines, backend.interpret; from clipcore import editorial; print('ok')"
    r = subprocess.run([sys.executable, "-c", code], cwd=APP, env=env, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-400:]
