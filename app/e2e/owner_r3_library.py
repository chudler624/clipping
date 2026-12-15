"""Archive every CURRENT library item (nothing is deleted) and import the new original beds and effects, through the running app's own API.
    app/.venv/Scripts/python.exe app/e2e/owner_r3_library.py --port 8765 --data app/data [--rehearsal]
Idempotent: items already archived stay archived; the import skips files already registered (by hash)."""
import argparse, json
from pathlib import Path
import httpx
ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, required=True); ap.add_argument("--data", required=True)
a = ap.parse_args()
token = (Path(a.data) / "auth" / "session-token").read_text().strip()
c = httpx.Client(base_url=f"http://127.0.0.1:{a.port}", headers={"x-clipops": "1"}, timeout=60)
assert c.get(f"/auth/{token}").status_code in (302, 303)
before = c.get("/api/assets?archived=include").json()["assets"]
todo = [x for x in before if not x["archived"]]
print("library items before:", len(before), "to archive:", len(todo))
for x in todo:
    r = c.post(f"/api/assets/{x['id']}/archive", json={"archived": True, "reason": "Replaced 2026-12-15: the owner rejected the earlier sustained-pad beds as a low humming bed. Kept for history; restore from Show archived."})
    assert r.status_code == 200, r.text
seed = c.post("/api/assets/seed").json()
print("import:", {k: seed[k] for k in ("added", "skipped", "problems")})
after = c.get("/api/assets?archived=include").json()["assets"]
vis = c.get("/api/assets").json()
print("visible by default:", vis["count"], [ (x["type"], x["title"]) for x in vis["assets"]])
print("archived:", vis["archived_count"])
Path(a.data, "r3-library.json").write_text(json.dumps({"archived": [x["id"] for x in todo], "visible": [x["id"] for x in vis["assets"]]}, indent=1))
