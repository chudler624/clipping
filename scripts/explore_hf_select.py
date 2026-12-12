"""Exploratory Higgsfield x 20VC run: prepare + candidate pool + the frozen skilled local arm (gpt-oss:20b, 5-order voting).

The 23 campaign-suggested moments are NOT read here. Only the general campaign requirements below are given to the
model (allowed by the owner). Output goes to runs/explore-hf/ (never the formal benchmark dir).

    python scripts/explore_hf_select.py --root runs/explore-hf
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clipcore import e1_batch as B  # noqa: E402
from clipcore import e1_run as E  # noqa: E402
from clipcore import selection as S  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402
from clipcore.run_selection import run_ollama_arm  # noqa: E402

SOURCE = Path(r"C:\dev\clipping-biz\campaigns\higgsfield-20vc\source\higgsfield-mashrabov-4k.mp4")
EP = "hf20vc"
BRIEF = """CAMPAIGN (general requirements only): short vertical clips from the 20VC podcast interview with Alex Mashrabov (founder of Higgsfield AI), host Harry Stebbings.
Each clip is 30-60 seconds and must tell ONE complete idea with enough setup for a cold viewer and end on the answer.
Open with the speaker's best line, a big number, or the host's short question; no introductions.
Never change what the speaker says and never make it look as if he endorses a product. Keep his corrections, qualifications and contrasts.
Keep the host's genuine reactions only when they help the story. No NSFW, violent or off-topic material.
Broad content categories the campaign wants: big money numbers with the story behind them; bold takes on AI with the reasoning; founder life and the personal cost of building a company."""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--skip-prepare", action="store_true")
    a = ap.parse_args(argv)
    root = a.root.resolve()
    cfg = E.E1Config(root=root, sources={EP: str(SOURCE)}, arms=["D"], k=5, mock_premium=True,
                     benchmark_yaml=Path(__file__).resolve().parents[1] / "config" / "clipsmith" / "explore-hf-selection.yaml")
    runner = E.make_runner(cfg)
    t0 = time.perf_counter()
    times = {}
    for kind in ([] if a.skip_prepare else ["prepare", "candidates"]):
        t = time.perf_counter()
        with ResourceMonitor(2.0, default_sampler) as mon:
            runner(B.Job(kind, EP, "", gpu=True))
        times[kind] = round(time.perf_counter() - t, 1)
        (root / EP).mkdir(parents=True, exist_ok=True)
        (root / EP / f"resources_{kind}.json").write_text(json.dumps(mon.summary(), indent=1))
        print(kind, times[kind], "s", flush=True)
    t = time.perf_counter()
    out = root / EP / "arm_D"
    sel = run_ollama_arm("D", "skilled", cfg.local_model, cfg.prepared(EP), k=5, out_dir=out, pack=cfg.pack, episode=EP,
                         num_ctx=cfg.num_ctx, orders=cfg.orders, brief=BRIEF, sampler=default_sampler)
    times["select_D"] = round(time.perf_counter() - t, 1)
    E.require_ok(sel, "D")
    pool, _ = S.load_pool(cfg.prepared(EP) / "candidates.json")
    S.write_moments(sel, pool, out / "moments_D.json")
    (root / EP / "timings.json").write_text(json.dumps({**times, "total": round(time.perf_counter() - t0, 1)}, indent=1))
    (root / EP / "brief_given_to_model.txt").write_text(BRIEF, encoding="utf-8")
    print("picks", [(p["id"], p["rank"]) for p in sel.picks], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
