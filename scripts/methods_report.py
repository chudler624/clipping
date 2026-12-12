"""Summarise runs/reliability/methods/*.json (written by selection_methods_compare.py). Stability only, not quality."""
from __future__ import annotations

import json
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clipcore import selection as S  # noqa: E402

SET1 = ["chrono", "reversed", "shuffle-1", "shuffle-2", "shuffle-3"]
SET2 = ["shuffle-4", "shuffle-5", "shuffle-6", "shuffle-7", "shuffle-8"]


def jac(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 1.0


def rank(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for t in range(i, j + 1):
            r[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y):
    rx, ry = rank(x), rank(y)
    n = len(x)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def res(r):
    x = r["resources"]
    return {"peak_temp_c": x.get("peak_temp_c"), "peak_vram_mib": x.get("peak_vram_mib"), "peak_ram_gb": x.get("peak_ram_gb"),
            "hw_thermal": x.get("hw_thermal_slowdown_seen"), "s_at_limit": x.get("seconds_at_or_above_temp_limit")}


def main(d: Path) -> dict:
    L = lambda n: json.loads((d / f"{n}.json").read_text(encoding="utf-8")) if (d / f"{n}.json").exists() else None  # noqa: E731
    out: dict = {}
    A = {o: L(f"A_{o}") for o in SET1 + SET2}
    A = {o: r for o, r in A.items() if r}
    if A:
        sets = {o: r["picks"] for o, r in A.items()}
        pairs = [jac(sets[a], sets[b]) for a, b in combinations(sets, 2)]
        out["A_single_order"] = {"runs": len(A), "mean_pairwise_top_k_jaccard": round(mean(pairs), 3),
                                 "min": round(min(pairs), 3), "max": round(max(pairs), 3),
                                 "mean_chrono_position": {o: r["mean_chrono_position"] for o, r in A.items()},
                                 "distinct_candidates_picked": len({i for s in sets.values() for i in s}),
                                 "model_seconds_mean": round(mean(r["model_seconds"] for r in A.values()), 1),
                                 "failed_calls": sum(r["failed_calls"] for r in A.values()),
                                 "quote_missing": sum(len(r["settings"].get("quote_check", {}).get("missing", [])) for r in A.values()),
                                 "resources_max": {"peak_temp_c": max(r["resources"]["peak_temp_c"] for r in A.values()),
                                                   "peak_ram_gb": max(r["resources"]["peak_ram_gb"] for r in A.values())}}
        if all(o in A for o in SET1 + SET2):
            pool, meta = S.load_pool(Path("runs/long/k30/candidates.json"))

            def vote(names):
                runs = [S.Selection("A", "x", [{"id": i, "rank": n + 1} for n, i in enumerate(A[o]["picks"])], [],
                                    {"order": o}, [], True, None) for o in names]
                return S.vote_orders(runs, pool, 5, min_s=meta["min_seconds"], max_s=meta["max_seconds"])
            v1, v2, v10 = vote(SET1), vote(SET2), vote(SET1 + SET2)
            ids = lambda v: [p["id"] for p in v.picks]  # noqa: E731
            out["B_five_order_vote"] = {"set1_vs_set2_jaccard": round(jac(ids(v1), ids(v2)), 3),
                                        "set1_vs_10order": round(jac(ids(v1), ids(v10)), 3),
                                        "set2_vs_10order": round(jac(ids(v2), ids(v10)), 3),
                                        "order_agreement_set1": v1.settings["order_agreement"],
                                        "order_agreement_set2": v2.settings["order_agreement"],
                                        "picks_set1": ids(v1), "picks_set2": ids(v2), "picks_10": ids(v10),
                                        "votes_10": {str(i): v10.settings["votes"].get(str(i)) for i in ids(v10)}}
            out["_vote_ids"] = {"B1": ids(v1), "B2": ids(v2), "B10": ids(v10)}
    for fam, (n1, n2) in {"C_independent_skilled": ("C1_indep_skilled_seed1_chrono", "C2_indep_skilled_seed2_shuffle21"),
                          "Cb_independent_basic": ("Cb1_indep_basic_seed1_chrono", "Cb2_indep_basic_seed2_shuffle21")}.items():
        r1, r2 = L(n1), L(n2)
        if not (r1 and r2):
            continue
        e1, e2 = r1["evaluations"], r2["evaluations"]
        common = sorted(set(e1) & set(e2), key=int)
        q = lambda e: [e[i]["quality"] if "quality" in e[i] else e[i]["overall_1_10"] for i in common]  # noqa: E731
        ov = lambda e: [e[i]["overall_1_10"] for i in common]  # noqa: E731
        pool_, _ = S.load_pool(Path("runs/long/k30/candidates.json"))
        st = {str(c.id): c.start for c in pool_}

        def order(e):
            return sorted(e, key=lambda i: (not e[i]["gate_pass"], -e[i].get("quality", e[i]["overall_1_10"]), -e[i]["overall_1_10"], st[i]))
        o1, o2 = order(e1), order(e2)
        qs = sorted((e1[i].get("quality", e1[i]["overall_1_10"]) for i in e1), reverse=True)
        extra = {"top10_jaccard_before_overlap_filter": round(jac(o1[:10], o2[:10]), 3),
                 "top5_jaccard_before_overlap_filter": round(jac(o1[:5], o2[:5]), 3),
                 "run1_candidates_within_0.25_of_5th_quality": sum(1 for q_ in qs if q_ >= qs[4] - 0.25),
                 "distinct_quality_values_run1": len(set(qs))}
        out[fam] = {**extra, "top_k_jaccard_between_runs": round(jac(r1["picks"], r2["picks"]), 3),
                    "spearman_quality_30": round(spearman(q(e1), q(e2)), 3), "spearman_overall_1_10": round(spearman(ov(e1), ov(e2)), 3),
                    "gate_pass_agreement": round(mean(e1[i]["gate_pass"] == e2[i]["gate_pass"] for i in common), 3),
                    "gate_pass_counts": [sum(e1[i]["gate_pass"] for i in common), sum(e2[i]["gate_pass"] for i in common)],
                    "mean_abs_overall_diff": round(mean(abs(a - b) for a, b in zip(ov(e1), ov(e2))), 2),
                    "coverage": [r1["settings"]["coverage"], r2["settings"]["coverage"]],
                    "failed_calls": [r1["failed_calls"], r2["failed_calls"]], "truncated": [r1["truncated_calls"], r2["truncated_calls"]],
                    "wall_s": [r1["wall_s"], r2["wall_s"]], "model_seconds": [r1["model_seconds"], r2["model_seconds"]],
                    "quote_check": [r1["settings"].get("quote_check", {}).get("found"), r1["settings"].get("quote_check", {}).get("total"),
                                    r2["settings"].get("quote_check", {}).get("found"), r2["settings"].get("quote_check", {}).get("total")],
                    "picks_start_s": [r1["picks_start_s"], r2["picks_start_s"]], "mean_chrono_position": [r1["mean_chrono_position"], r2["mean_chrono_position"]],
                    "resources": [res(r1), res(r2)], "dropped_overlap": [r1["settings"]["dropped"]["overlap"], r2["settings"]["dropped"]["overlap"]],
                    "deterministic_flags": [len(r1["settings"]["deterministic_flags"]), len(r2["settings"]["deterministic_flags"])]}
        out.setdefault("_vote_ids", {})["C1" if fam.startswith("C_") else "Cb1"] = r1["picks"]
        out["_vote_ids"]["C2" if fam.startswith("C_") else "Cb2"] = r2["picks"]
    d1, d2 = L("D1_indep_then_review_seed1"), L("D2_indep_then_review_seed2")
    if d1 and d2:
        out["D_independent_then_review"] = {"top_k_jaccard_between_runs": round(jac(d1["picks"], d2["picks"]), 3),
                                            "picks_start_s": [d1["picks_start_s"], d2["picks_start_s"]],
                                            "wall_s": [d1["wall_s"], d2["wall_s"]], "failed_calls": [d1["failed_calls"], d2["failed_calls"]],
                                            "cache_hits": [d1.get("cache_hits"), d2.get("cache_hits")],
                                            "review": [d1["settings"].get("review"), d2["settings"].get("review")],
                                            "quote_check": [d1["settings"].get("quote_check"), d2["settings"].get("quote_check")],
                                            "deterministic_flags": [len(d1["settings"]["deterministic_flags"]), len(d2["settings"]["deterministic_flags"])],
                                            "ok": [d1["ok"], d2["ok"]], "review_calls_seconds": [d1["model_seconds"], d2["model_seconds"]]}
        out.setdefault("_vote_ids", {})["D1"], out["_vote_ids"]["D2"] = d1["picks"], d2["picks"]
    v = out.get("_vote_ids", {})
    names = sorted(v)
    if len(names) > 1:
        out["cross_method_top_k_jaccard"] = {f"{a} vs {b}": round(jac(v[a], v[b]), 2) for a, b in combinations(names, 2)}
    return out


if __name__ == "__main__":
    d = Path(sys.argv[1] if len(sys.argv) > 1 else "runs/reliability/methods")
    r = main(d)
    (d / "report.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    print(json.dumps(r, indent=1))
