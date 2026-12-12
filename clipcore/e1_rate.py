"""From a benchmark run to a blind rating session, and from returned ratings to a scored report.

    python -m clipcore.e1_rate build --root runs/e1 --episodes ep1,ep2,ep3 --arms A,C,D,E --out runs/rating/s1
    python -m clipcore.e1_rate score --key runs/rating/s1/key.json --ratings r_owner.json r_friend.json \
        --comparisons D:A,E:A,D:C,E:D --out reports/e1_scores.md
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import e1_batch as B
from . import rating as R

MERGE_TOL_S = 1.5   # the same moment found by different arms (or located from an external clip) merges


def collect_clips(root: Path, episodes: list[str], arms: list[str], report_missing: bool = False):
    """One SessionClip per distinct moment per episode; a moment chosen by several arms is credited to each."""
    clips: list[R.SessionClip] = []
    missing: list[tuple] = []
    for ep in episodes:
        merged: list[dict] = []
        for arm in arms:
            d = B.arm_dir(root, ep, arm)
            mf = d / f"moments_{arm}.json"
            if not mf.exists():
                continue
            rendered = json.loads((d / "ep" / "clips.json").read_text(encoding="utf-8"))["clips"] \
                if (d / "ep" / "clips.json").exists() else []
            for m in json.loads(mf.read_text(encoding="utf-8")):
                near = [c for c in rendered if abs(c["start"] - m["start"]) <= MERGE_TOL_S]
                if not near:
                    missing.append((ep, arm, m["start"]))
                    continue
                c = min(near, key=lambda c: abs(c["start"] - m["start"]))
                hit = next((x for x in merged if abs(x["start"] - m["start"]) <= MERGE_TOL_S
                            and abs(x["end"] - m["end"]) <= MERGE_TOL_S), None)
                if hit:
                    hit["arms"].append(arm)
                else:
                    merged.append({"start": m["start"], "end": m["end"], "arms": [arm],
                                   "path": d / "ep" / c["file"]})
        for x in merged:
            clips.append(R.SessionClip(f"{ep}@{x['start']:.0f}", ep, x["arms"], x["path"], start=x["start"]))
    return (clips, missing) if report_missing else clips


def score_report(key: dict, ratings: list[dict], comparisons: list[tuple], n_boot: int = 2000, seed: int = 0) -> str:
    scores = R.clip_scores(ratings, key)
    by_ep = R.episode_arm_scores(scores, key)
    arms = sorted({a for v in key["clips"].values() for a in v["arms"]})
    L = ["# Blind rating results", "",
         f"- Raters: {len(ratings)} ({', '.join(r['rater'] for r in ratings)})",
         f"- Episodes: {len(by_ep)}; rated clips: {len(scores)}",
         f"- Rater consistency on repeated clips (within 1 point): {_fmt(R.rater_consistency(ratings, key))}"]
    inc = R.incomplete_raters(ratings, key)
    if inc:
        L.append("- **Incomplete raters** (missing ratings; comparisons may be biased): " +
                 "; ".join(f"{r}: {len(m)} clips" for r, m in inc.items()))
    L += ["", "Clips per arm: " + ", ".join(f"{a} {sum(len(v.get(a, [])) for v in by_ep.values())}" for a in arms), "",
          "## Pre-registered comparisons (unit = clip mean over raters; CI = episode-clustered bootstrap)", ""]
    for x, y in comparisons:
        r = R.compare(by_ep, x, y, n_boot=n_boot, seed=seed)
        ci = "n/a" if r.ci_low is None else f"[{r.ci_low:.2f}, {r.ci_high:.2f}]"
        L.append(f"- **{x} vs {y}**: win share {_fmt(r.win_share)} (wins {r.wins}, losses {r.losses}, ties {r.ties}), "
                 f"95% CI {ci}, {r.n_episodes} episodes, {r.decided} decided pairs -> **{r.status}**")
    L += ["", f"`pilot` = fewer than {R.FORMAL_MIN_EPISODES} episodes or {R.FORMAL_MIN_DECIDED} decided pairs: directional "
          "only, never a formal pass. `pass` needs the CI lower bound above 0.50.", ""]
    return "\n".join(L)


def _fmt(x) -> str:
    return "n/a" if x is None else f"{x:.2f}"


def main(argv: "list[str] | None" = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--root", type=Path, required=True)
    b.add_argument("--episodes", required=True)
    b.add_argument("--arms", default="A,C,D,E")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--seed", type=int, default=1)
    s = sub.add_parser("score")
    s.add_argument("--key", type=Path, required=True)
    s.add_argument("--ratings", type=Path, nargs="+", required=True)
    s.add_argument("--comparisons", default="D:A,E:A,D:C,E:D")
    s.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        clips, missing = collect_clips(a.root, a.episodes.split(","), a.arms.split(","), report_missing=True)
        for ep, arm, st in missing:
            print(f"WARNING: no rendered clip for {ep}/{arm} moment at {st:.0f}s (not rated)")
        print(R.build_session(clips, a.out, a.seed))
    else:
        key = json.loads(a.key.read_text(encoding="utf-8"))
        ratings = [json.loads(p.read_text(encoding="utf-8")) for p in a.ratings]
        md = score_report(key, ratings, [tuple(c.split(":")) for c in a.comparisons.split(",")])
        if a.out:
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(md, encoding="utf-8")
        print(md)


if __name__ == "__main__":
    main()
