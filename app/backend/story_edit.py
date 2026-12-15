"""Story Edit planning: from a clip's own words to a validated, evidence-backed edit plan.

A plan is data, not video. The model suggests WHICH moment (by quoting it) deserves WHICH technique and why; this module decides everything checkable:
where the quote sits on the clip's timeline (from the version's own caption cues), whether a figure on screen is exactly what was said, whether the
techniques fit together, how many are too many, and which sound files are cleared. An empty plan is valid and common. Nothing is claimed as applied until
a version has been rendered from it; the plan records what was PROPOSED, the version's meta records what was APPLIED.
"""
from __future__ import annotations
import json, re, subprocess
from pathlib import Path
from . import assets as AST, models as M, services as S, story_catalog as CAT, story_prefs as PREF, story_revise as REV
from sqlalchemy import select
from .settings import Settings

SCHEMA = "story-plan/1"
MIN_CARD_START, MIN_CARD_TAIL, MIN_ZOOM_START, MIN_CHIP_START = 2.0, 2.0, 1.2, 0.6
PRIORITY = ["source_cutaway", "wide_view", "fact_card_cutaway", "location_card", "stat_chip", "emphasis_push_in", "gradual_push_in"]       # earlier wins a conflict
SFX_TARGET_PEAK_DB = -13.0
GRAPHIC_TECHS = ("stat_chip", "fact_card_cutaway", "location_card")
CUT_TECHS = ("source_cutaway", "wide_view")            # a change of picture under the speaker's unbroken voice
ZOOM_TECHS = ("emphasis_push_in", "gradual_push_in")


class PlanError(Exception):
    def __init__(self, code: str, message: str, **detail):
        super().__init__(message); self.code, self.message, self.detail = code, message, detail


# ----------------------------------------------------------------------------------------------------------------------------- cues and quotes
def norm(s: str) -> str:
    s = (s or "").lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9'$%. ]+", " ", s)).replace(" .", " ").strip(" .")


def cues_from_srt(text: str) -> list[dict]:
    out = []
    for blk in re.split(r"\n\s*\n", text.strip()):
        ln = blk.strip().splitlines()
        if len(ln) < 3:
            continue
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", ln[1])
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        a, b = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        out.append({"index": len(out), "start": a, "end": b, "text": " ".join(x.strip() for x in ln[2:])})
    return out


def load_cues(version: M.ClipVersion) -> list[dict]:
    """The version's own caption cues, on the clip's timeline (after trimming and joins): the only timing the planner trusts."""
    if not version.engine_dir:
        return []
    root = Path(version.engine_dir)
    files = sorted((root / "ep" / "clips").glob("*.srt")) or sorted(root.glob("**/*.srt"))
    return cues_from_srt(files[0].read_text(encoding="utf-8")) if files else []


def locate(cues: list[dict], quote: str) -> dict | None:
    """Where a verbatim quote sits on the clip timeline. Times inside a caption cue are a linear estimate by character position (labelled as such)."""
    q = norm(quote)
    if len(q) < 6:
        return None
    pieces, pos = [], 0
    for c in cues:
        t = norm(c["text"])
        pieces.append((pos, pos + len(t), c))
        pos += len(t) + 1
    joined = " ".join(norm(c["text"]) for c in cues)
    i = joined.find(q)
    if i < 0:
        return None

    def at(offset: int) -> tuple[float, int]:
        for a, b, c in pieces:
            if offset <= b:
                frac = 0.0 if offset <= a else min(1.0, (offset - a) / max(1, b - a))
                return c["start"] + frac * (c["end"] - c["start"]), c["index"]
        c = pieces[-1][2]
        return c["end"], c["index"]
    s, si = at(i)
    e, ei = at(i + len(q))
    return {"start": round(s, 2), "end": round(max(e, s + 0.2), 2), "cue_index": si, "cue_end_index": ei, "timing": "estimated by character position inside the caption cue"}


# ---------------------------------------------------------------------------------------------------------------------------------- figures
MAG = {"k": "k", "thousand": "k", "m": "m", "mm": "m", "million": "m", "b": "b", "bn": "b", "billion": "b", "%": "%", "percent": "%", "x": "x"}
NUM = re.compile(r"\$?\s?(\d[\d,]*(?:\.\d+)?)\s?(thousand|million|billion|percent|mm|bn|k|m|b|%|x)?(?![a-z])", re.I)
WORD_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100}


def _val(s: str) -> str:
    return str(float(s.replace(",", ""))).rstrip("0").rstrip(".")


def numbers_in(text: str) -> set[tuple[str, str]]:
    """(value, magnitude) pairs a person would read in the text: '$20M', '20 million', 'twenty million' all give ('20', 'm')."""
    t = text or ""
    out = set()
    for m in NUM.finditer(t):
        out.add((_val(m.group(1)), MAG.get((m.group(2) or "").lower(), "")))
    for m in re.finditer(r"\b(" + "|".join(WORD_NUM) + r")\s+(thousand|million|billion|percent)\b", t, re.I):
        out.add((str(WORD_NUM[m.group(1).lower()]), MAG[m.group(2).lower()]))
    return out


def figure_problems(figure: str, evidence: str) -> list[str]:
    """A figure on screen must be exactly something the speaker said. Returns plain-language problems (empty = grounded)."""
    nf = numbers_in(figure)
    if nf:
        ne = numbers_in(evidence)
        miss = [f"{v}{m}" for v, m in nf if (v, m) not in ne]
        return [f"the figure {figure!r} is not what was said (the words contain {sorted(f'{v}{m}' for v, m in ne) or 'no number'})"] if miss else []
    words = [w for w in norm(figure).split() if len(w) > 2]
    nev = norm(evidence)
    return [f"{figure!r} does not appear in the quoted words"] if words and not all(w in nev for w in words) else []


def figure_from_quote(quote: str) -> str:
    """When the model asked for a figure chip but gave no figure: the one number-with-unit the speaker said (e.g. '20 million' -> '20M'). Nothing if there is not exactly one."""
    found = [(v, m) for v, m in numbers_in(quote) if m]
    if len(found) != 1:
        return ""
    v, m = found[0]
    return f"{v}{m.upper() if m in 'kmb' else m}"


def number_problems(text: str, evidence: str) -> list[str]:
    """Descriptive text (label, body) may paraphrase, but any number in it must be one the speaker said."""
    return figure_problems(text, evidence) if numbers_in(text) else []


# --------------------------------------------------------------------------------------------------------------------------------- building
def _overlap(a: dict, b: dict) -> bool:
    return a["start_s"] < b["end_s"] and b["start_s"] < a["end_s"]


def _conflicting(cat_by: dict, a: dict, b: dict) -> bool:
    if not _overlap(a, b):
        return False
    if a["technique_id"] in GRAPHIC_TECHS and b["technique_id"] in GRAPHIC_TECHS:
        return True                                   # the renderer draws one graphic at a time ('graphics overlap' is a hard render error)
    return b["technique_id"] in cat_by[a["technique_id"]].get("conflicts_with", []) or a["technique_id"] in cat_by[b["technique_id"]].get("conflicts_with", [])


def max_edits(duration: float) -> int:
    return max(2, int(duration // 9))


def build_edit(cat_by: dict, cues: list[dict], duration: float, sug: dict, n: int, shots: dict | None = None) -> tuple[dict | None, str | None]:
    """One suggestion -> one edit with computed times, or (None, why it was refused)."""
    tid = sug.get("technique_id")
    t = cat_by.get(tid)
    if not t:
        return None, f"unknown technique {tid!r}"
    if CAT.retired(t):
        return None, f"{tid} was rejected by the owner and is not used: {CAT.retired(t)['reason']}"
    if t["status"] not in CAT.PLANNABLE:
        return None, f"{tid} is '{t['status']}' and cannot be planned"
    loc = locate(cues, sug.get("quote", ""))
    if not loc:
        return None, "the quote is not in the clip's captions, so it cannot be placed or verified"
    qs, qe = loc["start"], loc["end"]
    p = t.get("parameters", {})
    params: dict = {}
    if tid == "emphasis_push_in":
        a = max(MIN_ZOOM_START, qs - 0.1)
        b = min(duration - 0.3, min(a + 3.4, max(a + 1.4, qe)))
        params = {"zoom": p["zoom"]["default"], "ramp": p["ramp_s"]["default"]}
    elif tid == "gradual_push_in":
        a = max(MIN_ZOOM_START, qs)
        b = min(duration - 0.3, a + 12.0, max(qe, a + 4.0))
        params = {"zoom": p["zoom"]["default"], "ramp": round(max(1.0, (b - a) / 2), 2)}
        if b - a < p["duration_s"]["min"]:
            return None, "the passage is shorter than a gradual push needs"
    elif tid in GRAPHIC_TECHS:
        dur = p["duration_s"]["default"]
        a = max(MIN_CHIP_START if tid == "stat_chip" else MIN_CARD_START, qs)
        b = a + dur
        if tid != "stat_chip" and b > duration - MIN_CARD_TAIL:
            a = duration - MIN_CARD_TAIL - dur
            b = a + dur
            if a < MIN_CARD_START or a < qs - 0.6:
                return None, "no room for a cutaway here: it would cover the opening or the ending, or miss its line"
        b = min(b, duration - 0.2)
        fig, label, head, body = (str(sug.get(k) or "").strip() for k in ("figure", "label", "heading", "body"))
        derived = False
        if tid == "stat_chip" and not fig:
            fig = figure_from_quote(sug.get("quote", ""))
            derived = bool(fig)
        if tid == "stat_chip" and not fig:
            return None, "a figure chip needs a figure"
        if tid == "location_card":
            head, fig = "Location", fig or str(sug.get("heading") or sug.get("label") or "")
            if not fig:
                return None, "a location card needs a place name"
        for fld, val in (("figure", fig), ("label", label), ("body", body)):
            probs = (figure_problems(val, sug["quote"]) if fld == "figure" else number_problems(val, sug["quote"])) if val else []
            if probs:
                return None, probs[0]
        params = {k: v for k, v in (("figure", fig), ("label", label), ("heading", head), ("body", body)) if v}
        params["palette"] = sug.get("palette") if sug.get("palette") in ("slate", "ink", "paper") else "slate"
    elif tid == "wide_view":
        a = max(MIN_CARD_START, qs)
        room = duration - MIN_CARD_TAIL - a
        length = min(p["duration_s"]["max"], room, max(p["duration_s"]["default"], qe - a if qe - a >= 1.0 else 0.0))
        if length < p["duration_s"]["min"]:
            return None, "no room for a wider view here: it would cover the ending"
        b = a + length
        params = {"disclosure": "The same shot at the same moment, shown whole. Nothing is added or borrowed."}
    elif tid == "source_cutaway":
        shot = (shots or {}).get(str(sug.get("shot_id") or ""))
        if not shot:
            return None, "no usable shot was named: a cutaway needs a shot in the library with a licence record"
        a = max(MIN_CARD_START, qs)
        room = duration - MIN_CARD_TAIL - a
        want = qe - a if qe - a >= 1.0 else p["duration_s"]["default"]
        length = min(float(shot["duration_s"]) - 0.1, p["duration_s"]["max"], room, max(want, 1.2))
        if length < p["duration_s"]["min"]:
            return None, "no room for a cutaway here: it would cover the ending or the shot is too short"
        b = a + length
        params = {"shot_id": shot["asset_id"], "shot_title": shot["title"], "subject": shot.get("subject") or "", "focus_x": shot["focus_x"], "src_offset": 0.0, "shot_duration_s": shot["duration_s"],
                  "disclosure": "A real shot of this subject from elsewhere in the same episode; not a reaction to this line, and not footage of anything being discussed.", **({"sha256": shot["sha256"]} if shot.get("sha256") else {})}
    else:
        return None, f"{tid} has no timing rule in this planner"
    if b - a < 0.6:
        return None, "too short to show"
    return {"edit_id": f"e{n}", "technique_id": tid, "start_s": round(a, 2), "end_s": round(b, 2), "beat": sug.get("beat") or "unspecified",
            "evidence": {"quote": sug["quote"], "cue_index": loc["cue_index"], "quote_start_s": qs, "quote_end_s": qe, "timing": loc["timing"]},
            "rationale": (str(sug.get("rationale") or "").strip()[:280] + (" (The figure was taken from the quoted words.)" if tid == "stat_chip" and derived else "")).strip(), "params": params, "asset_id": params.get("shot_id") if tid == "source_cutaway" else None,
            "clearance": ((shots or {}).get(params.get("shot_id"), {}).get("rights_state") or "unknown") if tid == "source_cutaway" else "not_applicable", "conflicts": [],
            "confidence": sug.get("confidence") if sug.get("confidence") in ("low", "medium", "high") else "low", "verification": {"status": "unverified"}}, None


def build_plan(*, version: M.ClipVersion, cues: list[dict], suggestions: list[dict], catalog: dict, planner: dict, audio: dict | None = None, absence_reason: str = "", shots: dict | None = None, placer=None) -> dict:
    """placer(edit) -> (placement or None, why not): where a figure chip may sit, measured against the speaker's head. None = no measurement is asked for."""
    cat_by = CAT.by_id(catalog)
    edits, dropped = [], []
    for i, sug in enumerate(suggestions):
        e, why = build_edit(cat_by, cues, version.duration_s, sug, i + 1, shots)
        if e and placer and e["technique_id"] == "stat_chip":
            z, why = placer(e)
            if not z:
                e, why = None, why
            else:
                pr = e["params"]
                pr.update({"position_x": z["position_x"], "position_y": z["position_y"], "scale": z.get("scale", 1.0)})
                if not z.get("label_kept", True):
                    pr.pop("label", None)
                e["placement"] = {k: z.get(k) for k in ("position_x", "position_y", "scale", "label_kept", "clear_of_face", "frames_checked", "frames_with_face", "rect", "method")}
        if e:
            edits.append(e)
        else:
            dropped.append({"technique_id": sug.get("technique_id"), "quote": str(sug.get("quote", ""))[:120], "reason": why})
    rank = lambda e: PRIORITY.index(e["technique_id"]) if e["technique_id"] in PRIORITY else 99
    kept: list[dict] = []
    for e in sorted(edits, key=rank):
        clash = next((k for k in kept if _conflicting(cat_by, e, k)), None)
        if clash:
            dropped.append({"technique_id": e["technique_id"], "quote": e["evidence"]["quote"][:120], "reason": f"conflicts with {clash['technique_id']} at the same time ({clash['edit_id']})"})
        else:
            kept.append(e)
    cap = max_edits(version.duration_s)
    if len(kept) > cap:
        ordered = sorted(kept, key=rank)
        for e in ordered[cap:]:
            dropped.append({"technique_id": e["technique_id"], "quote": e["evidence"]["quote"][:120], "reason": f"more than {cap} edits is too many for a {version.duration_s:.0f} s clip"})
        keep_ids = {e["edit_id"] for e in ordered[:cap]}
        kept = [e for e in kept if e["edit_id"] in keep_ids]
    kept.sort(key=lambda e: e["start_s"])
    has_audio = bool((audio or {}).get("music") or (audio or {}).get("sfx"))
    return {"schema": SCHEMA, "catalog_version": catalog["catalog_version"], "target_version_id": version.id, "target_sha256": version.sha256, "duration_s": version.duration_s,
            "planner": planner, "edits": kept, "dropped": dropped, "audio": audio or {"music": None, "sfx": [], "dialogue_only": True, "why": "no audio edit was planned"},
            "absence": {"reason": absence_reason or "no edit was clearly motivated by the words"} if not kept and not has_audio else None, "status": "proposed"}


# ----------------------------------------------------------------------------------------------------------------------------------- audio
def peak_db(path: Path) -> float | None:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"max_volume:\s*(-?[\d.]+) dB", r.stderr)
    return float(m[-1]) if m else None


def library_for_planner(session, settings: Settings, campaign_id: str) -> dict:
    """Assets the planner may choose from: usable for a local preview under this campaign (licence known, evidenced, permits use with video)."""
    music, sfx, shots, withheld = [], [], [], []
    for d in AST.search(session, settings, campaign_id=campaign_id):
        if not d["rights"]["render_allowed"]:
            continue
        a = session.get(M.Asset, d["id"])
        row = {"asset_id": a.id, "title": a.title, "mood": a.mood, "purposes": d["purposes"], "duration_s": a.duration_s, "rights_state": d["rights"]["state"], "has_lyrics": a.has_lyrics or "unknown", "sha256": a.sha256}
        if a.type == "music" and (a.has_lyrics or "unknown") == "no":
            music.append(row)
        elif a.type == "sfx":
            sfx.append(row)
        elif a.type == "broll" and a.duration_s:
            tags = d["purposes"]
            fx = next((float(t.split(":", 1)[1]) for t in tags if t.startswith("focus_x:")), None)
            if "reaction" in tags or "reaction" in (a.mood or ""):
                withheld.append({"asset_id": a.id, "title": a.title, "reason": "a person's reaction from another moment of the episode would read as a reaction to the speaker's line; only a contemporaneous shot may be used"})
            elif fx is not None:
                shots.append({"asset_id": a.id, "title": a.title, "duration_s": a.duration_s, "focus_x": fx, "sha256": a.sha256, "rights_state": d["rights"]["state"],
                              "subject": next((t.split(":", 1)[1] for t in tags if t.startswith("subject:")), ""), "tags": [t for t in tags if ":" not in t]})
    return {"music": music, "sfx": sfx, "shots": shots, "withheld_shots": withheld}


def audio_plan(session, settings: Settings, campaign_id: str, edits: list[dict], music_id: str | None, sfx_on: list[str], why: str, sfx_at: dict | None = None) -> tuple[dict, list[str]]:
    notes, music, sfx = [], None, []
    if music_id:
        try:
            a = AST.require_renderable(session, settings, music_id, campaign_id, purpose="preview")
            if a.type != "music" or (a.has_lyrics or "unknown") != "no":
                raise AST.AssetError("asset_blocked", "that asset is not an instrumental music track")
            ev = AST.evaluate(a, AST.current_clearance(session, a.id, campaign_id), settings)
            music = {"asset_id": a.id, "title": a.title, "sha256": a.sha256, "start_s": 0.0, "level_db_under_dialogue": -8.0, "lowpass_hz": 5000.0, "highpass_hz": 80.0, "fade_in_s": 1.0, "fade_out_s": 1.5, "rights_state": ev["state"], "why": (why or "chosen by the planner; no reason was given")[:200]}
        except AST.AssetError as e:
            notes.append(f"music not used: {e.message}")
    lib = library_for_planner(session, settings, campaign_id)["sfx"]
    by_purpose = lambda word: next((x for x in lib if any(word in p.lower() for p in x["purposes"])), None)
    for eid in sfx_on[:2]:
        e = next((x for x in edits if x["edit_id"] == eid), None)
        if not e or (e["technique_id"] not in GRAPHIC_TECHS and e["technique_id"] not in CUT_TECHS):
            continue
        forced = (sfx_at or {}).get(eid)
        pick = next((x for x in lib if x["asset_id"] == forced), None) if forced else None
        if not pick:
            pick = (by_purpose("transition") if e["technique_id"] in CUT_TECHS else None) or by_purpose("reveal accent") or by_purpose("accent")
        if not pick:
            notes.append("no sound effect with a usable licence for this edit")
            continue
        a = session.get(M.Asset, pick["asset_id"])
        pk = peak_db(AST.resolve_path(a))
        db = round(max(-24.0, min(0.0, SFX_TARGET_PEAK_DB - (pk if pk is not None else -6.0))), 1)
        sfx.append({"asset_id": a.id, "title": a.title, "sha256": a.sha256, "edit_id": eid, "t": e["start_s"], "db": db, "why": f"accent for {e['technique_id']}", "rights_state": pick["rights_state"]})
        if e["technique_id"] not in CUT_TECHS:
            e["asset_id"] = a.id
    return {"music": music, "sfx": sfx, "dialogue_only": not music and not sfx, "why": ((why or "chosen by the planner; no reason was given") if (music or sfx) else "no audio edit was planned")[:200]}, notes


# --------------------------------------------------------------------------------------------------------------------------------- validation
def validate_plan(plan: dict, version: M.ClipVersion, cues: list[dict], catalog: dict, shots: dict | None = None) -> dict:
    """Independent re-check of a plan (also used on owner-edited plans): problems block rendering; warnings are for the owner to weigh."""
    cat_by = CAT.by_id(catalog)
    probs, warns = [], []
    if plan.get("schema") != SCHEMA:
        probs.append("unknown plan schema")
    if plan.get("target_version_id") != version.id or plan.get("target_sha256") != version.sha256:
        probs.append("the plan was made for a different version or file")
    dur = version.duration_s
    edits = plan.get("edits", [])
    if len(edits) > max_edits(dur):
        probs.append(f"{len(edits)} edits is more than {max_edits(dur)}, the most a {dur:.0f} s clip supports")
    ids = set()
    ok_edits = []
    for e in edits:
        eid = e.get("edit_id")
        if eid in ids:
            probs.append(f"duplicate edit id {eid}")
        ids.add(eid)
        t = cat_by.get(e.get("technique_id"))
        if not t:
            probs.append(f"{eid}: unknown technique")
            continue
        if CAT.retired(t):
            probs.append(f"{eid}: {t['id']} was rejected by the owner and is not used")
        elif t["status"] not in CAT.PLANNABLE:
            probs.append(f"{eid}: {t['id']} is '{t['status']}'")
        a, b = e.get("start_s"), e.get("end_s")
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or not 0 <= a < b <= dur:
            probs.append(f"{eid}: times {a}-{b} are outside the {dur:.1f} s clip")
            continue
        ok_edits.append(e)
        if not e.get("rationale"):
            probs.append(f"{eid}: no rationale")
        q = (e.get("evidence") or {}).get("quote", "")
        loc = locate(cues, q) if q else None
        if not loc:
            probs.append(f"{eid}: the quoted words are not in the clip")
        else:
            if e["technique_id"] in ("fact_card_cutaway", "location_card") and (a < MIN_CARD_START - 1e-6 or b > dur - MIN_CARD_TAIL + 1e-6):
                probs.append(f"{eid}: a cutaway must not cover the first {MIN_CARD_START:.0f} s or last {MIN_CARD_TAIL:.0f} s")
            if e["technique_id"] in ZOOM_TECHS and a < MIN_ZOOM_START - 1e-6:
                probs.append(f"{eid}: no zoom in the first {MIN_ZOOM_START} s")
            if abs(a - loc["start"]) > 2.5 and e["technique_id"] != "gradual_push_in":
                warns.append(f"{eid}: starts {abs(a - loc['start']):.1f} s from the quoted words")
        pr = e.get("params", {})
        if e["technique_id"] in GRAPHIC_TECHS and q:
            for fld in ("figure", "label", "body"):
                if pr.get(fld):
                    probs += [f"{eid}: {p}" for p in (figure_problems if fld == "figure" else number_problems)(pr[fld], q)]
        if e["technique_id"] == "wide_view" and (a < MIN_CARD_START - 1e-6 or b > dur - MIN_CARD_TAIL + 1e-6):
            probs.append(f"{eid}: a change of picture must not cover the first {MIN_CARD_START:.0f} s or last {MIN_CARD_TAIL:.0f} s")
        if e["technique_id"] == "stat_chip":
            for k, lo, hi in (("position_x", 0.1, 0.9), ("position_y", 0.05, 0.95), ("scale", 0.5, 1.0)):
                if k in pr and not lo <= float(pr[k]) <= hi:
                    probs.append(f"{eid}: chip {k} {pr[k]} is outside {lo}-{hi}")
        if e["technique_id"] == "source_cutaway":
            shot = (shots or {}).get(str(pr.get("shot_id") or ""))
            if not shot or e.get("asset_id") != pr.get("shot_id"):
                probs.append(f"{eid}: the shot is not in the library or does not match the edit")
            elif b - a > float(shot["duration_s"]) + 1e-6:
                probs.append(f"{eid}: the cutaway is longer than its shot ({shot['duration_s']} s)")
            elif abs(float(pr.get("focus_x", -1)) - float(shot["focus_x"])) > 1e-6:
                probs.append(f"{eid}: focus does not match the shot's record")
            if e["technique_id"] == "source_cutaway" and (a < MIN_CARD_START - 1e-6 or b > dur - MIN_CARD_TAIL + 1e-6):
                probs.append(f"{eid}: a cutaway must not cover the first {MIN_CARD_START:.0f} s or last {MIN_CARD_TAIL:.0f} s")
        if e["technique_id"] in ZOOM_TECHS:
            z, lim = pr.get("zoom", 0), t["parameters"]["zoom"]
            if not lim["min"] <= z <= lim["max"]:
                probs.append(f"{eid}: zoom {z} is outside {lim['min']}-{lim['max']}")
    for i, a in enumerate(ok_edits):
        for b in ok_edits[i + 1:]:
            if a["technique_id"] in cat_by and b["technique_id"] in cat_by and _conflicting(cat_by, a, b):
                probs.append(f"{a['edit_id']} ({a['technique_id']}) and {b['edit_id']} ({b['technique_id']}) conflict at the same time")
    au = plan.get("audio") or {}
    if au.get("music") and not (au["music"].get("asset_id") and au["music"].get("sha256")):
        probs.append("music has no asset id and hash")
    if not edits and not au.get("music") and not plan.get("absence"):
        warns.append("an empty plan should say why nothing was added")
    return {"ok": not probs, "problems": probs, "warnings": warns}


# ---------------------------------------------------------------------------------------------------------------------------- plan -> render
def plan_to_story(plan: dict, include: set[str] | None = None) -> dict:
    """The renderable part of a plan, keyed by ids and hashes (never file paths, so a version's identity does not depend on where files live).
    include: which parts to render: {'visuals', 'audio'} (default both)."""
    inc = include or {"visuals", "audio"}
    zooms, graphics, cutaways = [], [], []
    if "visuals" in inc:
        for e in plan["edits"]:
            t, p = e["technique_id"], e.get("params", {})
            if t in ZOOM_TECHS:
                zooms.append({"start": e["start_s"], "end": e["end_s"], "zoom": p["zoom"], "ramp": round(p.get("ramp", 0.4), 2)})
            elif t == "stat_chip":
                graphics.append({k: v for k, v in {"kind": "stat", "start": e["start_s"], "end": e["end_s"], "figure": p.get("figure"), "label": p.get("label"), "palette": p.get("palette"),
                                                                                                                                    "position_x": p.get("position_x"), "position_y": p.get("position_y"), "scale": p.get("scale")}.items() if v not in (None, "")})
            elif t == "wide_view":
                cutaways.append({"kind": "wide", "start": e["start_s"], "end": e["end_s"]})
            elif t == "source_cutaway":
                cutaways.append({"start": e["start_s"], "end": e["end_s"], "asset_id": p["shot_id"], "src_start": float(p.get("src_offset", 0.0)), "focus_x": p["focus_x"], **({"sha256": p["sha256"]} if p.get("sha256") else {})})
            elif t in ("fact_card_cutaway", "location_card"):
                graphics.append({k: v for k, v in {"kind": "card", "start": e["start_s"], "end": e["end_s"], "heading": p.get("heading"), "figure": p.get("figure"), "body": p.get("body"), "palette": p.get("palette")}.items() if v not in (None, "")})
    story: dict = {}
    if zooms:
        story["zooms"] = zooms
    if graphics:
        story["graphics"] = graphics
    if cutaways:
        story["cutaways"] = cutaways
    au = plan.get("audio") or {}
    if "audio" in inc and (au.get("music") or au.get("sfx")):
        a: dict = {}
        if au.get("music"):
            m = au["music"]
            a["music"] = {k: m[k] for k in ("asset_id", "sha256", "start_s", "level_db_under_dialogue", "fade_in_s", "fade_out_s", "lowpass_hz", "highpass_hz") if k in m}
        sf = [{k: x[k] for k in ("asset_id", "sha256", "t", "db")} for x in au.get("sfx", [])]
        if sf:
            a["sfx"] = sf
        story["audio"] = a
    return story


def applied_edits(plan: dict, include: set[str]) -> list[dict]:
    """What a render built from this plan carries in the version's meta (scoring and review read it). 'verified' stays None until frames are checked."""
    if "visuals" not in include:
        return []
    return [{"edit_id": e["edit_id"], "technique_id": e["technique_id"], "start_s": e["start_s"], "end_s": e["end_s"], "rationale": e["rationale"], "evidence": e["evidence"]["quote"],
             "clearance": "ok", "verified": None, "params": e.get("params", {})} for e in plan["edits"]]


def resolve_story_for_render(session, settings: Settings, story: dict, campaign_id: str, *, platform: str | None = None) -> tuple[dict, list[dict]]:
    """Turn a stored story (asset ids + hashes) into an adapter request: paths, titles and rights_state, after re-evaluating rights NOW.
    Raises AssetError when anything is not usable. Returns (adapter_story, rights_log)."""
    out = {k: v for k, v in story.items() if k in ("zooms", "graphics")}
    log: list[dict] = []
    if story.get("cutaways"):
        out["cutaways"] = []
        for c in story["cutaways"]:
            if c.get("kind") == "wide":                 # the clip's own picture: no library asset, nothing to clear
                out["cutaways"].append({"kind": "wide", "start": c["start"], "end": c["end"], "title": "Wider view of the same shot"})
                continue
            a = AST.require_renderable(session, settings, c["asset_id"], campaign_id, purpose="preview")
            if a.type != "broll" or c.get("sha256") != a.sha256:
                raise AST.AssetError("asset_blocked", f"{a.title}: the library shot changed since the plan was made, or is not a shot")
            ev = AST.evaluate(a, AST.current_clearance(session, a.id, campaign_id), settings)
            log.append({"asset_id": a.id, "title": a.title, "sha256": a.sha256, "rights_state": ev["state"], "kind": "cutaway"})
            out["cutaways"].append({"start": c["start"], "end": c["end"], "src_start": c["src_start"], "focus_x": c["focus_x"], "asset_id": a.id, "title": a.title, "path": str(AST.resolve_path(a)), "sha256": a.sha256, "rights_state": ev["state"]})
    au = story.get("audio")
    if au:
        ra: dict = {}

        def one(item: dict, kind: str) -> dict:
            a = AST.require_renderable(session, settings, item["asset_id"], campaign_id, purpose="preview")
            if problem := AST.platform_problem(a, platform):
                raise AST.AssetError("asset_platform_blocked", f"{a.title}: {problem}.")
            if AST.current_clearance(session, a.id, campaign_id)["status"] == "prohibited":
                raise AST.AssetError("asset_blocked", f"{a.title}: this campaign prohibits this audio.")
            if item.get("sha256") != a.sha256:
                raise AST.AssetError("asset_blocked", f"{a.title}: the library file changed since the plan was made")
            ev = AST.evaluate(a, AST.current_clearance(session, a.id, campaign_id), settings)
            log.append({"asset_id": a.id, "title": a.title, "sha256": a.sha256, "rights_state": ev["state"], "kind": kind})
            return {"asset_id": a.id, "title": a.title, "path": str(AST.resolve_path(a)), "sha256": a.sha256, "rights_state": ev["state"]}
        if au.get("music"):
            m = one(au["music"], "music")
            a = session.get(M.Asset, au["music"]["asset_id"])
            if (a.has_lyrics or "unknown") != "no":
                raise AST.AssetError("asset_blocked", f"{a.title}: lyrics are not ruled out, and a dialogue-first mix needs an instrumental bed")
            ra["music"] = {**m, **{k: au["music"][k] for k in ("start_s", "level_db_under_dialogue", "fade_in_s", "fade_out_s", "lowpass_hz", "highpass_hz") if k in au["music"]}}
        ra["sfx"] = [{**{k: v for k, v in one(x, "sfx").items() if k in ("asset_id", "title", "path", "sha256")}, "t": x["t"], "db": x["db"]} for x in au.get("sfx", [])]
        out["audio"] = ra
    return out, log


# ----------------------------------------------------------------------------------------------------------------------------------- model
TECH_ENUM = ["emphasis_push_in", "gradual_push_in", "fact_card_cutaway", "location_card", "source_cutaway"]       # stat_chip and wide_view: rejected by the owner 2026-12-15 (catalog owner_retired)
SCHEMA_JSON = {"type": "object", "properties": {
    "edits": {"type": "array", "items": {"type": "object", "properties": {
        "technique_id": {"type": "string", "enum": TECH_ENUM}, "quote": {"type": "string"}, "beat": {"type": "string", "enum": ["hook", "setup", "turn", "payoff", "aside"]},
        "rationale": {"type": "string"}, "shot_id": {"type": "string"}, "figure": {"type": "string"}, "label": {"type": "string"}, "heading": {"type": "string"}, "body": {"type": "string"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]}}, "required": ["technique_id", "quote", "beat", "rationale", "confidence"]}},
    "music_asset_id": {"type": "string"}, "music_why": {"type": "string"}, "sfx_on_edits": {"type": "array", "items": {"type": "integer"}},
    "no_edit_reason": {"type": "string"}}, "required": ["edits", "no_edit_reason"]}

SYSTEM = """You are a restrained short-form video editor. You are given the spoken words of one finished vertical clip, with caption timing, and a list of editing techniques the software can really produce.
Decide which, if any, editing choices are clearly motivated by what the speaker says. Doing nothing is a valid and often good answer: return an empty "edits" list and say why in "no_edit_reason".
Rules:
- Every edit must quote words EXACTLY as they appear in the caption text (copy a short phrase, 4 to 14 words). Do not paraphrase.
- A fact card may show only what the speaker said: copy the number, unit or place from the quote (for example "20 million" may be shown as "20M"). Never add, round, convert or infer a figure.
- Fields each technique needs: fact_card_cutaway needs "heading" (2 to 4 words), "figure" and optionally "body" (one short line). location_card needs "figure" set to the place name exactly as spoken. emphasis_push_in and gradual_push_in need no extra fields. source_cutaway needs "shot_id" from the CUTAWAY SHOTS list; it briefly shows that real shot while the speaker keeps talking, so use it only at a beat where the line lands, never on an emotional admission, and never to imply the shot shows what is being discussed.
- Use few edits: usually 0 to 3 for a 30 to 40 second clip. Do not place edits at regular intervals. Do not use an edit just because it is available.
- emphasis_push_in suits the payoff or a stressed claim. To stress a stated number, use a subtle emphasis_push_in on the spoken payoff; never a floating figure badge or logo-like graphic (the owner rejected them). A blurred full-frame reframe is not a cutaway and is not offered. fact_card_cutaway hides the speaker, so use it rarely and only for a striking figure on a non-emotional line.
- Do not put a cutaway in the first 2 seconds or last 2 seconds.
- music_asset_id: choose from the provided list only if background music clearly suits the content and the speaker is not emotional or intense; otherwise leave it empty. sfx_on_edits: indexes (0-based) of at most 2 graphic edits that deserve a quiet sound accent; usually none.
Answer in the JSON schema. Keep every rationale to one sentence that points at the words."""


def propose_prompt(cues: list[dict], headline: str, duration: float, catalog: dict, music: list[dict], shots: list[dict] | None = None) -> str:
    techs = "\n".join(f"- {t['id']}: {t['purpose']} Use when: {'; '.join(t['when_to_use'][:2])}. Avoid: {'; '.join(t['when_not_to_use'][:2])}." for t in CAT.plannable(catalog) if t["id"] in TECH_ENUM)
    cue_text = "\n".join(f"[{c['start']:.1f}-{c['end']:.1f}] {c['text']}" for c in cues)
    mus = "\n".join(f"- {m['asset_id']}: {m['title']} (mood: {m['mood'] or 'unspecified'}; {m['rights_state'].replace('_', ' ')})" for m in music) or "(no music is available)"
    sh = "\n".join(f"- {x['asset_id']}: {x['title']} ({x['duration_s']:.1f} s; {x['subject'] or 'subject unspecified'}; a real shot from this episode, from a different moment)" for x in (shots or [])) or "(no shots are available: do not use source_cutaway)"
    return f"HEADLINE: {headline}\nCLIP LENGTH: {duration:.1f} s\n\nTECHNIQUES AVAILABLE:\n{techs}\n\nMUSIC BEDS AVAILABLE (all instrumental):\n{mus}\n\nCUTAWAY SHOTS AVAILABLE (real footage from the episode):\n{sh}\n\nCAPTIONS (clip time in seconds):\n{cue_text}"


def chip_placer(settings: Settings, version: M.ClipVersion):
    """The real placer: faces are measured in the clean version's own frames. Off when the settings say so (unit tests with synthetic videos)."""
    if not getattr(settings, "chip_safezone", True) or not getattr(version, "mp4_path", None):
        return None
    from . import safezone as SZ

    def place(e: dict):
        pr = e["params"]
        z, why = SZ.place_chip(Path(version.mp4_path), e["start_s"], e["end_s"], str(pr.get("figure") or ""), str(pr.get("label") or ""), boxes=SZ.face_boxes)
        return z, why
    return place


def plan_from_answer(session, settings: Settings, version: M.ClipVersion, out: dict, planner: dict, catalog: dict, cues: list[dict], lib: dict) -> dict:
    """Turn an answer (from the model, or written by the operator) into a validated plan. The same code, the same checks, whoever suggested the edits."""
    clip = session.get(M.Clip, version.clip_id)
    sugg = [x for x in (out.get("edits") or []) if isinstance(x, dict)]
    shots = {x["asset_id"]: x for x in lib.get("shots", [])}
    plan = build_plan(version=version, cues=cues, suggestions=sugg, catalog=catalog, planner=planner, absence_reason=str(out.get("no_edit_reason") or ""), shots=shots, placer=chip_placer(settings, version))
    music_id = str(out.get("music_asset_id") or "").strip() or None
    if music_id and music_id not in {m["asset_id"] for m in lib["music"]}:
        plan["dropped"].append({"technique_id": "music_bed_ducked", "quote": "", "reason": f"{music_id!r} is not an available music bed"})
        music_id = None
    kept = {e["edit_id"] for e in plan["edits"]}
    sfx_on = [f"e{i + 1}" for i in (out.get("sfx_on_edits") or []) if isinstance(i, int) and 0 <= i < len(sugg) and f"e{i + 1}" in kept]
    plan["audio"], notes = audio_plan(session, settings, clip.campaign_id, plan["edits"], music_id, sfx_on, str(out.get("music_why") or ""), sfx_at=out.get("sfx_at") or {})
    for n in notes:
        plan["dropped"].append({"technique_id": "audio", "quote": "", "reason": n})
    lvl = out.get("music_level_db")
    if plan["audio"]["music"] and isinstance(lvl, (int, float)) and not isinstance(lvl, bool):
        plan["audio"]["music"]["level_db_under_dialogue"] = float(max(-24.0, min(-6.0, lvl)))      # how far under the voice the bed sits when nobody is speaking over it; ducking still lowers it for speech
    for key, fld, lo, hi in (("music_lowpass_hz", "lowpass_hz", 1500, 12000), ("music_highpass_hz", "highpass_hz", 20, 400)):
        v = out.get(key)
        if plan["audio"]["music"] and isinstance(v, (int, float)) and not isinstance(v, bool):
            plan["audio"]["music"][fld] = float(max(lo, min(hi, v)))
    if plan["audio"]["music"] or plan["audio"]["sfx"]:
        plan["absence"] = None
    cat_row = session.get(M.ClipCategory, version.clip_id)
    PREF.apply_to_plan(plan, PREF.effective(session, clip.campaign_id, cat_row.category if cat_row else None, (version.spec or {}).get("preset")))      # confirmed owner preferences only
    plan["validation"] = validate_plan(plan, version, cues, catalog, shots=shots)
    return plan


def propose(session, settings: Settings, version: M.ClipVersion, chat_json, model: str, catalog: dict | None = None) -> dict:
    catalog = catalog or CAT.load()
    if (version.spec or {}).get("story"):
        raise PlanError("already_story", "This version already has Story Edit applied. Plan from the clean version instead.")
    clip = session.get(M.Clip, version.clip_id)
    cues = load_cues(version)
    if not cues:
        raise PlanError("no_cues", "This version has no caption timing on disk, so edits cannot be placed on its timeline.")
    lib = library_for_planner(session, settings, clip.campaign_id)
    out = chat_json(model, SYSTEM, propose_prompt(cues, version.headline, version.duration_s, catalog, lib["music"], lib.get("shots", [])), SCHEMA_JSON, num_ctx=8192, num_predict=1600, temperature=0.2, timeout=300)
    return plan_from_answer(session, settings, version, out, {"kind": "model", "model": model, "temperature": 0.2}, catalog, cues, lib)


def propose_manual(session, settings: Settings, version: M.ClipVersion, answer: dict, note: str = "", catalog: dict | None = None) -> dict:
    """A plan written by a person (or by the operator on the owner's behalf). It goes through exactly the placement, grounding and rights checks a model's plan does."""
    catalog = catalog or CAT.load()
    if (version.spec or {}).get("story"):
        raise PlanError("already_story", "This version already has Story Edit applied. Plan from the clean version instead.")
    clip = session.get(M.Clip, version.clip_id)
    cues = load_cues(version)
    if not cues:
        raise PlanError("no_cues", "This version has no caption timing on disk, so edits cannot be placed on its timeline.")
    lib = library_for_planner(session, settings, clip.campaign_id)
    return plan_from_answer(session, settings, version, answer, {"kind": "operator", "note": (note or "written by hand, not by the model")[:200]}, catalog, cues, lib)


def store_plan(session, clip_id: str, plan: dict) -> M.StoryPlan:
    p = M.StoryPlan(id=S.new_id("stp"), clip_id=clip_id, base_version_id=plan["target_version_id"], catalog_version=plan["catalog_version"], planner=plan["planner"].get("kind", ""),
                    model=plan["planner"].get("model", ""), plan_json=S.canon(plan))
    session.add(p)
    S.audit(session, "story_plan.proposed", "clip", clip_id, {"plan_id": p.id, "version": plan["target_version_id"], "edits": len(plan["edits"])})
    session.flush()
    return p


def plan_view(p: M.StoryPlan) -> dict:
    d = json.loads(p.plan_json)
    d["plan_id"] = p.id
    d["created_at"] = p.created_at.isoformat()
    return d


def render_from_plan(session, settings: Settings, plan_id: str, variant: str) -> M.Job:
    """Queue a render of a stored plan as a NEW version (the original is never touched). variant: 'visuals' (pictures only), 'audio' (the planned music and sound accents only) or 'visuals_audio' (both)."""
    row = session.get(M.StoryPlan, plan_id)
    if not row:
        raise PlanError("not_found", "No such plan.")
    plan = json.loads(row.plan_json)
    base = session.get(M.ClipVersion, row.base_version_id)
    if (base.spec or {}).get("story"):
        raise PlanError("already_story", "The plan's version already has Story Edit applied.")
    cat = CAT.load()
    camp = session.get(M.Clip, base.clip_id).campaign_id
    val = validate_plan(plan, base, load_cues(base), cat, shots={x["asset_id"]: x for x in library_for_planner(session, settings, camp).get("shots", [])})
    if not val["ok"]:
        raise PlanError("plan_invalid", "This plan does not validate: " + "; ".join(val["problems"][:3]), problems=val["problems"])
    if variant not in ("visuals", "audio", "visuals_audio"):
        raise PlanError("bad_variant", "variant must be visuals, audio or visuals_audio")
    include = {"visuals"} if variant == "visuals" else {"audio"} if variant == "audio" else {"visuals", "audio"}
    story = plan_to_story(plan, include)
    if not story or (variant == "visuals" and not (story.get("zooms") or story.get("graphics") or story.get("cutaways"))) or (variant == "audio" and not story.get("audio")):
        raise PlanError("nothing_to_render", "This plan has nothing to render for that variant: an empty plan is valid, and means the clip stays as it is.")
    full = base.spec
    spec = {**S.normalized_spec(full), "story": story}
    from . import disclosure as DSC, packages as PKG
    if not PKG.RUN_PROFILE.match(full["profile"]) and not (spec.get("style") or {}).get("disclosure_y"):
        spec["style"] = {**(spec.get("style") or {}), **DSC.DISCLOSURE_SAFE_STYLE}      # named profiles use the shared preset, whose disclosure box overlapped the headline; production profiles already have the safe copy
    h = S.spec_hash(full["profile"], full["preset"], spec)
    ex = session.execute(select_version(base.clip_id, h)).scalar_one_or_none()
    if ex:
        raise PlanError("exists", f"An identical version already exists (v{ex.number}).", version_id=ex.id)
    version_id = S.new_id("ver")
    key = f"story:{plan_id}:{variant}"
    prior = list(session.execute(select(M.Job).where((M.Job.idempotency_key == key) | M.Job.idempotency_key.like(key + ":retry%"))).scalars())
    if prior and all(j.status in ("failed", "cancelled") for j in prior):            # a render that failed (or was cancelled) may be asked for again; a running or finished one is never duplicated
        key = f"{key}:retry{len(prior)}"
    job = S.enqueue_job(session, kind="render_revision", resource="gpu", key=key, subject=("clip", base.clip_id),
                        payload={"version_id": version_id, "clip_id": base.clip_id, "base_version_id": base.id, "profile": full["profile"], "preset": full["preset"], "spec": spec, "kind": "story_edit",
                                 "plan_id": plan_id, "variant": variant, "catalog_version": plan["catalog_version"], "applied_edits": applied_edits(plan, include), "operations": [], "headline_options": False,
                                 "preference_version": (plan.get("preferences") or {}).get("version")})
    S.audit(session, "story_edit.render_queued", "clip", base.clip_id, {"plan_id": plan_id, "variant": variant, "job_id": job.id, "spec_hash": h})
    return job


def select_version(clip_id: str, spec_hash: str):
    from sqlalchemy import select
    return select(M.ClipVersion).where(M.ClipVersion.clip_id == clip_id, M.ClipVersion.spec_hash == spec_hash)


# ------------------------------------------------------------------------------------------------------------------------ owner revisions of a plan
def revise_plan(session, settings: Settings, plan_id: str, instruction: str = "", operations: list[dict] | None = None, preview: bool = False) -> dict:
    """Apply the owner's changes (plain English and/or structured operations) to a stored plan. Produces a NEW plan row (never edits the old one), or, with preview, only what WOULD happen.
    Nothing is rendered, and the new plan is 'planned, not rendered' until the owner renders it as a new version."""
    row = session.get(M.StoryPlan, plan_id)
    if not row:
        raise PlanError("not_found", "No such plan.")
    plan = json.loads(row.plan_json)
    base = session.get(M.ClipVersion, row.base_version_id)
    cues, cat = load_cues(base), CAT.load()
    clip = session.get(M.Clip, base.clip_id)
    lib = library_for_planner(session, settings, clip.campaign_id)
    shots = {x["asset_id"]: x for x in lib.get("shots", [])}
    interp = REV.interpret(instruction, plan) if instruction.strip() else {"operations": [], "routed": [], "unmapped": [], "questions": [], "interpreter": "structured"}
    ops = [*interp["operations"], *(operations or [])]
    new, report = REV.apply_operations(plan, ops, catalog=cat, music=lib["music"], placer=chip_placer(settings, base), instruction=instruction, from_plan_id=plan_id,
                                       validate=lambda p: validate_plan(p, base, cues, cat, shots=shots)["problems"], interpreter=interp["interpreter"])
    new["validation"] = validate_plan(new, base, cues, cat, shots=shots)
    applied = new["revision"]["applied"]
    out = {"interpretation": {k: interp[k] for k in ("operations", "routed", "unmapped", "questions", "interpreter")}, "report": report, "applied": applied, "validation": new["validation"],
           "state": "planned, not rendered" if applied else "nothing changed", "plan_id": None, "proposed_preferences": []}
    if preview or not applied or not new["validation"]["ok"]:
        out["preview"] = bool(preview)
        if applied and not new["validation"]["ok"]:
            out["state"] = "not stored: the result does not validate"
        out["plan"] = new if preview else None
        return out
    stored = store_plan(session, base.clip_id, new)
    PREF.record_signals(session, base.clip_id, stored.id, plan, report, (base.spec or {}).get("preset"))
    out["proposed_preferences"] = [PREF.view(p) for p in PREF.suggest(session)]
    out["plan_id"] = stored.id
    out["plan"] = plan_view(stored)
    return out
