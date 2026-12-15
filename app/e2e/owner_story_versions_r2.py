"""Make the Story Edit comparison versions through the RUNNING app's own API (the same calls the UI makes): import project audio/footage, write an operator plan, render
Version B (pictures only) and Version C (pictures + audio) as NEW versions, wait for them. Version A is the clip's existing clean version and is never touched.

    app/.venv/Scripts/python.exe app/e2e/owner_story_versions.py --port 8771 --data app/data-rehearsal P03 P05          (rehearsal copy)
    app/.venv/Scripts/python.exe app/e2e/owner_story_versions.py --port 8765 --data app/data P03 P05                    (the owner's instance, after backup)

The edits below were chosen by the operator (me) from the transcript and from frames of the real shots; they go through exactly the placement, grounding and rights checks a model's plan does,
and the plan is stored as planner.kind = "operator". Nothing is approved, posted or submitted. $0.
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, required=True)
ap.add_argument("--data", required=True)
ap.add_argument("--plan-only", action="store_true")
ap.add_argument("codes", nargs="*", default=["P03", "P05"])
a = ap.parse_args()
BASE = f"http://127.0.0.1:{a.port}"
token = (Path(a.data) / "auth" / "session-token").read_text().strip()
c = httpx.Client(base_url=BASE, headers={"x-clipops": "1"}, timeout=120, follow_redirects=False)
assert c.get(f"/auth/{token}").status_code in (303, 302)

PLANS = {
    "P03": {
        "note": "revision 2 (owner review): the 20M chip is compact and placed beside the head, or skipped, never on the face; no borrowed host shots; a wider view of the same moment instead; the quiet bed is replaced by a clearly audible dialogue-first bed",
        "edits": [
            {"technique_id": "stat_chip", "quote": "20 million people watched it", "beat": "hook", "figure": "20M", "label": "watched the property tour", "confidence": "high",
             "rationale": "The figure is the hook and is hard to take in while looking at a face, so it is shown once, small and beside the speaker, while he stays fully visible."},
            {"technique_id": "wide_view", "quote": "not that many people don't watch Bravo as a network", "beat": "setup", "confidence": "medium",
             "rationale": "A breath for the number to land: the same shot at the same moment, shown whole. Nothing is added or borrowed from elsewhere in the episode."},
        ],
        "music": "Interview bed pad", "music_level_db": -7.0, "music_why": "An audible but dialogue-first bed: about 18 dB under the voice while he speaks, rising into the pauses, rolled off above 5 kHz and below 80 Hz so it never masks consonants.",
        "sfx_on": [1], "sfx": {1: "Light whoosh"},
    },
    "P05": {
        "note": "revision 2 (owner review): the borrowed host laugh is gone; the one emphasis push-in stays, with a wider view of the same moment on the sign-off line",
        "edits": [
            {"technique_id": "emphasis_push_in", "quote": "I'd rather regret the things I did than the things I never tried", "beat": "payoff", "confidence": "high",
             "rationale": "This sentence is the point of the clip; a slow push-in leans toward the speaker as he says it."},
            {"technique_id": "wide_view", "quote": "That is my best advice to anyone", "beat": "payoff", "confidence": "medium",
             "rationale": "The sign-off line: the same shot at the same moment, shown whole, then straight back. No reaction is borrowed from another moment."},
        ],
        "music": "Reflective pad", "music_level_db": -7.0, "music_why": "A soft reflective bed that stays clearly under the voice (about 18 dB while he speaks) and fills the pauses.",
        "sfx_on": [], "sfx": {},
    },
}
VARIANTS = ("visuals", "audio", "visuals_audio")


def wait(job_id, limit=1500):
    t = time.time()
    while time.time() - t < limit:
        j = c.get(f"/api/jobs/{job_id}").json()
        j = j.get("job", j)
        if j["status"] in ("succeeded", "failed", "cancelled"):
            return j
        time.sleep(4)
    raise SystemExit(f"job {job_id} did not finish in {limit}s")


seed = c.post("/api/assets/seed").json()
print("assets seeded:", {k: seed[k] for k in ("added", "skipped", "problems")})
assets = {x["title"]: x["id"] for x in c.get("/api/assets").json()["assets"]}
clips = {x["code"]: x for x in c.get("/api/clips").json()["clips"]}
out = {}
for code in a.codes:
    clip = clips[code]
    det = c.get(f"/api/clips/{clip['id']}").json()
    clean = next(v for v in det["versions"] if v["kind"] == "import")
    spec = PLANS[code]
    ans = {"edits": [{k: v for k, v in {**e, "shot_id": assets.get(e.get("shot"))}.items() if k != "shot" and v is not None} for e in spec["edits"]],
           "music_asset_id": assets[spec["music"]], "music_why": spec["music_why"], "music_level_db": spec.get("music_level_db"), "music_lowpass_hz": 5000, "music_highpass_hz": 80, "sfx_on_edits": spec["sfx_on"], "sfx_at": {f"e{i + 1}": assets[t] for i, t in spec["sfx"].items()}}
    r = c.post(f"/api/versions/{clean['id']}/story-plans/manual", json={"answer": ans, "note": spec["note"]})
    if r.status_code != 201:
        print(code, "PLAN REFUSED", r.status_code, r.text[:400]); sys.exit(1)
    plan = r.json()
    print(f"\n{code}: plan {plan['plan_id']} on {clean['id']} (clean sha {clean['sha256'][:12]})  validation ok={plan['validation']['ok']}")
    for e in plan["edits"]:
        print(f"  {e['edit_id']} {e['technique_id']:<17} {e['start_s']:>6.2f}-{e['end_s']:<6.2f} {json.dumps(e['params'])[:120]}  quote: {e['evidence']['quote'][:60]}")
    for d in plan["dropped"]:
        print("  dropped:", d["technique_id"], d["reason"][:120])
    print("  audio:", json.dumps({k: (v if k != "music" else (v and {x: v[x] for x in ("title", "level_db_under_dialogue", "rights_state")})) for k, v in plan["audio"].items() if k != "sfx"}), "sfx:", [(s["title"], s["t"], s["db"]) for s in plan["audio"]["sfx"]])
    if not plan["validation"]["ok"] or a.plan_only:
        if not plan["validation"]["ok"]:
            print("  PROBLEMS:", plan["validation"]["problems"]); sys.exit(1)
        continue
    res = {"plan_id": plan["plan_id"], "clean_version": clean["id"], "plan": plan}
    for variant in VARIANTS:
        rr = c.post(f"/api/story-plans/{plan['plan_id']}/render", json={"variant": variant})
        if rr.status_code != 202:
            print(" ", variant, "REFUSED", rr.status_code, rr.text[:300]); continue
        j = wait(rr.json()["id"])
        print(" ", variant, j["status"], j.get("error"))
        vs = c.get(f"/api/clips/{clip['id']}").json()["versions"]
        made_v = next((v for v in vs if (v.get("story") or {}).get("plan_id") == plan["plan_id"] and v["story"]["variant"] == variant), None)
        res[variant] = {"job": j["id"], "status": j["status"], "version_id": made_v["id"] if made_v else None, "error": j.get("error")}
        print("   version:", res[variant]["version_id"])
    out[code] = res
Path(a.data, "story-versions-made-r2.json").write_text(json.dumps(out, indent=1), encoding="utf-8") if out else None
print("\ndone")
