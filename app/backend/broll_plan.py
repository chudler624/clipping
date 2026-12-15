"""Contextual B-roll planning for one clean version: the local model proposes what a line might need (or that nothing helps); code validates, sources per story from the authorised
recording and the rights-cleared library, decides honestly (footage / accurate graphic / skip) and writes the provenance. The result is an ordinary Story plan (planner kind 'broll'),
rendered through the existing path as a NEW version under the continuing dialogue. Nothing is hard-coded to any subject, clip or campaign."""
from __future__ import annotations
import json
from pathlib import Path

from . import assets as AST, broll as B, models as M, requirements as R, services as S, shots as SH, story_catalog as CAT, story_edit as SE
from .settings import Settings

NEED_SCHEMA = {"type": "object", "properties": {"needs": {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {
    "quote": {"type": "string"}, "helps": {"type": "boolean"}, "concept": {"type": "string"}, "kind": {"type": "string", "enum": ["illustrative", "specific"]},
    "subject": {"type": "string"}, "subject_type": {"type": "string", "enum": ["", "place", "person", "organization", "event", "thing"]}, "why": {"type": "string"}},
    "required": ["quote", "helps", "concept", "kind", "why"]}}}, "required": ["needs"]}
NEED_SYSTEM = """You advise an editor of short vertical podcast clips. You are given the spoken words of ONE finished clip, with timing. Decide, line by line, whether a cutaway picture would help the viewer
understand or feel that line, and if so what the picture should show. Most lines need no picture: a speaker's face usually carries the line, and doing nothing is a good answer (return an empty list, or helps=false).
For each line you propose: quote (copied exactly from the captions), concept (two to five plain words describing the picture), kind, why.
kind = "illustrative" when the line is about a general idea any viewer can picture (an activity, a feeling, a kind of place). kind = "specific" when the line names or points at one particular
person, place, event, company or thing (a proper name, or 'our/my ...'): then give subject and subject_type. Never invent a subject the words do not say. Propose at most two pictures."""


def propose_needs(chat, model: str, cues: list[dict], headline: str, duration: float) -> list[dict]:
    cue_text = "\n".join(f"[{c['start']:.1f}-{c['end']:.1f}] {c['text']}" for c in cues)
    out = chat(model, NEED_SYSTEM, f"HEADLINE: {headline}\nCLIP LENGTH: {duration:.1f} s\n\nCAPTIONS (clip time in seconds):\n{cue_text}", NEED_SCHEMA, num_ctx=8192, num_predict=900, temperature=0.2, timeout=300)
    return [x for x in (out.get("needs") or []) if isinstance(x, dict)]


SHOT_SCHEMA = {"type": "object", "properties": {"concepts": {"type": "array", "maxItems": 8, "items": {"type": "string"}}, "description": {"type": "string"}, "shows_person": {"type": "boolean"}},
               "required": ["concepts", "description", "shows_person"]}
SHOT_PROMPT = ("Describe this still frame from a video for a picture editor. List up to 8 plain nouns or short noun phrases for what is clearly visible (objects, place, activity, screen content). "
               "Say whether any person is visible. Do not guess names, brands or locations that are not written in the frame.")


def policy_for(session, campaign_id: str) -> dict:
    """What the campaign allows for pictures. Conservative defaults: only real campaign footage, no generated footage, plain graphics fine. The owner can confirm different values in the campaign's requirements."""
    g = lambda k, d: (lambda v: d if v is None else v)(R.confirmed(session, campaign_id, k))
    return {"real_footage_only": bool(g("broll_real_footage_only", True)), "generated_footage": bool(g("broll_generated_footage_allowed", False)), "graphics_allowed": bool(g("broll_graphics_allowed", True))}


def library_candidates(session, settings: Settings, campaign_id: str) -> list[dict]:
    """Rights- and campaign-evaluated library shots, as candidates. A shot of a person is never taken for B-roll (a person on screen may be speaking under another voice)."""
    lib = SE.library_for_planner(session, settings, campaign_id)
    out = []
    for s in lib.get("shots", []):
        a = session.get(M.Asset, s["asset_id"])
        cl = AST.current_clearance(session, a.id, campaign_id)
        out.append({"asset_id": a.id, "title": a.title, "concepts": s.get("tags", []), "depicts": "specific" if s.get("subject") else "generic", "subjects": [s["subject"]] if s.get("subject") else [],
                    "verified_subjects": [], "person_speaking": bool(s.get("subject")), "reaction": False, "rights_state": s["rights_state"], "campaign_cleared": a.origin in ("campaign_footage", "campaign_provided") or cl["status"] == "cleared",
                    "origin": a.origin, "source_t": None, "duration_s": s["duration_s"], "sha256": a.sha256, "focus_x": s["focus_x"], "from": "library"})
    for w in lib.get("withheld_shots", []):
        a = session.get(M.Asset, w["asset_id"])
        out.append({"asset_id": a.id, "title": a.title, "concepts": [], "depicts": "generic", "subjects": [], "verified_subjects": [], "person_speaking": True, "reaction": True, "rights_state": "local_preview_only",
                    "campaign_cleared": True, "origin": a.origin, "source_t": None, "duration_s": a.duration_s, "sha256": a.sha256, "focus_x": 0.5, "from": "library"})
    return out


def episode_candidates(idx: dict, vision, vision_model: str, source_authorised: bool) -> list[dict]:
    """The shots found around THIS story in the authorised recording that show no person, each described by the local vision model."""
    out = []
    for sh in idx.get("shots", []):
        if "excerpt" not in sh:
            continue
        try:
            d = vision(vision_model, sh["frame"], SHOT_PROMPT, SHOT_SCHEMA)
        except Exception as e:                                       # a shot that cannot be described cannot be matched: it is logged, not guessed
            out.append({"asset_id": f"idx:{sh['excerpt_sha256'][:10]}", "title": f"shot at {sh['t0']:.1f} s", "concepts": [], "depicts": "generic", "subjects": [], "verified_subjects": [], "person_speaking": False,
                        "reaction": False, "rights_state": "local_preview_only", "campaign_cleared": source_authorised, "origin": "campaign_footage", "source_t": sh["excerpt_src_start"], "duration_s": sh["excerpt_s"],
                        "sha256": sh["excerpt_sha256"], "focus_x": 0.5, "from": "episode", "excerpt": sh["excerpt"], "describe_error": f"{type(e).__name__}: {str(e)[:120]}"})
            continue
        out.append({"asset_id": f"idx:{sh['excerpt_sha256'][:10]}", "title": f"shot at {sh['t0']:.1f} s: {(d.get('description') or '')[:60]}", "concepts": [str(x) for x in d.get("concepts", [])],
                    "depicts": "generic", "subjects": [], "verified_subjects": [], "person_speaking": bool(d.get("shows_person")), "reaction": False, "rights_state": "local_preview_only",
                    "campaign_cleared": source_authorised, "origin": "campaign_footage", "source_t": sh["excerpt_src_start"], "duration_s": sh["excerpt_s"], "sha256": sh["excerpt_sha256"], "focus_x": 0.5,
                    "from": "episode", "excerpt": sh["excerpt"], "description": d.get("description", "")})
    return out


def _register(session, settings: Settings, clip: M.Clip, version: M.ClipVersion, c: dict, decision: dict, source: M.Source) -> M.Asset:
    a, _ = AST.register_asset(
        session, settings, type="broll", title=f"B-roll for {clip.code}: {decision['need']['concept'] or 'shot'} (episode {c['source_t']:.0f} s)", path=c["excerpt"], creator="The campaign's authorised source recording",
        source_ref=f"excerpt of {Path(source.path).name} at {c['source_t']:.2f} s (source sha256 {str(source.sha256)[:16]}); found by the app for {clip.code} v{version.number}", origin="campaign_footage",
        creation_method="verbatim excerpt of the campaign-authorised recording, cut with FFmpeg by the B-roll indexer", license_name="Campaign-provided episode footage",
        license_source=f"source {source.id}: {source.authorization_note or 'authorised by the owner'}", license_evidence=f"Campaign-supplied recording authorised by the owner ({source.authorization_note or 'see source record'}); excerpt sha256 {c['sha256']}",
        commercial_use="unknown", sync_permission="yes", modification_permission="yes", attribution_required="yes", attribution_text="Credit the campaign's podcast in the caption (a campaign requirement).",
        has_lyrics="no", campaign_restrictions="Illustrative footage from the same recording; it must not be presented as footage of anything the speaker is describing.",
        purposes=list(c["concepts"]) + [f"focus_x:{c['focus_x']}", "subject:"], notes=c.get("description", ""), use_scope="experiment")
    return a


def build(session, settings: Settings, version: M.ClipVersion, chat, model: str, vision, vision_model: str, indexer=SH.index_window, catalog: dict | None = None) -> dict:
    catalog = catalog or CAT.load()
    if (version.spec or {}).get("story"):
        raise SE.PlanError("already_story", "B-roll is planned from the clean version, not on top of a Story Edit version.")
    clip = session.get(M.Clip, version.clip_id)
    source = session.get(M.Source, clip.source_id)
    cues = SE.load_cues(version)
    if not cues:
        raise SE.PlanError("no_cues", "This version has no caption timing on disk, so pictures cannot be placed on its timeline.")
    policy = policy_for(session, clip.campaign_id)
    raw = propose_needs(chat, model, cues, version.headline, version.duration_s)
    checked = [B.validate_need(x, cues, version.duration_s) for x in raw]
    kept, dropped = B.restrain([c["need"] for c in checked if c["ok"]], version.duration_s)
    declined = [{"quote": c.get("quote", ""), "reason": c["reason"]} for c in checked if not c["ok"]]
    cache = settings.data_dir / "broll" / clip.id / version.id
    cands = library_candidates(session, settings, clip.campaign_id)
    idx = None
    authorised = bool(source and source.authorized and Path(source.path).is_file())
    index_note = ""
    if kept and authorised:
        try:
            idx = indexer(source.path, max(0.0, version.source_start - 120.0), version.source_end + 120.0, cache / "index")
            cands += episode_candidates(idx, vision, vision_model, True)
        except Exception as e:
            index_note = f"the source recording could not be searched for shots: {type(e).__name__}: {str(e)[:160]}"
    elif kept:
        index_note = "the source recording is not authorised or its file is missing, so it was not searched"
    window = (version.source_start, version.source_end)
    decisions = [B.decide(n, cands, policy, story_window=window) for n in kept]
    sugg, by_quote = [], {}
    for d in decisions:
        n = d["need"]
        if d["decision"] == "footage":
            c = next(x for x in cands if x["asset_id"] == d["asset_id"])
            asset_id = c["asset_id"]
            if c.get("from") == "episode":
                asset_id = _register(session, settings, clip, version, c, d, source).id
                d["registered_asset_id"] = asset_id
            sugg.append({"technique_id": "source_cutaway", "quote": n["quote"], "shot_id": asset_id, "beat": "setup", "rationale": f"{d['why_chosen']}. {n.get('why', '')}".strip(), "confidence": "medium"})
        elif d["decision"] == "graphic":
            sugg.append({"technique_id": "location_card", "quote": n["quote"], "figure": d["graphic"]["place"], "beat": "setup", "rationale": f"{d['reason']}. {n.get('why', '')}".strip(), "confidence": "medium"})
        else:
            continue
        by_quote[n["quote"]] = d
    lib = SE.library_for_planner(session, settings, clip.campaign_id)
    reasons = "; ".join(f"'{d['need']['quote'][:50]}': {d.get('reason')}" for d in decisions if d["decision"] == "skip") or "; ".join(x["reason"] for x in declined)[:300]
    out = {"edits": sugg, "no_edit_reason": ("No picture was added. " + reasons + (" " + index_note if index_note else "")).strip()}
    plan = SE.plan_from_answer(session, settings, version, out, {"kind": "broll", "model": model, "vision_model": vision_model, "note": "the app decided whether pictures help, found them per story, and logged why"}, catalog, cues, lib)
    for e in plan["edits"]:
        d = by_quote.get(e["evidence"]["quote"])
        if d and e["technique_id"] == "source_cutaway":
            e["params"]["disclosure"] = d["disclosure"]
            e["params"]["broll"] = {"role": d["role"], "need_kind": d["need"]["kind"], "concept": d["need"]["concept"], "why": d["need"].get("why", ""), "chosen_sha256": d["chosen_sha256"], "cache": str(cache)}
            e["clearance"] = "campaign_footage_preview_only"
    prov = B.provenance(clip.id, "", decisions, {"model": model, "vision_model": vision_model, "policy": policy, "catalog_version": catalog["catalog_version"], "source_id": source.id if source else None,
                                                   "source_sha256": source.sha256 if source else None, "story_window_s": list(window), "index": {"shots": len(idx["shots"]) if idx else 0, "without_person": idx["shots_without_a_person"] if idx else 0,
                                                   "scene_threshold": idx["scene_threshold"] if idx else None, "searched_window_s": idx["window"] if idx else None, "note": index_note},
                                                   "proposed": len(raw), "declined": declined, "restrained_away": dropped, "cache_dir": str(cache)})
    plan["broll"] = prov
    plan["broll_summary"] = {"proposed": len(raw), "footage": sum(1 for d in decisions if d["decision"] == "footage" and d.get("asset_id")), "graphic": sum(1 for d in decisions if d["decision"] == "graphic"),
                             "skipped": sum(1 for d in decisions if d["decision"] == "skip") + len(declined)}
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "provenance.json").write_text(json.dumps(prov, indent=1, default=str), encoding="utf-8")
    return plan
