"""Independent-reviewer recalibration (Serhant production corrections, 2026-12-14).

The frozen V3.2 engine let the reviewer veto any cut on a single objection (clipcore/story_plan.review_vetoes). The audit (docs/28) found
about half of those vetoes rested on soft or unsupported grounds, none cited a campaign rule, and identical cuts got opposite verdicts.
This policy keeps the reviewer as an ADVISORY creative critic:

  mandatory  - a defect confirmed by a rule or a measurement, never by the reviewer's opinion: a failed technical check or export check,
               a missing campaign element (watermark), an unauthorised source, a headline the cut does not support (factual), or a cut
               that is clearly incomplete by its own text (ends on a question or without terminal punctuation, starts on a lowercase fragment).
  advisory   - everything the reviewer says about opening, ending, headline, pacing or taste: kept as visible review flags with the
               reviewer's own words, lowers the rank slightly, never removes the clip.

The frozen engine files are not changed; this module is applied to stored reviews and to new renders.
"""
from __future__ import annotations

FLAG_PENALTY = 0.05
# Words a finished sentence does not end on. The transcript has unpunctuated ASR lines, so a missing full stop alone is only a flag.
DANGLING = {"and", "the", "a", "an", "to", "of", "that", "but", "so", "because", "or", "if", "with", "for", "in", "on", "at", "as", "than",
            "then", "my", "your", "our", "their", "his", "her", "its", "is", "are", "was", "were", "i", "we", "you", "they", "um", "uh", "oh", "like"}
FIXABLE = {"ends_on_question", "ends_mid_sentence", "starts_mid_sentence", "file_gate_failed", "watermark_missing"}


def _text_defects(first_line: str, last_line: str) -> list[dict]:
    out = []
    first, last = (first_line or "").strip(), (last_line or "").strip()
    if last.endswith("?"):
        out.append({"code": "ends_on_question", "detail": "the cut ends on a question: the answer is missing"})
    elif last and last[-1] not in '.!"\'”’':
        word = last.rstrip(" ,;:-").split(" ")[-1].lower().strip(".,!?'\"")
        if word in DANGLING:
            out.append({"code": "ends_mid_sentence", "detail": f"the cut ends on '{word}': '{last[-40:]}'"})
    if first and first[0].islower() and not first.startswith("i "):
        out.append({"code": "starts_mid_sentence", "detail": f"the first line starts on a lowercase fragment: '{first[:40]}'"})
    return out


def assess(review: dict | None, *, first_line: str, last_line: str, export_problems: list[str], gate_ok: bool, headline_problems: list[str],
           watermark_ok: bool, authorized_source: bool) -> dict:
    mandatory: list[dict] = []
    if not authorized_source:
        mandatory.append({"code": "unauthorized_source", "detail": "footage is not from an authorised source"})
    if headline_problems:
        mandatory.append({"code": "headline_not_grounded", "detail": "; ".join(headline_problems)[:200]})
    if not gate_ok:
        mandatory.append({"code": "file_gate_failed", "detail": "the final-file gate failed"})
    if not watermark_ok:
        mandatory.append({"code": "watermark_missing", "detail": "the required platform watermark is not present throughout"})
    for p in export_problems:
        mandatory.append({"code": f"export:{p}", "detail": "export check: " + p})
    mandatory += _text_defects(first_line, last_line)

    flags: list[dict] = []
    original_reason, original_verdict = "", "none"
    if not review or not review.get("ok"):
        flags.append({"code": "reviewer_unavailable", "text": "the independent reviewer did not answer (not a rejection)"})
    else:
        a = review.get("answer", {})
        original_reason = str(review.get("reason", ""))
        original_verdict = "accept" if (a.get("headline_delivered") and a.get("cold_open_clear") and a.get("ending_complete") and not a.get("unrelated_tail")) else "reject"
        if not a.get("headline_delivered", True):
            flags.append({"code": "reviewer_headline_not_delivered", "text": str(a.get("headline_gap", ""))[:160], "support": "unverified"})
        if not a.get("cold_open_clear", True):
            flags.append({"code": "reviewer_opening_unclear", "text": str(a.get("unclear_phrase", ""))[:160], "support": "unverified"})
        if not a.get("ending_complete", True):
            flags.append({"code": "reviewer_ending_incomplete", "text": str(a.get("still_waiting_for", ""))[:160], "support": "unverified"})
        if a.get("unrelated_tail"):
            flags.append({"code": "reviewer_unrelated_tail", "text": f"lines {a.get('tail_lines', [])}", "support": "unverified"})

    codes = [m["code"] for m in mandatory]
    if not mandatory:
        rec = "publish_candidate" if not flags else "publish_candidate_with_flags"
    elif all(c in FIXABLE or c.startswith("export:") for c in codes):
        rec = "fix_required"
    else:
        rec = "reject"
    return {"original_verdict": original_verdict, "original_reason": original_reason, "mandatory": mandatory, "flags": flags,
            "recommendation": rec, "rank_penalty": round(FLAG_PENALTY * len(flags), 3)}
