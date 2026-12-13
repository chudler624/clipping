"""Independent-of-the-transcript entity audit for clip text (names, products, companies).

Why: validating a headline against the same ASR transcript that produced it cannot catch a mishearing
("Hicksville" for Higgsfield, "Apple Lavin" for AppLovin). This module separates what is *verified* (the spelling
is backed by a source outside the ASR: campaign brief, source title, ...) from what is only *probable* (a glossary
alias, or a close resemblance) and from what is *unresolved* (an unknown proper name). Nothing is ever replaced on
resemblance alone; ``suggestion`` is information for a human or for a targeted audio re-check.

Statuses: verified | verified_correction | probable_correction | glossary_only | common_knowledge | unresolved.
Verdict per clip: clean | needs_review | blocked (an unresolved/probable/glossary-only name is in the headline).
"""
from __future__ import annotations

import difflib
import re

from clipcore import editorial as E

# ASSUMPTION: widely known organisations/places whose ASR spelling is rarely wrong and whose mishearing would not
# change the claim being clipped. Not independent evidence; reported as ``common_knowledge`` and never as verified.
WELL_KNOWN = {"google", "openai", "anthropic", "nvidia", "meta", "microsoft", "apple", "amazon", "bytedance", "tiktok",
              "instagram", "youtube", "snapchat", "netflix", "cursor", "canva", "claude", "codex", "chatgpt", "gemini",
              "europe", "european", "china", "chinese", "asia", "american", "americans", "singapore", "singaporean",
              "us", "uk", "silicon valley", "hollywood", "bloomberg", "tesla", "spacex", "facebook", "linkedin"}
STOP = {"i", "i'm", "i've", "i'd", "i'll", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
        "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
        "december", "ok", "okay", "yes", "yeah", "no"}
# Capitalised discourse words and everyday acronyms that are not names (ASR capitalises after a pause).
COMMON_CAPS = {"and", "but", "so", "then", "yeah", "well", "like", "right", "you", "you're", "we", "he", "she", "they", "it",
               "the", "that", "this", "oh", "did", "do", "why", "what", "how", "when", "who", "if", "because", "yes", "no",
               "okay", "ok", "all", "one", "there", "here", "now", "just", "actually", "also", "or", "as", "at", "in", "on"}
COMMON_ACRONYMS = {"vfx", "arr", "smb", "smbs", "nrr", "ceo", "cto", "cfo", "api", "saas", "roi", "ipo", "gpu", "gpus", "cpu",
                   "llm", "llms", "ugc", "cgi", "ml", "b2b", "b2c", "kpi", "ux", "ui", "pc", "tv", "ad", "ads", "q1", "q2", "q3", "q4"}
_NUM_SUFFIX = re.compile(r"^\d[\d,.]*(k|m|b|x|st|nd|rd|th|%)$", re.I)
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’&.\-]*")


def _clean(tok: str) -> str:
    tok = re.sub(r"['’]s$", "", tok)
    return tok.strip(".,;:!?\"'()[]-")


def _is_ent(tok: str) -> bool:
    t = _clean(tok)
    if not t or t.lower() in STOP or t.upper() in E.GENERIC_ACRONYMS or t.lower() in COMMON_CAPS \
            or t.lower() in COMMON_ACRONYMS or _NUM_SUFFIX.match(t):
        return False
    return t[0].isupper() or (any(c.isdigit() for c in t) and any(c.isalpha() for c in t))


def extract(text: str, known_tokens: set[str] | None = None) -> list[dict]:
    """Proper-name candidates: runs of capitalised tokens that are not merely the first word of a sentence."""
    known = {t.lower() for t in (known_tokens or set())}
    toks = []
    start = True
    for m in _TOKEN.finditer(text):
        raw = m.group(0)
        toks.append((raw, start))
        start = bool(re.search(r"[.?!]$", raw)) or text[m.end():m.end() + 1] in {".", "?", "!"}
    out, run = [], []

    def flush():
        nonlocal run
        if run:
            # a run that begins a sentence: its first word is only a name if some evidence vocabulary says so
            if run[0][1] and _clean(run[0][0]).lower() not in known:
                run = run[1:]
            if run:
                out.append({"text": " ".join(_clean(r[0]) for r in run)})
        run = []

    for raw, initial in toks:
        if _is_ent(raw) and not (initial and not run and _clean(raw).lower() not in known and len(_clean(raw)) <= 3
                                 and not any(c.isdigit() for c in raw)):
            if run and run[-1][0].endswith((".", "?", "!")):
                flush()
            run.append((raw, initial))
        else:
            flush()
    flush()
    # drop single sentence-initial leftovers (e.g. "Then") that survived because they were run starters
    return [e for e in out if e["text"]]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def low_confidence(words: list[dict], threshold: float = 0.6) -> list[dict]:
    """ASR words whose own probability is below ``threshold``: an uncertainty signal, not a verdict."""
    return [w for w in words if isinstance(w.get("p"), (int, float)) and w["p"] < threshold]


def audit(text: str, glossary: dict, evidence: dict, audio_confirmed: dict | None = None, headline: str = "",
          hints: dict | None = None) -> dict:
    """Classify every proper-name candidate in ``text`` (the raw ASR text of the clip).

    glossary:  canonical -> [misheard aliases]  (campaign spec)
    evidence:  canonical -> [independent sources that state this exact spelling]; an empty list means none.
    audio_confirmed: {heard form: canonical} from a targeted re-transcription whose result agreed.
    hints: {heard form: canonical} suggested by a vocabulary-biased re-transcription for a name the glossary does not
           know; never more than ``probable_correction`` (biasing can pull a decoder toward the vocabulary).
    """
    hints = hints or {}
    audio_confirmed = audio_confirmed or {}
    canon = {_norm(c): c for c in {*glossary, *evidence}}
    alias = {_norm(a): c for c, al in glossary.items() for a in al}
    ev = {c: list(v) for c, v in evidence.items()}
    known_tokens = {t for c in canon.values() for t in c.split()} if any(ev.values()) else set()
    head_n = _norm(headline)
    ents = []
    for e in extract(text, known_tokens):
        n = _norm(e["text"])
        row = {"text": e["text"], "status": None, "canonical": None, "sources": [], "suggestion": None, "hint": False,
               "in_headline": bool(n and n in head_n)}
        if n in alias:
            c = alias[n]
            row.update(canonical=c, sources=ev.get(c, []))
            confirmed = _norm(audio_confirmed.get(e["text"], "")) == _norm(c)
            row["status"] = "verified_correction" if (ev.get(c) and confirmed) else "probable_correction"
        elif n in canon:
            c = canon[n]
            row.update(canonical=c, sources=ev.get(c, []))
            row["status"] = "verified" if ev.get(c) else "glossary_only"
        elif any(t in n.split() for c in canon for t in _norm(c).split()) and n.split()[0] in {
                t for c in canon for t in _norm(c).split() if ev.get(canon[c.lower()] if c.lower() in canon else c)}:
            row.update(status="verified", sources=["part of a verified name"])
        elif n in WELL_KNOWN:
            row["status"] = "common_knowledge"
        elif e["text"] in hints:
            row.update(status="probable_correction", canonical=hints[e["text"]], hint=True,
                       sources=ev.get(hints[e["text"]], []))
        else:
            row["status"] = "unresolved"
            best = difflib.get_close_matches(n, list(canon), n=1, cutoff=0.8)
            row["suggestion"] = canon[best[0]] if best else None
        ents.append(row)
    blocking = [e for e in ents if e["in_headline"] and e["status"] in ("unresolved", "probable_correction", "glossary_only")]
    review = [e for e in ents if e["status"] in ("unresolved", "probable_correction", "glossary_only")]
    return {"entities": ents, "blocking": blocking, "review": review,
            "verdict": "blocked" if blocking else "needs_review" if review else "clean"}
