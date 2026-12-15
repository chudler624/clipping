"""Small helper: signed-in calls to a RUNNING instance.  usage: owner_call.py <port> <data> GET|POST <path> [json-body]"""
import json, sys, urllib.request, urllib.error, http.cookiejar
port, data, method, path = sys.argv[1:5]; body = json.loads(sys.argv[5]) if len(sys.argv) > 5 else None
base = f"http://127.0.0.1:{port}"; op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.open(f"{base}/auth/" + open(f"{data}/auth/session-token").read().strip()).read()
r = urllib.request.Request(base + path, data=None if method == "GET" else json.dumps(body or {}).encode(), headers={"x-clipops": "1", "content-type": "application/json"}, method=method)
try:
    with op.open(r) as f: print(f.status); print(json.dumps(json.load(f))[:6000])
except urllib.error.HTTPError as e: print(e.code); print(e.read()[:2000])
