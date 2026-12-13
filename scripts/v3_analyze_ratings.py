"""Reconcile the owner's exported ratings.json with the preserved blind answer key (engine v3, step 1).

Missing ratings stay missing (never zero); an empty publication decision is 'undecided'. The original ratings file is
read-only here. Writes runs/v3/analysis/ratings_analysis.json and ratings_analysis.md.

    python scripts/v3_analyze_ratings.py --ratings runs/v3/ratings.original.json
"""
from __future__ import annotations

import argparse
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "runs" / "bench-creative-v1"
DIMS = ["Moment selection", "Opening hook", "Headline quality", "Story completeness", "Caption quality",
        "Framing and visual presentation", "Audio quality", "Overall engagement"]
# what each arm's decision chain was (selection / cut planning / headline / production)
CHAIN = {
    "A": dict(selection="gpt-oss:20b (5-order vote -> shortlist 9)", cut="engine plan_cut (rules)",
              headline="gpt-oss:20b editorial pass", production="engine v2.1.1 preset"),
    "B": dict(selection="Claude Sonnet (Claude Code subagent)", cut="Sonnet's own boundaries (not repaired)",
              headline="Sonnet", production="engine v2.1.1 preset"),
    "B2": dict(selection="Claude Sonnet (same picks as B)", cut="engine plan_cut (rules)",
               headline="Sonnet", production="engine v2.1.1 preset"),
    "C": dict(selection="campaign-suggested moments (human curators)", cut="curator timestamps snapped to sentences",
              headline="gpt-oss:20b editorial pass", production="engine v2.1.1 preset"),
}
# owner's free-text notes mapped to defect classes (hand-coded from the exported notes; the notes are quoted in the md)
DEFECTS = {
    "Clip 01": ["wrong_speaker_framing"], "Clip 02": ["ending"], "Clip 03": ["ending", "weak_second_half"],
    "Clip 05": ["headline_incomplete", "not_interesting"], "Clip 07": ["ending"], "Clip 09": ["late_payoff_buildup"],
    "Clip 10": ["ending"], "Clip 11": ["late_payoff_buildup"], "Clip 14": ["ending"], "Clip 15": ["not_interesting"],
    "Clip 16": ["stutter_opening", "headline_unclear"], "Clip 17": ["ending"], "Clip 19": ["ending"],
    "Clip 20": ["camera_switching_opening"], "polish1": ["spelling_agentic"], "polish2": ["camera_switching_opening"],
}


def num(v):
    v = (v or "").strip()
    return int(v) if v.isdigit() else None


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(st.mean(xs), 2) if xs else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ratings", default=str(ROOT / "runs/v3/ratings.original.json"))
    ap.add_argument("--out", default=str(ROOT / "runs/v3/analysis"))
    a = ap.parse_args()
    ratings = json.loads(Path(a.ratings).read_text(encoding="utf-8"))
    key = json.loads((BENCH / "REVIEW/answer_key.json").read_text(encoding="utf-8"))
    perf = json.loads((BENCH / "performance.json").read_text(encoding="utf-8"))
    kmap = {c["neutral_id"]: c for c in key["clips"]}
    rows = []
    for e in ratings:
        c = kmap.get(e["clip"])
        pub = (e.get("Would publish as-is") or "").strip().lower() or "undecided"
        row = dict(clip=e["clip"], arm=c["arm"] if c else "polish", candidate=c["candidate_id"] if c else None,
                   source_start=c["source_start"] if c else None,
                   duration=round(c["source_end"] - c["source_start"], 1) if c else None,
                   sha256=c["sha256"] if c else None, headline=c["headline"] if c else None,
                   publish=pub, notes=e.get("notes", ""), defects=DEFECTS.get(e["clip"], []))
        for d in DIMS:
            row[d] = num(e.get(d))
        rows.append(row)
    clips = [r for r in rows if r["arm"] != "polish"]

    # --- duplicates and shared source cuts ---
    by_sha = defaultdict(list)
    for r in clips:
        by_sha[r["sha256"]].append(r["clip"])
    byte_dups = [v for v in by_sha.values() if len(v) > 1]
    by_start = defaultdict(list)
    for r in clips:
        by_start[round(r["source_start"])].append(r["clip"])
    # cuts that share a source start (+-2 s) but are not byte identical
    shared = []
    starts = sorted(by_start)
    seen = set()
    for s in starts:
        grp = sorted({c for t in starts if abs(t - s) <= 2 for c in by_start[t]})
        if len(grp) > 1 and tuple(grp) not in seen:
            seen.add(tuple(grp))
            shared.append(grp)
    dup_set = {c for g in byte_dups for c in g}

    # --- per-arm averages (raw, and duplicate-collapsed) ---
    def arm_table(collapse: bool):
        out = {}
        for arm in ["A", "B", "B2", "C"]:
            rs = [r for r in clips if r["arm"] == arm]
            if collapse:   # a byte-identical file counts once per arm; ratings of copies are averaged
                units = []
                groups = defaultdict(list)
                for r in rs:
                    groups[r["sha256"]].append(r)
                for g in groups.values():
                    u = {d: mean([x[d] for x in g]) for d in DIMS}
                    u["publish"] = [x["publish"] for x in g]
                    units.append(u)
            else:
                units = rs
            cat = {d: mean([u[d] for u in units]) for d in DIMS}
            overall_per = [mean([u[d] for d in DIMS]) for u in units]
            pubs = [p for u in units for p in (u["publish"] if isinstance(u["publish"], list) else [u["publish"]])]
            out[arm] = dict(n=len(units), category_means=cat, mean_of_all_categories=mean(overall_per),
                            overall_engagement=cat["Overall engagement"],
                            yes=pubs.count("yes"), no=pubs.count("no"), undecided=pubs.count("undecided"))
        return out

    raw, collapsed = arm_table(False), arm_table(True)
    # unique files across ALL arms (byte-identical copies counted once, ratings averaged); decision-maker groups:
    # gpt-oss (A, C headlines are gpt-oss too but C's moments are human-curated) / Sonnet (B+B2) / curated (C)
    uniq = defaultdict(list)
    for r in clips:
        uniq[r["sha256"]].append(r)
    groups = {"A gpt-oss": [], "Sonnet (B+B2)": [], "C curated": []}
    for g in uniq.values():
        arms = {x["arm"] for x in g}
        key = "A gpt-oss" if arms == {"A"} else "C curated" if arms == {"C"} else "Sonnet (B+B2)"
        u = {d: mean([x[d] for x in g]) for d in DIMS}
        u["pubs"] = [x["publish"] for x in g]
        groups[key].append(u)
    unique_table = {k: dict(n_unique_files=len(v), category_means={d: mean([u[d] for u in v]) for d in DIMS},
                            mean_of_8=mean([mean([u[d] for d in DIMS]) for u in v]),
                            yes_votes=sum(u["pubs"].count("yes") for u in v), no_votes=sum(u["pubs"].count("no") for u in v),
                            contradictory_files=sum(1 for u in v if len(set(u["pubs"])) > 1)) for k, v in groups.items()}

    # --- cost / time per arm and per approved clip ---
    cost = {}
    for arm in ["A", "B", "B2", "C"]:
        p = perf["arms"][arm]
        render = p.get("render_s") or 0
        infer = p.get("model_inference_s") if isinstance(p.get("model_inference_s"), (int, float)) else 0
        fin = p.get("finish_and_visual_qa_s_approx") or 0
        approved = raw[arm]["yes"]
        total = round(infer + render + fin, 1)
        cost[arm] = dict(inference_s=infer, render_s=render, finish_qa_s=fin, total_s=total, usd=p.get("cost_usd", 0.0),
                         approved_as_is=approved, seconds_per_approved=round(total / approved, 1) if approved else None,
                         usd_per_approved=0.0 if approved else None)

    # --- notable clips ---
    scored = [(mean([r[d] for d in DIMS]), r["clip"]) for r in clips]
    scored = sorted([s for s in scored if s[0] is not None])
    high_but_rejected = [r["clip"] for r in clips if (mean([r[d] for d in DIMS]) or 0) >= 5.75 and r["publish"] == "no"]
    # duplicate pairs = rater self-consistency probe
    consistency = []
    for g in byte_dups:
        a1, a2 = [next(r for r in clips if r["clip"] == c) for c in g]
        consistency.append(dict(files=g, same_bytes=True,
                                deltas={d: (a1[d] - a2[d]) if a1[d] is not None and a2[d] is not None else None for d in DIMS},
                                publish=[a1["publish"], a2["publish"]], notes=[a1["notes"], a2["notes"]]))
    # defect frequencies
    defects = defaultdict(list)
    for r in rows:
        for d in r["defects"]:
            defects[d].append(r["clip"])
    # how often did ending-defect clips score well on the other numbers
    ending_clips = [r for r in clips if "ending" in r["defects"]]
    missing = {r["clip"]: [d for d in DIMS if r[d] is None] for r in rows if any(r[d] is None for d in DIMS) and r["arm"] != "polish"}

    res = dict(source="runs/v3/ratings.original.json (read-only)", n_entries=len(rows), n_clips=len(clips),
               missing_ratings=missing, per_arm_raw=raw, per_arm_duplicate_collapsed=collapsed, unique_file_groups=unique_table, cost_time=cost,
               byte_identical_groups=byte_dups, shared_source_cut_groups=shared, rater_consistency_on_identical_files=consistency,
               lowest_rated=scored[:3], highest_rated=scored[-4:], high_numbers_but_rejected=high_but_rejected,
               defect_classes={k: v for k, v in sorted(defects.items())}, chain=CHAIN,
               ending_defect_clips=[dict(clip=r["clip"], arm=r["arm"], mean=mean([r[d] for d in DIMS]),
                                         story=r["Story completeness"], publish=r["publish"]) for r in ending_clips],
               approved=[r["clip"] for r in clips if r["publish"] == "yes"],
               rows=rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "ratings_analysis.json").write_text(json.dumps(res, indent=1), encoding="utf-8")

    L = ["# Ratings analysis (generated by scripts/v3_analyze_ratings.py)", "",
         f"Entries: {len(rows)} ({len(clips)} blind clips + 2 polish demos). Missing ratings stay missing; blank publication = undecided.", ""]
    L += ["## Per clip", "", "| Clip | Arm | Cand | Start s | Dur s | " + " | ".join(d.split()[0] for d in DIMS) + " | Publish | Defect classes |",
          "|" + "---|" * (7 + len(DIMS))]
    for r in rows:
        L.append(f"| {r['clip']} | {r['arm']} | {r['candidate'] or ''} | {round(r['source_start']) if r['source_start'] else ''} | {r['duration'] or ''} | "
                 + " | ".join("–" if r[d] is None else str(r[d]) for d in DIMS) + f" | {r['publish']} | {', '.join(r['defects'])} |")
    for title, tab in (("Per arm (raw, every blind clip counted)", raw), ("Per arm (duplicate-collapsed: identical files counted once)", collapsed)):
        L += ["", f"## {title}", "", "| Arm | n | " + " | ".join(d.split()[0] for d in DIMS) + " | mean of 8 | yes / no / undecided |", "|" + "---|" * (4 + len(DIMS))]
        for arm, t in tab.items():
            L.append(f"| {arm} | {t['n']} | " + " | ".join(str(t['category_means'][d]) for d in DIMS) + f" | {t['mean_of_all_categories']} | {t['yes']} / {t['no']} / {t['undecided']} |")
    L += ["", "## Unique files by decision-maker (byte-identical copies counted once)", "", "| Group | unique files | " + " | ".join(d.split()[0] for d in DIMS) + " | mean of 8 | yes votes | no votes | contradictory files |", "|" + "---|" * (5 + len(DIMS))]
    for k, t in unique_table.items():
        L.append(f"| {k} | {t['n_unique_files']} | " + " | ".join(str(t['category_means'][d]) for d in DIMS) + f" | {t['mean_of_8']} | {t['yes_votes']} | {t['no_votes']} | {t['contradictory_files']} |")
    L += ["", "## Time and cost per arm (incremental USD is 0 for every arm)", "", "| Arm | inference s | render s | finish+QA s | total s | approved as-is | s per approved |", "|---|---|---|---|---|---|---|"]
    for arm, c in cost.items():
        L.append(f"| {arm} | {c['inference_s']} | {c['render_s']} | {c['finish_qa_s']} | {c['total_s']} | {c['approved_as_is']} | {c['seconds_per_approved'] or 'n/a'} |")
    L += ["", f"Byte-identical files: {byte_dups}", f"Shared source cuts (same start, different file): {shared}",
          "", "### Rater consistency on byte-identical files", ""]
    for c in consistency:
        L.append(f"- {c['files']}: per-category deltas {c['deltas']}; publish {c['publish']}; notes {c['notes']}")
    L += ["", f"High numbers but rejected (mean of 8 >= 5.75, publish=no): {high_but_rejected}", f"Defect classes: {res['defect_classes']}"]
    (out / "ratings_analysis.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
