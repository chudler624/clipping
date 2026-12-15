"""Ask the RUNNING app to decide, on its own, whether a picture helps each clip and to source it (no timestamps or assets are supplied by me).

    app/.venv/Scripts/python.exe app/e2e/owner_broll_live.py --port 8765 --data app/data P03 P05

For each clip: POST /api/versions/<clean version>/broll-plan (the same call the Story tab's "Find B-roll" button makes), wait for the job, print every decision
(what / why / when, candidates considered, verdict, footage|graphic|skip, reason), and, only if the app chose at least one picture, render the plan as a NEW version
(variant "visuals"). If the app chose to skip everything, nothing is rendered and the skip is the result. Nothing is approved, posted or submitted. $0.
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, required=True)
ap.add_argument("--data", required=True)
ap.add_argument("codes", nargs="*", default=["P03", "P05"])
a = ap.parse_args()
c = httpx.Client(base_url=f"http://127.0.0.1:{a.port}", headers={"x-clipops": "1"}, timeout=120, follow_redirects=False)
assert c.get(f"/auth/{(Path(a.data) / 'auth' / 'session-token').read_text().strip()}").status_code in (302, 303)


def wait(job_id, limit=2400):
    t = time.time()
    while time.time() - t < limit:
        j = c.get(f"/api/jobs/{job_id}").json()
        j = j.get("job", j)
        if j["status"] in ("succeeded", "failed", "cancelled"):
            return j
        time.sleep(5)
    raise SystemExit(f"job {job_id} did not finish in {limit}s")


clips = {x["code"]: x for x in c.get("/api/clips").json()["clips"]}
out = {}
for code in a.codes:
    clip = clips[code]
    det = c.get(f"/api/clips/{clip['id']}").json()
    clean = next(v for v in det["versions"] if v["kind"] == "import")
    r = c.post(f"/api/versions/{clean['id']}/broll-plan")
    if r.status_code != 202:
        print(code, "REFUSED", r.status_code, r.text[:300]); continue
    j = wait(r.json()["id"])
    print(f"\n{code}: broll_plan job {j['id']} {j['status']} {j.get('error') or ''}")
    plans = c.get(f"/api/clips/{clip['id']}/story-plans").json()["plans"]
    plan = next((p for p in plans if (p.get("planner") or {}).get("kind") == "broll" and p["target_version_id"] == clean["id"]), None)
    if not plan:
        print("  no B-roll plan row"); out[code] = {"job": j["id"], "status": j["status"], "error": j.get("error")}; continue
    br = plan.get("broll") or {}
    print("  model:", br.get("model"), "| vision:", br.get("vision_model"), "| policy:", json.dumps(br.get("policy")))
    print("  index:", json.dumps(br.get("index")))
    print("  proposed:", br.get("proposed"), "| restrained away:", len(br.get("restrained_away") or []), "| declined:", len(br.get("declined") or []))
    for d in br.get("decisions", []):
        print(f"  [{d['decision']}] ({d['kind']}) {d['when'][0]:.1f}-{d['when'][1]:.1f}s  “{d['quote']}”\n      concept: {d['concept']}\n      why: {d['why']}\n      result: {d.get('reason')}")
        for x in d.get("considered", []):
            print(f"        - {x['verdict']:<10} {x['title']}: {x['reason'][:110]}")
    for x in br.get("declined", []):
        print("  declined:", x["quote"][:70], "|", x["reason"][:110])
    res = {"job": j["id"], "plan_id": plan["plan_id"], "clean_version": clean["id"], "summary": plan.get("broll_summary"), "cache_dir": br.get("cache_dir"), "applied_edits": len(plan.get("edits", []))}
    if plan.get("edits"):
        rr = c.post(f"/api/story-plans/{plan['plan_id']}/render", json={"variant": "visuals"})
        print("  render:", rr.status_code)
        if rr.status_code == 202:
            jj = wait(rr.json()["id"])
            vs = c.get(f"/api/clips/{clip['id']}").json()["versions"]
            made = next((v for v in vs if (v.get("story") or {}).get("plan_id") == plan["plan_id"] and v["story"]["variant"] == "visuals"), None)
            res["render"] = {"status": jj["status"], "error": jj.get("error"), "version_id": made["id"] if made else None}
            print("  version:", res["render"])
    else:
        print("  the app chose no picture for this clip: nothing is rendered (the skip/fallback above is the result)")
    out[code] = res
Path(a.data, "broll-live-run.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print("\ndone")
