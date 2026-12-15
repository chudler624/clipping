"""Owner Story Edit preferences: one-off changes are signals; a recurring one may be PROPOSED; only the owner's confirmation, with a scope, makes it a preference.

What this module does not do: it does not "learn" anything silently. A signal changes nothing. A proposed preference changes nothing. A confirmed preference changes the
DEFAULTS of later plans (never an existing plan, never a rendered version, never an approval), and every plan and render records the exact set of confirmed preferences it used."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone

from sqlalchemy import select

from . import models as M
from . import services as S
from . import story_revise as R

SCOPES = ("global", "editorial_preset", "content_category", "campaign")          # least to most specific: a more specific confirmed preference wins
KINDS = {"music_level_db_offset": "float", "zoom_factor": "float", "music_off": "bool", "sfx_off": "bool", "cutaway_off": "bool", "ending_clean": "bool"}
LABEL = {"music_level_db_offset": "Music level", "zoom_factor": "Push-in strength", "music_off": "No music", "sfx_off": "No sound effects", "cutaway_off": "No cutaway pictures", "ending_clean": "Clean ending"}
MIN_CLIPS = 2                                                                      # the same change on this many DIFFERENT clips before it is proposed
CLEAN_TAIL_S = 3.0


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def describe(kind: str, value) -> str:
    if kind == "music_level_db_offset":
        return f"music {'quieter' if value < 0 else 'louder'} by {abs(value):g} dB than the planner's default"
    if kind == "zoom_factor":
        return f"push-ins {'subtler' if value < 1 else 'stronger'} ({value:g}x the planner's strength)"
    return LABEL[kind].lower()


# ----------------------------------------------------------------------------------------------------------------------------------- signals
def signals_from_report(plan_before: dict, report: list[dict]) -> list[tuple[str, object]]:
    """The recurring-taste candidates inside one revision: (kind, value). Applied operations only."""
    out = []
    by_id = {e["edit_id"]: e for e in plan_before.get("edits", [])}
    for r in report:
        if r["status"] != "applied":
            continue
        a = r["args"]
        if r["op"] == "music_level":
            out.append(("music_level_db_offset", float(a["delta_db"])))
        elif r["op"] == "framing_intensity" and not a.get("edit_id"):
            out.append(("zoom_factor", float(a["factor"])))
        elif r["op"] == "remove_music":
            out.append(("music_off", True))
        elif r["op"] == "remove_sfx" and (a.get("match") or "all") == "all":
            out.append(("sfx_off", True))
        elif r["op"] == "leave_ending_clean":
            out.append(("ending_clean", True))
        elif r["op"] == "remove_edit" and by_id.get(a.get("edit_id"), {}).get("technique_id") in R.CUTS:
            out.append(("cutaway_off", True))
    return out


def clip_context(session, clip_id: str, preset: str | None = None) -> dict:
    clip = session.get(M.Clip, clip_id)
    cat = session.get(M.ClipCategory, clip_id)
    return {"campaign_id": clip.campaign_id, "category": cat.category if cat else None, "preset": preset}


def record_signals(session, clip_id: str, plan_id: str | None, plan_before: dict, report: list[dict], preset: str | None = None) -> list[M.StoryPreferenceSignal]:
    ctx = clip_context(session, clip_id, preset)
    rows = []
    for kind, val in signals_from_report(plan_before, report):
        r = M.StoryPreferenceSignal(id=S.new_id("psg"), clip_id=clip_id, plan_id=plan_id, kind=kind, value_json=json.dumps(val), **ctx)
        session.add(r)
        rows.append(r)
    session.flush()
    return rows


def _direction(kind: str, v) -> str:
    if kind == "music_level_db_offset":
        return "down" if v < 0 else "up"
    if kind == "zoom_factor":
        return "down" if v < 1 else "up"
    return "on"


def suggest(session) -> list[M.StoryPreference]:
    """Create 'proposed' rows for changes the owner has made on at least MIN_CLIPS different clips in the same direction. Proposals do nothing until confirmed."""
    sigs = list(session.execute(select(M.StoryPreferenceSignal).order_by(M.StoryPreferenceSignal.created_at)).scalars())
    groups: dict[tuple[str, str], list[M.StoryPreferenceSignal]] = {}
    for s in sigs:
        groups.setdefault((s.kind, _direction(s.kind, json.loads(s.value_json))), []).append(s)
    made = []
    for (kind, dr), rows in groups.items():
        clips = sorted({r.clip_id for r in rows})
        if len(clips) < MIN_CLIPS:
            continue
        existing = list(session.execute(select(M.StoryPreference).where(M.StoryPreference.kind == kind)).scalars())
        if any(p.status in ("proposed", "confirmed") and _direction(kind, json.loads(p.value_json)) == dr for p in existing):
            continue
        if any(p.status == "declined" and _direction(kind, json.loads(p.value_json)) == dr and (p.signal_count or 0) >= len(rows) for p in existing):
            continue                                              # declined, and nothing new has happened since
        vals = [json.loads(r.value_json) for r in rows]
        if kind == "music_level_db_offset":
            value = round(sum(vals) / len(vals) * 2) / 2
        elif kind == "zoom_factor":
            value = round(math.exp(sum(math.log(v) for v in vals) / len(vals)), 2)
        else:
            value = True
        p = M.StoryPreference(id=S.new_id("prf"), scope="global", scope_key="", kind=kind, value_json=json.dumps(value), status="proposed",
                              basis=f"You made this change on {len(clips)} different clips ({', '.join(clips)}), {len(rows)} times in total.", signal_count=len(rows))
        session.add(p)
        S.audit(session, "story_preference.proposed", "preference", p.id, {"kind": kind, "clips": clips})
        made.append(p)
    session.flush()
    return made


# ----------------------------------------------------------------------------------------------------------------------------- owner decisions
class PrefError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _check_scope(session, scope: str, key: str) -> str:
    if scope not in SCOPES:
        raise PrefError("bad_scope", f"scope must be one of {', '.join(SCOPES)}")
    key = (key or "").strip()
    if scope == "global":
        return ""
    if not key:
        raise PrefError("scope_key_required", f"a {scope.replace('_', ' ')} preference needs to say which one")
    if scope == "campaign" and not session.get(M.Campaign, key):
        raise PrefError("unknown_campaign", f"no campaign {key!r}")
    return key


def _check_value(kind: str, value):
    if kind not in KINDS:
        raise PrefError("bad_kind", f"unknown preference {kind!r}")
    if KINDS[kind] == "bool":
        if value is not True:
            raise PrefError("bad_value", "this preference is on or off")
        return True
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise PrefError("bad_value", "this preference needs a number")
    if kind == "music_level_db_offset" and not -12 <= v <= 12:
        raise PrefError("bad_value", "a music level preference is between -12 and 12 dB")
    if kind == "zoom_factor" and not 0.2 <= v <= 2.0:
        raise PrefError("bad_value", "a push-in strength preference is between 0.2 and 2.0")
    return round(v, 2)


def confirm(session, pref_id: str, scope: str, scope_key: str = "", value=None) -> M.StoryPreference:
    """Only the owner calls this (it is the Confirm button). The scope is the owner's choice; nothing is defaulted silently."""
    p = session.get(M.StoryPreference, pref_id)
    if not p or p.status != "proposed":
        raise PrefError("not_proposed", "only a proposed preference can be confirmed")
    p.scope, p.scope_key = scope, _check_scope(session, scope, scope_key)
    if value is not None:
        p.value_json = json.dumps(_check_value(p.kind, value))
    p.status, p.decided_at = "confirmed", _now()
    S.audit(session, "story_preference.confirmed", "preference", p.id, {"kind": p.kind, "scope": p.scope, "scope_key": p.scope_key, "value": json.loads(p.value_json)})
    session.flush()
    return p


def decline(session, pref_id: str) -> M.StoryPreference:
    p = session.get(M.StoryPreference, pref_id)
    if not p or p.status != "proposed":
        raise PrefError("not_proposed", "only a proposed preference can be declined")
    p.status, p.decided_at = "declined", _now()
    S.audit(session, "story_preference.declined", "preference", p.id, {"kind": p.kind})
    session.flush()
    return p


def retire(session, pref_id: str) -> M.StoryPreference:
    p = session.get(M.StoryPreference, pref_id)
    if not p or p.status != "confirmed":
        raise PrefError("not_confirmed", "only a confirmed preference can be turned off")
    p.status, p.decided_at = "retired", _now()
    S.audit(session, "story_preference.retired", "preference", p.id, {"kind": p.kind})
    session.flush()
    return p


def create(session, kind: str, value, scope: str, scope_key: str = "") -> M.StoryPreference:
    """The owner states a preference directly ('remember this'), with a scope. It is confirmed because the owner just said it."""
    v = _check_value(kind, value)
    key = _check_scope(session, scope, scope_key)
    p = M.StoryPreference(id=S.new_id("prf"), scope=scope, scope_key=key, kind=kind, value_json=json.dumps(v), status="confirmed", basis="Stated by the owner.", signal_count=0, decided_at=_now())
    session.add(p)
    S.audit(session, "story_preference.confirmed", "preference", p.id, {"kind": kind, "scope": scope, "scope_key": key, "value": v, "direct": True})
    session.flush()
    return p


def set_category(session, clip_id: str, category: str) -> M.ClipCategory:
    category = " ".join((category or "").split()).lower()
    if not category or len(category) > 40:
        raise PrefError("bad_category", "a category is 1 to 40 characters")
    if not session.get(M.Clip, clip_id):
        raise PrefError("not_found", "no such clip")
    row = session.get(M.ClipCategory, clip_id)
    if row:
        row.category, row.updated_at = category, _now()
    else:
        row = M.ClipCategory(clip_id=clip_id, category=category, updated_at=_now())
        session.add(row)
    session.flush()
    return row


# ------------------------------------------------------------------------------------------------------------------------------ effective set
def view(p: M.StoryPreference) -> dict:
    v = json.loads(p.value_json)
    return {"id": p.id, "scope": p.scope, "scope_key": p.scope_key, "kind": p.kind, "label": LABEL.get(p.kind, p.kind), "value": v, "text": describe(p.kind, v), "status": p.status, "basis": p.basis,
            "signal_count": p.signal_count, "created_at": p.created_at.isoformat() if p.created_at else None, "decided_at": p.decided_at.isoformat() if p.decided_at else None}


def confirmed(session) -> list[M.StoryPreference]:
    return list(session.execute(select(M.StoryPreference).where(M.StoryPreference.status == "confirmed").order_by(M.StoryPreference.id)).scalars())


def set_version(rows: list[M.StoryPreference]) -> str:
    """A short name for the exact set of confirmed preferences, recorded on every plan and render so a result can be traced to the preferences that shaped it."""
    if not rows:
        return "prefs-none"
    blob = json.dumps(sorted([r.id, r.scope, r.scope_key, r.kind, json.loads(r.value_json)] for r in rows), sort_keys=True)
    return "prefs-" + hashlib.sha256(blob.encode()).hexdigest()[:8]


def effective(session, campaign_id: str | None, category: str | None, preset: str | None) -> dict:
    """The confirmed preferences that apply to this clip. {version, kinds: {kind: {value, pref_id, scope, scope_key}}}. A more specific scope overrides a broader one for the same kind."""
    allr = confirmed(session)
    mine = {"global": "", "editorial_preset": preset or None, "content_category": category or None, "campaign": campaign_id or None}
    kinds: dict[str, dict] = {}
    for scope in SCOPES:                                                       # broad to specific: later ones overwrite
        for r in allr:
            if r.scope == scope and (scope == "global" or (mine[scope] is not None and r.scope_key == mine[scope])):
                kinds[r.kind] = {"value": json.loads(r.value_json), "pref_id": r.id, "scope": r.scope, "scope_key": r.scope_key}
    return {"version": set_version(allr), "kinds": kinds}


def apply_to_plan(plan: dict, eff: dict) -> dict:
    """Shape a NEW plan's defaults with the confirmed preferences that apply. Returns the plan (modified in place) with plan['preferences'] recording what was used and what it did."""
    used = []
    k = eff["kinds"]
    au = plan["audio"]
    def note(kind, what):
        used.append({"kind": kind, "pref_id": k[kind]["pref_id"], "scope": k[kind]["scope"], "scope_key": k[kind]["scope_key"], "effect": what})
    if "music_off" in k and au.get("music"):
        au["music"] = None
        note("music_off", "no music bed")
    elif "music_level_db_offset" in k and au.get("music"):
        old = float(au["music"]["level_db_under_dialogue"])
        new = round(min(R.MUSIC_DB[1], max(R.MUSIC_DB[0], old + float(k["music_level_db_offset"]["value"]))), 1)
        au["music"]["level_db_under_dialogue"] = new
        note("music_level_db_offset", f"music level {old:+.1f} -> {new:+.1f} dB")
    if "zoom_factor" in k:
        for e in plan["edits"]:
            if e["technique_id"] in R.ZOOMS:
                f = float(k["zoom_factor"]["value"])
                old = float(e["params"]["zoom"])
                lo, hi = (1.04, 1.16) if e["technique_id"] == "emphasis_push_in" else (1.03, 1.08)
                e["params"]["zoom"] = round(min(hi, max(lo, 1.0 + (old - 1.0) * f)), 3)
                note("zoom_factor", f"{e['edit_id']} push-in {old:.3f} -> {e['params']['zoom']:.3f}")
    if "cutaway_off" in k:
        gone = [e for e in plan["edits"] if e["technique_id"] in R.CUTS]
        if gone:
            plan["edits"] = [e for e in plan["edits"] if e not in gone]
            note("cutaway_off", "left out " + ", ".join(e["edit_id"] for e in gone))
    if "ending_clean" in k:
        gone = [e for e in plan["edits"] if e["end_s"] > plan["duration_s"] - CLEAN_TAIL_S]
        if gone:
            plan["edits"] = [e for e in plan["edits"] if e not in gone]
            note("ending_clean", "left out " + ", ".join(e["edit_id"] for e in gone))
    if "sfx_off" in k and au.get("sfx"):
        au["sfx"] = []
        note("sfx_off", "no sound effects")
    R._sync_sfx(plan)
    if used and not plan["edits"] and not au.get("music") and not au.get("sfx") and not plan.get("absence"):
        plan["absence"] = {"reason": "the owner's confirmed preferences left nothing to add to this clip"}
    plan["preferences"] = {"version": eff["version"], "applied": used}
    return plan
