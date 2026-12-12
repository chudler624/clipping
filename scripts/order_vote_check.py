"""Does voting over presentation orders stabilise gpt-oss's picks? Runs the shipped code path (selection._run_in_order +
vote_orders) once per order on a saved pool, then forms two different order-trios sharing chrono + reversed and compares
their voted picks (and the 4-order vote).

    python scripts/order_vote_check.py --pool runs/long/k30/candidates.json --out runs/reliability/vote.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clipcore import selection as S  # noqa: E402
from clipcore.llm import unload  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402
from clipcore.run_selection import PACK, make_ollama_call  # noqa: E402

ORDERS = ["chrono", "reversed", "shuffle-11", "shuffle-12"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pool", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="gpt-oss:20b")
    ap.add_argument("--mode", default="skilled")
    ap.add_argument("--k", type=int, default=5)
    a = ap.parse_args(argv)
    pool, meta = S.load_pool(a.pool)
    call = make_ollama_call(a.model, num_ctx=32768, temperature=0.2, seed=1, think="low")
    runs = {}
    t0 = time.perf_counter()
    try:
        with ResourceMonitor(2.0, default_sampler) as mon:
            for o in ORDERS:
                runs[o] = S._run_in_order("X", a.mode, call, pool, "", a.k, PACK, "vote-check", 2, 30,
                                          meta["min_seconds"], meta["max_seconds"], True, o)
                print(o, runs[o].ok, sorted(round(next(c.start for c in pool if c.id == p["id"])) for p in runs[o].picks),
                      flush=True)
    finally:
        unload(a.model)
    wall = time.perf_counter() - t0
    start = {c.id: c.start for c in pool}

    def vote(names):
        v = S.vote_orders([runs[n] for n in names], pool, a.k, min_s=meta["min_seconds"], max_s=meta["max_seconds"])
        return v

    trios = {"A(chrono,reversed,shuffle-11)": vote(ORDERS[:3]), "B(chrono,reversed,shuffle-12)": vote([ORDERS[0], ORDERS[1], ORDERS[3]]),
             "all4": vote(ORDERS)}
    sets = {n: {p["id"] for p in v.picks} for n, v in trios.items()}
    jac = lambda x, y: len(x & y) / len(x | y)  # noqa: E731
    single = {o: {p["id"] for p in runs[o].picks} for o in ORDERS}
    single_pairs = [jac(single[x], single[y]) for x, y in combinations(ORDERS, 2)]
    out = {"wall_s": round(wall, 1), "resources": mon.summary(),
           "single_order_picks_start_s": {o: sorted(round(start[i]) for i in s) for o, s in single.items()},
           "single_order_mean_pairwise_jaccard": round(sum(single_pairs) / len(single_pairs), 3),
           "voted": {n: {"picks_start_s": sorted(round(start[p["id"]]) for p in v.picks),
                         "votes": {str(p["id"]): p["votes"] for p in v.picks}, "order_agreement": v.settings["order_agreement"],
                         "shortfall": v.settings["shortfall"], "ok": v.ok} for n, v in trios.items()},
           "voted_trio_A_vs_B_jaccard": round(jac(sets["A(chrono,reversed,shuffle-11)"], sets["B(chrono,reversed,shuffle-12)"]), 3),
           "voted_trio_vs_all4_jaccard": [round(jac(sets["A(chrono,reversed,shuffle-11)"], sets["all4"]), 3),
                                          round(jac(sets["B(chrono,reversed,shuffle-12)"], sets["all4"]), 3)]}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "resources"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
