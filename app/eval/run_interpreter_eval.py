"""Score a revision interpreter against eval/interpreter_gold.json on the real P05 transcript (read from the owner DB, read-only).

    app/.venv/Scripts/python.exe app/eval/run_interpreter_eval.py rules
    app/.venv/Scripts/python.exe app/eval/run_interpreter_eval.py ollama qwen3.5:9b
A case passes only if status, the operation names (in order), the resolved start/end/headline where given, the warning where given and the
unsupported topics (as a set) all match. A model that returns anything the validator rejects is scored as what the owner would see."""
from __future__ import annotations
import json, sys, time
from collections import defaultdict
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP), str(APP.parent)]
from backend import interpret as I            # noqa: E402
from backend.settings import Settings         # noqa: E402
from backend.db import make_engine, make_session_factory   # noqa: E402
from backend import models as M, services as S               # noqa: E402

GOLD = json.loads((APP / "eval" / "interpreter_gold.json").read_text(encoding="utf8"))


def context():
    s = Settings(); F = make_session_factory(make_engine(s))
    with F() as ses:
        sents = S.transcript(ses, "src_serhant")
    return sents, s.owner_prefs


def check(case, r) -> list[str]:
    e, why = case["expect"], []
    if r["status"] != e["status"]:
        why.append(f"status {r['status']} != {e['status']}")
    if "ops" in e and [o["op"] for o in r.get("operations", [])] != e["ops"]:
        why.append(f"ops {[o['op'] for o in r.get('operations', [])]} != {e['ops']}")
    spec = r.get("proposed_spec") or {}
    for k in ("start_k", "end_k", "headline"):
        if k in e and spec.get(k) != e[k]:
            why.append(f"{k} {spec.get(k)!r} != {e[k]!r}")
    if "warning" in e and e["warning"] not in {w.get("code") or w.get("id") for w in r.get("warnings", [])}:
        why.append(f"missing warning {e['warning']} (have {[w.get('code') for w in r.get('warnings', [])]})")
    if "topics" in e and {u["topic"] for u in r.get("unsupported", [])} != set(e["topics"]):
        why.append(f"topics {sorted({u['topic'] for u in r.get('unsupported', [])})} != {e['topics']}")
    if e["status"] != "ready" and r.get("proposed_spec"):
        why.append("produced a spec for a non-ready status")
    return why


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else "rules"
    model = sys.argv[2] if len(sys.argv) > 2 else ""
    sents, prefs = context()
    base = GOLD["base_spec"]
    if kind == "ollama":
        from backend.llm_interpret import interpret_with_model
    rows, secs = [], []
    for c in GOLD["cases"]:
        t0 = time.time()
        try:
            if kind == "rules":
                r = I.interpret_rules(c["text"], base_spec=base, sents=sents, aliases={}, prefs=prefs, clip_start_k=base["start_k"])
            else:
                r = interpret_with_model(c["text"], model=model, base_spec=base, sents=sents, aliases={}, prefs=prefs, clip_start_k=base["start_k"])
        except Exception as ex:                            # a crash is a failure, not a skip
            r = {"status": "error", "operations": [], "unsupported": [], "warnings": [], "proposed_spec": None, "error": repr(ex)}
        secs.append(time.time() - t0)
        rows.append((c, r, check(c, r)))
    by = defaultdict(lambda: [0, 0])
    for c, r, why in rows:
        by[c["cat"]][1] += 1; by[c["cat"]][0] += not why
    n_ok = sum(not w for _, _, w in rows)
    # the two failure kinds that matter most: acting on something it should not (unsupported/safety/ambiguous that came back 'ready' with no topic) and refusing something clear
    unsafe = [c["id"] for c, r, w in rows if c["expect"]["status"] != "ready" and r["status"] == "ready"]
    refused = [c["id"] for c, r, w in rows if c["expect"]["status"] == "ready" and r["status"] != "ready"]
    print(f"interpreter={kind}{(':' + model) if model else ''}  passed {n_ok}/{len(rows)}  ({100 * n_ok / len(rows):.0f}%)  median {sorted(secs)[len(secs) // 2]:.2f}s  max {max(secs):.2f}s")
    print("by category:", ", ".join(f"{k} {a}/{b}" for k, (a, b) in by.items()))
    print("acted when it should have asked/refused:", unsafe or "none")
    print("refused or asked about a clear request:", refused or "none")
    for c, r, why in rows:
        if why:
            print(f"  FAIL {c['id']:6} {c['text'][:70]!r}: " + "; ".join(why) + (f" [{r.get('error')}]" if r.get("error") else ""))
    out = APP / "eval" / f"result-{kind}{('-' + model.replace(':', '_')) if model else ''}.json"
    out.write_text(json.dumps({"interpreter": kind, "model": model, "passed": n_ok, "total": len(rows), "by_category": by, "unsafe": unsafe, "refused_clear": refused,
                               "seconds_median": sorted(secs)[len(secs) // 2], "cases": [{"id": c["id"], "ok": not w, "why": w, "status": r["status"]} for c, r, w in rows]}, indent=1), encoding="utf8")


if __name__ == "__main__":
    main()
