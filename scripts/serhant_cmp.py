"""Serhant exploratory creative-model comparison (development evidence ONLY: this episode was already processed by the engine).

Arm A: gpt-oss:20b (local) + the existing creative skills.   Arm B: Sonnet (this Claude Code session, $0) + the same skills.
Arm C: Sonnet + a simple editorial brief.   Same transcript (interview body, sentence indices), same output contract, same mechanical
safeguards. The independent reviewer (qwen) is NOT used as a veto; its rubric is run afterwards only as a separate creative-weakness score.

    python scripts/serhant_cmp.py pack        # write the two input packs (identical transcript)
    python scripts/serhant_cmp.py armA        # local gpt-oss run
    python scripts/serhant_cmp.py validate    # mechanical safeguards for A, B, C answers -> cut table
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_run as SR  # noqa: E402

CMP = ROOT / "runs" / "v34" / "cmp"
BODY_START_K = 14      # sentences 0-13 = pre-roll teaser montage + host intro (see docs/28): not part of the interview body

OUTPUT_CONTRACT = """## Output contract (JSON only, no other text)
{"moments": [{"opening_sentence": <int line number to START on>, "closing_sentence": <int line number to END on, the last line included>,
              "headline": "<on-screen text>", "central_insight": "<one sentence>", "why_compelling": "<one or two plain sentences>",
              "weaknesses": ["<honest weaknesses, or empty>"]}],
 "notes": "<anything the editor should know, e.g. why fewer than five>"}
Rules for every answer (technical and factual safeguards, identical for every editor):
- Up to FIVE moments. Do NOT force five: return fewer if fewer are genuinely compelling. Zero is allowed.
- Moments must be genuinely distinct: different parts of the conversation and different ideas; no two may share any lines.
- All line numbers must be between {lo} and {hi} (the interview body). Never use lines outside that range. opening_sentence <= closing_sentence.
- A moment is one contiguous run of lines. You may not edit, reorder or paraphrase what is said.
- The headline: at most 8 words and at most 40 characters; it must state only facts that appear in the lines of your moment (numbers
  exactly as said; no names of companies or people that the lines do not contain); no clickbait; it must be answered by the moment.
- No campaign length limit exists. Let each moment be exactly as long as its story needs; a complete 15 s moment beats a padded 40 s one.
- Never imply the speaker endorses a product. Keep qualifications the speaker attaches.
"""

CAMPAIGN = """CAMPAIGN: clip the strongest moments of Ryan Serhant's conversation with host Sam Schneider on The Inside Deal podcast (real estate,
sales, entrepreneurship, personal development). The clips should make viewers want to watch the full episode. Speakers are labelled S1 and S2
in the transcript (do not guess which is which beyond what the words say). The transcript is raw speech recognition: names are sometimes misspelled
(for example "Serhan"/"Sirhan" mean Serhant) and sentence breaks are approximate."""

SKILLED_HEAD = """You are an editorial clip selector for short vertical videos cut from a podcast. Use the following existing skill material.
Use its hard gates (G1, G2, G4, G5, G6; G3 does not apply: no length range is set), its 12 editorial dimensions and the ending-first story method
as your thinking guide. IGNORE the output formats inside the skill material and use the output contract at the end.
"""

SIMPLE_BRIEF = """You are a short-form video editor. Find up to five of the most compelling moments in this interview.
What matters: (1) a compelling story or idea that a stranger would care about; (2) a strong opening line that works with no context;
(3) a natural ending where the thought is finished; (4) an accurate headline that the moment actually delivers on.
"""


def transcript_lines(sents) -> str:
    out = []
    for k, s in enumerate(sents):
        if k < BODY_START_K:
            continue
        t0 = int(s["start"])
        out.append(f"[{k}] {t0 // 60}:{t0 % 60:02d} {s['speaker']}: {s['text']}")
    return "\n".join(out)


def skill_text() -> str:
    parts = []
    for rel in ("skills/clip-selection/rubric.md", "skills/clip-selection/knowledge.md", "skills/clip-story/prompt.md"):
        parts.append(f"=== {rel} ===\n" + (ROOT / rel).read_text(encoding="utf-8"))
    return "\n\n".join(parts)


def make_task(kind: str, n_lines: int, lo: int, hi: int) -> str:
    head = SKILLED_HEAD + "\n" + skill_text() if kind == "skilled" else SIMPLE_BRIEF
    return head + "\n\n" + CAMPAIGN + "\n\n" + OUTPUT_CONTRACT.replace("{lo}", str(lo)).replace("{hi}", str(hi))


def build_packs() -> dict:
    SR.bind()
    spec, aliases, words, sents, legacy, rules3 = SR.setup()
    lo, hi = BODY_START_K, len(sents) - 1
    tx = transcript_lines(sents)
    for name, kind in (("pack_skilled", "skilled"), ("pack_simple", "simple")):
        d = CMP / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "transcript.txt").write_text(tx, encoding="utf-8")
        (d / "TASK.md").write_text(make_task(kind, len(sents), lo, hi), encoding="utf-8")
    return {"lines": [lo, hi], "transcript_chars": len(tx)}


MOMENT_SCHEMA = {"type": "object", "properties": {
    "moments": {"type": "array", "maxItems": 5, "items": {"type": "object", "properties": {
        "opening_sentence": {"type": "integer"}, "closing_sentence": {"type": "integer"}, "headline": {"type": "string"},
        "central_insight": {"type": "string"}, "why_compelling": {"type": "string"}, "weaknesses": {"type": "array", "items": {"type": "string"}}},
        "required": ["opening_sentence", "closing_sentence", "headline", "central_insight", "why_compelling", "weaknesses"]}},
    "notes": {"type": "string"}}, "required": ["moments", "notes"]}
ARM_A = {"model": "gpt-oss:20b", "num_ctx": 32768, "max_output": 8192, "think": "medium", "temperature": 0.2, "seed": 1,
         "note": "EXPLORATORY configuration, recorded separately from the frozen independent test (that run used num_ctx 16384 / max_output 4096 per call on short windows)"}


def run_armA() -> None:
    from clipcore.llm import ollama_chat, unload
    d = CMP / "pack_skilled"
    system = (d / "TASK.md").read_text(encoding="utf-8")
    user = "TRANSCRIPT (interview body; lines are numbered):\n\n" + (d / "transcript.txt").read_text(encoding="utf-8") + "\n\nProduce the JSON answer now."
    log = {"config": ARM_A, "attempts": []}
    for attempt, mo in enumerate((ARM_A["max_output"], ARM_A["max_output"] * 2), 1):
        t0 = time.perf_counter()
        try:
            r = ollama_chat(ARM_A["model"], system, user, num_ctx=ARM_A["num_ctx"] if attempt == 1 else ARM_A["num_ctx"] + 8192, temperature=ARM_A["temperature"],
                            seed=ARM_A["seed"], think=ARM_A["think"], schema=MOMENT_SCHEMA, max_output=mo, timeout=3000)
        except Exception as e:      # recorded, never silent
            log["attempts"].append({"attempt": attempt, "max_output": mo, "error": f"{type(e).__name__}: {str(e)[:300]}", "wall_s": round(time.perf_counter() - t0, 1)})
            continue
        log["attempts"].append({"attempt": attempt, "max_output": mo, "prompt_tokens": r.prompt_tokens, "output_tokens": r.output_tokens, "thinking_chars": len(r.thinking),
                                "wall_s": round(time.perf_counter() - t0, 1), "done_reason": r.done_reason, "timings": r.timings})
        (CMP / "armA_answer.json").write_text(r.text, encoding="utf-8")
        (CMP / "armA_thinking.txt").write_text(r.thinking, encoding="utf-8")
        break
    (CMP / "armA_run.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    unload(ARM_A["model"])
    print(json.dumps(log["attempts"], indent=1))


def validate() -> dict:
    import re
    from clipcore import editorial as E
    from clipcore import editorial_pass as EP
    SR.bind()
    spec, aliases, words, sents, legacy, rules3 = SR.setup()
    lo, hi = BODY_START_K, len(sents) - 1
    res = {}
    for arm in "ABC":
        p = CMP / f"arm{arm}_answer.json"
        if not p.exists():
            res[arm] = {"status": "missing"}
            continue
        try:
            ans = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            res[arm] = {"status": "invalid_json", "error": str(e)[:200]}
            continue
        out, used = [], set()
        for i, m in enumerate(ans.get("moments", []), 1):
            a, b = m.get("opening_sentence"), m.get("closing_sentence")
            probs = []
            if not (isinstance(a, int) and isinstance(b, int) and lo <= a <= b <= hi):
                out.append({"n": i, "problems": [f"line range {a}-{b} is outside {lo}-{hi} or reversed"], "usable": False, **{k: m.get(k) for k in ("headline", "central_insight", "why_compelling", "weaknesses")}})
                continue
            lines = set(range(a, b + 1))
            if lines & used:
                probs.append("shares lines with an earlier moment of the same arm")
            used |= lines
            text = " ".join(sents[k]["text"] for k in range(a, b + 1))
            h = m.get("headline", "")
            if len(h.split()) > 8 or len(h) > 40:
                probs.append(f"headline has {len(h.split())} words / {len(h)} chars (max 8 / 40)")
            if not EP.fits_two_lines(h, 22):
                probs.append("headline does not fit two lines of 22 characters")
            if set(w.lower().strip(".,!?'\"") for w in h.split()) & EP.PROFANITY:
                probs.append("profanity in on-screen headline")
            g = E.ground(h, text, aliases)
            if g:
                # The engine's grounding check reads every capitalised word as a name, so a Title Case headline
                # trips it on ordinary words ("After", "Home"). Re-check a sentence-case copy; the on-screen headline
                # stays exactly as the arm wrote it. Words that are still unsupported (e.g. an acronym absent from
                # the source) keep the moment unusable. Exploratory handling, recorded in the output.
                w = h.split()
                sc = " ".join([w[0]] + [x if (x.isupper() and len(x) > 1) or x.startswith("$") else x.lower() for x in w[1:]]) if w else h
                g2 = E.ground(sc, text, aliases)
                if not g2:
                    title_case_note = f"engine grounding flagged {g} only because of Title Case; sentence-case copy passes"
                else:
                    title_case_note = None
                g = g2
            else:
                title_case_note = None
            probs += g
            st, en = sents[a]["start"], sents[b]["end"]
            out.append({"n": i, "start_k": a, "end_k": b, "start": st, "end": en, "duration": round(en - st, 2),
                        "first_line": sents[a]["text"], "last_line": sents[b]["text"], "headline": h, "central_insight": m.get("central_insight"),
                        "why_compelling": m.get("why_compelling"), "weaknesses": m.get("weaknesses"), "problems": probs, "usable": not probs, "title_case_note": title_case_note,
                        "opening_speaker": sents[a]["speaker"], "starts_lowercase": sents[a]["text"][:1].islower(), "ends_terminal": sents[b]["text"].rstrip()[-1:] in ".?!\"",
                        "emphasis": []})
        res[arm] = {"status": "ok", "moments": out, "notes": ans.get("notes", "")}
    (CMP / "validated.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    for arm, r in res.items():
        print(arm, r.get("status"), [(m["n"], m.get("start_k"), m.get("end_k"), m.get("duration"), m["usable"], m["problems"]) for m in r.get("moments", [])])
    return res


def build_manifest() -> dict:
    """Render manifest for the usable moments of every arm; identical cuts (same line range) are merged and keep the mapping to each arm's moment."""
    import random
    v = json.loads((CMP / "validated.json").read_text(encoding="utf-8"))
    cuts = {}
    for arm in "ABC":
        for m in v.get(arm, {}).get("moments", []):
            if not m.get("usable"):
                continue
            key = (m["start_k"], m["end_k"])
            c = cuts.setdefault(key, {"plan": m, "represents": [], "headlines": {}})
            c["represents"].append(f"{arm}{m['n']}")
            c["headlines"][f"{arm}{m['n']}"] = m["headline"]
    base = ROOT / "runs" / "v34" / "cmp_render"
    base.mkdir(parents=True, exist_ok=True)
    old = json.loads((base / "manifest.json").read_text(encoding="utf-8"))["clips"] if (base / "manifest.json").exists() else []
    seen = {(c["plan"]["start_k"], c["plan"]["end_k"]): c for c in old}      # incremental: ids already issued never change
    items = []
    for key, c in cuts.items():
        if key in seen:
            for r in c["represents"]:
                if r not in seen[key]["represents"]:
                    seen[key]["represents"].append(r)
                    seen[key]["alt_headlines"][r] = c["headlines"][r]
        else:
            items.append(c)
    rng = random.Random(5521 + len(old))
    rng.shuffle(items)
    clips = list(old)
    for n, c in enumerate(items, len(old) + 1):
        m = c["plan"]
        plan = {"start": m["start"], "end": m["end"], "duration": m["duration"], "first_line": m["first_line"], "last_line": m["last_line"], "payoff_line": m["last_line"],
                "time_to_payoff_s": m["duration"], "payoff_reveal_s": m["duration"], "penalties": {}, "start_k": m["start_k"], "end_k": m["end_k"],
                "start_reason": "exploratory comparison: the arm's own boundaries, unrepaired", "end_reason": "exploratory comparison: the arm's own boundaries, unrepaired"}
        clips.append({"diag_id": f"M{n:02d}", "render_key": c["represents"][0], "represents": c["represents"], "role": "model_comparison", "path_of_origin": "cmp",
                      "candidate_id": 5000 + n, "plan": plan, "headline": m["headline"], "emphasis": [], "alt_headlines": c["headlines"]})
    man = {"note": "Exploratory model-comparison cuts (development evidence only). Cuts are the arms' own sentence ranges, unrepaired.", "clips": clips}
    (base / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    print(len(clips), "clips;", [(c["diag_id"], c["represents"]) for c in clips])
    return man


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pack", "armA", "validate", "manifest"])
    a = ap.parse_args()
    if a.cmd == "pack":
        print(build_packs())
    elif a.cmd == "manifest":
        build_manifest()
    elif a.cmd == "armA":
        SR.bind()
        run_armA()
    else:
        validate()


if __name__ == "__main__":
    main()
