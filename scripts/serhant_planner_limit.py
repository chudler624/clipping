"""Story-first planner output-limit investigation (exploratory; the frozen configuration is NOT modified).

Re-issues the planner's exact prompt for candidates whose call ended in OutputTruncated and for two that succeeded, under:
  frozen   : num_ctx 16384, max_output 4096, think medium     (what the independent test used)
  out8k    : num_ctx 16384, max_output 8192, think medium     (smallest change: only the output limit)
  low4k    : num_ctx 16384, max_output 4096, think low        (less reasoning, same limit)
and records prompt tokens, generated tokens, reasoning (thinking) characters, answer characters, done_reason and wall time.
Writes runs/v34/planner_limit/results.json.
"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_run as SR
import engine_run as ER
import engine_v31 as V31
from clipcore import story_plan as S
from clipcore.llm import ollama_chat, unload, estimate_tokens

CONFIGS = {"frozen": dict(max_output=4096, think="medium"), "out8k": dict(max_output=8192, think="medium"), "low4k": dict(max_output=4096, think="low")}
TRUNCATED = [8, 11, 20, 1060]
CONTROL = [19, 1]       # candidates whose planner call completed in the frozen run


def main():
    SR.bind()
    spec, aliases, words, sents, legacy, rules3 = SR.setup()
    d = json.load(open(ROOT / "runs/v33/serhant/plan_merged.json", encoding="utf-8"))
    recs = {r["candidate_id"]: r for r in d["records"]}
    out = ROOT / "runs/v34/planner_limit"
    out.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1].split(",") if len(sys.argv) > 1 else list(CONFIGS)
    rows = []
    for cid in TRUNCATED + CONTROL:
        r = recs[cid]
        w = r["window"]
        k0, k1 = ER.window_ks(sents, w[0], w[1], V31.WINDOW_BEFORE_S, V31.WINDOW_AFTER_S)
        moment = list(ER.window_ks(sents, w[0], w[1], 0.0, 0.0))
        notes = ER.NOTES + "\n" + (f"The selected moment is lines {moment[0]}-{moment[1]}: the payoff must be one of them; the other lines are context "
                                   "(the story may begin before or conclude after the moment).")
        system, user = S.planner_prompt(ER.PACK, sents, k0, k1, notes)
        for name in (only if cid in TRUNCATED else [n for n in only if n == 'frozen']):
            cfg = CONFIGS[name]
            t0 = time.perf_counter()
            row = {"candidate_id": cid, "config": name, "lines": [k0, k1], "window_lines": k1 - k0 + 1, "prompt_chars": len(system) + len(user), "prompt_est_tokens": estimate_tokens(system + user), **cfg, "num_ctx": 16384}
            try:
                res = ollama_chat(V31.PLANNER_MODEL, system, user, num_ctx=16384, temperature=0.2, seed=1, think=cfg["think"], schema=S.PLANNER_SCHEMA, max_output=cfg["max_output"], timeout=900)
                row.update(outcome="complete", prompt_tokens=res.prompt_tokens, output_tokens=res.output_tokens, thinking_chars=len(res.thinking), answer_chars=len(res.text), done_reason=res.done_reason)
                try:
                    a = json.loads(res.text)
                    row["viable"], row["headline"] = a.get("viable"), a.get("headline")
                except Exception as e:
                    row["json_error"] = str(e)[:100]
            except Exception as e:
                row.update(outcome=type(e).__name__, error=str(e)[:200])
            row["wall_s"] = round(time.perf_counter() - t0, 1)
            rows.append(row)
            print(row, flush=True)
            (out / "results.json").write_text(json.dumps({"configs": CONFIGS, "model": V31.PLANNER_MODEL, "rows": rows}, indent=1), encoding="utf-8")
    unload(V31.PLANNER_MODEL)


if __name__ == "__main__":
    main()
