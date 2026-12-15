"""Launch the app: API (and built UI) on 127.0.0.1 plus the background worker, as two processes. Ctrl+C stops both."""
from __future__ import annotations
import subprocess, sys, time, webbrowser
import uvicorn
from .settings import APP_DIR, Settings


def _first_run_library(app, s: Settings) -> None:
    """An empty asset library is useless to the editor: on start, if nothing is registered, import the project's own audio and authorised footage from their tracked rights records (idempotent, local files only)."""
    from sqlalchemy import func, select
    from . import assets as AST, models as M
    try:
        with app.state.factory() as sess:
            if sess.execute(select(func.count()).select_from(M.Asset)).scalar() == 0:
                a, b = AST.seed_existing(sess, s), AST.seed_broll(sess, s)
                sess.commit()
                print(f"  Asset library was empty: imported {a['added'] + b['added']} audio and footage file(s) from their rights records ({len(a['problems']) + len(b['problems'])} problem(s)).", flush=True)
    except Exception as e:                      # never stop the app from starting because a library import failed
        print(f"  Asset library import skipped: {e}", flush=True)


def main() -> None:
    s = Settings()
    from .security import load_or_create_token
    token = load_or_create_token(s)
    url = f"http://127.0.0.1:{s.port}/auth/{token}"
    worker = subprocess.Popen([sys.executable, "-m", "backend.worker"], cwd=APP_DIR)
    print(f"\nClip operations is starting.\n  Open: {url}\n  Data: {s.data_dir}\n  (this link signs your browser in; keep it private)\n", flush=True)
    if "--no-browser" not in sys.argv:
        import threading
        threading.Timer(2.0, lambda: webbrowser.open(url)).start()
    try:
        from .main import create_app
        app = create_app(s)
        _first_run_library(app, s)
        uvicorn.run(app, host="127.0.0.1", port=s.port, log_level="warning")
    finally:
        worker.terminate()
        try:
            worker.wait(timeout=10)
        except subprocess.TimeoutExpired:
            worker.kill()


if __name__ == "__main__":
    main()
