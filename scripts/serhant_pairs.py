"""Section B data: for every moment found by the story-first planner, the V3 cut of the same window (if any) and how they differ."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_diag_manifest as M

d, cands = M.build()
man = json.load(open(ROOT / "runs/v34/diag/manifest.json", encoding="utf-8"))
did = {}
for c in man["clips"]:
    for r in c["represents"]:
        did[r] = c["diag_id"]
by = {c["cand_key"]: c for c in cands}
def desc(k):
    if k is None:
        return "no cut (the planner found no acceptable cut for this window)"
    p = by[k]["plan"]
    return f"{k} {'[' + did[k] + ']' if k in did else '[not rendered]'} {p['start']:.0f}-{p['end']:.0f} s, {p['duration']:.1f} s; “{p['first_line'][:70]}” … “{p['last_line'][-60:]}”; headline “{by[k]['headline']}”"
rows = []
seen = set()
for sf in [k for k in by if k.startswith("SF-") and k != "SF-1"]:
    cid = by[sf]["candidate_id"]
    v3 = f"V3-{cid}" if f"V3-{cid}" in by else None
    if sf == "SF-4":
        v3 = "V3-21"
    p = by[sf]["plan"]
    if v3:
        q = by[v3]["plan"]
        same = abs(p["start"] - q["start"]) <= .5 and abs(p["end"] - q["end"]) <= .5
        diff = ("same cut; headlines differ" if same and by[sf]["headline"] != by[v3]["headline"] else "identical cut and headline" if same else
                f"story-first starts {p['start'] - q['start']:+.1f} s and ends {p['end'] - q['end']:+.1f} s relative to V3; duration {p['duration']:.1f} s vs {q['duration']:.1f} s")
    else:
        diff = "moment found only by the story-first planner (V3 produced no cut that passed its rules)"
    rows.append({"moment": f"source {p['start']:.0f} s", "v3": desc(v3), "story": desc(sf), "difference": diff})
for k in [k for k in by if k.startswith("V3-")]:
    if not any(r["v3"].startswith(k + " ") for r in rows):
        rows.append({"moment": f"source {by[k]['plan']['start']:.0f} s", "v3": desc(k), "story": desc(None), "difference": "V3 only"})
rows.sort(key=lambda r: float(r["moment"].split()[1]))
json.dump(rows, open(ROOT / "runs/v34/audit/pairs.json", "w", encoding="utf-8"), indent=1)
print(len(rows))
for r in rows: print(r["moment"], "|", r["difference"])
