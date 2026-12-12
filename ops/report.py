"""Weekly validation report (Markdown). Reports descriptive facts and gate status; never claims more than the data
supports (see the closing section)."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from . import gates as G
from .tracker import PostRow, TimeRow, is_operating

MACHINE_KW = 0.15        # ASSUMPTION: average draw while the pipeline runs
USD_PER_KWH = 0.15       # ASSUMPTION


def usd(x: float) -> str:
    return "$" + f"{Decimal(str(round(x, 6))).quantize(Decimal('0.01'), ROUND_HALF_UP):,}"


def _share(vals: list[bool]) -> str:
    return f"{round(100 * sum(vals) / len(vals))}%" if vals else "n/a"


def _hours(times: list[TimeRow], pred) -> float:
    return sum(t.minutes for t in times if pred(t.activity)) / 60.0


def _group_line(label: str, ps: list[PostRow]) -> str:
    with_views = [p for p in ps if p.views_7d is not None]
    if not with_views:
        return f"- {label}: n={len(ps)}, no 7-day views recorded yet"
    cleared = [p.cleared_min == "Y" for p in ps if p.cleared_min in ("Y", "N")]
    return (f"- {label}: n={len(with_views)}, median 7-day views {int(median(p.views_7d for p in with_views)):,}, "
            f"share >500: {_share([p.views_7d > 500 for p in with_views])}, share cleared minimum: {_share(cleared)}")


def render_report(posts: list[PostRow], times: list[TimeRow], campaigns: list, costs: list, start: date, today: date,
                  income: list | None = None, machine_minutes: float = 0.0) -> str:
    income = income or []
    day = G.study_day(today, start)
    ops_h = _hours(times, is_operating)
    dev_h = _hours(times, lambda a: a == "dev")
    setup_h = _hours(times, lambda a: a == "setup")
    tech_h = _hours(times, lambda a: a == "technical_evaluation")
    ret_h = _hours(times, lambda a: a == "retainer")
    cost_total = sum(c.usd for c in costs)
    live = [p for p in posts if p.flag != "clawback"]
    received = sum(p.received_usd for p in live)
    arriving = sum(p.arriving_usd for p in live)
    queued = sum(p.queued_usd for p in live)
    L: list[str] = [f"# Validation report - study day {day} ({today.isoformat()})", ""]

    L += ["## Totals", f"- Posts: {len(posts)} (submitted {sum(p.submitted == 'Y' for p in posts)})"]
    for label, key in (("platform", lambda p: p.platform), ("producer", lambda p: p.producer), ("arm", lambda p: p.arm)):
        counts: dict[str, int] = {}
        for p in posts:
            counts[key(p)] = counts.get(key(p), 0) + 1
        L.append(f"  - by {label}: " + (", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "none"))
    by_act: dict[str, int] = {}
    for t in times:
        by_act[t.activity] = by_act.get(t.activity, 0) + t.minutes
    L += ["- Minutes by activity: " + (", ".join(f"{k} {v}" for k, v in sorted(by_act.items())) or "none"),
          f"- Operating hours: {ops_h:.1f}",
          f"- Separate (not operating): dev {dev_h:.1f} h, setup {setup_h:.1f} h, technical evaluation {tech_h:.1f} h",
          f"- Cash costs to date: {usd(cost_total)}",
          f"- Machine hours: {machine_minutes / 60:.1f}",
          f"- Estimated electricity: {usd(machine_minutes / 60 * MACHINE_KW * USD_PER_KWH)} "
          f"(assumes {MACHINE_KW * 1000:.0f} W x {usd(USD_PER_KWH)}/kWh)", ""]

    raw = [p.views_7d for p in posts if p.views_7d is not None]
    elig = [p.eligible_views for p in posts if p.eligible_views is not None]
    paid = [p.paid_views for p in posts if p.paid_views is not None]
    L += ["## Views and money (kept in separate tiers)",
          f"- Raw views (platform counter, 7 d): total {sum(raw):,} (n={len(raw)})",
          f"- Eligible views (tracked by the marketplace): total {sum(elig):,} (n={len(elig)})",
          f"- Paid views (qualified, within caps and budget): total {sum(paid):,} (n={len(paid)})",
          f"- Rejected submissions: {sum(p.approval == 'rejected' for p in posts)}",
          f"- Budget-exhausted posts: {sum(p.budget_exhausted == 'Y' for p in posts)}",
          f"- Queued (pending review): {usd(queued)}",
          f"- Approved but unsettled (arriving): {usd(arriving)}",
          f"- Received (realized cash): {usd(received)}", ""]

    L.append("## Gate status")
    if day < 14:
        L.append("- Early warning: due on day 14")
    elif not any(1 <= G.study_day(p.date_posted, start) <= 14 and p.views_7d is not None for p in posts):
        L.append("- Early warning: no 7-day data yet (cannot be evaluated)")
    else:
        L.append("- Early warning: FIRES (distribution failure: stop or change niche)" if G.early_warning(posts, start)
                 else "- Early warning: not triggered")
    if day < 28:
        L.append("- G2a due on day 28 (cohort: days 1-14)")
    else:
        m = G.g2a_metrics(posts, times, start)
        d = G.g2a_decision(m, day)
        L.append("- G2a (cohort days 1-14):")
        L += [f"  - approved $: {usd(m.approved_usd)} -> {d['approved_usd']}",
              f"  - posts clearing the minimum: {'n/a' if m.cleared_rate is None else f'{m.cleared_rate:.0%}'} -> {d['cleared_rate']}",
              f"  - approval rate: {'n/a' if m.approval_rate is None else f'{m.approval_rate:.0%}'} -> {d['approval_rate']}",
              f"  - approved $ per operating hour: {'n/a' if m.approved_per_ops_hour is None else usd(m.approved_per_ops_hour)} -> {d['approved_per_ops_hour']}",
              f"  - settlement: {'not yet paid' if m.settlement_days is None else f'{m.settlement_days} days'} -> {d['settlement']}",
              f"  - account health: flagged platforms {sorted(m.flagged_platforms) or 'none'}",
              f"  - overall: {d['overall']}"]
    op_per_h = (received - cost_total) / ops_h if ops_h else None
    if day < 45:
        L.append("- G2b due on day ~45")
    else:
        gb = G.g2b_metrics(posts, times, costs, start)
        gd = G.g2b_decision(gb)
        L.append(f"- G2b (cohort days 15-28): realized net "
                 f"{'n/a' if gb.net_per_ops_hour is None else usd(gb.net_per_ops_hour)}/operating hour, received share of "
                 f"approved {'n/a' if gb.received_share is None else f'{gb.received_share:.0%}'} "
                 f"({'settled' if gd['settled_ok'] else 'NOT settled: no GO band allowed'}) -> {gd['band']}")
    L.append("")

    human_h = ops_h + setup_h + dev_h + tech_h
    cum = received - cost_total
    L += ["## Profitability (two views)",
          f"- Operating profit per operating hour: {usd(op_per_h) if op_per_h is not None else 'n/a'} "
          f"(received {usd(received)} - cash costs {usd(cost_total)}) / {ops_h:.1f} h",
          f"- Cumulative project profit: {usd(cum)} (received - all cash costs)",
          f"- Total human hours: {human_h:.1f} (operating + setup + development + technical evaluation)",
          f"- All-in $/hour: {usd(cum / human_h) if human_h else 'n/a'}", ""]

    pc = [p for p in posts if p.arm == "positive_control"]
    std = [p for p in posts if p.arm == "standard"]
    L += ["## Positive control vs standard", _group_line("Positive control", pc), _group_line("Standard", std), ""]

    L.append("## Transformation features (directional only (n < 150))")
    feats: dict[str, list[float]] = {}
    for p in posts:
        if p.nonfollower_pct is not None:
            for f in p.transformation:
                feats.setdefault(f, []).append(p.nonfollower_pct)
    L += [f"- {f}: n={len(v)}, median non-followers {median(v):.0f}%" for f, v in sorted(feats.items())] or [
        "- no non-follower data yet"]
    L.append("")

    L += ["## Retainer (tracked separately)", f"- Hours: {ret_h:.1f}", f"- Income: {usd(sum(i.usd for i in income))}", ""]
    L += ["## Not enough evidence to conclude",
          "With 150-300 clips: no rankings among more than ~4 patterns, no effects below ~1.5x, no posting-time or "
          "platform effects, no generalization to other creators or niches, nothing from weeks 1-2 of a new account, "
          "and no causal claims from observational data.",
          "Single viral clips are mostly noise: do not change strategy because of one."]
    return "\n".join(L) + "\n"
