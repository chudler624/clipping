"""Editorial decisions that don't depend on any one episode: where a clip starts and ends, how fast it pays off, and
whether its headline/rationale is grounded in what was actually said.

The rules (config/editorial/rules.json) come from measuring the brand's reference edits (scripts/reference_edits.py).
Everything here is deterministic and stdlib-only; LLM output (a payoff hint, a headline) is checked here, never
trusted. Scores are editorial penalties, not predictions of views.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

TERMINAL = re.compile(r"[.!?][\"')\]]*$")
CONNECTIVE_OPENERS = {"and", "but", "so", "because", "yes", "yeah", "no", "exactly", "right", "which", "thats",
                      "its", "this", "that", "they", "he", "she", "it", "well", "also", "then", "plus"}
CONTINUATIONS = {"and", "but", "so", "because", "which", "or"}
INCOMPLETE_ENDINGS = {"who", "which", "that", "because", "like", "is", "are", "was", "were", "be", "so", "and", "but",
                      "or", "to", "of", "the", "a", "an", "my", "our", "your", "their", "we", "i", "you", "they", "its",
                      "this", "these", "if", "when", "than", "as", "with", "for", "in", "on", "at", "by", "from", "about",
                      "just", "very", "really", "not", "also", "then", "where", "how", "what", "why", "um", "uh"}
GENERIC_ACRONYMS = {"AI", "CEO", "CTO", "VC", "IPO", "US", "USA", "UK", "EU", "AGI", "LLM", "API", "ARR", "R&D", "PMF",
                    "SAAS", "B2B", "B2C", "OK", "TV", "PR"}
PENALTY = {"reply_to_missing_question": 3.0, "connective_opening": 1.0, "mid_thought_end": 3.0, "too_short": 3.0,
           "too_long": 3.0, "payoff_after_half": 1.0, "fragment_opening": 2.0}


# ------------------------------------------------------------------ words and sentences
def norm(tok: str) -> str:
    t = tok.lower().replace(",", "")
    return re.sub(r"[^\w$%]", "", t)


def clean_text(text: str) -> str:
    """Undo ASR token spacing: '$10 ,000' -> '$10,000', 'R &D' -> 'R&D', 'state -of -the' -> 'state-of-the'."""
    t = re.sub(r"(\d)\s+([,.]\d)", r"\1\2", text)
    t = re.sub(r"(\w)\s+&\s*(\w)", r"\1&\2", t)
    t = re.sub(r"(\w)\s+-(\w)", r"\1-\2", t)
    t = re.sub(r"\s+([,.?!%;:])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def words_from_transcript(t: dict) -> list[dict]:
    segs = t["segments"] if isinstance(t, dict) else t
    out = []
    for s in segs:
        ws = [w for w in s.get("words", []) if str(w.get("word", "")).strip()]
        for k, w in enumerate(ws):
            out.append({"start": float(w["start"]), "end": float(w["end"]), "word": str(w["word"]).strip(),
                        "seg_end": k == len(ws) - 1})
    return out


def attach_speakers(words: list[dict], speakers: dict | None) -> list[dict]:
    """Copy speaker labels onto words: by index when the diarizer labelled every word, else by turn midpoint."""
    if not speakers:
        return words
    labels = speakers.get("words")
    if isinstance(labels, list) and len(labels) == len(words):
        return [{**w, "speaker": lab} for w, lab in zip(words, labels)]
    turns = speakers.get("turns") or []
    out, j = [], 0
    for w in words:
        mid = (w["start"] + w["end"]) / 2
        while j + 1 < len(turns) and turns[j]["end"] < mid:
            j += 1
        spk = turns[j]["speaker"] if turns and turns[j]["start"] <= mid <= turns[j]["end"] + 0.5 else None
        out.append({**w, "speaker": spk})
    return out


def sentences(words: list[dict], max_pause: float = 1.5, run_on_words: int = 18, run_on_pause: float = 0.45) -> list[dict]:
    """Group words into sentences: break after terminal punctuation, on a speaker change, or on a long pause. Stretches
    the ASR left unpunctuated are split once they reach ``run_on_words`` at a Whisper segment end or a pause of at least
    ``run_on_pause``. ``complete`` = ends with terminal punctuation, or ends at such a break followed by a pause.
    Zero-length words are kept (they still belong to the text and the captions)."""
    out, cur = [], []

    def flush(forced: bool):
        if not cur:
            return
        i0, i1 = cur[0][0], cur[-1][0]
        ws = [w for _, w in cur]
        spk = [w.get("speaker") for w in ws if w.get("speaker")]
        text = clean_text(" ".join(w["word"] for w in ws))
        nxt = words[i1 + 1] if i1 + 1 < len(words) else None
        gap = (nxt["start"] - ws[-1]["end"]) if nxt else 9.9
        complete = bool(TERMINAL.search(ws[-1]["word"])) or (forced and gap >= 0.6 and
                                                              norm(ws[-1]["word"]) not in INCOMPLETE_ENDINGS)
        out.append({"i0": i0, "i1": i1, "start": ws[0]["start"], "end": max(w["end"] for w in ws), "text": text,
                    "speaker": max(set(spk), key=spk.count) if spk else None,
                    "question": text.rstrip("\"') ").endswith("?"), "complete": complete, "words": ws})
        cur.clear()

    words = smooth_speakers(words)
    for i, w in enumerate(words):
        if cur:
            prev = cur[-1][1]
            if (w.get("speaker") and prev.get("speaker") and w["speaker"] != prev["speaker"]) or \
                    w["start"] - prev["end"] > max_pause:
                flush(True)
        cur.append((i, w))
        nxt = words[i + 1] if i + 1 < len(words) else None
        ends_soon = any(TERMINAL.search(x["word"]) for x in words[i + 1:i + 4])
        if TERMINAL.search(w["word"]):
            flush(False)
        elif len(cur) >= run_on_words and not ends_soon and \
                (w.get("seg_end") or (nxt and nxt["start"] - w["end"] >= run_on_pause)):
            flush(True)
    flush(True)
    return out


def smooth_speakers(words: list[dict], max_stub: int = 3) -> list[dict]:
    """A speaker change can't happen mid-sentence: when the label flips after a word without end punctuation and the
    sentence ends within ``max_stub`` words, those words keep the previous speaker (diarizer noise at turn edges)."""
    out = [dict(w) for w in words]
    i = 1
    while i < len(out):
        prev, w = out[i - 1], out[i]
        if w.get("speaker") and prev.get("speaker") and w["speaker"] != prev["speaker"] and \
                not TERMINAL.search(prev["word"]):
            stub = next((j for j in range(i, min(len(out), i + max_stub)) if TERMINAL.search(out[j]["word"])), None)
            if stub is not None:
                for j in range(i, stub + 1):
                    out[j]["speaker"] = prev["speaker"]
                i = stub + 1
                continue
        i += 1
    return out


def apply_glossary(words: list[dict], aliases: dict | None) -> list[dict]:
    """Rewrite ASR spellings of campaign names to the canonical spelling ('Apple Lavin.' -> 'AppLovin.'), merging
    multi-word aliases into one word that spans their time. Trailing punctuation and possessives are kept."""
    if not aliases:
        return [dict(w) for w in words]
    table = sorted(((tuple(a.lower().split()), canon) for canon, alts in aliases.items() for a in alts),
                   key=lambda x: -len(x[0]))
    out, i = [], 0
    while i < len(words):
        hit = None
        for toks, canon in table:
            seg = words[i:i + len(toks)]
            if len(seg) == len(toks) and all(re.sub(r"[^\w]", "", w["word"].lower()) == t.replace("'", "") or
                                            (k == len(toks) - 1 and re.sub(r"('s|’s)?[^\w]*$", "", w["word"].lower()) == t)
                                            for k, (w, t) in enumerate(zip(seg, toks))):
                hit = (toks, canon)
                break
        if hit:
            toks, canon = hit
            last = words[i + len(toks) - 1]["word"]
            tail = re.search(r"(('s|’s)?[^\w]*)$", last).group(1)
            if (not out or TERMINAL.search(out[-1]["word"])) and canon.isalpha() and canon.islower():
                canon = canon[0].upper() + canon[1:]   # sentence-initial 'Igentic' -> 'Agentic', not 'agentic'
            out.append({**words[i], "word": canon + tail, "end": words[i + len(toks) - 1]["end"]})
            i += len(toks)
        else:
            out.append(dict(words[i]))
            i += 1
    return out


def first_sentence_text(words: list[dict]) -> str:
    s = sentences(words)
    return s[0]["text"] if s else ""


def at_sentence_start(sents: list[dict], i: int) -> bool:
    return any(s["i0"] == i for s in sents)


def at_sentence_end(sents: list[dict], i: int) -> bool:
    return any(s["i1"] == i for s in sents)


def sentence_before(sents: list[dict], i: int) -> dict | None:
    prev = [s for s in sents if s["i1"] < i]
    return prev[-1] if prev else None


def media_duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def load_rules(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))["rules"]


def glossary(spec: dict) -> dict:
    """Campaign glossary {canonical: [ASR spellings]} without note keys."""
    return {k: list(v) for k, v in (spec.get("glossary") or {}).items() if not k.startswith("_")}


def merge_split_tokens(words: list[dict]) -> list[dict]:
    """Join ASR tokens split off a figure or compound ('$10' ',000' -> '$10,000', 'R' '&D' -> 'R&D', '30' '-day')."""
    out: list[dict] = []
    for w in words:
        t = w["word"].strip()
        if out and re.match(r"^(,\d|-|&|%)", t):
            out[-1] = {**out[-1], "word": out[-1]["word"].rstrip() + t, "end": w["end"]}
        elif out and t == "000" and re.fullmatch(r"\$?\d{1,3}", out[-1]["word"].strip()) and w["start"] - out[-1]["end"] < 0.4:
            # an unpunctuated stretch writes "30" "000" for 30,000 (and a diarization flip can fall between them)
            out[-1] = {**out[-1], "word": out[-1]["word"].strip() + ",000", "end": w["end"]}
        else:
            out.append(dict(w))
    return out


# ------------------------------------------------------------------ numbers and names
_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_SCALES = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "mm": 1e6, "billion": 1e9, "b": 1e9, "bn": 1e9,
           "trillion": 1e12, "t": 1e12}
_SCALE_WORDS = {"thousand", "million", "billion", "trillion"}


def _tokens(text: str) -> list[str]:
    t = clean_text(text)
    t = re.sub(r"(\d)\s*-\s*(\d)", r"\1 - \2", t)  # ranges: 20-30% -> 20 - 30%
    return [x for x in re.split(r"[\s/]+", t) if x]


def numbers(text: str) -> list[tuple[str, float]]:
    """Numbers stated in text as (kind, value), kind in money / percent / plain. Handles $4M+, 4 million, $10,000,
    80%, 20 to 30 percent, a billion, four hundred."""
    toks = _tokens(text)
    out: list[tuple[str, float]] = []
    i = 0
    while i < len(toks):
        raw = toks[i]
        tok = raw.lower().strip("~≈(),.;:!?\"'<>").lstrip("+")
        m = re.match(r"^(\$)?(\d[\d,]*(?:\.\d+)?)(%|k|m|mm|b|bn|t)?\+?$", tok)
        value = kind = None
        j = i + 1
        if m:
            value = float(m.group(2).replace(",", ""))
            kind = "money" if m.group(1) else "plain"
            if m.group(3) == "%":
                kind = "percent"
            elif m.group(3):
                value *= _SCALES[m.group(3)]
        elif tok in _ONES or tok in _TENS or (tok in ("a", "one") and i + 1 < len(toks)
                                              and toks[i + 1].lower().strip(",.") in _SCALE_WORDS | {"hundred"}):
            total, current, j = 0.0, 0.0, i
            while j < len(toks):
                w = toks[j].lower().strip(",.;:!?")
                if w in _ONES:
                    current += _ONES[w]
                elif w in _TENS:
                    current += _TENS[w]
                elif w in ("a", "one") and j == i:
                    current = 1
                elif w == "hundred":
                    current = (current or 1) * 100
                elif w in _SCALE_WORDS:
                    total += (current or 1) * _SCALES[w]
                    current = 0
                elif w == "and" and j + 1 < len(toks) and toks[j + 1].lower() in _ONES | _TENS:
                    pass
                else:
                    break
                j += 1
            value, kind = total + current, "plain"
        if value is None:
            i += 1
            continue
        # scale and unit words that follow: "4 million dollars", "30 percent"
        while j < len(toks):
            w = toks[j].lower().strip(",.;:!?+")
            if w in _SCALE_WORDS and m:
                value *= _SCALES[w]
            elif w in ("percent", "%"):
                kind = "percent"
            elif w in ("dollars", "dollar", "usd"):
                kind = "money" if kind != "percent" else kind
            else:
                break
            j += 1
        out.append((kind, value))
        i = j
    return out


def _alias_norm(text: str, aliases: dict | None) -> str:
    t = clean_text(text)
    for canon, alts in (aliases or {}).items():
        for a in alts:
            t = re.sub(rf"\b{re.escape(a)}\b", canon, t, flags=re.IGNORECASE)
    return t


def names(text: str, aliases: dict | None = None) -> list[str]:
    """Proper names in text: glossary names, capitalised words mid-sentence, and words with inner capitals or digits
    (OpenAI, AppLovin, 20VC). Generic acronyms (AI, CEO, R&D) are not names."""
    t = _alias_norm(text, aliases)
    found = []
    for canon in (aliases or {}):
        if re.search(rf"\b{re.escape(canon)}\b", t, flags=re.IGNORECASE):
            found.append(canon)
    sentence_start = True
    for raw in re.findall(r"[\w&'’.:;!?-]+", t):
        tok = re.sub(r"^[^\w]+|[^\w&]+$", "", raw)
        tok = re.sub(r"['’]s$", "", tok)
        if not tok:
            sentence_start = True
            continue
        inner = bool(re.search(r".[A-Z]", tok)) or bool(re.search(r"\d", tok) and re.search(r"[A-Za-z]", tok))
        is_cap = tok[0].isupper()
        if tok.upper() in GENERIC_ACRONYMS or re.fullmatch(r"[\d$%.,+]+[kKmMbB]?", tok):
            pass
        elif is_cap and (not sentence_start or inner) and len(tok) > 1 and tok not in found:
            found.append(tok)
        sentence_start = bool(re.search(r"[.:;!?]$", raw))
    return found


def _fmt(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 1 and float(v).is_integer() else f"{v:g}"


def _same_number(a: tuple[str, float], b: tuple[str, float]) -> bool:
    (ka, va), (kb, vb) = a, b
    if abs(va - vb) > 1e-6 * max(1.0, abs(va)):
        return False
    return ka == kb or "plain" in (ka, kb)


def ground(text: str, source: str, aliases: dict | None = None) -> list[str]:
    """Problems with text (a headline or caption) against the source transcript: numbers not stated in the source, and
    names that don't appear in it. Empty list = grounded."""
    src = _alias_norm(source, aliases)
    src_nums = numbers(src)
    probs = []
    for n in numbers(text):
        if not any(_same_number(n, s) for s in src_nums):
            probs.append(f"number {_fmt(n[1])} ({n[0]}) is not stated in the source")
    for nm in names(text, aliases):
        if not re.search(rf"\b{re.escape(nm)}\b", src, flags=re.IGNORECASE):
            probs.append(f"name '{nm}' does not appear in the source")
    return probs


FIRST_PERSON = {"we", "our", "us", "i", "were", "weve", "im", "my", "ours", "were"}


def _figure_owners(sentence: str, n: tuple[str, float]) -> list[str]:
    """For each place this figure is stated in the sentence: 'self' if a first-person word (we/our/I) comes within the
    six words before it (the speaker's own company), else 'named'."""
    toks = _tokens(sentence)
    owners = []
    for j in range(len(toks)):
        before = numbers(" ".join(toks[:j]))
        upto = numbers(" ".join(toks[:j + 1]))
        if len([x for x in upto if _same_number(n, x)]) > len([x for x in before if _same_number(n, x)]):
            lead = {norm(t).replace("'", "") for t in toks[max(0, j - 7):j]}
            owners.append("self" if lead & FIRST_PERSON else "named")
    return owners


def pair_check(text: str, window_sentences: list[str], aliases: dict | None = None,
               self_names: list[str] | tuple = ()) -> list[str]:
    """A claim that ties a name to a figure (e.g. 'Higgsfield is worth $200B') must match the source: the figure stated
    in a sentence that names it, or right after the sentence that names it, and not as the speaker's own figure ('we're
    gonna be over 100 billion' belongs to the speaker's company, listed in ``self_names``, not to a company named
    nearby). Catches rationales and headlines that attribute a figure to the wrong company."""
    src = [_alias_norm(s, aliases) for s in window_sentences]
    selfs = {x.lower() for x in self_names}
    probs = []
    for clause in re.split(r"(?<=[.;!?])\s+", clean_text(text)):
        nums, nms = numbers(clause), names(clause, aliases)
        for nm in nms:
            for n in nums:
                ok = False
                for i, sent in enumerate(src):
                    owners = _figure_owners(sent, n)
                    if not owners:
                        continue
                    if nm.lower() in selfs and "self" in owners:
                        ok = True
                    named_here = re.search(rf"\b{re.escape(nm)}\b", sent, flags=re.IGNORECASE)
                    named_before = i > 0 and re.search(rf"\b{re.escape(nm)}\b", src[i - 1], flags=re.IGNORECASE)
                    if "named" in owners and (named_here or named_before):
                        ok = True
                    if ok:
                        break
                if not ok:
                    probs.append(f"'{nm}' is tied to {_fmt(n[1])} ({n[0]}) but no source sentence says so")
    return probs


# ------------------------------------------------------------------ payoff and cut planning
def specificity(text: str) -> float:
    nums = numbers(text)
    return 2.0 * len(nums) + sum(1.0 for k, _ in nums if k in ("money", "percent"))


def payoff_index(sents: list[dict], k0: int, k1: int, hint: str | None = None) -> int:
    """The payoff sentence in sents[k0..k1]: the one that best matches the model's payoff hint, else the most
    specific one (numbers, money, percentages), earliest on ties."""
    ks = list(range(max(0, k0), min(len(sents) - 1, k1) + 1))
    if hint:
        h = {norm(t) for t in _tokens(hint)} - {""}

        def overlap(k):
            s = {norm(t) for t in _tokens(sents[k]["text"])}
            return len(h & s) / max(1, len(h))
        best = max(ks, key=lambda k: (overlap(k), -k))
        if overlap(best) >= 0.5:
            return best
    return max(ks, key=lambda k: (specificity(sents[k]["text"]), -k))


def _first_word(s: dict) -> str:
    return norm(s["text"].split()[0]) if s["text"].split() else ""


def _reveal_time(s: dict) -> float:
    """When the payoff's key figure is spoken: the first word carrying a number, else the sentence end."""
    for w in s["words"]:
        if numbers(w["word"]) or norm(w["word"]) in _ONES or norm(w["word"]) in _SCALE_WORDS:
            return w["end"]
    return s["end"]


def evaluate_cut(sents: list[dict], start: float, end: float, payoff_k: int, rules: dict) -> dict:
    """Score a given cut [start, end] (seconds) against the rules. Returns penalties and the timing facts."""
    inside = [k for k, s in enumerate(sents) if s["end"] > start + 0.05 and s["start"] < end - 0.05]
    pen: dict[str, float] = {}
    if not inside:
        return {"penalties": {"empty": 99.0}, "penalty_total": 99.0}
    k0, k1 = inside[0], inside[-1]
    first, last = sents[k0], sents[k1]
    prev = sents[k0 - 1] if k0 > 0 else None
    nxt = sents[k1 + 1] if k1 + 1 < len(sents) else None
    if prev and prev["question"] and prev["speaker"] != first["speaker"] and not first["question"]:
        pen["reply_to_missing_question"] = PENALTY["reply_to_missing_question"]
    if _first_word(first) in CONNECTIVE_OPENERS and not first["question"]:
        pen["connective_opening"] = PENALTY["connective_opening"]
    if len(first["text"].split()) < 3:
        pen["fragment_opening"] = PENALTY["fragment_opening"]
    cut_inside_last = last["end"] > end + 0.05
    continues = (nxt is not None and nxt["speaker"] == last["speaker"] and nxt["start"] - last["end"] < 0.6
                 and _first_word(nxt) in CONTINUATIONS)
    if cut_inside_last or not last.get("complete", bool(TERMINAL.search(last["text"]))) or continues:
        pen["mid_thought_end"] = PENALTY["mid_thought_end"]
    dur = end - start
    pay = sents[payoff_k]
    to_payoff = pay["start"] - start
    reveal = _reveal_time(pay) - start
    if to_payoff > rules["max_setup_s"]:
        pen["long_setup"] = round(1.0 + (to_payoff - rules["max_setup_s"]) / 3.0, 2)
    if reveal > 0.5 * dur:
        pen["payoff_after_half"] = PENALTY["payoff_after_half"]
    if dur < rules["min_s"]:
        pen["too_short"] = PENALTY["too_short"]
    if dur > rules["max_s"]:
        pen["too_long"] = PENALTY["too_long"]
    if not (k0 <= payoff_k <= k1):
        pen["payoff_outside_cut"] = 10.0
    return {"start": round(start, 3), "end": round(end, 3), "duration": round(dur, 3), "first_line": first["text"],
            "last_line": last["text"], "payoff_line": pay["text"], "time_to_payoff_s": round(to_payoff, 2),
            "payoff_reveal_s": round(reveal, 2), "penalties": pen, "penalty_total": round(sum(pen.values()), 2),
            "start_k": k0, "end_k": k1, "payoff_k": payoff_k}


def _natural_end(sents: list[dict], j: int, rules: dict, speaker=None) -> str | None:
    """Why sents[j] is a good last sentence, or None. It must be complete, spoken by the payoff's speaker (a clip
    doesn't end on the interviewer starting the next topic), and not continued by the same speaker."""
    s = sents[j]
    if not s.get("complete", bool(TERMINAL.search(s["text"]))):
        return None
    if speaker is not None and s["speaker"] is not None and s["speaker"] != speaker:
        return None
    if j + 1 >= len(sents):
        return "the source ends"
    n = sents[j + 1]
    if n["speaker"] == s["speaker"] and n["start"] - s["end"] < 0.6 and _first_word(n) in CONTINUATIONS:
        return None
    if n["speaker"] != s["speaker"]:
        return "the speaker's turn ends"
    if n["question"]:
        return "a new question begins"
    if n["start"] - s["end"] >= rules["natural_end_pause_s"]:
        return "a pause follows a complete sentence"
    return None


def hook_bonus(s: dict, payoff_speaker) -> float:
    """Reference edits open on the guest's own statement that states the stakes: reward a declarative, self-contained
    first sentence by the payoff's speaker, more if it carries a specific figure."""
    if s["question"] or _first_word(s) in CONNECTIVE_OPENERS:
        return 0.0
    return (0.5 if s["speaker"] == payoff_speaker else 0.0) + (1.0 if specificity(s["text"]) > 0 else 0.0)


def _cut_from(sents: list[dict], start_k: int, payoff_k: int, rules: dict,
              end_speaker=None) -> tuple[int, int, str, str]:
    """End (and, if needed, an earlier start) for a cut that opens on sents[start_k]."""
    lo_s, hi_s = rules["min_s"] + rules["margin_s"], rules["max_s"] - rules["margin_s"]
    spk = end_speaker if end_speaker is not None else sents[payoff_k]["speaker"]
    t0 = sents[start_k]["start"]
    j, end_reason, start_note = payoff_k, None, ""
    last_good = payoff_k if _natural_end(sents, payoff_k, rules, spk) or (
        sents[payoff_k].get("complete") and sents[payoff_k]["speaker"] in (spk, None)) else None
    while True:
        dur = sents[j]["end"] - t0
        nat = _natural_end(sents, j, rules, spk)
        if nat:
            last_good = j
        if dur >= lo_s and nat:
            end_reason = f"ends on a complete sentence where {nat}"
            break
        if (j + 1 < len(sents) and sents[j + 1]["question"] and sents[j + 1]["speaker"] != spk
                and last_good is not None and sents[last_good]["end"] - t0 >= rules["min_s"]):
            j, end_reason = last_good, "ends on the speaker's last complete sentence before a new question"
            break
        if j + 1 >= len(sents) or sents[j + 1]["end"] - t0 > hi_s:
            if last_good is not None and last_good >= payoff_k:
                j = last_good
                end_reason = "ends on the speaker's last complete sentence before the length limit"
            else:
                end_reason = "length limit reached without a complete ending"
            break
        j += 1
    while sents[j]["end"] - t0 < lo_s and start_k > 0 and sents[j]["end"] - sents[start_k - 1]["start"] <= hi_s:
        start_k -= 1
        t0 = sents[start_k]["start"]
        start_note = "; extended earlier to reach the minimum length"
    return start_k, j, end_reason, start_note


def plan_cut(sents: list[dict], payoff_k: int, rules: dict, latest_start_k: int | None = None,
             end_speaker=None) -> dict:
    """Build the cut around the payoff. Every sentence that starts within ``question_lookback_s`` before the payoff is
    tried as the opening; each option gets the end rule (complete thought, before the next topic, inside the length
    limits) and is scored: penalties (reply to a missing question, connective opening, long setup, late payoff,
    mid-thought end) minus a hook bonus for a self-contained statement, plus a small penalty for opening on a question
    (the reference edits open on statements). Lowest score wins; ties go to the shorter setup.
    ``latest_start_k``: the opening may not start after this sentence (the line a cold viewer needs).
    ``end_speaker``: the clip ends on this speaker's complete sentence (the moment's main speaker); default: the
    payoff's speaker."""
    p = sents[payoff_k]
    ignored = (latest_start_k is not None and
               p["start"] - sents[max(0, min(payoff_k, latest_start_k))]["start"] > rules["question_lookback_s"])
    top = payoff_k if latest_start_k is None or ignored else max(0, min(payoff_k, latest_start_k))
    options = [k for k in range(top, -1, -1) if p["start"] - sents[k]["start"] <= rules["question_lookback_s"]] or [top]
    best = None
    for k in options:
        k0, j, end_reason, note = _cut_from(sents, k, payoff_k, rules, end_speaker)
        prev_end = sents[k0 - 1]["end"] if k0 > 0 else 0.0
        next_start = sents[j + 1]["start"] if j + 1 < len(sents) else sents[j]["end"] + rules["tail_s"]
        start = max(sents[k0]["start"] - rules["lead_in_s"], prev_end + 0.02, 0.0)
        end = min(sents[j]["end"] + rules["tail_s"], next_start - 0.05)
        ev = evaluate_cut(sents, start, end, payoff_k, rules)
        first = sents[k0]
        score = ev["penalty_total"] - hook_bonus(first, p["speaker"]) + \
            (rules.get("question_open_penalty", 0.5) if first["question"] else 0.0)
        if first["question"] and first["speaker"] != p["speaker"]:
            reason = "starts on the interviewer's question that the payoff answers"
        elif k0 == payoff_k:
            reason = "starts on the payoff sentence itself (self-contained)"
        else:
            reason = "starts on a self-contained statement that sets up the payoff"
        ev.update(start_reason=reason + note, end_reason=end_reason, score=round(score, 2),
                  hook_bonus=hook_bonus(first, p["speaker"]), options_tried=len(options), context_ignored=ignored)
        if best is None or score < best["score"] - 1e-9:
            best = ev
    return best


def plan_from_bounds(sents: list[dict], start_k: int, end_k: int, payoff_k: int, rules: dict,
                     start_reason: str = "decision-maker's chosen opening", end_reason: str = "decision-maker's chosen ending") -> dict:
    """Cut exactly the sentences an external decision-maker chose (a different model, or a human-curated moment).
    Lead-in, tail and the penalty/timing report are identical to ``plan_cut``; nothing is moved or repaired here, so a
    weak choice stays visible in ``penalties``."""
    if not (0 <= start_k <= end_k < len(sents)):
        raise ValueError(f"bad sentence range {start_k}..{end_k} for {len(sents)} sentences")
    first = sents[start_k]
    prev_end = sents[start_k - 1]["end"] if start_k > 0 else 0.0
    next_start = sents[end_k + 1]["start"] if end_k + 1 < len(sents) else sents[end_k]["end"] + rules["tail_s"]
    start = max(first["start"] - rules["lead_in_s"], prev_end + 0.02, 0.0)
    end = min(sents[end_k]["end"] + rules["tail_s"], next_start - 0.05)
    ev = evaluate_cut(sents, start, end, payoff_k, rules)
    pay_speaker = sents[payoff_k]["speaker"] if 0 <= payoff_k < len(sents) else None
    bonus = hook_bonus(first, pay_speaker)
    score = ev["penalty_total"] - bonus + (rules.get("question_open_penalty", 0.5) if first["question"] else 0.0)
    ev.update(start_reason=start_reason, end_reason=end_reason, score=round(score, 2), hook_bonus=bonus,
              options_tried=1, context_ignored=False)
    return ev


def snap_to_sentences(sents: list[dict], start_s: float, end_s: float, rules: dict,
                      before: float = 5.0, after: float = 3.0) -> tuple[int, int]:
    """Sentence range for a human-curated moment given as rounded timestamps: the sentence starting nearest ``start_s``
    (within ``before`` s earlier / ``after`` s later) through the complete sentence ending nearest ``end_s``; trimmed to
    the campaign maximum if over it (a complete sentence is preferred only when within 3 s of the curator's end). The curator's
    words are never edited."""
    starts = [k for k, s in enumerate(sents) if start_s - before <= s["start"] <= start_s + after]
    if not starts:
        starts = [min(range(len(sents)), key=lambda k: abs(sents[k]["start"] - start_s))]
    k0 = min(starts, key=lambda k: (abs(sents[k]["start"] - start_s), k))
    ends = [k for k in range(k0, len(sents)) if end_s - 4.0 <= sents[k]["end"] <= end_s + 5.0
            and sents[k].get("complete", bool(TERMINAL.search(sents[k]["text"])))]
    if not ends:
        ends = [min(range(k0, len(sents)), key=lambda k: abs(sents[k]["end"] - end_s))]
    k1 = min(ends, key=lambda k: (abs(sents[k]["end"] - end_s), k))
    limit = rules["max_s"] - rules["margin_s"]
    over = lambda k: sents[k]["end"] - sents[k0]["start"] > limit
    while k1 > k0 and over(k1):   # only the length limit may move the curator's end; ASR run-ons make 'complete' unreliable
        k1 -= 1
    if over(k1):
        return k0, k0
    # prefer a complete sentence if one is within the limit and not much earlier than the curator's end
    if not sents[k1].get("complete", bool(TERMINAL.search(sents[k1]["text"]))):
        alt = next((k for k in range(k1 - 1, k0, -1) if sents[k].get("complete", bool(TERMINAL.search(sents[k]["text"])))), None)
        if alt is not None and sents[k1]["end"] - sents[alt]["end"] <= 3.0:
            k1 = alt
    return k0, k1


def main_speaker(sents: list[dict], k0: int, k1: int):
    """The speaker with the most words in sents[k0..k1] (the guest, in an interview moment)."""
    count: dict = {}
    for k in range(k0, k1 + 1):
        count[sents[k]["speaker"]] = count.get(sents[k]["speaker"], 0) + len(sents[k]["text"].split())
    return max(count, key=count.get) if count else None


def headline_reveal(sents: list[dict], plan: dict, headline: str) -> float | None:
    """Seconds into the cut when every number in the headline has been spoken (None if one never is, or the headline
    has no number). A headline promise should be paid off early, not at 0:40 of a 0:45 clip."""
    need = numbers(headline)
    if not need:
        return None
    seen: list[tuple[str, float]] = []
    for k in range(plan["start_k"], plan["end_k"] + 1):
        ws = sents[k]["words"]
        for wi in range(len(ws)):
            have = seen + numbers(" ".join(w["word"] for w in ws[:wi + 1]))
            if all(any(_same_number(n, h) for h in have) for n in need):
                return round(ws[wi]["end"] - plan["start"], 2)
        seen += numbers(sents[k]["text"])
    return None


def choose_non_overlapping(decisions: list[dict], n: int, min_gap: float = 1.0) -> list[dict]:
    """Best-ranked usable decisions whose cuts are at least ``min_gap`` seconds apart (the renderer drops moments that
    touch), returned in source order."""
    ok = sorted((d for d in decisions if d.get("status") == "ok"), key=lambda d: -d["rank_score"])
    chosen: list[dict] = []
    for d in ok:
        a, b = d["plan"]["start"], d["plan"]["end"]
        if all(b + min_gap <= x["plan"]["start"] or a >= x["plan"]["end"] + min_gap for x in chosen):
            chosen.append(d)
        if len(chosen) == n:
            break
    return sorted(chosen, key=lambda d: d["plan"]["start"])
