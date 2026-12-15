"""Isolated test server whose page fetcher serves a LOCAL fixture instead of the network (so the browser proof never contacts the marketplace and can change what 'the page' says).
Files in CLIPOPS_DATA_DIR: fixture-page.html (the page), fixture-mode.txt ('ok' | 'fail'), fetch-count.txt (one line per request made)."""
import os
from pathlib import Path
from backend.main import create_app


def create():
    app = create_app()
    d = Path(os.environ["CLIPOPS_DATA_DIR"])

    def fixture_fetcher(url, timeout, max_bytes):
        with open(d / "fetch-count.txt", "a") as f: f.write(url + "\n")
        mode = (d / "fixture-mode.txt").read_text().strip() if (d / "fixture-mode.txt").exists() else "ok"
        if mode == "fail": return 503, {"content-type": "text/html"}, b"down"
        return 200, {"content-type": "text/html; charset=utf-8"}, (d / "fixture-page.html").read_bytes()
    app.state.fetcher = fixture_fetcher
    return app
