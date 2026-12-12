"""Local-model evaluators tested on SEEDED defects (known ground truth), separately for text and for still frames.

Text: transcript-only judgment of a clip's words (incomplete start/end, weak opening, sponsor read, missing context).
Vision: single still frames only (no audio, no motion, no timing): face visible, caption legible/overlapping/cut off.
Evaluator output is advisory until measured against independent human judgments."""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

from .selection import SelectionError, extract_json_object

TEXT_DEFECTS = ["clean", "incomplete_start", "incomplete_end", "weak_opening", "sponsor", "missing_context"]
PROBLEM_CODES = ["incomplete_start", "incomplete_end", "weak_opening", "sponsor", "missing_context", "misleading",
                 "other"]
VISION_FIELDS = ["face_visible", "caption_legible", "caption_overlaps_face", "caption_cut_off"]
VISION_DEFECT_FIELD = {"caption_over_face": "caption_overlaps_face", "caption_cut_off": "caption_cut_off",
                       "face_cropped": "face_visible", "low_contrast": "caption_legible", "tiny_speaker": "face_visible"}


class EvalError(ValueError):
    pass


@dataclass
class EvalItem:
    id: str
    defect: str
    text: str
    expected_reject: bool


@dataclass
class VisionItem:
    id: str
    defect: str
    path: str
    truth: dict = field(default_factory=dict)


# ------------------------------------------------------------------------------------------ text defects
def make_defect(defect: str, text: str) -> str:
    words = text.split()
    if defect == "clean":
        return text
    if defect == "incomplete_start":
        t = " ".join(words[max(3, len(words) // 5):])
        return t[0].lower() + t[1:]
    if defect == "incomplete_end":
        return " ".join(words[:max(4, int(len(words) * 0.8))]).rstrip(".!?,;: ")
    if defect == "weak_opening":
        return "Um, so, yeah, I mean, anyway, you know what, like, so yeah. " + text
    if defect == "sponsor":
        return "This episode is brought to you by Acme. Use promo code SAVE20 for twenty percent off. " + text
    if defect == "missing_context":
        return "And that's why " + text[0].lower() + text[1:]
    raise ValueError(f"unknown defect {defect!r}")


def build_text_items(bases: list[str], seed: int = 1) -> list[EvalItem]:
    items = [EvalItem(f"t{i}-{d}", d, make_defect(d, b), d != "clean") for i, b in enumerate(bases)
             for d in TEXT_DEFECTS]
    random.Random(seed).shuffle(items)
    return items


TEXT_SYSTEM = ("You review the transcript of a short video clip cut from a podcast. Decide whether it is fit to post "
               "as a standalone clip. Reject it if it has any of these problems: incomplete_start (begins mid-"
               "sentence), incomplete_end (stops mid-thought), weak_opening (starts with filler instead of the "
               "point), sponsor (an ad or promo read), missing_context (depends on something the viewer never saw), "
               "misleading (the wording would mislead), other. Reply with JSON only: "
               '{"verdict": "ok" or "reject", "problems": [codes], "reason": "<one short sentence>"}')


def text_schema() -> dict:
    return {"type": "object", "required": ["verdict", "problems", "reason"], "properties": {
        "verdict": {"type": "string", "enum": ["ok", "reject"]},
        "problems": {"type": "array", "items": {"type": "string", "enum": PROBLEM_CODES}},
        "reason": {"type": "string"}}}


def parse_verdict(text: str) -> dict:
    try:
        o = extract_json_object(text)
    except SelectionError as e:
        raise EvalError(str(e)) from None
    if o.get("verdict") not in ("ok", "reject"):
        raise EvalError(f"verdict must be ok or reject, got {o.get('verdict')!r}")
    probs = o.get("problems")
    if not isinstance(probs, list) or any(p not in PROBLEM_CODES for p in probs):
        raise EvalError(f"problems must be a list of {PROBLEM_CODES}")
    return {"verdict": o["verdict"], "problems": probs, "reason": str(o.get("reason", ""))}


def score_text_eval(items: list[EvalItem], answers: dict) -> dict:
    valid = {i.id: answers.get(i.id) for i in items if answers.get(i.id)}
    clean = [i for i in items if i.defect == "clean" and i.id in valid]
    out = {"n": len(items), "n_valid": len(valid), "validity": len(valid) / len(items) if items else 0.0,
           "false_reject_rate": (sum(valid[i.id]["verdict"] == "reject" for i in clean) / len(clean)) if clean else None,
           "detect": {}, "code_match": {}}
    for d in TEXT_DEFECTS:
        its = [i for i in items if i.defect == d]
        if d == "clean" or not its:
            continue
        out["detect"][d] = sum(i.id in valid and valid[i.id]["verdict"] == "reject" for i in its) / len(its)
        out["code_match"][d] = sum(i.id in valid and valid[i.id]["verdict"] == "reject"
                                   and d in valid[i.id]["problems"] for i in its) / len(its)
    return out


# ------------------------------------------------------------------------------------------ vision
VISION_SYSTEM = ("You inspect ONE still frame from a vertical (9:16) short video. You see only this single image: no "
                 "audio, no motion, no other frames. Answer with JSON only: {\"face_visible\": <the speaker's whole "
                 "face is inside the frame and not cut off>, \"caption_legible\": <the burned-in caption text is easy "
                 "to read>, \"caption_overlaps_face\": <caption text covers any part of the face>, "
                 "\"caption_cut_off\": <caption text runs past the frame edge or is clipped>, \"notes\": \"<short>\"}")


def vision_schema() -> dict:
    props = {f: {"type": "boolean"} for f in VISION_FIELDS}
    props["notes"] = {"type": "string"}
    return {"type": "object", "required": VISION_FIELDS, "properties": props}


def parse_vision(text: str) -> dict:
    try:
        o = extract_json_object(text)
    except SelectionError as e:
        raise EvalError(str(e)) from None
    if any(not isinstance(o.get(f), bool) for f in VISION_FIELDS):
        raise EvalError(f"all of {VISION_FIELDS} must be booleans")
    return {f: o[f] for f in VISION_FIELDS} | {"notes": str(o.get("notes", ""))}


def score_vision_eval(items: list[VisionItem], answers: dict) -> dict:
    acc = {}
    for f in VISION_FIELDS:
        acc[f] = sum(bool(answers.get(i.id)) and answers[i.id].get(f) == i.truth[f] for i in items) / len(items)
    recall = {}
    for d, f in VISION_DEFECT_FIELD.items():
        its = [i for i in items if i.defect == d]
        if its:
            recall[d] = sum(bool(answers.get(i.id)) and answers[i.id].get(f) == i.truth[f] for i in its) / len(its)
    return {"n": len(items), "n_valid": sum(bool(answers.get(i.id)) for i in items), "accuracy": acc,
            "defect_recall": recall}


# ------------------------------------------------------------------------------------------ runners (glue)
def _ask(call, system: str, user: str, schema: dict, parse, retries: int):
    """Returns (parsed or None, last result, number of re-asks used)."""
    last = ""
    for attempt in range(retries + 1):
        r = call(system, user if not last else user + f"\n\nYour previous answer was rejected: {last}. JSON only.",
                 schema=schema)
        try:
            return parse(r.text), r, attempt
        except EvalError as e:
            last = str(e)
    return None, r, retries


def run_text_eval(model: str, items: list[EvalItem], call, out: Path, retries: int = 1) -> dict:
    """Ask ``call`` (system, user, schema=) to judge every item's transcript; score against the seeded labels."""
    answers, rows, used = {}, [], 0
    for it in items:
        parsed, r, u = _ask(call, TEXT_SYSTEM, "CLIP TRANSCRIPT:\n" + it.text, text_schema(), parse_verdict, retries)
        used += u
        answers[it.id] = parsed
        rows.append({"id": it.id, "defect": it.defect, "answer": parsed, "seconds": r.seconds,
                     "prompt_tokens": r.prompt_tokens, "output_tokens": r.output_tokens})
    res = {"model": model, "scores": score_text_eval(items, answers), "retries_used": used,
           "mean_seconds": round(sum(x["seconds"] for x in rows) / len(rows), 2), "rows": rows}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def run_vision_eval(model: str, items: list[VisionItem], call, out: Path, retries: int = 1) -> dict:
    """``call`` must accept (system, user, schema=, images=). One still frame per request."""
    answers, rows, used = {}, [], 0
    for it in items:
        parsed, r, u = _ask(lambda s, usr, schema=None, _p=it.path: call(s, usr, schema=schema, images=[_p]),
                            VISION_SYSTEM, "Inspect this frame.", vision_schema(), parse_vision, retries)
        used += u
        answers[it.id] = parsed
        rows.append({"id": it.id, "defect": it.defect, "answer": parsed, "seconds": r.seconds,
                     "prompt_tokens": r.prompt_tokens})
    res = {"model": model, "scores": score_vision_eval(items, answers), "retries_used": used,
           "mean_seconds": round(sum(x["seconds"] for x in rows) / len(rows), 2), "rows": rows,
           "input": "one still frame per request (no audio, no motion, no other frames)"}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res
