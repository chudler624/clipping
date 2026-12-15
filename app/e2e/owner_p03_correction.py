"""ONE correction of P03 from its existing clean version, through the running app's own API (the calls the UI makes): no floating figure badge, no blurred wide view, no music bed.
Only a subtle, motivated push-in on the spoken payoff. The clean version is never touched. Nothing is approved, posted or submitted.
    app/.venv/Scripts/python.exe app/e2e/owner_p03_correction.py --port 8765 --data app/data [--plan-only]"""
import argparse, json, sys, time
from pathlib import Path
import httpx
ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, required=True); ap.add_argument("--data", required=True); ap.add_argument("--plan-only", action="store_true"); ap.add_argument("--check-refusals", action="store_true")
a = ap.parse_args()
token = (Path(a.data) / "auth" / "session-token").read_text().strip()
c = httpx.Client(base_url=f"http://127.0.0.1:{a.port}", headers={"x-clipops": "1"}, timeout=120)
assert c.get(f"/auth/{token}").status_code in (302, 303)
clip = next(x for x in c.get("/api/clips").json()["clips"] if x["code"] == "P03")
det = c.get(f"/api/clips/{clip['id']}").json()
clean = next(v for v in det["versions"] if v["kind"] == "import")
# the retired techniques are refused by the app itself: prove it with the exact calls the old plan made
for tech, extra in ((("stat_chip", {"figure": "20M", "label": "watched the property tour"}), ("wide_view", {})) if a.check_refusals else ()):
    r = c.post(f"/api/versions/{clean['id']}/story-plans/manual", json={"answer": {"edits": [{"technique_id": tech, "quote": "20 million people watched it", "beat": "hook", "confidence": "high", "rationale": "old plan", **extra}]}, "note": "refusal check"})
    body = r.json()
    print(f"{tech}: HTTP {r.status_code}; dropped:", [d["reason"][:90] for d in body.get("dropped", [])] if r.status_code == 201 else body)
ans = {"edits": [{"technique_id": "emphasis_push_in", "quote": "20 million people watched it", "beat": "payoff", "confidence": "high",
                  "rationale": "The number is the payoff of the story. A slow, slight push-in leans toward the speaker as he says it; nothing is added on top of the picture."}]}
r = c.post(f"/api/versions/{clean['id']}/story-plans/manual", json={"answer": ans, "note": "revision 3 correction: no badge, no blurred wide view, no music; only a subtle push-in on the spoken payoff"})
assert r.status_code == 201, r.text
plan = r.json()
print("plan", plan["plan_id"], "ok" if plan["validation"]["ok"] else plan["validation"], [(e["edit_id"], e["technique_id"], e["start_s"], e["end_s"], e["params"]) for e in plan["edits"]], "dropped:", plan["dropped"])
if not plan["validation"]["ok"] or a.plan_only:
    sys.exit(0 if plan["validation"]["ok"] else 1)
rr = c.post(f"/api/story-plans/{plan['plan_id']}/render", json={"variant": "visuals"})
print("render", rr.status_code, rr.text[:200])
jid = rr.json()["id"]
t = time.time()
while time.time() - t < 1500:
    j = c.get(f"/api/jobs/{jid}").json(); j = j.get("job", j)
    if j["status"] in ("succeeded", "failed", "cancelled"):
        break
    time.sleep(4)
print("job", j["status"], j.get("error"))
vs = c.get(f"/api/clips/{clip['id']}").json()["versions"]
mine = next((v for v in vs if (v.get("story") or {}).get("plan_id") == plan["plan_id"]), None)
print("version:", mine and (mine["id"], mine["number"], mine["sha256"][:12]))
Path(a.data, "p03-correction-r3.json").write_text(json.dumps({"plan_id": plan["plan_id"], "clean": clean["id"], "version": mine and mine["id"], "plan": plan}, indent=1))
