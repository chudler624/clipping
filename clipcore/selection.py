"""Uniform selection runner: every arm picks from the same candidate pool through the same output contract.

Arms: A random-eligible, C basic prompt, D skill pack (local model), E skill pack (Sonnet). Arms B (OpusClip) and
F (proven moments) enter the benchmark from outside the pool (see locate.py). Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Callable

from . import gates
from .llm import LLMResult

RUBRIC_DIMENSIONS = ["hook", "comprehension", "coherence", "curiosity", "emotion", "audience", "specificity",
                     "payoff", "context", "truthfulness", "shareability", "transformation"]
CLASH_MARGIN_S = 2.0  # Clipsmith drops moments that overlap or sit within ~1 s; keep a 2 s margin
CONTEXT_WORDS = 40
RANK_EXTRA = 3  # models rank k+3; code keeps the top k that share no footage


def list_size(k: int, pool_n: int) -> int:
    return min(pool_n, k + RANK_EXTRA)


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
    """The candidate block, identical for every arm. It lists which candidates overlap in time: a mechanical fact
    (not editorial judgment) that every arm needs to satisfy the no-shared-footage rule."""
    parts = []
    for c in pool:
        ov = [o.id for o in pool if o.id != c.id and clash(c, o)]
        parts.append(f"[id {c.id}] {_mmss(c.start)}-{_mmss(c.end)} ({c.end - c.start:.0f}s)"
                     + (f"  OVERLAPS WITH: {', '.join(map(str, ov))}" if ov else "") + "\n"
                     f"BEFORE: {_tail(c.before, CONTEXT_WORDS) or '(start of episode)'}\n"
                     f"CLIP: {c.text}\n"
                     f"AFTER: {_head(c.after, CONTEXT_WORDS) or '(end of episode)'}")
    return "\n\n".join(parts)


def clash(a: Candidate, b: Candidate) -> bool:
    """True if two moments share footage or are closer than the render margin."""
    return a.start < b.end + CLASH_MARGIN_S and b.start < a.end + CLASH_MARGIN_S


# ------------------------------------------------------------------------------------------- random arm
def pick_random(pool: list[Candidate], k: int, seed: int, *, min_s: float, max_s: float, episode: str) -> Selection:
    ok_pool = sorted((c for c in pool if gates.eligible(c, min_s, max_s)), key=lambda c: c.id)
    order = ok_pool[:]
    random.Random(seed).shuffle(order)
    chosen: list[Candidate] = []
    for c in order:
        if len(chosen) == k:
            break
        if not any(clash(c, o) for o in chosen):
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
    m = list_size(k, len(pool))
    if mode == "basic":
        system = (pack / "basic.md").read_text(encoding="utf-8").replace("{k}", str(k)).replace("{m}", str(m)).strip()
    elif mode == "skilled":
        system = ((pack / "rubric.md").read_text(encoding="utf-8") + "\n\n" +
                  (pack / "knowledge.md").read_text(encoding="utf-8")).replace("{k}", str(k)).replace(
                      "{m}", str(m)).strip()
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
        user.append(f"Return exactly {m} ranked picks (best first). Reply with the JSON object only.")
    return system, "\n\n".join(user)


def output_schema(mode: str, ids: list[int], k: int) -> dict:
    """JSON schema for Ollama's `format` constraint (ids restricted to the pool). Validation is separate."""
    idp = {"type": "integer", "enum": list(ids)}
    verdicts = {"type": "array", "maxItems": len(ids), "items": {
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


def parse_verdicts(obj: dict, ids: set[int], mode: str, required: "set[int] | None" = None) -> list[dict]:
    """Verdicts for a subset of ids are fine unless listed in ``required``. Duplicates keep the first verdict."""
    vs = obj.get("verdicts")
    if not isinstance(vs, list):
        raise SelectionError("missing 'verdicts' list")
    out, seen = [], set()
    for v in vs:
        if not isinstance(v, dict) or not _is_int(v.get("id")) or v["id"] not in ids:
            raise SelectionError(f"verdict with unknown id {v.get('id') if isinstance(v, dict) else v!r}")
        if v["id"] in seen:
            continue
        seen.add(v["id"])
        out.append({"id": v["id"], "gate_pass": bool(v.get("gate_pass", True)),
                    "gate_failed": str(v.get("gate_failed", "")), "score_1_10": v.get("score_1_10"),
                    "reason": str(v.get("reason", ""))})
    missing = sorted((required if required is not None else set()) - seen)
    if missing:
        raise SelectionError(f"missing verdict for id {missing[0]}" +
                             (f" (and {len(missing) - 1} more)" if len(missing) > 1 else ""))
    return out


def parse_selection(text: str, pool_ids: set[int], k: int, mode: str) -> tuple[list[dict], list[dict]]:
    """Validate a model answer holding exactly ``k`` ranked picks (the runner passes the ranked-list size)."""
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
    verdicts = (parse_verdicts(obj, pool_ids, mode, required={p["id"] for p in picks})
                if mode == "skilled" else [])
    return sorted(picks, key=lambda p: p.get("rank", 0) if _is_int(p.get("rank")) else 0), verdicts


def select_from_ranked(picks: list[dict], verdicts: list[dict], by_id: dict, k: int) -> tuple[list[dict], dict]:
    """Deterministic mechanics, identical for every arm: walk the model's ranking, keep the first ``k`` picks that
    share no footage with an earlier keeper, preferring picks whose gates passed. Failing picks fill in only if too
    few pass (flagged ``gate_fill``). Returns (kept with ranks renumbered, {"overlap": [...], "gate": [...]})."""
    passed = {v["id"]: v["gate_pass"] for v in verdicts}
    dropped: dict = {"overlap": [], "gate": []}
    kept: list[dict] = []

    def take(candidates: list[dict], fill: bool) -> None:
        for p in candidates:
            if len(kept) == k:
                return
            if any(clash(by_id[p["id"]], by_id[q["id"]]) for q in kept):
                if p["id"] not in dropped["overlap"]:
                    dropped["overlap"].append(p["id"])
                continue
            kept.append({**p, "gate_fill": True} if fill else dict(p))

    take([p for p in picks if passed.get(p["id"], True)], fill=False)
    failing = [p for p in picks if not passed.get(p["id"], True)]
    take(failing, fill=True)
    dropped["gate"] = [p["id"] for p in failing if p["id"] not in {q["id"] for q in kept}]
    for r, p in enumerate(kept):
        p["rank"] = r + 1
    return kept, dropped


def _norm(t: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", t.lower().replace("\u2011", "-")).split())


def quote_check(picks: list[dict], by_id: dict) -> tuple[int, int, list]:
    """How many rubric evidence quotes appear verbatim (normalized) in the candidate's text or context."""
    found = total = 0
    missing = []
    for p in picks:
        c = by_id[p["id"]]
        hay = _norm(f"{c.before} {c.text} {c.after}")
        for dim, e in (p.get("rubric") or {}).items():
            total += 1
            if _norm(str(e.get("quote", ""))) and _norm(str(e["quote"])) in hay:
                found += 1
            else:
                missing.append((p["id"], dim, e.get("quote", "")))
    return found, total, missing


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
               "timings": r.timings, "usd": r.usd, "done_reason": r.done_reason, "raw": r.text}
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


def sequence(pool: list[Candidate], order: str) -> list[Candidate]:
    """The pool (original candidates) in a named presentation order: ``chrono`` (default), ``reversed`` or
    ``shuffle-<seed>``. Models favour early-listed candidates (measured: docs/16), so arms can vote across orders."""
    chrono = sorted(pool, key=lambda c: (c.start, c.id))
    if order == "chrono":
        return chrono
    if order == "reversed":
        return chrono[::-1]
    if re.fullmatch(r"shuffle-\d+", order):
        seq = list(chrono)
        random.Random(int(order.split("-")[1])).shuffle(seq)
        return seq
    raise ValueError(f"unknown presentation order {order!r}: use 'chrono', 'reversed' or 'shuffle-<seed>'")


def _run_in_order(arm, mode, call, pool, brief, k, pack, episode, retries, batch_size, min_s, max_s, with_schema,
                  order: str) -> Selection:
    """Show the pool in ``order`` with neutral ids, run the arm, and map every id back to the original ids."""
    seq = sequence(pool, order)
    shown = [replace(c, id=i + 1) for i, c in enumerate(seq)]              # neutral ids 1..N in presentation order
    back = {i + 1: c.id for i, c in enumerate(seq)}                          # shown id -> original id
    sel = _run_arm_shown(arm, mode, call, shown, brief, k, pack, episode, retries, batch_size, min_s, max_s,
                         with_schema)
    m = lambda i: back[i]  # noqa: E731
    for p in sel.picks:
        p["id"] = m(p["id"])
    for v in sel.verdicts:
        v["id"] = m(v["id"])
    st = sel.settings
    if "dropped" in st:
        st["dropped"] = {kind: [m(i) for i in ids] for kind, ids in st["dropped"].items()}
    if "deterministic_flags" in st:
        st["deterministic_flags"] = {str(m(int(i))): f for i, f in st["deterministic_flags"].items()}
    if "quote_check" in st:
        st["quote_check"]["missing"] = [(m(i), d, q) for i, d, q in st["quote_check"]["missing"]]
    st["id_alias"] = {str(i): back[i] for i in sorted(back)}
    st["order"] = order
    return sel


def run_arm(arm: str, mode: str, call, pool: list[Candidate], brief: str, k: int, pack: Path, episode: str = "",
            retries: int = 2, batch_size: int = 30, min_s: float = 20, max_s: float = 60,
            with_schema: bool = False, orders: "tuple[str, ...]" = ("chrono",)) -> Selection:
    """Show the pool with neutral sequential ids (Clipsmith numbers candidates by heuristic score, which would
    otherwise leak into every model's choice), run the arm, and map all ids back. With several ``orders`` the arm runs
    once per presentation order and the results are combined by vote (``vote_orders``) to cancel position bias."""
    for o in orders:
        sequence([], o)  # validates the names early
    if tuple(orders) == ("chrono",):
        return _run_in_order(arm, mode, call, pool, brief, k, pack, episode, retries, batch_size, min_s, max_s,
                             with_schema, "chrono")
    runs = [_run_in_order(arm, mode, call, pool, brief, k, pack, episode, retries, batch_size, min_s, max_s,
                          with_schema, o) for o in orders]
    return vote_orders(runs, pool, k, min_s=min_s, max_s=max_s)


def vote_orders(runs: list[Selection], pool: list[Candidate], k: int, *, min_s: float, max_s: float) -> Selection:
    """Combine per-order selections (ids already original). Rank by number of orders that picked a candidate, then by
    summed rank points, then by earlier start (deterministic); keep the first ``k`` that share no footage with an
    earlier keeper. If any order failed, the whole arm fails: nothing is filled in by guesswork."""
    base = runs[0]
    calls = [c for r in runs for c in r.calls]
    failed = [r for r in runs if not r.ok]
    settings = dict(base.settings)
    settings["orders"] = [{"name": r.settings.get("order"), "ok": r.ok, "picks": [p["id"] for p in r.picks]} for r in runs]
    if failed:
        err = "; ".join(f"order {r.settings.get('order')}: {r.error}" for r in failed)
        return Selection(base.arm, base.episode, [], [], settings, calls, False, err)
    by_id = {c.id: c for c in pool}
    votes: dict[int, int] = {}
    points: dict[int, int] = {}
    best: dict[int, tuple[int, dict, list]] = {}
    for r in runs:
        for rank, p in enumerate(r.picks):
            votes[p["id"]] = votes.get(p["id"], 0) + 1
            points[p["id"]] = points.get(p["id"], 0) + (k - rank)
            if p["id"] not in best or rank < best[p["id"]][0]:
                best[p["id"]] = (rank, p, r.verdicts)
    ranked = sorted(votes, key=lambda i: (-votes[i], -points[i], by_id[i].start))
    kept, overlap = [], []
    for i in ranked:
        if len(kept) == k:
            break
        if any(clash(by_id[i], by_id[q["id"]]) for q in kept):
            overlap.append(i)
            continue
        kept.append(dict(best[i][1]))
    for rank, p in enumerate(kept):
        p["rank"] = rank + 1
        p["votes"] = votes[p["id"]]
    sets = [set(p["id"] for p in r.picks) for r in runs]
    pairs = [(a, b) for n, a in enumerate(sets) for b in sets[n + 1:]]
    agreement = sum(len(a & b) / len(a | b) if a | b else 1.0 for a, b in pairs) / len(pairs)
    settings.update({"votes": {str(i): votes[i] for i in ranked}, "order_agreement": round(agreement, 3),
                     "dropped": {"overlap": overlap, "gate": []}, "shortfall": k - len(kept),
                     "deterministic_flags": {str(p["id"]): f for p in kept
                                             if (f := gates.failures(by_id[p["id"]], min_s, max_s))}})
    settings.pop("id_alias", None)
    settings.pop("order", None)
    if "quote_check" in base.settings:
        found, total, missing = quote_check(kept, by_id)
        settings["quote_check"] = {"found": found, "total": total, "missing": missing}
    verdicts = sorted({v["id"]: v for r in runs for v in r.verdicts}.values(), key=lambda v: v["id"])
    return Selection(base.arm, base.episode, kept, verdicts, settings, calls, True, None)


def _run_arm_shown(arm: str, mode: str, call, pool: list[Candidate], brief: str, k: int, pack: Path, episode: str,
                   retries: int, batch_size: int, min_s: float, max_s: float, with_schema: bool) -> Selection:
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
            # Finalists: up to batch_size candidates, gate-passing first, then by score; failing ones only top up the
            # round so the final call always has room to choose (it still prefers gate-passing picks).
            ranked_ids = sorted(scored, key=lambda i: (not scored[i][0], -scored[i][1], i))
            keep = sorted(ranked_ids[:batch_size])
            finalists = [by_id[i] for i in keep]
            settings["finalists"] = len(finalists)
        system, user = build_prompt(mode, pack, finalists, brief, k, min_s=min_s, max_s=max_s)
        ids = {c.id for c in finalists}
        m = list_size(k, len(finalists))
        settings["prompt_hash"] = hashlib.sha256((system + "\n" + user).encode()).hexdigest()[:12]
        ranked_picks, verdicts = _ask(call, system, user, lambda t: parse_selection(t, ids, m, mode), retries,
                                      "select", calls, output_schema(mode, sorted(ids), m), with_schema)
        kept, dropped = select_from_ranked(ranked_picks, verdicts, by_id, k)
        settings.update({"ranked_requested": m, "dropped": dropped, "shortfall": k - len(kept)})
        flags = {str(p["id"]): f for p in kept if (f := gates.failures(by_id[p["id"]], min_s, max_s))}
        settings["deterministic_flags"] = flags  # recorded for analysis; never changes the picks
        if mode == "skilled":
            found, total, missing = quote_check(kept, by_id)
            settings["quote_check"] = {"found": found, "total": total, "missing": missing}
        return Selection(arm, episode, kept, verdicts, settings, calls, True, None)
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
