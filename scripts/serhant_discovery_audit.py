"""Candidate-discovery audit (read-only): where did the pool, the votes, the planners and the reviewer look, and what did they miss?"""
from __future__ import annotations
import json, re, sys, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_run as SR
import serhant_diag_manifest as M

SR.bind()
spec, aliases, words, sents, legacy, rules3 = SR.setup()
BODY0 = sents[14]["start"]
END = sents[-1]["end"]
BIN = 600.0
bins = [(BODY0 + i * BIN, min(END, BODY0 + (i + 1) * BIN)) for i in range(int((END - BODY0) // BIN) + 1)]
bins = [b for b in bins if b[1] - b[0] > 30]
d = json.load(open(ROOT / "runs/v33/serhant/plan_merged.json", encoding="utf-8"))
first = json.load(open(ROOT / "runs/v33/serhant/serhant/prepared/candidates.json"))["candidates"]
full60 = json.load(open(ROOT / "runs/v33/serhant/ext/serhant/prepared/candidates_full60.json"))["candidates"]
votes = {int(k): v for k, v in json.load(open(ROOT / "runs/v33/serhant/serhant/arm_D/selection_D.json"))["settings"]["votes"].items()}
ext_votes = {}
try:
    ext_votes = {int(k): v for k, v in json.load(open(ROOT / "runs/v33/serhant/ext/serhant/arm_D/selection_D.json"))["settings"]["votes"].items()}
except Exception:
    pass


def union(iv):
    iv = sorted(iv)
    out = []
    for a, b in iv:
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def cov(iv, lo, hi):
    return sum(max(0.0, min(b, hi) - max(a, lo)) for a, b in union(iv))


def ov(a, b):
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


body_len = END - BODY0
res = {"body": [round(BODY0, 1), round(END, 1)], "body_s": round(body_len, 1)}
pool30 = [(c["start"], c["end"]) for c in first]
pool60 = [(c["start"], c["end"]) for c in full60]
new10 = [c for c in full60 if not any(c["start"] < f["end"] and f["start"] < c["end"] for f in first)]
res["pool30_union_s"] = round(sum(b - a for a, b in union(pool30)), 1)
res["pool30_coverage_of_body_pct"] = round(100 * cov(pool30, BODY0, END) / body_len, 1)
res["pool60_coverage_of_body_pct"] = round(100 * cov(pool60, BODY0, END) / body_len, 1)
res["pool60_count"] = len(full60)
res["pool60_overlapping_first30"] = len(full60) - len(new10)
res["pool60_new_non_overlapping"] = len(new10)
res["window_len_s_first30"] = [round(min(b - a for a, b in pool30), 1), round(sum(b - a for a, b in pool30) / 30, 1), round(max(b - a for a, b in pool30), 1)]
# the 60-pool: how many distinct regions (clusters after merging overlapping windows)
res["pool60_distinct_regions"] = len(union(pool60))
res["pool30_distinct_regions"] = len(union(pool30))
# pairwise overlap inside the first 30
res["pool30_overlapping_pairs"] = sum(1 for i in range(30) for j in range(i + 1, 30) if ov(pool30[i], pool30[j]) > 0)
res["pool60_overlapping_pairs"] = sum(1 for i in range(len(pool60)) for j in range(i + 1, len(pool60)) if ov(pool60[i], pool60[j]) > 0)

evaluated = [(r["window"][0], r["window"][1]) for r in d["records"]]
cuts = []
for r in d["records"]:
    for c in (r["v3"].get("plan"), (r["story"].get("cut") or {}).get("plan")):
        if c:
            cuts.append((c["start"], c["end"]))
fin = [(r["final"]["render_decision"]["plan"]["start"], r["final"]["render_decision"]["plan"]["end"]) for r in d["records"] if r["final"]["status"] == "ok"]
# time bins table
FIN = re.compile(r"\$|\bmillion\b|\bbillion\b|\bpercent\b|%|\brevenue\b|\bvaluation\b|\braised?\b|\binvestors?\b|\bseed\b|\bcommissions?\b|\bprofit|\bfunding\b|\bmoney\b|\d{2,}")
def fin_share(text):
    return bool(FIN.search(text))
sb = sorted(range(14, len(sents)), key=lambda k: k)
tab = []
for lo, hi in bins:
    ks = [k for k in sb if lo <= sents[k]["start"] < hi]
    ev = [r for r in d["records"] if lo <= r["window"][0] < hi]
    v3ok = [r for r in ev if r["v3"].get("status") == "ok"]
    sfok = [r for r in ev if (r["story"].get("cut") or {}).get("status") == "ok"]
    tab.append({"range": f"{int(lo)//60}:{int(lo)%60:02d}-{int(hi)//60}:{int(hi)%60:02d}", "sentences": len(ks),
                "fin_sentence_pct": round(100 * sum(fin_share(sents[k]["text"]) for k in ks) / max(1, len(ks)), 1),
                "pool30_candidates": sum(1 for c in first if lo <= c["start"] < hi), "pool30_cov_pct": round(100 * cov(pool30, lo, hi) / (hi - lo), 1),
                "pool60_extra_candidates": sum(1 for c in new10 if lo <= c["start"] < hi),
                "votes_total": sum(votes.get(c["id"], 0) for c in first if lo <= c["start"] < hi) + sum(ext_votes.get(c["id"], 0) for c in new10 if lo <= c["start"] < hi),
                "evaluated": len(ev), "v3_rule_pass": len(v3ok), "story_cut_ok": len(sfok), "final_accepted": sum(1 for r in ev if r["final"]["status"] == "ok"),
                "evaluated_cov_pct": round(100 * cov(evaluated, lo, hi) / (hi - lo), 1)})
res["by_time"] = tab
# financial/numeric emphasis
body_fin = sum(fin_share(sents[k]["text"]) for k in range(14, len(sents))) / (len(sents) - 14)
def win_fin(a, b):
    ks = [k for k in range(14, len(sents)) if a <= sents[k]["start"] < b]
    return sum(fin_share(sents[k]["text"]) for k in ks) / max(1, len(ks))
res["financial_term_share"] = {"body_sentences": round(100 * body_fin, 1),
    "pool30_windows": round(100 * sum(win_fin(a, b) for a, b in pool30) / 30, 1),
    "pool_new10_windows": round(100 * sum(win_fin(c["start"], c["end"]) for c in new10) / max(1, len(new10)), 1),
    "voted_windows(votes>=2)": round(100 * sum(win_fin(c["start"], c["end"]) for c in first if votes.get(c["id"], 0) >= 2) / max(1, sum(1 for c in first if votes.get(c["id"], 0) >= 2)), 1)}
# features: what the pool generator rewards
fired = collections.Counter(f for c in first for f in c["fired"])
res["pool30_fired_signals"] = dict(fired.most_common())
res["pool30_candidates_with_numbers_signal"] = sum(1 for c in first if "numbers" in c["fired"])
res["pool30_candidates_with_loud_signal"] = sum(1 for c in first if any(f.startswith("LOUD") for f in c["fired"]))
# time skew of attention
third = [BODY0 + body_len * i / 3 for i in range(4)]
def third_of(t):
    return min(2, int((t - BODY0) // (body_len / 3)))
res["thirds"] = {"labels": ["first third", "middle third", "last third"],
    "pool30": [sum(1 for c in first if third_of(c["start"]) == i) for i in range(3)],
    "votes": [sum(votes.get(c["id"], 0) for c in first if third_of(c["start"]) == i) for i in range(3)],
    "evaluated_all40": [sum(1 for r in d["records"] if third_of(r["window"][0]) == i) for i in range(3)],
    "v3_rule_pass": [sum(1 for r in d["records"] if r["v3"].get("status") == "ok" and third_of(r["window"][0]) == i) for i in range(3)],
    "pool_cov_pct": [round(100 * cov(pool30, third[i], third[i + 1]) / (third[i + 1] - third[i]), 1) for i in range(3)],
    "evaluated_cov_pct": [round(100 * cov(evaluated, third[i], third[i + 1]) / (third[i + 1] - third[i]), 1) for i in range(3)]}
res["evaluated_union_cov_pct"] = round(100 * cov(evaluated, BODY0, END) / body_len, 1)
res["accepted_cut_cov_pct"] = round(100 * cov(fin, BODY0, END) / body_len, 1)
res["near_miss_cut_cov_pct"] = round(100 * cov(cuts, BODY0, END) / body_len, 1)
# the sentence-level 'stories' the pool missed: Sonnet moments vs pool
cmpv = {}
p = ROOT / "runs/v34/cmp/validated.json"
if p.exists():
    v = json.load(open(p, encoding="utf-8"))
    for arm in "ABC":
        for m in v.get(arm, {}).get("moments", []):
            if "start" not in m:
                continue
            c30 = cov(pool30, m["start"], m["end"]) / (m["end"] - m["start"])
            c60 = cov(pool60, m["start"], m["end"]) / (m["end"] - m["start"])
            ce = cov(evaluated, m["start"], m["end"]) / (m["end"] - m["start"])
            cc = cov(cuts, m["start"], m["end"]) / (m["end"] - m["start"])
            cmpv[f"{arm}{m['n']}"] = {"start": m["start"], "end": m["end"], "headline": m["headline"], "in_pool30_pct": round(100 * c30), "in_pool60_pct": round(100 * c60),
                                      "in_evaluated_windows_pct": round(100 * ce), "in_frozen_cut_pct": round(100 * cc), "fin_share": round(100 * win_fin(m["start"], m["end"]), 1)}
res["comparison_arm_moments_vs_pool"] = cmpv
# reviewed sentences: sentences never inside any evaluated window
unseen = [k for k in range(14, len(sents)) if not any(a <= sents[k]["start"] < b for a, b in evaluated)]
res["sentences_never_in_an_evaluated_window_pct"] = round(100 * len(unseen) / (len(sents) - 14), 1)
# gaps: largest stretches with no evaluated window
gaps = []
u = union(evaluated)
prev = BODY0
for a, b in u + [[END, END]]:
    if a - prev > 120:
        gaps.append([round(prev), round(a), round(a - prev)])
    prev = max(prev, b)
res["largest_unexamined_gaps_s"] = sorted(gaps, key=lambda g: -g[2])[:8]
# duplicate/overlap handling in the frozen run: choose_distinct and the 1038/1048 offsets
res["near_miss_cuts"] = len(cuts)
Path(ROOT / "runs/v34/audit/discovery.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in res.items() if k not in ("by_time", "comparison_arm_moments_vs_pool", "pool30_fired_signals")}, indent=1))
print(json.dumps(res["by_time"], indent=0)[:3500])
print(json.dumps(res["comparison_arm_moments_vs_pool"], indent=0)[:3000])
