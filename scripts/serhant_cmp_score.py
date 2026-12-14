"""Creative-weakness scores (local 9B rubric, NOT a veto) for every exported cut, so arms and near misses can be compared on one scale.

Uses the frozen clip-story rubric (7 items, 0-5, weights in clipcore/plan_compare.py) with qwen3.5:9b. Scores are noisy editorial signals,
never predictions. Writes runs/v34/cmp/rubric_scores.json (comparison clips) and runs/v34/diag/rubric_scores.json (diagnostic clips).
"""
from __future__ import annotations
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_run as SR
import engine_v31 as V31
from clipcore import editorial_pass as EP
from clipcore import plan_compare as PC
from clipcore.llm import unload

SR.bind()
spec, aliases, words, sents, legacy, rules3 = SR.setup()
call = EP.make_ollama_editor(V31.REVIEWER_MODEL, num_ctx=8192, think=False)
for name, base, out in (("cmp", ROOT / "runs/v34/cmp_render", ROOT / "runs/v34/cmp/rubric_scores.json"), ("diag", ROOT / "runs/v34/diag", ROOT / "runs/v34/diag/rubric_scores.json")):
    man = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    res = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    for c in man["clips"]:
        if c["diag_id"] in res:
            continue
        p = c["plan"]
        r = PC.run_rubric(call, SR.SPACK, sents, p["start_k"], p["end_k"], c["headline"], p["duration"])
        res[c["diag_id"]] = {"ok": r["ok"], "score": round(PC.rubric_score(r["answer"]), 3) if r["ok"] else None, "items": r["answer"] if r["ok"] else {}}
        print(name, c["diag_id"], res[c["diag_id"]]["score"], (r["answer"] or {}).get("weakest", "")[:80], flush=True)
        out.write_text(json.dumps(res, indent=1), encoding="utf-8")
unload(V31.REVIEWER_MODEL)
