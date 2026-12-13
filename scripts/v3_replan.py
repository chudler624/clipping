"""Re-plan the benchmark clips' cuts with the v3 boundary planner, keeping each clip's source moment (payoff sentence,
opening context line, headline) unchanged. Development regression only: not independent validation."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import engine_run as ER  # noqa: E402
from clipcore import boundaries as B  # noqa: E402
from clipcore import campaign as C  # noqa: E402
from clipcore import editorial as E  # noqa: E402

ARMDIR = {"A": "armA", "B": "armB", "B2": "armB2", "C": "armC"}


def old_decision(c: dict):
    sel = json.loads((ROOT / f"runs/bench-creative-v1/{ARMDIR[c['arm']]}/selection.json").read_text(encoding="utf-8"))
    d = next(x for x in sel["decisions"] if x["candidate_id"] == c["candidate_id"] and x.get("plan"))
    ans = ((d.get("pass") or {}).get("answer")) or {}
    ctx = ans.get("context_sentence") if ans else (d.get("sonnet") or {}).get("start_sentence")
    return d, ctx


def main() -> None:
    only = set(sys.argv[1:])
    spec = C.load_spec(ER.SPEC_PATH)
    aliases = E.glossary(spec)
    words, sents = ER.load_episode(ER.BASE_PREPARED, aliases)
    rules = B.default_rules()
    lo, hi = spec["duration_s"]
    key = json.loads((ROOT / "runs/bench-creative-v1/REVIEW/answer_key.json").read_text(encoding="utf-8"))
    for c in key["clips"]:
        if only and c["neutral_id"] not in only:
            continue
        d, ctx = old_decision(c)
        pl = d["plan"]
        core = E.main_speaker(sents, pl["start_k"], pl["end_k"])
        anchor = B.payoff_anchor(sents, pl["payoff_k"], c["headline"], ctx)
        v = B.plan_v3(sents, pl["payoff_k"], rules, lo, hi, latest_start_k=ctx, end_speaker=core, anchor_k=anchor)
        head = f"{c['neutral_id']} {c['arm']:>2} old {pl['duration']:5.1f}s"
        if v["status"] == "ok":
            print(f"{head} -> {v['duration']:5.1f}s pay@{v['time_to_payoff_s']:4.1f} open[{v['first_line'][:48]!r}] "
                  f"END[{v['last_line'][-60:]!r}] {v['end_reason'][:70]} score {v['score']}")
        else:
            print(f"{head} REJECT {v['reject_reason'][:90]}")


if __name__ == "__main__":
    main()
