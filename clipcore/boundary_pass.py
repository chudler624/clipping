"""The model's say in where a clip ends (engine v3). ``clipcore.boundaries`` enumerates valid cuts; the model chooses one
of them or rejects all, and ``choose`` combines that with the rule ranking under a bounded-influence policy. Pure
functions plus ``run_judge`` which takes any ``call(system, user, schema) -> str`` (``editorial_pass.make_ollama_editor``).
"""
from __future__ import annotations

import json
from pathlib import Path

from clipcore import editorial_pass as EP

SCHEMA = {
    "type": "object",
    "properties": {
        "choice": {"type": "integer"},
        "ending_resolved": {"type": "boolean"},
        "next_is": {"type": "string"},
        "reason": {"type": "string"},
        "rejected": {"type": "array", "items": {"type": "string"}},
        "issues": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["choice", "ending_resolved", "next_is", "reason", "rejected", "issues"],
}
MAX_OPTIONS = 5


def pick_menu(options: list[dict], n: int = MAX_OPTIONS) -> list[dict]:
    """The rule-ranked options reduced to distinct (opening, ending) pairs, best first, at most ``n``."""
    seen, out = set(), []
    for o in options:
        key = (o["start_k"], o["end_k"])
        if key in seen:
            continue
        seen.add(key)
        out.append(o)
        if len(out) == n:
            break
    return out


def build_prompt(pack: Path, sents: list[dict], menu: list[dict], notes: str = "") -> tuple[str, str]:
    system = (Path(pack) / "prompt.md").read_text(encoding="utf-8")
    lo = max(0, min(o["start_k"] for o in menu) - 1)
    hi = min(len(sents) - 1, max(o["end_k"] for o in menu) + 2)
    lines = EP.window_lines(sents, lo, hi)
    opts = []
    for n, o in enumerate(menu, 1):
        nxt = sents[o["end_k"] + 1]["text"] if o["end_k"] + 1 < len(sents) else "(end of source)"
        opts.append(f"OPTION {n}: lines {o['start_k']} to {o['end_k']}, {o['duration']:.0f} s long, the key payoff is "
                    f"heard {o['time_to_payoff_s']:.0f} s in. Last line: \"{o['last_line'][-140:]}\" "
                    f"What the interview says right after it: \"{nxt[:140]}\"")
    user = ((notes + "\n\n") if notes else "") + f"Transcript lines {lo}-{hi}:\n{lines}\n\n" + "\n".join(opts) + \
        "\n\nUse only the option numbers above (or -1)."
    return system, user


def validate(ans: dict, n_options: int) -> list[str]:
    probs = []
    c = ans.get("choice")
    if not isinstance(c, int) or not (c == -1 or 1 <= c <= n_options):
        probs.append(f"choice must be an option number 1-{n_options} or -1, got {c!r}")
    if not str(ans.get("reason", "")).strip():
        probs.append("reason is empty")
    return probs


def run_judge(call, pack: Path, sents: list[dict], menu: list[dict], notes: str = "", retries: int = 1) -> dict:
    system, user = build_prompt(pack, sents, menu, notes)
    attempts, ans, probs = [], {}, []
    for _ in range(retries + 1):
        text = call(system, user, SCHEMA)
        try:
            ans = json.loads(text)
            probs = validate(ans, len(menu))
        except json.JSONDecodeError:
            ans, probs = {}, ["answer was not valid JSON"]
        attempts.append({"answer": dict(ans), "problems": probs})
        if not probs:
            return {"ok": True, "answer": ans, "problems": [], "attempts": attempts}
        user = user.split("\n\nYour previous answer")[0] + "\n\nYour previous answer had problems; fix and answer again:\n- " + \
            "\n- ".join(probs)
    return {"ok": False, "answer": ans, "problems": probs, "attempts": attempts}


def choose(menu: list[dict], judge: dict | None, max_rule_gap: float = 2.5) -> dict:
    """Combine rules and model. Bounded influence: the model may pick any menu option whose rule score is within
    ``max_rule_gap`` of the best; it may reject everything (``-1``) - the candidate is then dropped with its reason; a
    judge that failed validation changes nothing. Returns {'option', 'decided_by', 'judge', 'agreement'}."""
    best = menu[0]
    if not judge or not judge.get("ok"):
        return {"option": best, "decided_by": "rules (no valid model answer)", "judge": judge, "agreement": None}
    c = judge["answer"]["choice"]
    if c == -1:
        return {"option": None, "decided_by": "model rejected every option", "judge": judge, "agreement": False,
                "reject_reason": "the editor model found no ending that leaves a finished thought: " +
                                 str(judge["answer"].get("reason", ""))[:300]}
    picked = menu[c - 1]
    if picked["score"] - best["score"] > max_rule_gap:
        return {"option": best, "decided_by": f"rules (model's option {c} scores {picked['score'] - best['score']:.1f} worse "
                                              "than the rule-best, outside the allowed gap)", "judge": judge, "agreement": False}
    return {"option": picked, "decided_by": "model among rule-valid options" if picked is not best else "rules and model agree",
            "judge": judge, "agreement": picked is best}
