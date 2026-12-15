"""Contextual B-roll decisions. The app, not the operator, decides whether a visual helps a line, what it should show, why and when; it sources the picture per story from rights- and
campaign-cleared footage (or an accurate graphic, or nothing) and records every candidate it considered, so the choice can be reproduced and audited.

Two kinds of need are kept strictly apart:
  illustrative  a general idea ("everything has to be video"); a generic shot may illustrate it, and says so on its face.
  specific      a particular person, place, event or thing ("our property tour in LA"); only verified actual imagery of THAT subject may be used. A look-alike never stands in for it;
                the fallback is an accurate graphic made from the speaker's own words, or the clean shot.

Pure logic (no database, no video). The worker supplies candidates and the policy; nothing here accepts a hand-supplied timestamp or asset as the decision."""
from __future__ import annotations
import re

MIN_START = 2.0                     # never cover the opening
MIN_TAIL = 2.0                      # never cover the ending
MIN_LEN, MAX_LEN = 1.2, 4.5
MAX_NEEDS = 2
MIN_GAP = 6.0
CONTEMPORANEOUS_S = 90.0            # footage taken within this many seconds of the line, in the same recording, is "contemporaneous"
SENTENCE_START = {"and", "but", "so", "then", "now", "well", "yeah", "yes", "no", "you", "the", "that", "this", "it", "he", "she", "we", "they", "there", "what", "when", "why", "how", "if", "i", "i'm", "i've", "i'd", "i'll"}
ACRONYMS_GENERIC = {"CEO", "CFO", "CTO", "TV", "AI", "OK", "US", "USA", "UK", "PR", "HR", "IT", "ROI", "KPI", "SaaS"}
POSSESSIVE = re.compile(r"\b(my|our|his|her|their)\s+([a-z][a-z\-]+(?:\s+[a-z][a-z\-]+)?)", re.I)
STOP = {"the", "a", "an", "of", "in", "on", "at", "to", "and", "or", "for", "with", "is", "are", "was", "were", "it", "its", "that", "this", "as", "by", "from"}


def _stem(w: str) -> str:
    w = w.lower()
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def tokens(text: str) -> set[str]:
    return {_stem(t) for t in re.findall(r"[A-Za-z][A-Za-z\-']+", text or "") if t.lower() not in STOP and len(t) > 2}


def specificity(quote: str) -> dict:
    """Does the line refer to a particular person, place, event or thing (specific), or to a general idea (illustrative)? Conservative: any named entity or 'our/my ...' makes it specific."""
    subjects: list[str] = []
    words = re.findall(r"[A-Za-z][A-Za-z\-'.]*|[.!?,;:]", quote or "")
    start = True
    for w in words:
        if w in ".!?":
            start = True
            continue
        if w in ",;:":
            continue
        core = w.strip(".'")
        if not core:
            continue
        if start:
            start = False
            if core.lower() in SENTENCE_START or core[0].isupper():
                continue
        if core.lower() in SENTENCE_START:
            continue
        if (core[0].isupper() and len(core) > 1 and core not in ACRONYMS_GENERIC) or (core.isupper() and len(core) >= 2 and core not in ACRONYMS_GENERIC):
            if core not in subjects:
                subjects.append(core)
    for m in POSSESSIVE.finditer(quote or ""):
        subjects.append(f"{m.group(1).lower()} {m.group(2).lower()}")
    return {"kind": "specific" if subjects else "illustrative", "subjects": subjects}


def validate_need(raw: dict, cues: list[dict], duration: float) -> dict:
    """One proposed need -> placed and checked, or why not. The model proposes; this decides."""
    from . import story_edit as SE
    why = str(raw.get("why") or "").strip()
    if raw.get("helps") is False:
        return {"ok": False, "skipped": True, "reason": f"the planner judged that no picture helps this line: {why or 'no reason given'}", "quote": raw.get("quote", "")}
    loc = SE.locate(cues, raw.get("quote", ""))
    if not loc:
        return {"ok": False, "reason": "the quote is not in the clip's captions, so it cannot be placed or verified", "quote": raw.get("quote", "")}
    qs, qe = loc["start"], loc["end"]
    a = max(MIN_START, qs)
    if a > duration - MIN_TAIL - MIN_LEN:
        return {"ok": False, "reason": "the line is in the ending, which a picture must not cover", "quote": raw.get("quote", "")}
    b = min(a + max(MIN_LEN, min(MAX_LEN, qe - a)), duration - MIN_TAIL)
    sp = specificity(raw.get("quote", ""))
    declared = raw.get("kind") if raw.get("kind") in ("illustrative", "specific") else sp["kind"]
    kind = "specific" if "specific" in (declared, sp["kind"]) else "illustrative"      # the model may raise specificity, never lower it
    subj = str(raw.get("subject") or "").strip() or (sp["subjects"][0] if sp["subjects"] else "")
    need = {"quote": raw["quote"], "concept": str(raw.get("concept") or "").strip()[:80], "kind": kind, "kind_corrected": declared == "illustrative" and kind == "specific",
            "subject": subj, "subject_type": raw.get("subject_type") or "", "subjects": sp["subjects"], "why": why[:240], "start_s": round(a, 2), "end_s": round(b, 2),
            "quote_start_s": qs, "quote_end_s": qe, "timing": loc["timing"], "cue_index": loc["cue_index"]}
    return {"ok": True, "need": need}


def restrain(needs: list[dict], duration: float) -> tuple[list[dict], list[dict]]:
    """At most MAX_NEEDS pictures per clip, never overlapping or crowding; earlier, more specific lines first."""
    kept, dropped = [], []
    for n in sorted(needs, key=lambda n: (n["start_s"], n["kind"] != "specific")):
        if any(n["start_s"] < k["end_s"] + MIN_GAP and n["end_s"] > k["start_s"] - MIN_GAP for k in kept):
            dropped.append({"quote": n["quote"], "reason": "too close to another picture: restraint"})
        elif len(kept) >= MAX_NEEDS:
            dropped.append({"quote": n["quote"], "reason": f"more than {MAX_NEEDS} pictures in one clip would be busy"})
        else:
            kept.append(n)
    return kept, dropped


def _same_subject(a: str, b: str) -> bool:
    a, b = a.lower().strip(), b.lower().strip()
    return bool(a and b and (a in b or b in a))


def judge(need: dict, c: dict, policy: dict, window: tuple[float, float] | None) -> dict:
    """One candidate against one need: a verdict with the reason, and a score if it can be used."""
    rec = {"asset_id": c["asset_id"], "title": c.get("title", ""), "sha256": c.get("sha256"), "origin": c.get("origin"), "source_t": c.get("source_t")}
    def no(reason): return {**rec, "verdict": "rejected", "reason": reason}
    if c.get("rights_state") == "blocked":
        return no("rights: this asset is blocked")
    if not c.get("campaign_cleared", False):
        return no("campaign: this asset is not cleared for this campaign")
    if policy.get("real_footage_only") and c.get("origin") not in ("campaign_footage", "campaign_provided", "campaign_asset"):
        return no("campaign: only real campaign footage may be used, and this is not")
    if c.get("reaction"):
        return no("a person's reaction from another moment would read as a reaction to this line")
    if c.get("person_speaking"):
        return no("a person visibly speaking under another speaker's voice would confuse the viewer")
    verified = [s for s in c.get("verified_subjects", [])]
    if need["kind"] == "specific":
        if c.get("depicts") != "specific":
            return no("the line names a specific subject and this shot is generic: it could be mistaken for the real thing")
        if not any(_same_subject(need["subject"], s) for s in c.get("subjects", [])):
            return no(f"depicts a different specific subject ({', '.join(c.get('subjects', [])) or 'unnamed'})")
        if not any(_same_subject(need["subject"], s) for s in verified):
            return no("the subject is not verified as the actual thing the speaker means")
    elif c.get("depicts") == "specific":
        return no(f"depicts a different specific subject ({', '.join(c.get('subjects', []))}); an illustration of a general idea must not suggest it")
    overlap = tokens(need["concept"] + " " + need["quote"]) & {_stem(x) for x in c.get("concepts", [])}
    concept = tokens(need["concept"]) & {_stem(x) for x in c.get("concepts", [])}
    if not concept:
        return no(f"not relevant to '{need['concept']}'")
    score = 2.0 * len(concept) + 0.5 * len(overlap - concept)
    contemporaneous = False
    if window and c.get("source_t") is not None and window[0] - CONTEMPORANEOUS_S <= c["source_t"] <= window[1] + CONTEMPORANEOUS_S:
        score += 3.0
        contemporaneous = True
    return {**rec, "verdict": "usable", "reason": "relevant, cleared and honest for this line", "score": score, "contemporaneous": contemporaneous, "concept_overlap": sorted(concept)}


def decide(need: dict, candidates: list[dict], policy: dict, story_window: tuple[float, float] | None = None, allow_generated: bool = False) -> dict:
    gen_note = ("AI-generated footage is prohibited by this campaign; none was made." if not policy.get("generated_footage") else "")
    considered = [judge(need, c, policy, story_window) for c in candidates]
    usable = sorted([c for c in considered if c["verdict"] == "usable"], key=lambda c: (-c["score"], c["asset_id"]))
    base = {"need": need, "considered": considered, "generation_note": gen_note, "asset_id": None, "chosen_sha256": None}
    if usable:
        best = usable[0]
        for c in considered:
            if c is best:
                c["verdict"] = "chosen"
        role = "evidence" if need["kind"] == "specific" else "illustrative"
        subject = need.get("subject") or "the speaker's own subject"
        disclosure = (f"Verified footage of {subject}." if role == "evidence"
                      else f"Illustrative footage of the general idea. It does not show {subject if need['kind'] == 'specific' else 'the speaker or anything the speaker owns'} and is not a reaction to the line.")
        return {**base, "decision": "footage", "role": role, "asset_id": best["asset_id"], "chosen_sha256": best.get("sha256"), "disclosure": disclosure,
                "why_chosen": f"relevant to '{need['concept']}'" + ("; contemporaneous (taken within the same stretch of the recording)" if best["contemporaneous"] else ""), "need_why": need.get("why", "")}
    # nothing usable: an accurate graphic only for a specific place the speaker actually named, else the clean shot
    if need["kind"] == "specific" and need.get("subject_type") == "place" and need.get("subject") and need["subject"].lower() in need["quote"].lower():
        if not policy.get("graphics_allowed", True):
            return {**base, "decision": "skip", "reason": "no relevant, cleared footage; and graphics are not allowed by this campaign, so the clean shot stays"}
        return {**base, "decision": "graphic", "graphic": {"technique_id": "location_card", "place": need["subject"]}, "reason": "no verified footage of the place; an accurate card carries the name the speaker said"}
    why = "no relevant, rights- and campaign-cleared footage was found" + (f" for the specific subject '{need['subject']}'" if need["kind"] == "specific" else "") + "; the clean shot stays"
    return {**base, "decision": "skip", "reason": why}


def provenance(clip_id: str, plan_id: str, decisions: list[dict], meta: dict) -> dict:
    return {"clip_id": clip_id, "plan_id": plan_id, **meta, "decisions": [
        {"quote": d["need"]["quote"], "kind": d["need"]["kind"], "concept": d["need"]["concept"], "when": [d["need"]["start_s"], d["need"]["end_s"]], "why": d["need"].get("why", ""),
         "decision": d["decision"], "role": d.get("role"), "asset_id": d.get("asset_id"), "chosen_sha256": d.get("chosen_sha256"), "reason": d.get("reason") or d.get("why_chosen"),
         "generation_note": d.get("generation_note"), "considered": d["considered"]} for d in decisions],
        "reproducible_from": "sha256 of every chosen excerpt, the need, the candidates considered and the policy"}
