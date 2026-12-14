"""Launch the app: API (and built UI) on 127.0.0.1 plus the background worker, as two processes. Ctrl+C stops both."""
from __future__ import annotations
import subprocess, sys, time, webbrowser
import uvicorn
from .settings import APP_DIR, Settings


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
        uvicorn.run(create_app(s), host="127.0.0.1", port=s.port, log_level="warning")
    finally:
        worker.terminate()
        try:
            worker.wait(timeout=10)
        except subprocess.TimeoutExpired:
            worker.kill()


if __name__ == "__main__":
    main()
