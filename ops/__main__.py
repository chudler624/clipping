"""CLI: python -m ops report --tracker tracker --start YYYY-MM-DD [--today YYYY-MM-DD] [--out reports]"""
from __future__ import annotations

import argparse
import csv
from datetime import date
from pathlib import Path

from . import gates, report, tracker


def _machine_minutes(path: Path) -> float:
    if not path.exists():
        return 0.0
    with open(path, encoding="utf-8", newline="") as f:
        return sum(float(r.get("minutes") or 0) for r in csv.DictReader(f))


def main(argv: "list[str] | None" = None) -> Path:
    ap = argparse.ArgumentParser(prog="python -m ops")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("report")
    p.add_argument("--tracker", type=Path, default=Path("tracker"))
    p.add_argument("--start", required=True, type=date.fromisoformat)
    p.add_argument("--today", type=date.fromisoformat, default=date.today())
    p.add_argument("--out", type=Path, default=Path("reports"))
    p.add_argument("--machine-log", type=Path, default=Path("runs/machine_log.csv"))
    a = ap.parse_args(argv)
    t = a.tracker
    md = report.render_report(tracker.load_posts(t / "posts.csv"), tracker.load_time_log(t / "time_log.csv"),
                              tracker.load_campaigns(t / "campaigns.csv"), tracker.load_costs(t / "costs.csv"),
                              a.start, a.today, income=tracker.load_income(t / "retainer_income.csv"),
                              machine_minutes=_machine_minutes(a.machine_log))
    a.out.mkdir(parents=True, exist_ok=True)
    out = a.out / f"week-{(gates.study_day(a.today, a.start) - 1) // 7 + 1}.md"
    out.write_text(md, encoding="utf-8")
    print(out)
    return out


if __name__ == "__main__":
    main()
