"""The editorial model pass for one candidate: numbered lines in, structured proposals out, each proposal verified.

The model proposes; ``clipcore.editorial`` decides and checks. ``call(system, user, schema) -> str`` is any chat
function (``make_ollama_editor`` wraps the local Ollama client with explicit num_ctx, timeout and truncation guard).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from clipcore import editorial as E

SCHEMA = {
    "type": "object",
    "properties": {
        "payoff_sentence": {"type": "integer"},
        "context_sentence": {"type": "integer"},
        "self_contained": {"type": "boolean"},
        "headline": {"type": "string"},
        "headline_basis": {"type": "array", "items": {"type": "integer"}},
        "emphasis_words": {"type": "array", "items": {"type": "string"}},
        "reason": {"type": "string"},
        "editorial_score": {"type": "integer"},
        "issues": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["payoff_sentence", "context_sentence", "self_contained", "headline", "headline_basis",
                 "emphasis_words", "reason", "editorial_score", "issues"],
}
MAX_HEADLINE_WORDS = 8
# On-screen text in a sponsored clip must be brand-safe (spoken words in captions stay verbatim).
PROFANITY = {"fuck", "fucking", "fucked", "shit", "bullshit", "shitty", "damn", "goddamn", "bitch", "ass", "asshole",
             "crap", "hell", "dick", "piss", "bastard"}


def fits_two_lines(text: str, max_chars: int) -> bool:
    """Can the headline be shown whole on at most two lines of max_chars (the renderer otherwise cuts it with "…")?"""
    words = text.split()
    if len(" ".join(words)) <= max_chars:
        return True
    return any(max(len(" ".join(words[:i])), len(" ".join(words[i:]))) <= max_chars for i in range(1, len(words)))


def pack_version(pack: Path) -> str:
    m = re.search(r'version:\s*"?([\w.]+)"?', (Path(pack) / "SKILL.md").read_text(encoding="utf-8"))
    return m.group(1) if m else "unknown"


def window_lines(sents: list[dict], k0: int, k1: int) -> str:
    labels: dict = {}
    out = []
    for k in range(k0, k1 + 1):
        spk = sents[k]["speaker"]
        if spk not in labels:
            labels[spk] = f"Speaker {chr(ord('A') + len(labels))}"
        out.append(f"[{k}] {labels[spk]}: {sents[k]['text']}")
    return "\n".join(out)


def build_prompt(pack: Path, sents: list[dict], k0: int, k1: int, notes: str = "") -> tuple[str, str]:
    system = (Path(pack) / "prompt.md").read_text(encoding="utf-8")
    user = (f"{notes}\n\nTranscript lines {k0}-{k1}:\n" if notes else f"Transcript lines {k0}-{k1}:\n") + \
        window_lines(sents, k0, k1) + "\n\nUse only line numbers shown above."
    return system, user


def validate(ans: dict, sents: list[dict], k0: int, k1: int, aliases: dict | None = None,
             payoff_range: tuple[int, int] | None = None, self_names: tuple = (),
             max_line_chars: int | None = None) -> list[str]:
    """Blocking problems (indices, headline). Reason problems are separate: see ``reason_problems``."""
    probs = []
    p, c = ans.get("payoff_sentence"), ans.get("context_sentence")
    pr0, pr1 = payoff_range or (k0, k1)
    if not (isinstance(p, int) and pr0 <= p <= pr1):
        probs.append(f"payoff_sentence {p} must be one of lines {pr0}-{pr1} (the selected moment; other lines are context)")
    if not (isinstance(c, int) and k0 <= c <= k1):
        probs.append(f"context_sentence {c} is not one of the lines {k0}-{k1}")
    elif isinstance(p, int) and c > p:
        probs.append(f"context_sentence {c} comes after payoff_sentence {p}; it must be at or before it")
    head = str(ans.get("headline", "")).strip()
    if not head:
        probs.append("headline is empty")
    elif len(head.split()) > MAX_HEADLINE_WORDS:
        probs.append(f"headline has {len(head.split())} words; at most {MAX_HEADLINE_WORDS}")
    elif any(re.sub(r"[^a-z]", "", w.lower()) in PROFANITY for w in head.split()):
        probs.append("headline is not brand-safe (profanity); rephrase without it")
    elif max_line_chars and not fits_two_lines(head, max_line_chars):
        probs.append(f"headline does not fit on two lines of {max_line_chars} characters; shorten it")
    window_text = " ".join(sents[k]["text"] for k in range(k0, k1 + 1))
    basis = [b for b in ans.get("headline_basis", []) if isinstance(b, int) and k0 <= b <= k1]
    basis_text = " ".join(sents[b]["text"] for b in basis) or window_text
    for g in E.ground(head, basis_text, aliases):
        probs.append(f"headline: {g} (lines {basis or 'none given'})")
    for g in E.pair_check(head, [sents[k]["text"] for k in range(k0, k1 + 1)], aliases, self_names):
        probs.append(f"headline: {g}")
    low = E.clean_text(window_text).lower()
    bad = [w for w in ans.get("emphasis_words", []) if E.clean_text(str(w)).lower() not in low]
    if bad:
        probs.append(f"emphasis_words not found verbatim in the lines: {bad}")
    sc = ans.get("editorial_score")
    if not (isinstance(sc, int) and 1 <= sc <= 10):
        probs.append(f"editorial_score {sc} must be an integer 1-10")
    return probs


def sanitize_emphasis(ans: dict, sents: list[dict], k0: int, k1: int) -> list[str]:
    """Keep only emphasis words that occur verbatim in the lines (they are highlighted in captions); return the dropped."""
    low = E.clean_text(" ".join(sents[k]["text"] for k in range(k0, k1 + 1))).lower()
    keep, dropped = [], []
    for w in ans.get("emphasis_words", []) or []:
        (keep if E.clean_text(str(w)).lower() in low else dropped).append(w)
    ans["emphasis_words"] = keep
    return dropped


def reason_problems(ans: dict, sents: list[dict], k0: int, k1: int, aliases: dict | None = None,
                    self_names: tuple = ()) -> list[str]:
    """The rationale is internal, never on screen: a misattribution there is recorded and the reason is hidden."""
    window_text = " ".join(sents[k]["text"] for k in range(k0, k1 + 1))
    reason = str(ans.get("reason", ""))
    return ([f"reason: {g}" for g in E.pair_check(reason, [sents[k]["text"] for k in range(k0, k1 + 1)], aliases,
                                                  self_names)]
            + [f"reason: {g}" for g in E.ground(reason, window_text, aliases)])


def run_pass(call, pack: Path, sents: list[dict], k0: int, k1: int, aliases: dict | None, notes: str = "",
             retries: int = 1, payoff_range: tuple[int, int] | None = None, self_names: tuple = (),
             max_line_chars: int | None = None) -> dict:
    """Ask, verify, send the problems back up to ``retries`` times. Returns {'ok', 'answer', 'problems', 'attempts'}."""
    if payoff_range:
        notes = (notes + "\n" if notes else "") + (f"The selected moment is lines {payoff_range[0]}-{payoff_range[1]}: "
                                                    "the payoff must be one of them; the other lines are context.")
    system, user = build_prompt(pack, sents, k0, k1, notes)
    attempts = []
    ans: dict = {}
    probs: list[str] = []
    for attempt in range(retries + 1):
        text = call(system, user, SCHEMA)
        try:
            ans = json.loads(text)
        except json.JSONDecodeError:
            ans, probs = {}, ["answer was not valid JSON"]
        else:
            dropped = sanitize_emphasis(ans, sents, k0, k1)
            probs = validate(ans, sents, k0, k1, aliases, payoff_range, self_names, max_line_chars)
        attempts.append({"answer": dict(ans), "problems": probs})
        if not probs:
            rejected = reason_problems(ans, sents, k0, k1, aliases, self_names)
            if rejected:
                ans["reason"] = ""
            return {"ok": True, "answer": ans, "problems": [], "attempts": attempts, "dropped_emphasis": dropped,
                    "reason_rejected": rejected}
        user = (user.split("\n\nYour previous answer had problems")[0] +
                "\n\nYour previous answer had problems; fix them and answer again:\n- " + "\n- ".join(probs))
    return {"ok": False, "answer": ans, "problems": probs, "attempts": attempts}


def make_ollama_editor(model: str = "gpt-oss:20b", num_ctx: int = 16384, temperature: float = 0.2, seed: int = 1,
                       think: str = "low", max_output: int = 4096, timeout: float = 600.0):
    from clipcore.llm import ollama_chat

    def call(system: str, user: str, schema: dict) -> str:
        return ollama_chat(model, system, user, num_ctx=num_ctx, temperature=temperature, seed=seed, think=think,
                           schema=schema, max_output=max_output, timeout=timeout).text
    return call
