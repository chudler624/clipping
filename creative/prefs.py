"""Editorial preference store: inspect, edit and learn (with owner confirmation) the creative director's standing preferences.

    python -m creative.prefs list [--scope global|campaign:serhant-insidedeal|clip:P03 ...] [--all]
    python -m creative.prefs add --scope global --kind broll --strength avoid --rule "..." [--source "..."]
    python -m creative.prefs confirm ID | retire ID
    python -m creative.prefs learn                # proposes global preferences from repeated revision kinds across clips
    python -m creative.prefs resolve --campaign serhant-insidedeal --clip P03 [--channel ID]

Rules: clip-specific revisions are stored with scope clip:<id> only. A pattern becomes a *proposed* global preference after it
recurs on >= settings.learn_promotion_min_clips different clips; it is never active until the owner confirms it.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "config" / "creative" / "preferences.json"
FEEDBACK = ROOT / "config" / "creative" / "feedback-log.json"


def load(path: Path = STORE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(d: dict, path: Path = STORE) -> None:
    path.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")


def resolve(d: dict, campaign: str | None = None, clip: str | None = None, channel: str | None = None) -> list[dict]:
    """Active preferences that apply here, most specific last (clip > campaign > channel > global)."""
    order = {"global": 0, "channel": 1, "campaign": 2, "clip": 3}
    ok = {"global", f"channel:{channel}", f"campaign:{campaign}", f"clip:{clip}"}
    items = [i for i in d["items"] if i["status"] == "active" and i["scope"] in ok]
    return sorted(items, key=lambda i: order[i["scope"].split(":")[0]])


def record_feedback(entry: dict, path: Path = FEEDBACK) -> None:
    """Every revision/approval/rejection is logged with its clip; this is the evidence learning reads."""
    log = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    log.append(entry)
    path.write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")


def learn(d: dict, log: list[dict]) -> list[dict]:
    """Group revision kinds by distinct clips; propose (never activate) a global preference when a kind recurs on enough clips."""
    by_kind = defaultdict(set)
    examples = defaultdict(list)
    for e in log:
        if e.get("type") == "revision":
            for k in e.get("kinds", []):
                by_kind[k].add(e["clip"])
                examples[k].append(e.get("request", ""))
    need = d["settings"].get("learn_promotion_min_clips", 3)
    have = {i.get("learned_kind") for i in d["items"]}
    new = []
    for k, clips in by_kind.items():
        if len(clips) >= need and k not in have:
            new.append({"id": f"learned-{k}", "scope": "global", "kind": "learned", "strength": "prefer", "learned_kind": k,
                        "rule": f"Recurring owner revision '{k}' on {len(clips)} clips; examples: " + " | ".join(examples[k][:3]),
                        "source": {"type": "learned", "date": str(date.today()), "clips": sorted(clips)}, "status": "proposed"})
    d["items"] += new
    return new


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    l_ = sub.add_parser("list"); l_.add_argument("--scope"); l_.add_argument("--all", action="store_true")
    a_ = sub.add_parser("add")
    for k in ("scope", "kind", "strength", "rule"):
        a_.add_argument(f"--{k}", required=True)
    a_.add_argument("--source", default="owner")
    for name in ("confirm", "retire"):
        x = sub.add_parser(name); x.add_argument("id")
    sub.add_parser("learn")
    r_ = sub.add_parser("resolve"); r_.add_argument("--campaign"); r_.add_argument("--clip"); r_.add_argument("--channel")
    a = ap.parse_args(argv)
    d = load()
    if a.cmd == "list":
        for i in d["items"]:
            if (a.all or i["status"] != "retired") and (not a.scope or i["scope"] == a.scope):
                print(f"[{i['status']:8}] {i['id']:24} {i['scope']:30} {i['strength']:7} {i['rule']}")
    elif a.cmd == "add":
        pid = f"{a.scope.split(':')[0][0]}-{len(d['items']) + 1}"
        d["items"].append({"id": pid, "scope": a.scope, "kind": a.kind, "strength": a.strength, "rule": a.rule,
                           "source": {"type": "owner", "date": str(date.today()), "ref": a.source}, "status": "active"})
        save(d); print(pid)
    elif a.cmd in ("confirm", "retire"):
        it = next(i for i in d["items"] if i["id"] == a.id)
        it["status"] = "active" if a.cmd == "confirm" else "retired"
        save(d); print(a.id, it["status"])
    elif a.cmd == "learn":
        log = json.loads(FEEDBACK.read_text(encoding="utf-8")) if FEEDBACK.exists() else []
        new = learn(d, log)
        save(d)
        print(json.dumps(new, indent=1, ensure_ascii=False) if new else "no pattern recurs on enough clips yet")
    elif a.cmd == "resolve":
        print(json.dumps(resolve(d, a.campaign, a.clip, a.channel), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
