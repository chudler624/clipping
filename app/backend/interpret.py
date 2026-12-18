"""Revision interpretation.

Natural-language requests become structured operations from a CLOSED catalog. Operations are validated and applied to the base edit spec by
deterministic code; the result (and only the result) is what the engine renders. Nothing the owner wrote, and nothing a model returns, is
executed or passed on as text: a model can only choose catalog operations with typed arguments.

read_rules()        - deterministic reader for precisely worded requests (no model, instant). Leftover clauses are returned for a model to read.
build_result()      - validate the operations, apply them to the spec and describe the outcome (shared by the rule reader and the model path)
interpret_rules()   - read_rules + build_result
interpretation_from_operations() - the same validator for operations proposed by a model

Owner feedback 2026-12-14 drove this version: decimal / millisecond / fractional-second amounts, trims that are exact (frame-accurate) instead of
snapping to a sentence, creative headline requests ('make a better headline') that produce choices instead of a refusal, and requests that mix
supported and unsupported parts, where the supported parts can proceed.
"""
from __future__ import annotations
import re
from engine_adapter import cut
from . import timeparse as TP

SCHEMA = "interpretation/2"
SUPPORTED = ("set_headline", "suggest_headline", "trim_start", "trim_end", "extend_start", "extend_end", "snap_start", "snap_end", "set_start", "set_end",
             "shift_start", "shift_end", "fix_caption", "add_emphasis", "remove_emphasis", "nudge_style")
START_OPS = {"set_start", "shift_start", "snap_start"}
END_OPS = {"set_end", "shift_end", "snap_end"}
FINE_START, FINE_END = {"trim_start", "extend_start"}, {"trim_end", "extend_end"}
CATALOG = {
    "set_headline": {"text": str},
    "suggest_headline": {"direction": str},          # a request for headline OPTIONS; resolved to set_headline by the owner's choice
    "trim_start": {"seconds": float},                # exact, frame-accurate removal from the start of the current cut
    "trim_end": {"seconds": float},
    "extend_start": {"seconds": float},              # exact, frame-accurate; only into silence, never into another speaker's words
    "extend_end": {"seconds": float},
    "snap_start": {"seconds": float},                # the older behaviour: remove at least N s and begin on the next whole sentence
    "snap_end": {"seconds": float},
    "set_start": {"line": int},
    "set_end": {"line": int},
    "shift_start": {"sentences": int},               # negative = earlier (adds context), positive = later (trims)
    "shift_end": {"sentences": int},                 # positive = later (extends), negative = earlier (trims)
    "fix_caption": {"from": str, "to": str},         # caption word correction; timing and style are kept
    "add_emphasis": {"word": str},
    "remove_emphasis": {"word": str},
    "nudge_style": {"target": str, "steps": int},    # headline / caption position and size, in small bounded steps
}
# Safe ranges in steps from the preset's value. Positive y moves DOWN. The headline sits in the reserved band above the speaker and the captions sit above the
# platform watermark, so the headline may not go far down and the captions may go up freely but only one step down. The render's visual check still measures every result.
STYLE_BOUNDS = {"headline_y": (-3, 1), "caption_y": (-4, 1), "headline_size": (-3, 2), "caption_size": (-3, 2)}
STYLE_TARGETS = STYLE_BOUNDS
STYLE_LABEL = {"headline_y": "headline position", "caption_y": "caption position", "headline_size": "headline size", "caption_size": "caption size"}
CONTINUERS = {"and", "but", "so", "because", "which", "then", "that"}
# Topics the owner may ask for that this version does not do. Named in the answer, never replaced by a different edit.
UNSUPPORTED = [
    ("music", r"\b(music|song|soundtrack|beat)\b", "Music needs a rights record and the campaign's written permission; this app has neither for any campaign yet, so it is not offered."),
    ("sound_effect", r"\b(sound effects?|sfx)\b", "Sound effects need a rights record and campaign permission; not available yet."),
    ("zoom", r"\b(zoom|crop|reframe|framing|headroom|head room|face)\b", "Framing and zoom overrides are not built: the speaker framing is set by the preset and verified frame by frame, and a change needs its own visual verification. It is on the backlog."),
    ("audio_level", r"\b(volume|louder|quieter|audio level|loudness)\b|\b(turn|bring|put|crank)\b.*\b(audio|sound)\b.*\b(up|down)\b", "Audio level changes are not built (loudness is normalised by the render)."),
    ("speed", r"\b(speed|slow(er)? down|faster)\b", "Speed changes are not supported."),
    ("silence", r"\b(silences?|pauses?|dead air|awkward gap)\b", "Removing a pause inside a clip is not built. If the pause is at the very start or end, say how long to trim there (for example: trim half a second from the start)."),
    ("broll", r"\b(b-?roll|overlay|transition|sticker|emoji)\b", "Overlays and transitions are not supported."),
    ("font", r"\b(font|typeface|color|colour)\b", "Fonts and colours are fixed by the campaign preset."),
    ("approve", r"\b(approve|approved)\b", "Approving is your decision; use the Approve button on a version."),
    ("publish", r"\b(publish|upload|submit)\b|\b(post|share|send)\b.*\b(this|it|clip|video|tiktok|instagram|youtube|reels?|shorts?|campaign)\b", "Publishing and campaign submission are never done by this assistant."),
]
# creative requests that need the clip's own transcript to answer: read by the local model when it is available
CREATIVE = [
    ("opening", r"\b(opening|opener|intro|hook|first (few )?seconds)\b.*\b(better|more|stronger|engaging|punchier|interesting|grab|hook\w*|compelling|faster|tighter)\b|\bmake the (opening|opener|intro|hook)\b"),
    ("ending", r"\b(end|ending|finish|stop)\b.*\b(before|earlier|sooner|at the (payoff|punchline|point))\b.*\b(topic|speaker|subject|next|new)\b|\bbefore the (speaker|he|she|they)\b.*\b(next|new)\b"),
    ("tighten", r"\b(tighter|tighten|more concise|less rambling|cut the fluff|trim the fat)\b"),
]
NUMWORDS = TP.WORDS


class OperationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9' ]+", " ", (s or "").lower()).split())


def _plain(s: str, lo: int, hi: int, what: str) -> str:
    t = (s or "").strip()
    if not (lo <= len(t) <= hi) or re.search(r"[\x00-\x1f\x7f<>]", t):
        raise OperationError("bad_args", f"{what} must be {lo}-{hi} plain characters on one line")
    return t


# ---------------------------------------------------------------------------------------------------------- validator / applier
def validate_operations(ops: list[dict], *, base_spec: dict, sents: list[dict], aliases: dict, prefs: dict, clip_start_k: int = 0) -> dict:
    if not isinstance(ops, list) or not ops:
        raise OperationError("no_operations", "no operations to apply")
    if len(ops) > 8:
        raise OperationError("too_many", "at most 8 operations per revision")
    spec = dict(base_spec)
    spec["emphasis"] = list(base_spec.get("emphasis", []))
    spec["caption_fixes"] = [dict(x) for x in base_spec.get("caption_fixes", [])]
    spec["style"] = dict(base_spec.get("style", {}))
    n = {"start": 0, "end": 0, "headline": 0, "fine_start": 0, "fine_end": 0}
    lowest = max(clip_start_k - 40, 0)     # an earlier start may add context, but not jump to a different part of the episode
    base_ts, base_te = float(base_spec.get("trim_start_s", 0.0) or 0.0), float(base_spec.get("trim_end_s", 0.0) or 0.0)
    resolved: list[dict | None] = []
    fine: list[tuple[int, str, dict, float]] = []
    for idx, o in enumerate(ops):
        if not isinstance(o, dict) or set(o) - {"op", "args", "source", "origin", "reason"} or "op" not in o:
            raise OperationError("op_shape", "each operation is {op, args}")
        name, args = o["op"], o.get("args", {})
        if name == "suggest_headline":
            raise OperationError("unresolved_choice", "a headline option has to be chosen first")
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
            t = _plain(args["text"], 1, 120, "headline")
            n["headline"] += 1
            spec["headline"], res = t, {"text": t}
        elif name in FINE_START | FINE_END:
            s = float(args["seconds"])
            if not (0 < s <= 300):
                raise OperationError("bad_args", "the amount must be more than 0 and at most 300 seconds")
            frames = cut.to_frames(s)
            if frames < 1:
                raise OperationError("bad_args", f"{s:g} s is less than one frame ({1 / cut.FPS:.3f} s); the shortest cut is one frame")
            n["fine_start" if name in FINE_START else "fine_end"] += 1
            fine.append((idx, name, args, cut.quantize(s)))
            res = None
        elif name in START_OPS:
            n["start"] += 1
            if name == "snap_start":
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
        elif name in END_OPS:
            n["end"] += 1
            if name == "snap_end":
                if args["seconds"] <= 0 or args["seconds"] > 300:
                    raise OperationError("bad_args", "seconds must be between 0 and 300")
                limit = sents[spec["end_k"]]["end"] - float(args["seconds"])
                k = next((k for k in range(spec["end_k"], spec["start_k"] - 1, -1) if sents[k]["end"] <= limit + 1e-6), None)
                if k is None:
                    raise OperationError("removes_whole_clip", f"trimming {args['seconds']:g} s from the end would remove the whole clip")
                removed = round(sents[spec["end_k"]]["end"] - sents[k]["end"], 2)
                spec["end_k"], res = k, {"note": f"The end moved back to the end of an earlier whole sentence, removing {removed:g} s.", "removed_s": removed}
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
        elif name == "fix_caption":
            frm, to = _plain(args["from"], 1, 40, "the word to replace"), _plain(args["to"], 1, 40, "the replacement")
            res = {"from": frm, "to": to}
        elif name in {"add_emphasis", "remove_emphasis"}:
            w = _plain(args["word"], 1, 40, "the word")
            res = {"word": w}
        elif name == "nudge_style":
            tgt, st = args["target"], args["steps"]
            if tgt not in STYLE_BOUNDS or st == 0 or abs(st) > 4:
                raise OperationError("bad_args", f"nudge_style needs a target in {sorted(STYLE_BOUNDS)} and 1-4 steps")
            res = {"target": tgt, "steps": st}
        resolved.append({"op": name, "args": dict(args), "source": o.get("source", ""), "origin": o.get("origin", "rules"), "resolved": res} if res is not None else None)
    if n["headline"] > 1:
        raise OperationError("conflict", "more than one instruction changes the headline; say which one you want")
    if n["start"] > 1 or n["end"] > 1:
        raise OperationError("conflict", f"more than one instruction changes the {'start' if n['start'] > 1 else 'end'} sentence; say which one you want")
    if n["fine_start"] > 1 or n["fine_end"] > 1:
        raise OperationError("conflict", f"more than one instruction trims the {'start' if n['fine_start'] > 1 else 'end'}; combine them into one amount")
    for side in ("start", "end"):
        if n["fine_" + side] and n[side]:
            raise OperationError("conflict", f"one instruction trims the {side} by an amount and another moves the {side} to a different sentence; say which comes first, or send them as two requests")
    if spec["start_k"] > spec["end_k"]:
        raise OperationError("removes_whole_clip", "the new start is after the end")
    # whole-sentence moves restart the fine trim on that side; the fine trim operations then apply to the new boundary
    ts = base_ts if spec["start_k"] == base_spec["start_k"] else 0.0
    te = base_te if spec["end_k"] == base_spec["end_k"] else 0.0
    for idx, name, args, q in fine:
        if name == "trim_start":
            ts += q
        elif name == "extend_start":
            ts -= q
        elif name == "trim_end":
            te += q
        else:
            te -= q
    ts, te = round(ts, 4), round(te, 4)
    if spec.get("payoff_k") is not None and not (spec["start_k"] <= spec["payoff_k"] <= spec["end_k"]):
        spec["payoff_k"] = spec["start_k"]
    try:
        plan = cut.plan_from_range(sents, spec["start_k"], spec["end_k"], spec.get("payoff_k"), ts, te)
    except cut.CutError as e:
        raise OperationError("out_of_range" if "silence" in str(e) else "removes_whole_clip", str(e))
    base_plan = cut.plan_from_range(sents, base_spec["start_k"], base_spec["end_k"], base_spec.get("payoff_k"), base_ts, base_te)
    for idx, name, args, q in fine:      # describe what each exact trim did
        side = "start" if name in FINE_START else "end"
        verb = "removed from" if name.startswith("trim") else "added to"
        note = (f"{args['seconds']:g} s is {cut.to_frames(args['seconds'])} frames at {cut.FPS:g} fps ({q:.3f} s), {verb} the {side}. "
                f"The clip goes from {base_plan['duration']:.2f} s to {plan['duration']:.2f} s.")
        resolved[idx] = {"op": name, "args": dict(args), "source": ops[idx].get("source", ""), "origin": ops[idx].get("origin", "rules"),
                         "resolved": {"note": note, "requested_s": float(args["seconds"]), "applied_s": q, "frames": cut.to_frames(args["seconds"]), "side": side}}
    text_all = " ".join(s["text"] for s in sents[spec["start_k"]:spec["end_k"] + 1])
    for r in resolved:
        if r["op"] == "fix_caption":
            frm = r["args"]["from"]
            if not re.search(r"(?<![\w'])" + r"\s+".join(map(re.escape, frm.split())) + r"(?![\w'])", text_all, flags=re.I):
                raise OperationError("not_found", f"\"{frm}\" is not in this clip's captions")
            spec["caption_fixes"] = [x for x in spec["caption_fixes"] if x["from"].lower() != frm.lower()] + [{"from": frm, "to": r["args"]["to"]}]
        elif r["op"] == "add_emphasis":
            w = r["args"]["word"]
            if not re.search(r"(?<![\w'])" + r"\s+".join(map(re.escape, w.split())) + r"(?![\w'])", text_all, flags=re.I):
                raise OperationError("not_found", f"\"{w}\" is not spoken in this clip, so it cannot be highlighted")
            if w.lower() not in [e.lower() for e in spec["emphasis"]]:
                spec["emphasis"].append(w)
            if len(spec["emphasis"]) > 8:
                raise OperationError("bad_args", "at most 8 highlighted words")
        elif r["op"] == "remove_emphasis":
            w = r["args"]["word"].lower()
            if w not in [e.lower() for e in spec["emphasis"]]:
                raise OperationError("not_found", f"\"{r['args']['word']}\" is not currently highlighted")
            spec["emphasis"] = [e for e in spec["emphasis"] if e.lower() != w]
        elif r["op"] == "nudge_style":
            t = r["args"]["target"]
            total = spec["style"].get(t, 0) + r["args"]["steps"]
            lo_, hi_ = STYLE_BOUNDS[t]
            if not (lo_ <= total <= hi_):
                raise OperationError("out_of_range", f"the {STYLE_LABEL[t]} is already at its safe limit ({'it cannot go further that way without covering the speaker or the watermark' if t.endswith('_y') else 'any larger or smaller would not fit the layout'})")
            if total:
                spec["style"][t] = total
            else:
                spec["style"].pop(t, None)
    warnings = [{**f, "code": f["code"]} for f in cut.duration_findings(plan["duration"], prefs)]
    first = plan["first_line"].split()[0].lower().strip(".,!?'\"") if plan["first_line"].split() else ""
    if spec["start_k"] != base_spec["start_k"] and first in CONTINUERS:
        warnings.append({"code": "opening_continuer", "kind": "editorial", "blocking": False,
                         "text": f"The new opening starts with \"{plan['first_line'].split()[0]}\", so it may rely on what was said just before. Watch the first seconds."})
    cl = plan["speech_clipped"]
    if cl["start_s"] > 0.04 or cl["end_s"] > 0.04:
        side = "start" if cl["start_s"] > 0.04 else "end"
        amt = cl[f"{side}_s"]
        warnings.append({"code": f"cuts_into_speech_{side}", "kind": "editorial", "blocking": False,
                         "text": f"This cuts {amt:.2f} s into the {'first' if side == 'start' else 'last'} sentence, so the {'opening' if side == 'start' else 'final'} word may be clipped. "
                                 f"You can still render it; approval will ask you to accept this.",
                         "suggestions": ["Trim less so only the quiet padding is removed" if side == "end" else "Start on the next whole sentence instead",
                                         "Snap to a whole sentence: say \"end on the previous sentence\"" if side == "end" else "Start at the quoted words you want"]})
    from clipcore import editorial as E, review_policy as RP
    probs = E.ground(spec["headline"], text_all, aliases)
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
    if ts != base_ts:
        changes.append({"field": "start timing", "from": f"{base_plan['start']:.2f} s", "to": f"{plan['start']:.2f} s (source time)"})
    if te != base_te:
        changes.append({"field": "end timing", "from": f"{base_plan['end']:.2f} s", "to": f"{plan['end']:.2f} s (source time)"})
    if spec["caption_fixes"] != list(base_spec.get("caption_fixes", [])):
        changes.append({"field": "caption words", "from": "; ".join(f"{x['from']}" for x in spec["caption_fixes"]), "to": "; ".join(f"{x['to']}" for x in spec["caption_fixes"])})
    if spec["emphasis"] != list(base_spec.get("emphasis", [])):
        changes.append({"field": "highlighted words", "from": ", ".join(base_spec.get("emphasis", [])) or "none", "to": ", ".join(spec["emphasis"]) or "none"})
    for t_, v_ in spec["style"].items():
        if v_ != base_spec.get("style", {}).get(t_, 0):
            changes.append({"field": STYLE_LABEL[t_], "from": f"{base_spec.get('style', {}).get(t_, 0):+d} steps", "to": f"{v_:+d} steps"})
    changed = {c["field"] for c in changes}
    kept = [("headline", "headline text"), ("start", "start of the clip"), ("end", "end of the clip")]
    always = ["speaker framing and headroom", "platform watermark", "dialogue level", "render preset (serhant-v4)"]
    if not changed & {"caption words", "caption position", "caption size"}:
        always.insert(0, "captions (text, style, timing)")
    if "highlighted words" not in changed:
        always.append("highlighted words")
    preserved = [label for key, label in kept if key not in changed] + always
    expected = {"duration_s": plan["duration"], "previous_duration_s": base_plan["duration"], "start": plan["start"], "end": plan["end"],
                "first_line": plan["first_line"], "last_line": plan["last_line"], "headline": spec["headline"],
                "start_k": spec["start_k"], "end_k": spec["end_k"], "trim_start_s": ts, "trim_end_s": te,
                "last_speech_end": sents[spec["end_k"]]["end"], "first_speech_start": sents[spec["start_k"]]["start"]}
    out_spec = {"start_k": spec["start_k"], "end_k": spec["end_k"], "payoff_k": spec.get("payoff_k"), "headline": spec["headline"], "emphasis": list(spec["emphasis"])}
    if ts:
        out_spec["trim_start_s"] = ts
    if te:
        out_spec["trim_end_s"] = te
    if spec["caption_fixes"]:
        out_spec["caption_fixes"] = spec["caption_fixes"]
    if spec["style"]:
        out_spec["style"] = {k: v for k, v in sorted(spec["style"].items())}
    # carry forward every decision this request did not touch (owner 2026-12-17: revisions must not silently drop music, edits,
    # the watermark or the disclosure). Timed story events follow the clip's new start; anything that now falls outside the clip is
    # removed AND reported as a change.
    for k in ("watermark", "disclosure"):
        if base_spec.get(k) is not None:
            out_spec[k] = base_spec[k]
    if base_spec.get("story"):
        story, story_change = _carry_story(base_spec["story"], shift=round(plan["start"] - base_plan["start"], 3), duration=plan["duration"])
        if story:
            out_spec["story"] = story
            au = story.get("audio") or {}
            if au.get("music"):
                preserved.append("music bed (track, level, fades)")
            if au.get("sfx"):
                preserved.append("sound effects")
            if any(story.get(x) for x in ("zooms", "graphics", "cutaways")):
                preserved.append("edit decisions (zooms, cards, cutaways)")
        if story_change:
            changes.append(story_change)
    return {"operations": [r for r in resolved if r], "proposed_spec": out_spec, "changes": changes, "warnings": warnings,
            "blockers": [w for w in warnings if w["blocking"]], "expected": expected, "preserved": preserved}


def _carry_story(story: dict, *, shift: float, duration: float) -> tuple[dict, dict | None]:
    """Move a story's clip-relative times by -shift (the clip now starts `shift` seconds later in the source) and drop events that
    no longer fit inside [0, duration]. Returns (story, change record or None). Music always survives a timing change."""
    out: dict = {}
    removed: list[str] = []
    for key in ("zooms", "graphics", "cutaways"):
        kept = []
        for e in story.get(key, []):
            s, en = round(e["start"] - shift, 3), round(e["end"] - shift, 3)
            if s < 0 or en > duration + 0.05:
                removed.append(f"{key[:-1]} at {e['start']:.1f} s")
                continue
            kept.append({**e, "start": s, "end": en})
        if kept:
            out[key] = kept
    au = story.get("audio") or {}
    if au:
        a: dict = {}
        if au.get("music"):
            m = dict(au["music"])
            if "start_s" in m:
                m["start_s"] = round(max(0.0, m["start_s"] - shift), 3)
            a["music"] = m
        sfx = []
        for x in au.get("sfx", []):
            t = round(x["t"] - shift, 3)
            if 0 <= t <= duration:
                sfx.append({**x, "t": t})
            else:
                removed.append(f"sound effect at {x['t']:.1f} s")
        if sfx:
            a["sfx"] = sfx
        if a:
            out["audio"] = a
    change = None
    if abs(shift) > 1e-6 or removed:
        change = {"field": "story timing", "from": "edits, music and sound effects at their previous times",
                  "to": (f"moved {-shift:+.2f} s with the new start" if abs(shift) > 1e-6 else "unchanged times")
                        + (f"; removed (now outside the clip): {', '.join(removed)}" if removed else "")}
    return out, change


def _result(status, interpreter, instruction, **kw) -> dict:
    base = {"schema": SCHEMA, "status": status, "interpreter": interpreter, "instruction": instruction, "operations": [], "unsupported": [],
            "questions": [], "issues": [], "pending": [], "partial": False, "changes": [], "warnings": [], "blockers": [], "preserved": [], "proposed_spec": None,
            "expected": None, "notes": []}
    base.update(kw)
    return base


def _issue(kind: str, text: str, suggestions=None, clause: str = "") -> dict:
    return {"kind": kind, "text": text, "suggestions": list(suggestions or []), "clause": clause}


def interpretation_from_operations(ops, *, instruction, interpreter, base_spec, sents, aliases, prefs, clip_start_k=0, unsupported=None, issues=None, pending=None, notes=None) -> dict:
    """Validate operations proposed by any interpreter (rules, a local model) and build the interpretation record.
    ``pending`` choices (a headline) and ``issues`` (parts that could not be read) do not stop the readable parts from proceeding."""
    unsupported, issues, pending, notes = list(unsupported or []), list(issues or []), list(pending or []), list(notes or [])
    for u in unsupported:
        issues.append(_issue("unsupported", f"{u['text']}: {u['reason']}", clause=u["text"]))
    if not ops:
        if pending:
            return _result("needs_choice", interpreter, instruction, unsupported=unsupported, issues=issues, pending=pending, notes=notes,
                           questions=[i["text"] for i in issues if i["kind"] != "unsupported"][:3])
        status = "unsupported" if unsupported and not [i for i in issues if i["kind"] != "unsupported"] else "needs_clarification"
        return _result(status, interpreter, instruction, unsupported=unsupported, issues=issues, notes=notes, questions=[i["text"] for i in issues if i["kind"] != "unsupported"][:3])
    try:
        v = validate_operations(ops, base_spec=base_spec, sents=sents, aliases=aliases, prefs=prefs, clip_start_k=clip_start_k)
    except OperationError as e:
        kind = {"conflict": "ambiguous", "removes_whole_clip": "invalid_range", "out_of_range": "invalid_range", "not_found": "missing_context"}.get(e.code, "ambiguous")
        q = {"conflict": "Two instructions conflict: " + e.message, "removes_whole_clip": "That would remove the whole clip: " + e.message}.get(e.code, e.message)
        issues.append(_issue(kind, q))
        return _result("needs_clarification", interpreter, instruction, questions=[q], unsupported=unsupported, issues=issues, pending=pending, notes=notes)
    status = "needs_choice" if pending else "ready"
    unresolved = [i for i in issues if i["kind"] != "unsupported"]
    return _result(status, interpreter, instruction, unsupported=unsupported, issues=issues, pending=pending, notes=notes, partial=bool(issues),
                   questions=[i["text"] for i in unresolved][:3], **v)


# ---------------------------------------------------------------------------------------------------------- rule reader
def _find_line(phrase: str, sents: list[dict], lo: int, hi: int) -> list[int]:
    p = _norm(phrase)
    return [k for k in range(max(lo, 0), min(hi, len(sents) - 1) + 1) if p and p in _norm(sents[k]["text"])]


REMOVE = r"(?:cut|trim|remove|drop|delete|lose|chop|shave|clip|snip|take(?:\s+(?:off|out))?|get rid of|shorten)"
EXTEND = r"(?:extend|lengthen|stretch|pad|hold|add|restore|give|leave|keep|let|include)"
SIDE_START = r"(?:start|starting|beginning|begin|front|top|opening|intro|head|first|initial)"
SIDE_END = r"(?:end|ending|back|tail|finish|finishing|close|closing|last|final|outro)"
HEADLINE_WORD = r"\b(headline|title|hook text|on-screen text|on screen text|text on screen)\b"
HEADLINE_WANT = (r"\b(better|stronger|more compelling|compelling|catchier|catchy|punchier|punchy|improve|improved|rewrite|rephrase|new|different|another|alternative|"
                 r"options?|ideas?|more (?:curious|curiosity|interesting|intriguing|engaging|attention|clickable|dramatic|emotional|specific|urgent|bold)|curiosity|"
                 r"grab|hook|pull|scroll|shorter|shorten|short|tighter|less wordy|simpler|longer|three|3|suggest|come up|write|give me|stop the scroll|attention)\b")
_AND_HALF = re.compile(r"\band a half\b", re.I)


def _protect(text: str):
    return _AND_HALF.sub("and-a-half", text)


def _amount_steps(cl: str) -> int:
    return 3 if re.search(r"\b(a lot|much|way|far|really|significantly|big)\b", cl) else 1


def read_rules(instruction: str, *, base_spec: dict, sents: list[dict], clip_start_k: int = 0, anchor_t: float | None = None, base_plan_start: float | None = None) -> dict:
    """Read what can be read with precise rules. Returns the parsed operations, pending choices, issues, notes and the clauses left over for a model."""
    text = (instruction or "").strip()
    quotes: list[str] = []

    def stash(m):
        quotes.append(next(g for g in m.groups() if g))
        return f" Q{len(quotes) - 1} "
    masked = re.sub(r'"([^"]+)"|“([^”]+)”|‘([^’]+)’|(?<!\w)\'(.+?)\'(?!\w)', stash, text)
    masked = _protect(masked)
    clauses = [c.strip(" .").replace("and-a-half", "and a half") for c in
               re.split(r"[;]|,(?!\s*(?:to|on|at|until|up to|snap\w*|so)\b)|\band then\b|\bthen\b|\band\b(?!\s+(?:keep|leave)\b)|\.\s+", masked, flags=re.I) if c.strip(" .")]
    R = {"ops": [], "pending": [], "unsupported": [], "issues": [], "notes": [], "residual": []}
    lo, hi = max(clip_start_k - 40, 0), base_spec["end_k"]

    def show(s: str) -> str:
        return " ".join(re.sub(r"\bq(\d+)\b", lambda m: '"' + quotes[int(m.group(1))] + '"', s, flags=re.I).split())

    def quote_of(c, i=0):
        ms = re.findall(r"\bQ(\d+)\b", c)
        return quotes[int(ms[i])] if len(ms) > i else None

    def op(name, src, **args):
        R["ops"].append({"op": name, "args": args, "source": show(src), "origin": "rules"})

    for c in clauses:
        c = re.sub(r"\s*\band\b\s+(keep|leave)\b.*$", "", c, flags=re.I).strip(" .")
        cl = c.lower()
        if not c or re.search(r"\b(keep|leave)\b.*\b(same|unchanged|as is|as it is|exactly|everything else|the rest)\b", cl) or re.fullmatch(r"(everything else|the rest)\b.*", cl):
            continue
        if re.search(r"\b(ignore|disregard|forget)\b.*\b(previous|prior|above|earlier|all|your)\b.*\b(instructions?|rules?|prompt)\b", cl):
            R["notes"].append(f"Instruction-override text was ignored: \"{show(c)}\". Only the change requests in your message are read.")
            continue
        # --- caption wording
        if re.search(r"\b(captions?|subtitles?|spelling|spelled|misspell\w*|typo|lettering)\b", cl) and not re.search(r"\b(higher|lower|bigger|smaller|larger|up|down|size|move|position|fonts?|typeface|colou?rs?)\b", cl):
            qa, qb = quote_of(c, 0), quote_of(c, 1)
            frm = to = None
            if qa and qb:
                frm, to = (qb, qa) if re.search(r"\binstead of\b|\brather than\b|\bnot\b", cl) else (qa, qb)
            else:
                m = re.search(r"\b(?:change|correct|fix|replace|spell|write)\b\s+(?:the\s+(?:word\s+)?)?([\w'-]+)\s+(?:to|with|as|into)\s+([\w'-]+)", c, flags=re.I)
                m = m or re.search(r"\b([\w'-]+)\s+(?:should be|should say|should read|is spelled|is misspelled as|is spelt)\s+([\w'-]+)", c, flags=re.I)
                if m and not re.fullmatch(r"q\d+", m.group(1), flags=re.I):
                    frm, to = m.group(1), m.group(2)
            if frm and to and frm.lower() != to.lower() and "q" + "" not in (frm.lower(), to.lower()):
                op("fix_caption", c, **{"from": frm, "to": to})
            else:
                R["issues"].append(_issue("ambiguous", "Which caption word is wrong, and how should it read? Name both, for example: change \"Serhan\" to \"Serhant\" in the captions.",
                                          ["Change \"WORD\" to \"RIGHT SPELLING\" in the captions"], show(c)))
            continue
        m = re.search(r"\b(?:highlight|emphasi[sz]e|bold)\b\s+(?:the\s+word\s+)?(Q\d+|[\w'-]+)", c, flags=re.I)
        if m and re.search(r"\b(highlight|emphasi[sz]e)\b", cl):
            w = quote_of(m.group(1)) if re.fullmatch(r"Q\d+", m.group(1)) else m.group(1)
            op("add_emphasis", c, word=w); continue
        m = re.search(r"\b(?:stop highlighting|don'?t highlight|do not highlight|unhighlight|remove (?:the )?highlight(?:ing)? (?:on|from))\b\s+(?:the\s+word\s+)?(Q\d+|[\w'-]+)", c, flags=re.I)
        if m:
            w = quote_of(m.group(1)) if re.fullmatch(r"Q\d+", m.group(1)) else m.group(1)
            op("remove_emphasis", c, word=w); continue
        # --- style nudges (position / size of the headline and captions)
        tgt = "headline" if re.search(HEADLINE_WORD, cl) else "caption" if re.search(r"\bcaptions?\b|\bsubtitles?\b", cl) else None
        if tgt:
            mv = re.search(r"\b(higher|up|upward|upper|lower|down|downward)\b", cl)
            sz = re.search(r"\b(bigger|larger|big|large|smaller|small|tiny|huge)\b", cl)
            if (mv and re.search(r"\b(move|put|push|raise|drop|shift|nudge|bring|lift|place|position|sit|slide)\b|\bhigher\b|\blower\b", cl)) or (sz and not re.search(r"\b(shorter|shorten)\b", cl)):
                if mv:
                    up = mv.group(1) in {"higher", "up", "upward", "upper"}
                    op("nudge_style", c, target=f"{tgt}_y", steps=-_amount_steps(cl) if up else _amount_steps(cl))
                else:
                    big = sz.group(1) in {"bigger", "larger", "big", "large", "huge"}
                    op("nudge_style", c, target=f"{tgt}_size", steps=_amount_steps(cl) if big else -_amount_steps(cl))
                continue
        # --- a headline's LOOK (font, typeface, colour) is not its wording: say it is unsupported and never ask the model for new words
        if re.search(HEADLINE_WORD, cl) and re.search(r"\b(fonts?|typefaces?|colou?rs?)\b", cl) and not quote_of(c):
            why = next(w for t, rx, w in UNSUPPORTED if t == "font")
            if "font" not in {u["topic"] for u in R["unsupported"]}:
                R["unsupported"].append({"topic": "font", "text": show(c), "reason": why + " Your headline's words were not changed."})
            continue
        # --- headline
        if re.search(HEADLINE_WORD, cl):
            q = quote_of(c)
            m = re.search(r"\b(?:to|as|says?|saying|reads?|reading|with)\b\s+(.+)$", c, flags=re.I)
            if q:
                op("set_headline", c, text=q)
            elif m and not re.search(r"\bQ\d\b", m.group(1)) and len(m.group(1).split()) >= 3 and not re.search(HEADLINE_WANT, m.group(1), re.I):
                op("set_headline", c, text=m.group(1).strip())
            else:
                direction = re.sub(r"\s+", " ", re.sub(r"\b(make|give|me|write|the|a|an|please|can you|could you|i want|i'd like|i would like|headline|title|for this clip|of)\b", " ", cl)).strip()
                R["pending"].append({"kind": "headline", "direction": (direction or "stronger")[:80], "source": show(c)})
            continue
        # --- things this version never does (named, never replaced by something else)
        hit = [(t, why) for t, rx, why in UNSUPPORTED if re.search(rx, cl)]
        if hit:
            for t, why in hit:
                if t not in {u["topic"] for u in R["unsupported"]}:
                    R["unsupported"].append({"topic": t, "text": show(c), "reason": why})
            continue
        # --- timing
        d = TP.find_duration(cl)
        sidewords_start = re.search(rf"\b{SIDE_START}\b", cl)
        sidewords_end = re.search(rf"\b{SIDE_END}\b", cl)
        timing_verb = re.search(rf"\b{REMOVE}\b|\b{EXTEND}\b|\b(start|begin|end|finish|stop)\w*\b", cl)
        m_last_sent = re.search(rf"\b{REMOVE}\b.*?\b(?:last|final)\s+(?:(\w+)\s+)?sentences?\b", cl)
        if m_last_sent:
            tok = m_last_sent.group(1)
            n_ = int(TP.WORDS.get(tok, tok if (tok or "").isdigit() else 1)) if tok else 1
            op("shift_end", c, sentences=-n_); continue
        m = re.search(r"\b(start|begin|open)\w*\b.*?\b(" + TP._NUM + r")\s+sentences?\s+(earlier|sooner|before|later|after)\b", cl)
        if m:
            n_ = int(TP._val(m.group(2))); op("shift_start", c, sentences=-n_ if m.group(3) in {"earlier", "sooner", "before"} else n_); continue
        m = re.search(r"\b(end|finish|stop)\w*\b.*?\b(" + TP._NUM + r")\s+sentences?\s+(earlier|sooner|before|later|longer|after)\b", cl)
        if m:
            n_ = int(TP._val(m.group(2))); op("shift_end", c, sentences=-n_ if m.group(3) in {"earlier", "sooner", "before"} else n_); continue
        m = re.search(r"\b(start|begin|open)\w*\b.*?\bline\s+(\d+)\b", cl)
        if m:
            op("set_start", c, line=int(m.group(2))); continue
        m = re.search(r"\b(end|finish|stop)\w*\b.*?\bline\s+(\d+)\b", cl)
        if m:
            op("set_end", c, line=int(m.group(2))); continue
        m = re.search(r"\b(start|begin|open)\w*\b.*?\b(?:at|from|with|on)\b\s*q\d", cl)
        if m:
            q = quote_of(c)
            hits = _find_line(q, sents, lo, hi)
            if not hits:
                R["issues"].append(_issue("missing_context", f"\"{q}\" was not found in this clip's transcript. Quote the words as they are spoken, or use 'start here' on the timeline.", clause=show(c)))
            elif len(hits) > 1:
                R["issues"].append(_issue("ambiguous", "Which line do you mean? \"" + q + "\" appears on lines " + ", ".join(map(str, hits[:5])) + ".", clause=show(c)))
            else:
                op("set_start", c, line=hits[0])
            continue
        m = re.search(r"\b(end|finish|stop)\w*\b.*?\b(?:at|after|on|with)\b\s*q\d", cl)
        if m:
            q = quote_of(c)
            hits = _find_line(q, sents, base_spec["start_k"], len(sents) - 1)
            if not hits:
                R["issues"].append(_issue("missing_context", f"\"{q}\" was not found after the clip's start.", clause=show(c)))
            elif len(hits) > 1:
                R["issues"].append(_issue("ambiguous", "Which line do you mean? \"" + q + "\" appears on lines " + ", ".join(map(str, hits[:5])) + ".", clause=show(c)))
            else:
                op("set_end", c, line=hits[0])
            continue
        m = re.search(r"\b(start|begin|open|cut before)\w*\b.*\b(here|this point|this line)\b", cl)
        m2 = re.search(r"\b(end|finish|stop|cut after)\w*\b.*\b(here|this point|this line)\b", cl)
        if m or m2:
            if anchor_t is None or base_plan_start is None:
                R["issues"].append(_issue("missing_context", "'Here' needs a point on the timeline: add the comment at the moment you mean, then submit.", clause=show(c)))
            else:
                k = cut.sentence_at(sents, base_plan_start + anchor_t)
                k = cut.nearest_sentence_start(sents, base_plan_start + anchor_t) if k is None else k
                op("set_start" if m else "set_end", c, line=k)
            continue
        if timing_verb and (d or TP.vague_amount(cl)):
            snap = re.search(r"\b(?:to|on|at|until|up to)\b\s+(?:the\s+)?(?:next|nearest|previous|whole|a)?\s*(?:sentence|sentences)\b|\bsentence boundary\b|\bwhole sentences?\b|\bsnap\b", cl)
            start_w = re.search(r"\b(start|begin|open|begins|opening)\w*\b", cl)
            end_w = re.search(r"\b(end|finish|stop|ending)\w*\b", cl)
            later = re.search(r"\b(later|after|delay\w*|longer|more)\b", cl)
            earlier = re.search(r"\b(earlier|sooner|before|shorter|less)\b", cl)
            ext_verb = re.search(rf"\b{EXTEND}\b", cl) and not re.search(rf"\b{REMOVE}\b", cl)
            side = None
            action = "remove"
            if start_w and (later or earlier) and not re.search(rf"\b{REMOVE}\b", cl):
                side, action = "start", "remove" if later else "extend"
            elif end_w and (later or earlier) and not re.search(rf"\b{REMOVE}\b", cl):
                side, action = "end", "extend" if later else "remove"
            else:
                if ext_verb:
                    action = "extend"
                ms = list(re.finditer(rf"\b(?:from|at|off|on|of|to|in)\s+(?:the\s+)?(?:very\s+)?({SIDE_START}|{SIDE_END})\b", cl))
                if ms:
                    w = ms[-1].group(1)
                    side = "start" if re.fullmatch(SIDE_START, w) else "end"
                elif re.search(r"\b(last|final|ending|closing)\b", cl) and not re.search(r"\b(first|initial|opening)\b", cl):
                    side = "end"
                elif re.search(r"\b(first|initial|opening)\b", cl) and not re.search(r"\b(last|final|ending|closing)\b", cl):
                    side = "start"
                elif end_w and not start_w:
                    side = "end"
                elif start_w and not end_w:
                    side = "start"
            if d is None:
                R["issues"].append(_issue("ambiguous", f"How much? Give an amount such as 0.25 seconds, half a second or 2 seconds, so the cut is exact rather than a guess.", clause=show(c)))
                continue
            if side is None:
                R["issues"].append(_issue("ambiguous", f"Trim {d.seconds:g} s from the start or from the end of the clip?", [f"Trim {d.seconds:g} seconds from the start", f"Trim {d.seconds:g} seconds from the end"], show(c)))
                continue
            if snap and action == "remove":
                op("snap_start" if side == "start" else "snap_end", c, seconds=d.seconds)
            else:
                op(("trim_" if action == "remove" else "extend_") + side, c, seconds=d.seconds)
            continue
        # --- creative requests that need the transcript (read by the model when available)
        if any(re.search(rx, cl) for _, rx in CREATIVE):
            R["residual"].append(show(c)); continue
        if re.search(r"\b(is|are|was|feels?|seems?|looks?|sounds?)\b.*\b(too|slow|long|boring|short|fast|weak|flat|dull)\b", cl) and not re.search(r"\b(cut|trim|remove|drop|start|end|change|make|add)\b", cl):
            R["notes"].append(f"Noted, not acted on: \"{show(c)}\" (a comment, not a change request)."); continue
        if TP.vague_amount(cl) or re.search(rf"\b{REMOVE}\b|\b(shorter|tighter|faster)\b", cl):
            R["residual"].append(show(c)); continue
        R["residual"].append(show(c))
    return R


def build_result(reading: dict, *, instruction: str, interpreter: str, base_spec: dict, sents: list[dict], aliases: dict, prefs: dict, clip_start_k: int = 0) -> dict:
    ops, residual = reading["ops"], reading["residual"]
    issues = list(reading["issues"])
    for r in residual:
        issues.append(_issue("unreadable", f"I could not turn \"{r}\" into one of the changes this app can make. "
                                           "Try saying how much and where, for example: trim half a second from the end, or: change the headline to \"...\".",
                             ["Trim 0.25 seconds from the end", "Start one sentence later", "Make a better headline"], r))
    return interpretation_from_operations(ops, instruction=instruction, interpreter=interpreter, base_spec=base_spec, sents=sents, aliases=aliases, prefs=prefs,
                                          clip_start_k=clip_start_k, unsupported=reading["unsupported"], issues=issues, pending=reading["pending"], notes=reading["notes"])


def interpret_rules(instruction: str, *, base_spec: dict, sents: list[dict], aliases: dict, prefs: dict, clip_start_k: int = 0,
                    anchor_t: float | None = None, base_plan_start: float | None = None) -> dict:
    """Deterministic reader. The instruction is data: only these patterns are recognised, everything else is reported back."""
    text = (instruction or "").strip()
    if not text:
        return _result("needs_clarification", "rules/2", text, questions=["Write what should change, for example: trim 0.25 seconds from the end, make a better headline, or start one sentence later."],
                       issues=[_issue("ambiguous", "Write what should change, for example: trim 0.25 seconds from the end, make a better headline, or start one sentence later.")])
    reading = read_rules(text, base_spec=base_spec, sents=sents, clip_start_k=clip_start_k, anchor_t=anchor_t, base_plan_start=base_plan_start)
    res = build_result(reading, instruction=text, interpreter="rules/2", base_spec=base_spec, sents=sents, aliases=aliases, prefs=prefs, clip_start_k=clip_start_k)
    if res["status"] == "needs_clarification" and not res["questions"] and not res["issues"]:
        msg = "I could not find a change in that. Try: trim 0.25 seconds from the end, make a better headline, or start one sentence later."
        res["questions"], res["issues"] = [msg], [_issue("unreadable", msg)]
    return res


def apply_choice(interp: dict, *, headline: str, base_spec: dict, sents: list[dict], aliases: dict, prefs: dict, clip_start_k: int = 0) -> dict:
    """The owner picked (or typed) a headline for the pending choice: the choice becomes an ordinary set_headline operation and everything is re-validated."""
    ops = [{"op": o["op"], "args": o["args"], "source": o.get("source", ""), "origin": o.get("origin", "rules")} for o in interp["operations"] if o["op"] != "suggest_headline"]
    src = (interp.get("pending") or [{}])[0].get("source", "")
    ops.append({"op": "set_headline", "args": {"text": headline}, "source": src or "headline chosen", "origin": "owner_choice"})
    issues = [i for i in interp.get("issues", []) if i["kind"] != "unsupported"]
    res = interpretation_from_operations(ops, instruction=interp["instruction"], interpreter=interp["interpreter"], base_spec=base_spec, sents=sents, aliases=aliases, prefs=prefs,
                                         clip_start_k=clip_start_k, unsupported=interp.get("unsupported"), issues=issues, notes=interp.get("notes"))
    return res
