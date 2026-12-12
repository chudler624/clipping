"""Uniform selection runner: every arm picks from the same candidate pool through the same output contract.

Arms: A random-eligible, C basic prompt, D skill pack (local model), E skill pack (Sonnet). Arms B (OpusClip) and
F (proven moments) enter the benchmark from outside the pool (see locate.py). Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from . import gates
from .llm import LLMResult

RUBRIC_DIMENSIONS = ["hook", "comprehension", "coherence", "curiosity", "emotion", "audience", "specificity",
                     "payoff", "context", "truthfulness", "shareability", "transformation"]
OVERLAP_LIMIT = 0.3  # picks may share at most 30% of the shorter pick's duration
CONTEXT_WORDS = 40


class SelectionError(ValueError):
    """The model's answer violated the output contract (re-asked up to ``retries`` times)."""


@dataclass(frozen=True)
class Candidate:
    id: int
    start: float
    end: float
    text: str
    before: str
    after: str


@dataclass
class Selection:
    arm: str
    episode: str
    picks: list
    verdicts: list
    settings: dict
    calls: list
    ok: bool
    error: "str | None"


# ------------------------------------------------------------------------------------------------ pool
def load_pool(candidates_json: Path) -> tuple[list[Candidate], dict]:
    doc = json.loads(Path(candidates_json).read_text(encoding="utf-8"))
    join = lambda items: " ".join(s["text"].strip() for s in items)  # noqa: E731
    pool = [Candidate(int(c["id"]), float(c["start"]), float(c["end"]), c["text"].strip(),
                      join(c.get("context_before", [])[-3:]), join(c.get("context_after", [])[:3]))
            for c in doc["candidates"]]
    return pool, {"min_seconds": doc["min_seconds"], "max_seconds": doc["max_seconds"]}


def _mmss(t: float) -> str:
    return f"{int(t) // 60:02d}:{int(t) % 60:02d}"


def _tail(text: str, n: int) -> str:
    w = text.split()
    return ("..." if len(w) > n else "") + " ".join(w[-n:])


def _head(text: str, n: int) -> str:
    w = text.split()
    return " ".join(w[:n]) + ("..." if len(w) > n else "")


def format_pool(pool: list[Candidate]) -> str:
    parts = []
    for c in pool:
        parts.append(f"[id {c.id}] {_mmss(c.start)}-{_mmss(c.end)} ({c.end - c.start:.0f}s)\n"
                     f"BEFORE: {_tail(c.before, CONTEXT_WORDS) or '(start of episode)'}\n"
                     f"CLIP: {c.text}\n"
                     f"AFTER: {_head(c.after, CONTEXT_WORDS) or '(end of episode)'}")
    return "\n\n".join(parts)


def _overlap(a: Candidate, b: Candidate) -> float:
    inter = max(0.0, min(a.end, b.end) - max(a.start, b.start))
    return inter / max(1e-9, min(a.end - a.start, b.end - b.start))


# ------------------------------------------------------------------------------------------- random arm
def pick_random(pool: list[Candidate], k: int, seed: int, *, min_s: float, max_s: float, episode: str) -> Selection:
    ok_pool = sorted((c for c in pool if gates.eligible(c, min_s, max_s)), key=lambda c: c.id)
    order = ok_pool[:]
    random.Random(seed).shuffle(order)
    chosen: list[Candidate] = []
    for c in order:
        if len(chosen) == k:
            break
        if all(_overlap(c, o) <= OVERLAP_LIMIT for o in chosen):
            chosen.append(c)
    picks = [{"id": c.id, "rank": i + 1, "reason": "random eligible"} for i, c in enumerate(chosen)]
    return Selection("A", episode, picks, [], {"mode": "random", "seed": seed, "k": k, "pool_size": len(pool),
                                               "eligible": len(ok_pool), "shortfall": k - len(chosen)},
                     [], True, None)


# ------------------------------------------------------------------------------------------- prompts
def _pack_version(pack: Path) -> str:
    m = re.search(r'version:\s*"?([\w.]+)"?', (pack / "SKILL.md").read_text(encoding="utf-8"))
    return m.group(1) if m else "unknown"


def build_prompt(mode: str, pack: Path, pool: list[Candidate], brief: str, k: int, *,
                 min_s: float = 20, max_s: float = 60, screening: bool = False) -> tuple[str, str]:
    pack = Path(pack)
    if mode == "basic":
        system = (pack / "basic.md").read_text(encoding="utf-8").replace("{k}", str(k)).strip()
    elif mode == "skilled":
        system = ((pack / "rubric.md").read_text(encoding="utf-8") + "\n\n" +
                  (pack / "knowledge.md").read_text(encoding="utf-8")).replace("{k}", str(k)).strip()
    else:
        raise ValueError(f"unknown mode {mode!r}")
    user = []
    if brief.strip():
        user.append("CAMPAIGN BRIEF:\n" + brief.strip())
    if mode == "skilled":
        user.append(f"ALLOWED LENGTH: {min_s:.0f}-{max_s:.0f} seconds.")
    user.append("CANDIDATES:\n\n" + format_pool(pool))
    if screening:
        user.append("SCREENING ROUND: return ONLY a JSON object {\"verdicts\": [...]} with one verdict for EVERY "
                    "candidate shown" + ("" if mode == "skilled" else " (id and score_1_10 only)") +
                    ". Do not return picks.")
    else:
        user.append(f"Choose exactly {k}. Reply with the JSON object only.")
    return system, "\n\n".join(user)


def output_schema(mode: str, ids: list[int], k: int) -> dict:
    """JSON schema for Ollama's `format` constraint (ids restricted to the pool). Validation is separate."""
    idp = {"type": "integer", "enum": list(ids)}
    verdicts = {"type": "array", "minItems": len(ids), "maxItems": len(ids), "items": {
        "type": "object", "required": ["id", "gate_pass", "gate_failed", "score_1_10", "reason"], "properties": {
            "id": idp, "gate_pass": {"type": "boolean"}, "gate_failed": {"type": "string"},
            "score_1_10": {"type": "integer", "minimum": 1, "maximum": 10}, "reason": {"type": "string"}}}}
    if mode == "screen":
        return {"type": "object", "required": ["verdicts"], "properties": {"verdicts": verdicts}}
    dim = {"type": "object", "required": ["score", "quote"], "properties": {
        "score": {"type": "integer", "minimum": 1, "maximum": 5}, "quote": {"type": "string"}}}
    if mode == "basic":
        item = {"type": "object", "required": ["id", "rank", "reason"],
                "properties": {"id": idp, "rank": {"type": "integer"}, "reason": {"type": "string"}}}
        return {"type": "object", "required": ["picks"], "properties": {
            "picks": {"type": "array", "minItems": k, "maxItems": k, "items": item}}}
    item = {"type": "object", "required": ["id", "rank", "title", "reason", "rubric"], "properties": {
        "id": idp, "rank": {"type": "integer"}, "title": {"type": "string"}, "reason": {"type": "string"},
        "rubric": {"type": "object", "required": RUBRIC_DIMENSIONS, "properties": {d: dim for d in RUBRIC_DIMENSIONS}}}}
    return {"type": "object", "required": ["verdicts", "picks"], "properties": {
        "verdicts": verdicts, "picks": {"type": "array", "minItems": k, "maxItems": k, "items": item}}}


# ------------------------------------------------------------------------------------------- parsing
def extract_json_object(text: str) -> dict:
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    raise SelectionError("no JSON object found in the answer")


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def parse_verdicts(obj: dict, ids: set[int], mode: str) -> list[dict]:
    vs = obj.get("verdicts")
    if not isinstance(vs, list):
        raise SelectionError("missing 'verdicts' list")
    out, seen = [], set()
    for v in vs:
        if not isinstance(v, dict) or not _is_int(v.get("id")) or v["id"] not in ids:
            raise SelectionError(f"verdict with unknown id {v.get('id') if isinstance(v, dict) else v!r}")
        seen.add(v["id"])
        out.append({"id": v["id"], "gate_pass": bool(v.get("gate_pass", True)),
                    "gate_failed": str(v.get("gate_failed", "")), "score_1_10": v.get("score_1_10"),
                    "reason": str(v.get("reason", ""))})
    missing = sorted(ids - seen)
    if missing:
        raise SelectionError(f"missing verdict for id {missing[0]} (and {len(missing) - 1} more)"
                             if len(missing) > 1 else f"missing verdict for id {missing[0]}")
    return out


def parse_selection(text: str, pool_ids: set[int], k: int, mode: str, by_id: "dict | None" = None
                    ) -> tuple[list[dict], list[dict]]:
    obj = extract_json_object(text)
    picks = obj.get("picks")
    if not isinstance(picks, list) or len(picks) != k:
        raise SelectionError(f"'picks' must be a list of exactly {k} items "
                             f"(got {len(picks) if isinstance(picks, list) else type(picks).__name__})")
    seen: set[int] = set()
    for p in picks:
        pid = p.get("id") if isinstance(p, dict) else None
        if not _is_int(pid) or pid not in pool_ids:
            raise SelectionError(f"unknown id {pid!r}: use only ids from the candidate list")
        if pid in seen:
            raise SelectionError(f"duplicate pick id {pid}")
        seen.add(pid)
        if mode == "skilled":
            rub = p.get("rubric")
            if not isinstance(rub, dict):
                raise SelectionError(f"pick {pid}: rubric is missing")
            for d in RUBRIC_DIMENSIONS:
                e = rub.get(d)
                if not isinstance(e, dict):
                    raise SelectionError(f"pick {pid}: rubric is missing dimension '{d}'")
                if not _is_int(e.get("score")) or not 1 <= e["score"] <= 5:
                    raise SelectionError(f"pick {pid}: rubric '{d}' score must be an integer 1-5")
                if not str(e.get("quote", "")).strip():
                    raise SelectionError(f"pick {pid}: rubric '{d}' needs a non-empty quote")
    if by_id:
        ids = [p["id"] for p in picks]
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if _overlap(by_id[a], by_id[b]) > OVERLAP_LIMIT:
                    raise SelectionError(f"picks {a} and {b} overlap in time; choose clips that share no footage")
    verdicts = parse_verdicts(obj, pool_ids, mode) if mode == "skilled" else []
    return sorted(picks, key=lambda p: p.get("rank", 0) if _is_int(p.get("rank")) else 0), verdicts


# ------------------------------------------------------------------------------------------- the arm runner
def _ask(call, system: str, user: str, parse: Callable[[str], object], retries: int, purpose: str,
         calls: list, schema: "dict | None", with_schema: bool):
    """Call the model; on a contract violation re-ask with the error appended, at most ``retries`` times."""
    err = ""
    for attempt in range(1, retries + 2):
        u = user if not err else (user + f"\n\nYour previous answer was rejected: {err}. "
                                  "Return only the corrected JSON object.")
        r: LLMResult = call(system, u, schema=schema) if with_schema else call(system, u)
        rec = {"purpose": purpose, "attempt": attempt, "ok": False, "error": None, "model": r.model,
               "prompt_tokens": r.prompt_tokens, "output_tokens": r.output_tokens, "seconds": r.seconds,
               "timings": r.timings, "usd": r.usd, "done_reason": r.done_reason}
        calls.append(rec)
        try:
            parsed = parse(r.text)
        except SelectionError as e:
            err = str(e)
            rec["error"] = err
            continue
        rec["ok"] = True
        return parsed
    raise SelectionError(err)


def run_arm(arm: str, mode: str, call, pool: list[Candidate], brief: str, k: int, pack: Path, episode: str = "",
            retries: int = 2, batch_size: int = 30, min_s: float = 20, max_s: float = 60,
            with_schema: bool = False) -> Selection:
    """Pick k candidates with ``call(system, user[, schema=]) -> LLMResult``. Pools larger than ``batch_size`` are
    screened in batches of consecutive candidates, then the top-scoring gate-passing ones go to a final round.
    On failure the Selection has ok=False and no picks: nothing is ever filled in by guesswork."""
    calls: list = []
    staged = len(pool) > batch_size
    settings = {"mode": mode, "k": k, "pool_size": len(pool), "pack_version": _pack_version(Path(pack)),
                "staged": staged, "batch_size": batch_size, "retries": retries}
    by_id = {c.id: c for c in pool}
    try:
        finalists = pool
        if staged:
            batches = [pool[i:i + batch_size] for i in range(0, len(pool), batch_size)]
            settings["batches"] = len(batches)
            scored: dict[int, tuple[bool, int]] = {}
            for b in batches:
                sys_s, usr_s = build_prompt(mode, pack, b, brief, k, min_s=min_s, max_s=max_s, screening=True)
                ids = {c.id for c in b}
                vs = _ask(call, sys_s, usr_s, lambda t, ids=ids: parse_verdicts(extract_json_object(t), ids, mode),
                          retries, "screen", calls, output_schema("screen", sorted(ids), k), with_schema)
                for v in vs:
                    scored[v["id"]] = (v["gate_pass"], v["score_1_10"] or 0)
            passing = sorted((i for i, (g, _) in scored.items() if g), key=lambda i: (-scored[i][1], i))
            keep = sorted(passing[:batch_size])
            if len(keep) < k:  # too few pass the gates: top up with the best of the rest, flagged in verdicts
                rest = sorted((i for i in scored if i not in keep), key=lambda i: (-scored[i][1], i))
                keep = sorted(keep + rest[:k - len(keep)])
            finalists = [by_id[i] for i in keep]
            settings["finalists"] = len(finalists)
        system, user = build_prompt(mode, pack, finalists, brief, k, min_s=min_s, max_s=max_s)
        ids = {c.id for c in finalists}
        settings["prompt_hash"] = hashlib.sha256((system + "\n" + user).encode()).hexdigest()[:12]
        picks, verdicts = _ask(call, system, user,
                               lambda t: parse_selection(t, ids, k, mode, by_id={i: by_id[i] for i in ids}),
                               retries, "select", calls, output_schema(mode, sorted(ids), k), with_schema)
        return Selection(arm, episode, picks, verdicts, settings, calls, True, None)
    except SelectionError as e:
        return Selection(arm, episode, [], [], settings, calls, False, str(e))


# ------------------------------------------------------------------------------------------- outputs
def _neutral_title(c: Candidate) -> str:
    first = re.split(r"(?<=[.!?])\s", c.text.strip())[0].rstrip(".!? ")
    return " ".join(first.split()[:8])


def write_moments(sel: Selection, pool: list[Candidate], out: Path) -> Path:
    """Clipsmith moments.json. Titles are neutral (first sentence), identical in style for every arm, so nothing
    the model wrote can reach the render (the benchmark must not confound selection with hook text)."""
    by_id = {c.id: c for c in pool}
    moments = [{"start": by_id[p["id"]].start, "end": by_id[p["id"]].end, "title": _neutral_title(by_id[p["id"]])}
               for p in sel.picks]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(moments, indent=1), encoding="utf-8")
    return out


def save_selection(sel: Selection, out: Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(asdict(sel), indent=1), encoding="utf-8")
    return out
