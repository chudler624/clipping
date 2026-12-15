"""Rehearsal ONLY (never run on the owner data): approve a Story Edit version (marked test) and try to prepare a posting package. Music/SFX/footage are preview-only, so the package must carry a failed audio.assets_cleared check."""
import json, sys, urllib.request, urllib.error, http.cookiejar
port, data, code = sys.argv[1], sys.argv[2], sys.argv[3]
assert "rehearsal" in data, "refusing to run outside a rehearsal copy"
base = f"http://127.0.0.1:{port}"
cj = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
op.open(f"{base}/auth/" + open(f"{data}/auth/session-token").read().strip()).read()
def req(path, body=None):
    r = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers={"x-clipops": "1", "content-type": "application/json"}, method="GET" if body is None else "POST")
    try:
        with op.open(r) as f: return f.status, json.load(f)
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
made = json.load(open(f"{data}/story-versions-made.json"))[code]
vid = made[sys.argv[4] if len(sys.argv) > 4 else "visuals_audio"]["version_id"]
print("version", vid)
st, d = req(f"/api/versions/{vid}/decision", {"decision": "approve", "acknowledged": [], "note": "rehearsal copy only", "is_test": True}); print("approve", st, json.dumps(d)[:300])
st, d = req(f"/api/versions/{vid}/packages", {"platform": "Instagram", "handle": "@rehearsal", "caption": "#ad rehearsal"}); print("package", st, json.dumps(d)[:700])
pk = d
checks = pk.get("checks", [])
for c in checks:
    if c["id"].startswith("audio") or c["status"] == "failed": print(" ", c["id"], c["status"], (c.get("detail") or c.get("message") or "")[:300])
print("ready:", pk.get("ready"), pk.get("status"), pk.get("blockers"))
