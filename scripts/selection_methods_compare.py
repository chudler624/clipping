"""Candidate-order bias: compare selection methods on one authorized engineering fixture (no paid calls).

  A  single-order comparative ranking       (each of 10 presentation orders alone)
  B  5-order balanced voting                (two DISJOINT 5-order sets -> do two independent votes agree?)
  C  independent candidate evaluation       (every candidate judged alone; deterministic ranking; 2 seeds/call orders)
  D  independent evaluation -> comparative review of the top k+3 finalists (voted over 2 orders)
  Cb independent evaluation with the one-line baseline prompt (so D-vs-baseline stays a like-for-like skill test)

Resumable: every step is cached under --out; delete a step's file to redo it. Sequential only (one model on the GPU).
Stability is not quality: this measures how much the picks move when nothing about the episode changes.

    python -u scripts/selection_methods_compare.py --pool runs/long/k30/candidates.json --out runs/reliability/methods
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clipcore import independent as I  # noqa: E402
from clipcore import selection as S  # noqa: E402
from clipcore.llm import LLMResult, unload  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402
from clipcore.run_selection import PACK, make_ollama_call  # noqa: E402

MODEL = "gpt-oss:20b"
SET1 = ["chrono", "reversed", "shuffle-1", "shuffle-2", "shuffle-3"]
SET2 = ["shuffle-4", "shuffle-5", "shuffle-6", "shuffle-7", "shuffle-8"]
K = 5


class CachedCall:
    """Replays an identical (settings, prompt) answer from disk. Used only so that D can reuse C's per-candidate
    evaluations (temperature 0.2 + fixed seed reproduces them exactly: docs/16); hits are counted and reported."""

    def __init__(self, inner, path: Path, tag: str):
        self.inner, self.path, self.tag, self.hits, self.misses = inner, path, tag, 0, 0
        self.store = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def __call__(self, system, user, schema=None):
        key = hashlib.sha256((self.tag + "\x00" + system + "\x00" + user).encode()).hexdigest()
        if key in self.store:
            self.hits += 1
            return LLMResult(**self.store[key])
        self.misses += 1
        t0 = time.perf_counter()
        r = self.inner(system, user, schema=schema) if schema is not None else self.inner(system, user)
        print(f"   call {self.hits + self.misses} {self.tag}: {time.perf_counter() - t0:.0f}s {r.output_tokens} tok "
              f"{r.done_reason}", flush=True)
        self.store[key] = {f: getattr(r, f) for f in ("text", "model", "prompt_tokens", "output_tokens", "seconds", "usd",
                                                      "settings", "thinking", "timings", "done_reason")}
        self.path.write_text(json.dumps(self.store), encoding="utf-8")
        return r


def summarize(sel: S.Selection, pool, wall_s, mon, extra=None) -> dict:
    start = {c.id: c.start for c in pool}
    order = {c.id: i for i, c in enumerate(sorted(pool, key=lambda c: (c.start, c.id)))}
    n = len(pool)
    calls = sel.calls
    out = {"ok": sel.ok, "error": sel.error, "picks": [p["id"] for p in sel.picks],
           "picks_start_s": sorted(round(start[p["id"]]) for p in sel.picks),
           "mean_chrono_position": round(sum(order[p["id"]] for p in sel.picks) / max(1, len(sel.picks)) / max(1, n - 1), 3),
           "calls": len(calls), "failed_calls": sum(1 for c in calls if not c["ok"]),
           "truncated_calls": sum(1 for c in calls if c.get("done_reason") == "length"),
           "model_seconds": round(sum(c["seconds"] for c in calls), 1), "wall_s": round(wall_s, 1),
           "output_tokens": sum(c["output_tokens"] for c in calls),
           "settings": {k: v for k, v in sel.settings.items() if k not in ("evaluations",)},
           "evaluations": sel.settings.get("evaluations"), "resources": mon.summary()}
    if extra:
        out.update(extra)
    return out


def step(out_dir: Path, name: str, fn):
    f = out_dir / f"{name}.json"
    if f.exists():
        print(f"[skip] {name} (cached)", flush=True)
        return json.loads(f.read_text(encoding="utf-8"))
    print(f"[run ] {name}", flush=True)
    res = fn()
    f.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(f"[done] {name}: picks {res.get('picks_start_s')} wall {res.get('wall_s')}s", flush=True)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pool", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--skip", default="", help="comma list of step-name prefixes to skip, e.g. 'A,Cb'")
    a = ap.parse_args(argv)
    skip = tuple(x for x in a.skip.split(",") if x)
    a.out.mkdir(parents=True, exist_ok=True)
    pool, meta = S.load_pool(a.pool)
    lo, hi = meta["min_seconds"], meta["max_seconds"]
    cmp_call = make_ollama_call(MODEL, num_ctx=32768, temperature=0.2, seed=1, think="low", max_output=8192, timeout=900)

    def ind_call(seed):
        return make_ollama_call(MODEL, num_ctx=16384, temperature=0.2, seed=seed, think="low", max_output=4000, timeout=420)

    def timed(fn):
        t0 = time.perf_counter()
        with ResourceMonitor(2.0, default_sampler) as mon:
            sel, extra = fn()
        return summarize(sel, pool, time.perf_counter() - t0, mon, extra)

    def indep(name, mode, seed, call_order, review=None, review_orders=("chrono", "reversed")):
        def go():
            cache = CachedCall(ind_call(seed), a.out / f"cache_{mode}_seed{seed}.json", f"{mode}-{seed}")
            sel = I.run_independent(name, mode, cache, pool, "", K, PACK, episode="fixture", retries=2, min_s=lo, max_s=hi,
                                    with_schema=True, call_order=call_order, review=review, review_orders=review_orders,
                                    review_call=cmp_call)
            return sel, {"cache_hits": cache.hits, "cache_misses": cache.misses}
        return lambda: timed(go)

    def single(order):
        def go():
            sel = S._run_in_order("A", "skilled", cmp_call, pool, "", K, PACK, "fixture", 2, 30, lo, hi, True, order)
            return sel, {"order": order}
        return lambda: timed(go)

    todo = [("C1_indep_skilled_seed1_chrono", indep("C", "skilled", 1, "chrono")),
            ("Cb1_indep_basic_seed1_chrono", indep("Cb", "basic", 1, "chrono")),
            ("C2_indep_skilled_seed2_shuffle21", indep("C", "skilled", 2, "shuffle-21"))]
    todo += [(f"A_{o}", single(o)) for o in SET1 + SET2]
    todo += [("D1_indep_then_review_seed1", indep("D", "skilled", 1, "chrono", "skilled", ("chrono", "reversed"))),
             ("D2_indep_then_review_seed2", indep("D", "skilled", 2, "shuffle-21", "skilled", ("shuffle-31", "shuffle-32"))),
             ("Cb2_indep_basic_seed2_shuffle21", indep("Cb", "basic", 2, "shuffle-21"))]
    t0 = time.perf_counter()
    try:
        for name, fn in todo:
            if name.startswith(skip) and skip:
                continue
            step(a.out, name, fn)
    finally:
        unload(MODEL)
    print(f"all steps done in {time.perf_counter() - t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
