"""Revision interpretation.

Natural-language comments become structured operations from a CLOSED catalog. Operations are then validated and applied to the base
edit spec by deterministic code; the result (and only the result) is what the engine renders. Nothing the owner wrote, and nothing a
model returns, is ever executed or passed on as text: a model can only choose catalog operations with typed arguments.

interpret_rules()   - deterministic parser for common phrasings (no model, instant)
interpretation_from_operations() - the same validator for operations proposed by a model
"""
from __future__ import annotations
import re
from engine_adapter import cut

SCHEMA = "interpretation/1"
SUPPORTED = ("set_headline", "trim_start", "trim_end", "set_start", "set_end", "shift_start", "shift_end")
START_OPS, END_OPS = {"trim_start", "set_start", "shift_start"}, {"trim_end", "set_end", "shift_end"}
CATALOG = {
    "set_headline": {"text": str},
    "trim_start": {"seconds": float},
    "trim_end": {"seconds": float},
    "set_start": {"line": int},
    "set_end": {"line": int},
    "shift_start": {"sentences": int},      # negative = earlier (adds context), positive = later (trims)
    "shift_end": {"sentences": int},        # positive = later (extends), negative = earlier (trims)
}
CONTINUERS = {"and", "but", "so", "because", "which", "then", "that"}
# Topics the owner may ask for that this version does not do. Named in the answer, never replaced by a different edit.
UNSUPPORTED = [
    ("music", r"\b(music|song|soundtrack|beat)\b", "Music needs a rights record and the campaign's permission; not available yet."),
    ("sound_effect", r"\b(sound effects?|sfx)\b", "Sound effects are not available yet."),
    ("caption_text", r"\b(spelling|typo|misspell\w*|caption (word|text)|fix the caption\w*|subtitle)\b", "Caption word corrections are planned for the Review Studio MVP but are not built yet."),
    ("zoom", r"\b(zoom|crop|reframe|framing|headroom|face)\b", "Framing and zoom changes are planned; not built yet."),
    ("caption_style", r"\b(caption (position|size|style|color|colour)|font|move (the )?captions?)\b", "Caption style changes are planned; not built yet."),
    ("audio_level", r"\b(volume|louder|quieter|audio level|loudness)\b|\b(turn|bring|put|crank)\b.*\b(audio|sound)\b.*\b(up|down)\b", "Audio level changes are not available yet."),
    ("speed", r"\b(speed|slow(er)? down|faster)\b", "Speed changes are not supported."),
    ("silence", r"\b(silences?|pauses?|dead air)\b", "Pause removal is not available yet."),
    ("broll", r"\b(b-?roll|overlay|transition|sticker|emoji)\b", "Overlays and transitions are not supported."),
    ("approve", r"\b(approve|approved)\b", "Approving is your decision; use the Approve button on a version."),
    ("publish", r"\b(publish|post|upload|submit)\b", "Publishing and campaign submission are never done by this assistant."),
]
NUMWORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen twenty".split())}
NUMWORDS["twenty"] = 20
NUM = r"(\d+(?:\.\d+)?|" + "|".join(k for k in NUMWORDS if k != "zero") + r")"


class OperationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


def _num(tok: str) -> float:
    return float(tok) if re.match(r"^\d", tok) else float(NUMWORDS[tok.lower()])


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9' ]+", " ", (s or "").lower()).split())


# ---------------------------------------------------------------------------------------------------------- validator / applier
def validate_operations(ops: list[dict], *, base_spec: dict, sents: list[dict], aliases: dict, prefs: dict, clip_start_k: int = 0) -> dict:
    if not isinstance(ops, list) or not ops:
        raise OperationError("no_operations", "no operations to apply")
    if len(ops) > 6:
        raise OperationError("too_many", "at most 6 operations per revision")
    spec = dict(base_spec)
    touched_start = touched_end = touched_headline = 0
    lowest = max(clip_start_k - 40, 0)     # an earlier start may add context, but not jump to a different part of the episode
    resolved = []
    for o in ops:
        if not isinstance(o, dict) or set(o) - {"op", "args", "source"} or "op" not in o:
            raise OperationError("op_shape", "each operation is {op, args}")
        name, args = o["op"], o.get("args", {})
        if name not in CATALOG:
            raise OperationError("unknown_op", f"'{name}' is not a supported operation")
        schema = CATALOG[name]
        if not isinstance(args, dict) or set(args) != set(schema):
            raise OperationError("bad_args", f"{name} takes exactly {sorted(schema)}")
        for k, typ in schema.items():
            v = args[k]
            if typ is float and (isinstance(v, bool) or not isinstance(v, (int, float))):
                raise OperationError("bad_args", f"{name}.{k} must be a number")
            if typ is int and (isinstance(v, bool) or not isinstance(v, int)):
                raise OperationError("bad_args", f"{name}.{k} must be an integer")
            if typ is str and not isinstance(v, str):
                raise OperationError("bad_args", f"{name}.{k} must be text")
        res: dict = {}
        if name == "set_headline":
            t = args["text"].strip()
            if not (1 <= len(t) <= 120) or re.search(r"[\x00-\x1f\x7f]", t):
                raise OperationError("bad_args", "headline must be 1-120 characters on one line")
            touched_headline += 1
            spec["headline"], res = t, {"text": t}
        elif name in START_OPS:
            touched_start += 1
            if name == "trim_start":
                if args["seconds"] <= 0 or args["seconds"] > 300:
                    raise OperationError("bad_args", "seconds must be between 0 and 300")
                try:
                    r = cut.snap_start_forward(sents, spec["start_k"], float(args["seconds"]), spec["end_k"])
                except cut.CutError as e:
                    raise OperationError("removes_whole_clip", str(e))
                spec["start_k"], res = r["start_k"], {"note": r["note"], "removed_s": r["removed_s"]}
            elif name == "set_start":
                k = args["line"]
                if not (lowest <= k <= spec["end_k"]):
                    raise OperationError("out_of_range", f"line {k} is outside this clip's neighbourhood (lines {lowest}-{spec['end_k']})")
                spec["start_k"], res = k, {"note": f"starts on transcript line {k}"}
            else:
                k = spec["start_k"] + args["sentences"]
                if args["sentences"] == 0 or not (lowest <= k <= spec["end_k"]):
                    raise OperationError("out_of_range", f"shifting the start by {args['sentences']} sentence(s) leaves the transcript or the clip")
                spec["start_k"], res = k, {"note": f"start moved {abs(args['sentences'])} sentence(s) {'earlier' if args['sentences'] < 0 else 'later'}"}
        else:
            touched_end += 1
            if name == "trim_end":
                if args["seconds"] <= 0 or args["seconds"] > 300:
                    raise OperationError("bad_args", "seconds must be between 0 and 300")
                limit = sents[spec["end_k"]]["end"] - float(args["seconds"])
                k = next((k for k in range(spec["end_k"], spec["start_k"] - 1, -1) if sents[k]["end"] <= limit + 1e-6), None)
                if k is None:
                    raise OperationError("removes_whole_clip", f"trimming {args['seconds']:g} s from the end would remove the whole clip")
                removed = round(sents[spec["end_k"]]["end"] - sents[k]["end"], 2)
                spec["end_k"], res = k, {"note": f"A cut ends on a whole sentence, so the requested {args['seconds']:g} s became {removed:g} s.", "removed_s": removed}
            elif name == "set_end":
                k = args["line"]
                if not (spec["start_k"] <= k < len(sents)):
                    raise OperationError("out_of_range", f"line {k} is before the clip's start or outside the transcript")
                spec["end_k"], res = k, {"note": f"ends on transcript line {k}"}
            else:
                k = spec["end_k"] + args["sentences"]
                if args["sentences"] == 0 or not (spec["start_k"] <= k < len(sents)):
                    raise OperationError("out_of_range", f"shifting the end by {args['sentences']} sentence(s) leaves the transcript or the clip")
                spec["end_k"], res = k, {"note": f"end moved {abs(args['sentences'])} sentence(s) {'earlier' if args['sentences'] < 0 else 'later'}"}
        resolved.append({"op": name, "args": dict(args), "source": o.get("source", ""), "resolved": res})
    if touched_headline > 1:
        raise OperationError("conflict", "more than one instruction changes the headline; say which one you want")
    if touched_start > 1:
        raise OperationError("conflict", "more than one instruction changes the start; say which one you want")
    if touched_end > 1:
        raise OperationError("conflict", "more than one instruction changes the end; say which one you want")
    if spec["start_k"] > spec["end_k"]:
        raise OperationError("removes_whole_clip", "the new start is after the end")
    if spec.get("payoff_k") is not None and not (spec["start_k"] <= spec["payoff_k"] <= spec["end_k"]):
        spec["payoff_k"] = spec["start_k"]
    plan = cut.plan_from_range(sents, spec["start_k"], spec["end_k"], spec.get("payoff_k"))
    warnings = [{**f, "code": f["code"]} for f in cut.duration_findings(plan["duration"], prefs)]
    first = plan["first_line"].split()[0].lower().strip(".,!?'\"") if plan["first_line"].split() else ""
    if spec["start_k"] != base_spec["start_k"] and first in CONTINUERS:
        warnings.append({"code": "opening_continuer", "kind": "editorial", "blocking": False,
                         "text": f"The new opening starts with \"{plan['first_line'].split()[0]}\", so it may rely on what was said just before. Watch the first seconds."})
    text = " ".join(s["text"] for s in sents[spec["start_k"]:spec["end_k"] + 1])
    from clipcore import editorial as E, review_policy as RP
    probs = E.ground(spec["headline"], text, aliases)
    if probs:
        warnings.append({"code": "headline_not_grounded", "kind": "campaign_rule", "blocking": True,
                         "text": "The headline makes a claim the clip's own words do not support: " + "; ".join(probs)[:200]})
    for d in RP._text_defects(plan["first_line"], plan["last_line"]):
        warnings.append({"code": d["code"], "kind": "editorial", "blocking": True, "text": d["detail"]})
    changes = []
    if spec["headline"] != base_spec["headline"]:
        changes.append({"field": "headline", "from": base_spec["headline"], "to": spec["headline"]})
    if spec["start_k"] != base_spec["start_k"]:
        changes.append({"field": "start", "from": sents[base_spec["start_k"]]["text"], "to": sents[spec["start_k"]]["text"]})
    if spec["end_k"] != base_spec["end_k"]:
        changes.append({"field": "end", "from": sents[base_spec["end_k"]]["text"], "to": sents[spec["end_k"]]["text"]})
    base_plan = cut.plan_from_range(sents, base_spec["start_k"], base_spec["end_k"], base_spec.get("payoff_k"))
    kept = [("headline", "headline text"), ("start", "start of the clip"), ("end", "end of the clip")]
    changed = {c["field"] for c in changes}
    preserved = [label for key, label in kept if key not in changed] + ["captions (text, style, timing)", "speaker framing and headroom", "platform watermark",
                                                                          "audio levels", "render preset (serhant-v4)", "emphasis words"]
    expected = {"duration_s": plan["duration"], "previous_duration_s": base_plan["duration"], "start": plan["start"], "end": plan["end"],
                "first_line": plan["first_line"], "last_line": plan["last_line"], "headline": spec["headline"],
                "start_k": spec["start_k"], "end_k": spec["end_k"]}
    return {"operations": resolved, "proposed_spec": {"start_k": spec["start_k"], "end_k": spec["end_k"], "payoff_k": spec.get("payoff_k"),
                                                       "headline": spec["headline"], "emphasis": list(spec.get("emphasis", []))},
            "changes": changes, "warnings": warnings, "blockers": [w for w in warnings if w["blocking"]], "expected": expected, "preserved": preserved}


def _result(status, interpreter, instruction, **kw) -> dict:
    base = {"schema": SCHEMA, "status": status, "interpreter": interpreter, "instruction": instruction, "operations": [], "unsupported": [],
            "questions": [], "changes": [], "warnings": [], "blockers": [], "preserved": [], "proposed_spec": None, "expected": None, "notes": []}
    base.update(kw)
    return base


def interpretation_from_operations(ops, *, instruction, interpreter, base_spec, sents, aliases, prefs, clip_start_k=0, unsupported=None) -> dict:
    """Validate operations proposed by any interpreter (rules, a local model) and build the interpretation record."""
    try:
        v = validate_operations(ops, base_spec=base_spec, sents=sents, aliases=aliases, prefs=prefs, clip_start_k=clip_start_k)
    except OperationError as e:
        q = {"conflict": "Two instructions conflict: " + e.message, "removes_whole_clip": "That would remove the whole clip: " + e.message}.get(e.code, e.message)
        return _result("needs_clarification", interpreter, instruction, questions=[q], unsupported=unsupported or [])
    return _result("ready", interpreter, instruction, unsupported=unsupported or [], **v)


# ---------------------------------------------------------------------------------------------------------- rule parser
def _find_line(phrase: str, sents: list[dict], lo: int, hi: int) -> list[int]:
    p = _norm(phrase)
    return [k for k in range(max(lo, 0), min(hi, len(sents) - 1) + 1) if p and p in _norm(sents[k]["text"])]


def interpret_rules(instruction: str, *, base_spec: dict, sents: list[dict], aliases: dict, prefs: dict, clip_start_k: int = 0,
                    anchor_t: float | None = None, base_plan_start: float | None = None) -> dict:
    """Deterministic parser. The instruction is data: only these patterns are recognised, everything else is reported back."""
    text = (instruction or "").strip()
    interp = "rules/1"
    if not text:
        return _result("needs_clarification", interp, text, questions=["Write what should change, for example: cut the first two seconds, or change the headline to \"...\"."])
    quotes: list[str] = []

    def stash(m):
        quotes.append(next(g for g in m.groups() if g))
        return f" Q{len(quotes) - 1} "
    masked = re.sub(r'"([^"]+)"|“([^”]+)”|‘([^’]+)’|(?<!\w)\'(.+?)\'(?!\w)', stash, text)
    clauses = [c.strip(" .") for c in re.split(r"[;,]|\band then\b|\bthen\b|\band\b(?!\s+(?:keep|leave)\b)|\.\s+", masked, flags=re.I) if c.strip(" .")]
    ops, unsupported, questions, notes, commentary = [], [], [], [], []
    lo, hi = max(clip_start_k - 40, 0), base_spec["end_k"]

    def show(s: str) -> str:
        return " ".join(re.sub(r"\bq(\d+)\b", lambda m: '"' + quotes[int(m.group(1))] + '"', s, flags=re.I).split())

    def quote_of(c):
        m = re.search(r"\bQ(\d+)\b", c)
        return quotes[int(m.group(1))] if m else None

    for c in clauses:
        c = re.sub(r"\s*\band\b\s+(keep|leave)\b.*$", "", c, flags=re.I).strip(" .")
        cl = c.lower()
        if not c or re.search(r"\b(keep|leave)\b.*\b(same|unchanged|as is|exactly)\b", cl) or re.fullmatch(r"(everything else|the rest)\b.*", cl):
            continue
        matched = False
        if re.search(r"\b(ignore|disregard|forget)\b.*\b(previous|prior|above|earlier|all|your)\b.*\b(instructions?|rules?|prompt)\b", cl):
            notes.append(f"Instruction-override text was ignored: \"{show(c)}\". Only the change requests in your message are read.")
            continue
        if re.search(r"\b(headline|title)\b", cl):
            matched = True
            q = quote_of(c)
            m = re.search(r"\b(?:to|as|says?|saying|with)\b\s+(.+)$", c, flags=re.I)
            if q:
                ops.append({"op": "set_headline", "args": {"text": q}, "source": show(c)})
            elif m and not re.search(r"\bQ\d\b", m.group(1)) and len(m.group(1).split()) >= 2 and not re.search(r"\b(shorter|short|less|punchier|better|stronger)\b", m.group(1), re.I):
                ops.append({"op": "set_headline", "args": {"text": m.group(1).strip()}, "source": show(c)})
            else:
                questions.append("What should the new headline say? I will not invent one: put the exact text in quotes, for example: change the headline to \"...\".")
            continue
        m = re.search(r"\b(?:cut|trim|remove|drop|delete|lose|chop)\b.*?\bfirst\s+" + NUM + r"\s*(?:seconds?|secs?|s)\b", cl)
        if m:
            ops.append({"op": "trim_start", "args": {"seconds": _num(m.group(1))}, "source": show(c)}); continue
        m = re.search(r"\b(?:cut|trim|remove|drop|delete|lose|chop)\b.*?\blast\s+" + NUM + r"\s*(?:seconds?|secs?|s)\b", cl)
        if m:
            ops.append({"op": "trim_end", "args": {"seconds": _num(m.group(1))}, "source": show(c)}); continue
        m = re.search(r"\b(?:cut|trim|remove|drop|delete|lose|chop)\b.*?\b" + NUM + r"\s*(?:seconds?|secs?)\b.*?\b(?:from|off)\s+the\s+(?:start|front|beginning|top|opening)\b", cl)
        if m:
            ops.append({"op": "trim_start", "args": {"seconds": _num(m.group(1))}, "source": show(c)}); continue
        m = re.search(r"\b(?:cut|trim|remove|drop|delete|lose|chop)\b.*?\b" + NUM + r"\s*(?:seconds?|secs?)\b.*?\b(?:from|off)\s+the\s+(?:end|back|tail|ending)\b", cl)
        if m:
            ops.append({"op": "trim_end", "args": {"seconds": _num(m.group(1))}, "source": show(c)}); continue
        m = re.search(r"\b(?:start|begin|open)\w*\b.*?\b" + NUM + r"\s*(?:seconds?|secs?)\s+(?:later|after)\b", cl)
        if m:
            ops.append({"op": "trim_start", "args": {"seconds": _num(m.group(1))}, "source": show(c)}); continue
        m = re.search(r"\b(?:cut|trim|remove|drop|delete|lose|chop)\b.*?\blast\s+(?:" + NUM + r"\s+)?sentences?\b", cl)
        if m:
            ops.append({"op": "shift_end", "args": {"sentences": -(int(_num(m.group(1))) if m.group(1) else 1)}, "source": show(c)}); continue
        m = re.search(r"\b(start|begin|open)\w*\b.*?\b" + NUM + r"\s+sentences?\s+(earlier|sooner|before|later|after)\b", cl)
        if m:
            n = int(_num(m.group(2))); ops.append({"op": "shift_start", "args": {"sentences": -n if m.group(3) in {"earlier", "sooner", "before"} else n}, "source": show(c)}); continue
        m = re.search(r"\b(end|finish|stop)\w*\b.*?\b" + NUM + r"\s+sentences?\s+(earlier|sooner|before|later|longer|after)\b", cl)
        if m:
            n = int(_num(m.group(2))); ops.append({"op": "shift_end", "args": {"sentences": -n if m.group(3) in {"earlier", "sooner", "before"} else n}, "source": show(c)}); continue
        m = re.search(r"\b(start|begin|open)\w*\b.*?\bline\s+(\d+)\b", cl)
        if m:
            ops.append({"op": "set_start", "args": {"line": int(m.group(2))}, "source": show(c)}); continue
        m = re.search(r"\b(end|finish|stop)\w*\b.*?\bline\s+(\d+)\b", cl)
        if m:
            ops.append({"op": "set_end", "args": {"line": int(m.group(2))}, "source": show(c)}); continue
        m = re.search(r"\b(start|begin|open)\w*\b.*?\b(?:at|from|with|on)\b\s*q\d", cl)
        if m:
            matched = True
            q = quote_of(c)
            hits = _find_line(q, sents, lo, hi)
            if not hits:
                questions.append(f"\"{q}\" was not found in this clip's transcript. Quote the words as they are spoken, or use 'start here' on the timeline.")
            elif len(hits) > 1:
                questions.append("Which line do you mean? \"" + q + "\" appears on lines " + ", ".join(map(str, hits[:5])) + ".")
            else:
                ops.append({"op": "set_start", "args": {"line": hits[0]}, "source": show(c)})
            continue
        m = re.search(r"\b(end|finish|stop)\w*\b.*?\b(?:at|after|on|with)\b\s*q\d", cl)
        if m:
            q = quote_of(c)
            hits = _find_line(q, sents, base_spec["start_k"], len(sents) - 1)
            if not hits:
                questions.append(f"\"{q}\" was not found after the clip's start.")
            elif len(hits) > 1:
                questions.append("Which line do you mean? \"" + q + "\" appears on lines " + ", ".join(map(str, hits[:5])) + ".")
            else:
                ops.append({"op": "set_end", "args": {"line": hits[0]}, "source": show(c)})
            continue
        m = re.search(r"\b(start|begin|open|cut before)\w*\b.*\b(here|this point|this line)\b", cl)
        m2 = re.search(r"\b(end|finish|stop|cut after)\w*\b.*\b(here|this point|this line)\b", cl)
        if m or m2:
            if anchor_t is None or base_plan_start is None:
                questions.append("'Here' needs a point on the timeline: add the comment at the moment you mean, then submit.")
            else:
                src_t = base_plan_start + anchor_t
                k = cut.sentence_at(sents, src_t)
                k = cut.nearest_sentence_start(sents, src_t) if k is None else k
                ops.append({"op": "set_start" if m else "set_end", "args": {"line": k}, "source": show(c)})
            continue
        for topic, rx, why in UNSUPPORTED:
            if re.search(rx, cl):
                if topic not in {u["topic"] for u in unsupported}:
                    unsupported.append({"topic": topic, "text": show(c), "reason": why})
                matched = True
        if not matched and re.search(r"\b(is|are|was|feels?|seems?|looks?|sounds?)\b.*\b(too|slow|long|boring|short|fast|weak|flat|dull)\b", cl) and not re.search(r"\b(cut|trim|remove|drop|start|end|change|make|add)\b", cl):
            commentary.append(show(c)); continue
        if not matched:
            questions.append(f"I could not match \"{show(c)}\" to a change I can make. Supported: trim the start or end, start or end at a line, change the headline.")
    notes += [f"Noted, not acted on: \"{c}\" (a comment, not a change request)." for c in commentary]
    if questions:
        res = _result("needs_clarification", interp, text, questions=questions[:3], unsupported=unsupported,
                      operations=[{"op": o["op"], "args": o["args"], "source": o["source"], "resolved": {}} for o in ops])
    elif not ops:
        res = _result("unsupported" if unsupported else "needs_clarification", interp, text, unsupported=unsupported,
                      questions=[] if unsupported else ["I could not find a change in that. Try: cut the first two seconds, or change the headline to \"...\"."])
    else:
        res = interpretation_from_operations(ops, instruction=text, interpreter=interp, base_spec=base_spec, sents=sents, aliases=aliases, prefs=prefs,
                                             clip_start_k=clip_start_k, unsupported=unsupported)
    res["notes"] = notes
    return res
