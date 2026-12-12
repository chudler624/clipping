"""Small local check: does candidate presentation order, or plain run-to-run variation, change what gpt-oss picks?

Uses the existing selection code on a saved candidate pool (no new framework). Each condition shows the same pool
in a different order with neutral sequential ids and compares picks by the candidate's start time.

    python scripts/order_sensitivity.py --pool runs/long/k30/candidates.json --out runs/reliability/order.json

Conditions: chrono x3 (identical input and settings: repeatability), reversed x1, shuffled (seeds 11, 12).
Position-bias read-out: mean *shown* position of the picks as a fraction of the list (0 = top, 1 = bottom).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from dataclasses import replace
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clipcore import selection as S  # noqa: E402
from clipcore.llm import unload  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402
from clipcore.run_selection import PACK, make_ollama_call  # noqa: E402


def order_for(name: str, pool: list) -> list:
    chrono = sorted(pool, key=lambda c: (c.start, c.id))
    if name.startswith("chrono"):
        return chrono
    if name == "reversed":
        return list(reversed(chrono))
    if name.startswith("shuffle"):
        seed = int(name.split("-")[1])
        out = list(chrono)
        random.Random(seed).shuffle(out)
        return out
    raise ValueError(name)


def run_condition(name: str, pool: list, call, k: int, meta: dict, mode: str) -> dict:
    shown_order = order_for(name, pool)
    shown = [replace(c, id=i + 1) for i, c in enumerate(shown_order)]
    t0 = time.perf_counter()
    sel = S._run_arm_shown("X", mode, call, shown, "", k, PACK, name, 2, 30, meta["min_seconds"], meta["max_seconds"], True)
    wall = time.perf_counter() - t0
    by_id = {c.id: c for c in shown}
    picks = [{"shown_id": p["id"], "start": by_id[p["id"]].start, "frac_pos": (p["id"] - 1) / max(1, len(shown) - 1)}
             for p in sel.picks]
    return {"condition": name, "ok": sel.ok, "error": sel.error, "wall_s": round(wall, 1), "picks": picks,
            "n_picks": len(picks), "shortfall": sel.settings.get("shortfall"),
            "dropped": sel.settings.get("dropped"), "prompt_hash": sel.settings.get("prompt_hash")}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a | b) else 1.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pool", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="gpt-oss:20b")
    ap.add_argument("--mode", default="skilled", choices=["basic", "skilled"])
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--conditions", default="chrono-1,chrono-2,chrono-3,reversed,shuffle-11,shuffle-12")
    a = ap.parse_args(argv)
    pool, meta = S.load_pool(a.pool)
    call = make_ollama_call(a.model, num_ctx=32768, temperature=0.2, seed=1, think="low")
    results = []
    a.out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with ResourceMonitor(2.0, default_sampler) as mon:
            for name in a.conditions.split(","):
                r = run_condition(name, pool, call, a.k, meta, a.mode)
                results.append(r)
                print(name, r["ok"], r["n_picks"], r["wall_s"], sorted(round(p["start"]) for p in r["picks"]), flush=True)
                a.out.write_text(json.dumps({"partial": True, "results": results}, indent=1), encoding="utf-8")
    finally:
        unload(a.model)
    ok = [r for r in results if r["ok"]]
    sets = {r["condition"]: {round(p["start"], 1) for p in r["picks"]} for r in ok}
    pairs = {f"{x}|{y}": round(jaccard(sets[x], sets[y]), 3) for x, y in combinations(sets, 2)}
    rep = [v for k_, v in pairs.items() if all(t.startswith("chrono") for t in k_.split("|"))]
    cross = [v for k_, v in pairs.items() if not all(t.startswith("chrono") for t in k_.split("|"))]
    mean = lambda xs: round(sum(xs) / len(xs), 3) if xs else None  # noqa: E731
    pos = {r["condition"]: mean([p["frac_pos"] for p in r["picks"]]) for r in ok}
    summary = {"pairwise_jaccard": pairs, "repeatability_jaccard_mean": mean(rep), "cross_order_jaccard_mean": mean(cross),
               "mean_shown_position_of_picks": pos, "resources": mon.summary(), "settings": {
                   "model": a.model, "mode": a.mode, "k": a.k, "pool_size": len(pool), "temperature": 0.2, "seed": 1}}
    a.out.write_text(json.dumps({"partial": False, "summary": summary, "results": results}, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
