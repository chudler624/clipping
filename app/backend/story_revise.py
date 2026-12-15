"""Owner changes to a Story Edit plan: structured operations, a rules reader for plain-English requests, and the pure function that applies them.

Nothing here renders and nothing here approves. Applying operations produces a NEW plan (a new insert-only row, `revision.from_plan_id` points back); the owner then renders it
as a new version. A change is only ever described as *planned* until a render has produced a version that carries it. Every operation is validated against the same rules a
model's plan is held to, and one that would break a rule is refused with the reason (the others still apply). Requests the system cannot map are listed, never dropped silently."""
from __future__ import annotations

import copy
import re

from . import story_catalog as CAT
from . import timeparse as TP

FPS = 30.0
SCHEMA = "story-revision/1"
OPS = ("remove_edit", "move_edit", "set_edit_duration", "framing_intensity", "music_level", "remove_music", "replace_music", "remove_sfx", "sfx_level",
       "leave_ending_clean", "less_busy", "use_figure_instead")
ROUTED = ("clean_revision", "headline_options", "another_treatment")
MUSIC_DB = (-24.0, -6.0)
CUTS = ("source_cutaway", "wide_view")
GRAPHICS = ("stat_chip", "fact_card_cutaway", "location_card")
ZOOMS = ("emphasis_push_in", "gradual_push_in")
PRIORITY = ["source_cutaway", "wide_view", "fact_card_cutaway", "location_card", "stat_chip", "emphasis_push_in", "gradual_push_in"]
KIND_OF = {"music_level": "music_level_db_offset", "framing_intensity": "zoom_factor", "remove_music": "music_off", "remove_sfx": "sfx_off", "leave_ending_clean": "ending_clean"}


def snap(t: float) -> float:
    return round(round(float(t) * FPS) / FPS, 3)


def _edit(plan: dict, eid: str) -> dict | None:
    return next((e for e in plan["edits"] if e["edit_id"] == eid), None)


def _sync_sfx(plan: dict) -> None:
    """A sound accent sits on the start of the edit it belongs to; an accent whose edit is gone goes with it."""
    ids = {e["edit_id"]: e for e in plan["edits"]}
    keep = []
    for s in plan["audio"].get("sfx", []):
        e = ids.get(s.get("edit_id"))
        if e:
            s["t"] = e["start_s"]
            keep.append(s)
    plan["audio"]["sfx"] = keep
    plan["audio"]["dialogue_only"] = not plan["audio"].get("music") and not keep


def _note(e: dict, text: str) -> None:
    e.setdefault("owner_changes", []).append(text)


def _result(op: dict, status: str, reason: str, **kw) -> dict:
    return {"op": op.get("op"), "args": {k: v for k, v in op.items() if k != "op"}, "status": status, "reason": reason, **kw}


def _bounds(e: dict, catalog_by: dict) -> tuple[float, float] | None:
    t = catalog_by.get(e["technique_id"], {})
    d = (t.get("parameters") or {}).get("duration_s")
    return (float(d["min"]), float(d["max"])) if isinstance(d, dict) and "min" in d else None


def _one(plan: dict, op: dict, ctx: dict) -> dict:
    """Apply ONE operation to ``plan`` in place; return its report row. The caller reverts the plan if this row is not 'applied'."""
    kind = op.get("op")
    dur = float(plan["duration_s"])
    cat_by = ctx["catalog_by"]
    if kind not in OPS:
        return _result(op, "refused", f"{kind!r} is not an operation this editor can apply")
    if kind in ("remove_edit", "move_edit", "set_edit_duration", "use_figure_instead") or (kind == "framing_intensity" and op.get("edit_id")):
        e = _edit(plan, str(op.get("edit_id") or ""))
        if not e:
            return _result(op, "refused", f"there is no edit {op.get('edit_id')!r} in this plan")
    if kind == "remove_edit":
        plan["edits"] = [x for x in plan["edits"] if x["edit_id"] != e["edit_id"]]
        _sync_sfx(plan)
        return _result(op, "applied", f"removed {e['technique_id']} at {e['start_s']:.2f}-{e['end_s']:.2f} s")
    if kind == "move_edit":
        try:
            sh = float(op["shift_s"])
        except (KeyError, TypeError, ValueError):
            return _result(op, "refused", "a move needs a number of seconds (negative = earlier)")
        a, b = snap(e["start_s"] + sh), snap(e["end_s"] + sh)
        if a < 0 or b > dur:
            return _result(op, "refused", f"moving it by {sh:+.2f} s would leave the clip (0-{dur:.2f} s)")
        e["start_s"], e["end_s"] = a, b
        _note(e, f"moved {sh:+.2f} s by the owner")
        why = _replace_chip(e, ctx)
        if why:
            return _result(op, "refused", why)
        _sync_sfx(plan)
        return _result(op, "applied", f"{e['technique_id']} now {a:.2f}-{b:.2f} s")
    if kind == "set_edit_duration":
        try:
            new = float(op["duration_s"]) if op.get("duration_s") is not None else (e["end_s"] - e["start_s"]) + float(op["delta_s"])
        except (KeyError, TypeError, ValueError):
            return _result(op, "refused", "a duration change needs duration_s or delta_s")
        new = snap(new)
        lim = _bounds(e, cat_by)
        if lim and not lim[0] - 1e-6 <= new <= lim[1] + 1e-6:
            return _result(op, "refused", f"{e['technique_id']} lasts {lim[0]}-{lim[1]} s; {new:.2f} s is outside that")
        if e["start_s"] + new > dur:
            return _result(op, "refused", "that would run past the end of the clip")
        e["end_s"] = snap(e["start_s"] + new)
        _note(e, f"duration set to {new:.2f} s by the owner")
        why = _replace_chip(e, ctx)
        if why:
            return _result(op, "refused", why)
        _sync_sfx(plan)
        return _result(op, "applied", f"{e['technique_id']} now lasts {new:.2f} s")
    if kind == "framing_intensity":
        try:
            f = float(op["factor"])
        except (KeyError, TypeError, ValueError):
            return _result(op, "refused", "a framing change needs a factor (below 1 = subtler, above 1 = stronger)")
        if not 0.2 <= f <= 2.0:
            return _result(op, "refused", "the factor must be between 0.2 and 2.0")
        targets = [e] if op.get("edit_id") else [x for x in plan["edits"] if x["technique_id"] in ZOOMS]
        done = []
        for x in targets:
            if x["technique_id"] not in ZOOMS:
                return _result(op, "refused", f"{x['technique_id']} has no framing intensity (only push-ins do)")
            lim = cat_by[x["technique_id"]]["parameters"]["zoom"]
            old = float(x["params"]["zoom"])
            new = round(min(lim["max"], max(lim["min"], 1.0 + (old - 1.0) * f)), 3)
            x["params"]["zoom"] = new
            _note(x, f"push-in strength {old:.3f} -> {new:.3f} by the owner")
            done.append(f"{x['edit_id']} {old:.3f}->{new:.3f}")
        if not targets:
            return _result(op, "refused", "this plan has no push-in to adjust")
        return _result(op, "applied", "push-in strength: " + ", ".join(done))
    if kind == "use_figure_instead":
        from . import story_catalog as _SC
        if _SC.retired(cat_by.get("stat_chip") or {}):
            return _result(op, "refused", "the floating figure badge was rejected by the owner and is not used. Emphasise the number with a subtle push-in on the spoken payoff, or leave the clip clean.")
        if e["technique_id"] not in CUTS + ("fact_card_cutaway",):
            return _result(op, "refused", f"{e['technique_id']} is not a picture cutaway")
        from .story_edit import figure_from_quote
        fig = figure_from_quote(e["evidence"]["quote"])
        if not fig:
            return _result(op, "refused", "there is no single number in the quoted words to draw, so no graphic can be made honestly")
        e.update({"technique_id": "stat_chip", "asset_id": None, "params": {"figure": fig, "palette": "slate"}})
        e.pop("placement", None)
        _note(e, "replaced a picture cutaway with a figure graphic by the owner")
        why = _replace_chip(e, ctx, force=True)
        if why:
            return _result(op, "refused", why)
        _sync_sfx(plan)
        return _result(op, "applied", f"now a figure graphic ({fig}) at {e['start_s']:.2f} s")
    au = plan["audio"]
    if kind == "music_level":
        if not au.get("music"):
            return _result(op, "refused", "this plan has no music to change")
        try:
            d = float(op["delta_db"])
        except (KeyError, TypeError, ValueError):
            return _result(op, "refused", "a level change needs delta_db")
        old = float(au["music"]["level_db_under_dialogue"])
        new = round(min(MUSIC_DB[1], max(MUSIC_DB[0], old + d)), 1)
        if new == old:
            return _result(op, "refused", f"the music is already at its {'loudest' if d > 0 else 'quietest'} allowed level ({old} dB)")
        au["music"]["level_db_under_dialogue"] = new
        return _result(op, "applied", f"music level {old:+.1f} -> {new:+.1f} dB (it still ducks under every word)")
    if kind == "remove_music":
        if not au.get("music"):
            return _result(op, "refused", "this plan has no music to remove")
        au["music"] = None
        _sync_sfx(plan)
        return _result(op, "applied", "the music bed is removed")
    if kind == "replace_music":
        mood = str(op.get("mood") or "").lower().strip()
        pick = None
        if op.get("asset_id"):
            pick = next((m for m in ctx["music"] if m["asset_id"] == op["asset_id"]), None)
        elif mood:
            pick = next((m for m in ctx["music"] if any(w in (m.get("mood") or "").lower() for w in _mood_words(mood)) and m["asset_id"] != (au.get("music") or {}).get("asset_id")), None)
        if not pick:
            have = ", ".join(sorted({(m.get("mood") or "unlabelled") for m in ctx["music"]}))
            return _result(op, "refused", f"no cleared music bed matches {mood or 'that'}; the library has: {have}")
        old = au.get("music") or {}
        au["music"] = {**{"start_s": 0.0, "level_db_under_dialogue": old.get("level_db_under_dialogue", -8.0), "lowpass_hz": old.get("lowpass_hz", 5000.0), "highpass_hz": old.get("highpass_hz", 80.0),
                          "fade_in_s": 1.0, "fade_out_s": 1.5}, "asset_id": pick["asset_id"], "title": pick["title"], "sha256": pick.get("sha256") or ctx["sha"].get(pick["asset_id"], ""),
                       "rights_state": pick["rights_state"], "why": f"chosen at the owner's request ({mood or 'another bed'})"}
        if not au["music"]["sha256"]:
            au["music"] = old or None
            return _result(op, "refused", "that bed has no recorded hash")
        au["dialogue_only"] = False
        return _result(op, "applied", f"music is now {pick['title']} ({pick.get('mood') or 'unlabelled'}); the earlier bed stays in the earlier plan")
    if kind == "remove_sfx":
        m = str(op.get("match") or "all").lower().strip()
        gone = [s for s in au.get("sfx", []) if m == "all" or m in s.get("title", "").lower()]
        if not gone:
            have = ", ".join(s["title"] for s in au.get("sfx", [])) or "none"
            return _result(op, "refused", f"no sound effect here matches {m!r} (this plan's effects: {have})")
        au["sfx"] = [s for s in au["sfx"] if s not in gone]
        au["dialogue_only"] = not au.get("music") and not au["sfx"]
        return _result(op, "applied", "removed " + ", ".join(f"{s['title']} at {s['t']:.2f} s" for s in gone))
    if kind == "sfx_level":
        if not au.get("sfx"):
            return _result(op, "refused", "this plan has no sound effects to change")
        d = float(op.get("delta_db", 0))
        for s in au["sfx"]:
            s["db"] = round(min(0.0, max(-24.0, s["db"] + d)), 1)
        return _result(op, "applied", f"sound effects {d:+.1f} dB")
    if kind == "leave_ending_clean":
        tail = float(op.get("seconds") or 3.0)
        cut = [x for x in plan["edits"] if x["end_s"] > dur - tail]
        plan["edits"] = [x for x in plan["edits"] if x not in cut]
        _sync_sfx(plan)
        if not cut:
            return _result(op, "applied", f"nothing was on the last {tail:g} s; the ending is already clean")
        return _result(op, "applied", "removed " + ", ".join(f"{x['technique_id']} at {x['start_s']:.2f} s" for x in cut) + f" so the last {tail:g} s are clean")
    if kind == "less_busy":
        a, b = float(op.get("start_s", 0)), float(op.get("end_s", dur))
        inside = [x for x in plan["edits"] if x["start_s"] < b and x["end_s"] > a]
        if len(inside) <= 1:
            return _result(op, "refused", f"{len(inside)} edit(s) in {a:.1f}-{b:.1f} s: there is nothing to thin out")
        inside.sort(key=lambda x: PRIORITY.index(x["technique_id"]) if x["technique_id"] in PRIORITY else 99)
        drop = inside[1:]
        plan["edits"] = [x for x in plan["edits"] if x not in drop]
        _sync_sfx(plan)
        return _result(op, "applied", f"kept {inside[0]['technique_id']} at {inside[0]['start_s']:.2f} s, removed " + ", ".join(f"{x['technique_id']} at {x['start_s']:.2f} s" for x in drop))
    return _result(op, "refused", "not handled")


def _mood_words(mood: str) -> list[str]:
    table = {"emotional": ["emotional", "reflective", "storytelling"], "reflective": ["reflective", "emotional"], "calm": ["neutral", "reflective", "business"], "upbeat": ["uplifting", "positive"],
             "uplifting": ["uplifting"], "tense": ["tension"], "tension": ["tension"], "serious": ["serious", "business", "tension"], "neutral": ["neutral", "business"]}
    for k, v in table.items():
        if k in mood:
            return v
    return [w for w in re.findall(r"[a-z]+", mood) if len(w) > 3]


def _replace_chip(e: dict, ctx: dict, force: bool = False) -> str | None:
    """A figure chip that moved or changed length is measured again against the speaker's head; None = fine, otherwise why the change is refused."""
    if e["technique_id"] != "stat_chip":
        return None
    pl = ctx.get("placer")
    if not pl:
        if force:
            return None
        return None
    z, why = pl(e)
    if not z:
        return why or "no position for the chip is clear of the speaker's head"
    pr = e["params"]
    pr.update({"position_x": z["position_x"], "position_y": z["position_y"], "scale": z.get("scale", 1.0)})
    if not z.get("label_kept", True):
        pr.pop("label", None)
    e["placement"] = {k: z.get(k) for k in ("position_x", "position_y", "scale", "label_kept", "clear_of_face", "frames_checked", "frames_with_face", "rect", "method")}
    return None


def apply_operations(plan: dict, ops: list[dict], *, catalog: dict, music: list[dict] | None = None, placer=None, validate=None, sha: dict | None = None,
                     instruction: str = "", interpreter: str = "structured", from_plan_id: str = "") -> tuple[dict, list[dict]]:
    """Return (new_plan, report). ``validate(plan) -> list[str]`` returns problems; an operation that adds a problem is refused and undone. The input plan is never modified."""
    work = copy.deepcopy(plan)
    ctx = {"catalog_by": CAT.by_id(catalog), "music": music or [], "placer": placer, "sha": sha or {}}
    base_probs = set(validate(work)) if validate else set()
    report = []
    for op in ops:
        trial = copy.deepcopy(work)
        try:
            row = _one(trial, op, ctx)
        except (KeyError, TypeError, ValueError) as err:
            row = _result(op, "refused", f"the operation could not be read ({type(err).__name__})")
        if row["status"] == "applied" and validate:
            new = [p for p in validate(trial) if p not in base_probs]
            if new:
                row = _result(op, "refused", "this would break a rule: " + "; ".join(new[:2]))
        if row["status"] == "applied":
            work = trial
        report.append(row)
    work["revision"] = {"schema": SCHEMA, "from_plan_id": from_plan_id, "instruction": instruction[:400], "interpreter": interpreter, "report": report,
                        "applied": sum(r["status"] == "applied" for r in report), "state": "planned, not rendered"}
    work["planner"] = {"kind": "owner_revision", "note": (instruction or "structured change")[:200], "of": plan.get("planner", {}).get("kind")}
    work["status"] = "proposed"
    work.pop("validation", None)
    return work, report


# ------------------------------------------------------------------------------------------------------------------------- plain-English reader
_TIME_AT = re.compile(r"\b(?:at|around|near|about|by)\s+(?:about\s+|roughly\s+)?(\d+(?::\d{2})?(?:\.\d+)?|\.\d+)\s*(?:s\b|sec\w*)?", re.I)
_CLOCK = re.compile(r"\b(\d+):(\d{2})\b")


def _at_time(clause: str) -> float | None:
    m = _CLOCK.search(clause)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = _TIME_AT.search(clause)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    return None


def _edit_at(plan: dict, t: float, kinds: tuple[str, ...] | None = None) -> list[dict]:
    cand = [e for e in plan["edits"] if kinds is None or e["technique_id"] in kinds]
    cover = [e for e in cand if e["start_s"] - 0.25 <= t <= e["end_s"] + 0.25]
    if cover:
        return cover
    near = sorted(cand, key=lambda e: abs(e["start_s"] - t))[:1]
    return near if near and abs(near[0]["start_s"] - t) <= 1.5 else []


def _what_kinds(clause: str) -> tuple[str, ...] | None:
    c = clause.lower()
    if re.search(r"photo|picture|image|cutaway|cut-away|b-?roll|footage|shot", c):
        return CUTS + ("fact_card_cutaway",)
    if re.search(r"graphic|chip|pill|figure|number|stat|card|label", c):
        return GRAPHICS
    if re.search(r"zoom|punch|push|framing", c):
        return ZOOMS
    return None


def interpret(instruction: str, plan: dict) -> dict:
    """Plain English -> {operations, routed, unmapped, questions}. Rules only (no model): what is not understood is listed back, never guessed."""
    text = re.sub(r"\s+", " ", (instruction or "")).strip()
    ops, routed, unmapped, questions = [], [], [], []
    clauses = [c.strip(" .") for c in re.split(r"(?<=[.!?;])\s+|\s+(?:and then|and also|then|, and)\s+|;", text) if c.strip(" .")]
    for cl in clauses:
        c = cl.lower()
        dur = TP.find_duration(cl)
        t_at = _at_time(cl)
        # --- routed to other workflows
        if re.search(r"\b(headline|title|hook text)\b", c) and re.search(r"better|stronger|another|new|different|generate|rewrite|improve|catchier|punchier", c):
            routed.append({"kind": "headline_options", "clause": cl}); continue
        if re.search(r"\b(trim|shave|cut|remove|take)\b.*\b(start|beginning|end|ending|front|back|tail)\b|\b(start|beginning|end|ending)\b.*\b(trim|shorter|earlier|later)\b", c) and dur and not re.search(r"music|sound|effect|graphic|cutaway|zoom|push|chip", c):
            routed.append({"kind": "clean_revision", "clause": cl, "note": "a trim changes the clean clip, so it is made on the clean version first; the Story Edit is planned again afterwards"}); continue
        if re.search(r"another (?:treatment|version|take|approach)|different treatment|try something else|redo the (?:edit|plan)|start over", c):
            routed.append({"kind": "another_treatment", "clause": cl, "direction": cl}); continue
        # --- audio
        if re.search(r"\b(no|without|remove|drop|kill|turn off|get rid of|take out)\b.*\bmusic\b|\bmusic\b.*\b(off|out|away|gone)\b", c) and not re.search(r"replace|instead|swap", c):
            ops.append({"op": "remove_music"}); continue
        if re.search(r"(replace|swap|change|use)\b.*\b(music|track|bed|song)\b|\bmusic\b.*\b(more|less|different|instead)\b.*(emotional|reflective|upbeat|calm|tense|tension|serious|uplifting|neutral)", c) or re.search(r"(?:something|music)\s+(?:more\s+)?(emotional|reflective|upbeat|calm|tense|serious|uplifting)", c):
            m = re.search(r"(emotional|reflective|upbeat|calm|calmer|tense|tension|serious|uplifting|neutral|moving)", c)
            ops.append({"op": "replace_music", "mood": (m.group(1) if m else "")}); continue
        if re.search(r"\bmusic\b|\bbed\b|\bbackground\b", c) and re.search(r"quiet|softer|lower|down|less loud|subtle|turn down|reduce", c):
            ops.append({"op": "music_level", "delta_db": -6.0 if re.search(r"much|a lot|way|far", c) else -3.0}); continue
        if re.search(r"\bmusic\b|\bbed\b", c) and re.search(r"louder|higher|up|more audible|stronger|turn up|raise", c):
            ops.append({"op": "music_level", "delta_db": 6.0 if re.search(r"much|a lot|way|far", c) else 3.0}); continue
        if re.search(r"\b(sound effects?|sfx|whoosh|shutter|accent|click|riser|impact|tick|cue|hit)\b", c):
            m = re.search(r"(camera shutter|shutter|whoosh|riser|impact|transition tick|interface cue|reveal accent|tonal accent|figure hit|payoff|headline in|tick|click|cue|hit|accent)", c)
            if re.search(r"remove|\bno\b|without|drop|delete|take out|get rid|cut the|kill|turn off", c):
                ops.append({"op": "remove_sfx", "match": (m.group(1) if m else "all")}); continue
            if re.search(r"quiet|softer|lower|down|less|subtle", c):
                ops.append({"op": "sfx_level", "delta_db": -4.0}); continue
            if re.search(r"louder|stronger|more", c):
                ops.append({"op": "sfx_level", "delta_db": 3.0}); continue
        # --- pictures
        if re.search(r"leave (?:the )?(?:ending|end) clean|keep (?:the )?(?:ending|end) clean|clean ending|nothing at the end", c):
            ops.append({"op": "leave_ending_clean", "seconds": 3.0}); continue
        if re.search(r"less (?:visually )?busy|too busy|too much (?:going on|happening)|calm(?:er)? (?:this )?(?:section|part)|fewer edits|simpler", c):
            op = {"op": "less_busy"}
            m = re.search(r"between\s+(\d+(?:\.\d+)?)\s*(?:s|sec\w*)?\s*(?:and|to|-)\s*(\d+(?:\.\d+)?)", c)
            if m:
                op.update({"start_s": float(m.group(1)), "end_s": float(m.group(2))})
            elif t_at is not None:
                op.update({"start_s": max(0.0, t_at - 4), "end_s": t_at + 4})
            else:
                questions.append({"clause": cl, "question": "Which stretch? Give a range, for example 'between 10 and 20 seconds'."}); continue
            ops.append(op); continue
        if re.search(r"(subtle|gentler|softer|less|smaller|weaker).*(punch|zoom|push|framing)|(punch|zoom|push|framing).*(subtle|gentler|softer|less|smaller|weaker)", c):
            ops.append({"op": "framing_intensity", "factor": 0.6, **({"edit_id": _only_id(plan, ZOOMS, t_at)} if t_at is not None and _only_id(plan, ZOOMS, t_at) else {})}); continue
        if re.search(r"(stronger|more|bigger|bolder).*(punch|zoom|push|framing)|(punch|zoom|push|framing).*(stronger|more|bigger|bolder)", c):
            ops.append({"op": "framing_intensity", "factor": 1.4}); continue
        if re.search(r"keep the speaker visible|show the speaker|don'?t cover|do not cover|keep (?:him|her|them) in (?:the )?(?:frame|shot|view)", c):
            if t_at is None:
                questions.append({"clause": cl, "question": "Which moment? Give a time, for example 'at 7 seconds'."}); continue
            hit = _edit_at(plan, t_at, CUTS + GRAPHICS + ("fact_card_cutaway",))
            if not hit:
                unmapped.append({"clause": cl, "why": f"nothing in this plan covers {t_at:g} s, so the speaker is already visible there"}); continue
            for e in hit:
                ops.append({"op": "remove_edit", "edit_id": e["edit_id"]})
            continue
        if re.search(r"use a (?:graphic|figure|chip|number)(?: card)? instead|graphic instead of|instead of (?:that|the) (?:photo|picture|image|cutaway|shot)", c):
            kinds = CUTS + ("fact_card_cutaway",)
            hit = _edit_at(plan, t_at, kinds) if t_at is not None else [e for e in plan["edits"] if e["technique_id"] in kinds]
            if len(hit) != 1:
                questions.append({"clause": cl, "question": "Which picture? " + _list_edits(plan, kinds)}); continue
            ops.append({"op": "use_figure_instead", "edit_id": hit[0]["edit_id"]}); continue
        if re.search(r"\b(remove|delete|drop|get rid of|take out|cut|lose|no more|without)\b", c) and _what_kinds(c):
            kinds = _what_kinds(c)
            hit = _edit_at(plan, t_at, kinds) if t_at is not None else [e for e in plan["edits"] if e["technique_id"] in kinds]
            if not hit:
                unmapped.append({"clause": cl, "why": "no matching edit" + (f" at {t_at:g} s" if t_at is not None else "") + " in this plan"}); continue
            if len(hit) > 1 and t_at is None and not re.search(r"\ball\b|every|any", c):
                questions.append({"clause": cl, "question": "Which one? " + _list_edits(plan, kinds)}); continue
            for e in hit:
                ops.append({"op": "remove_edit", "edit_id": e["edit_id"]})
            continue
        if dur and re.search(r"earlier|before|sooner|later|after|delay", c):
            sign = -1.0 if re.search(r"earlier|before|sooner", c) else 1.0
            kinds = _what_kinds(c) or GRAPHICS + CUTS
            hit = [e for e in plan["edits"] if e["technique_id"] in kinds]
            if t_at is not None:
                hit = _edit_at(plan, t_at, kinds)
            if len(hit) != 1:
                questions.append({"clause": cl, "question": "Which edit should move? " + _list_edits(plan, kinds)}); continue
            ops.append({"op": "move_edit", "edit_id": hit[0]["edit_id"], "shift_s": sign * dur.seconds}); continue
        if re.search(r"\b(shorter|longer|hold|extend|shorten|lengthen)\b", c) and dur:
            kinds = _what_kinds(c) or GRAPHICS + CUTS + ZOOMS
            hit = [e for e in plan["edits"] if e["technique_id"] in kinds] if t_at is None else _edit_at(plan, t_at, kinds)
            if len(hit) != 1:
                questions.append({"clause": cl, "question": "Which edit? " + _list_edits(plan, kinds)}); continue
            ops.append({"op": "set_edit_duration", "edit_id": hit[0]["edit_id"], "delta_s": (-1 if re.search(r"shorter|shorten", c) else 1) * dur.seconds}); continue
        unmapped.append({"clause": cl, "why": "this request is not one the editor can map to a validated change yet"})
    return {"operations": ops, "routed": routed, "unmapped": unmapped, "questions": questions, "interpreter": "rules"}


def _only_id(plan: dict, kinds: tuple[str, ...], t: float | None) -> str | None:
    hit = _edit_at(plan, t, kinds) if t is not None else []
    return hit[0]["edit_id"] if len(hit) == 1 else None


def _list_edits(plan: dict, kinds: tuple[str, ...]) -> str:
    rows = [f"{e['edit_id']} = {e['technique_id']} at {e['start_s']:.1f} s" for e in plan["edits"] if e["technique_id"] in kinds]
    return "; ".join(rows) if rows else "there is no such edit in this plan"
