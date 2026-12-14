"""Production batch for owner review: up to eight distinct, existing Serhant moments with the corrected composition; durations are extended
only where neighbouring sentences of the SAME story add context (owner preference: 30-45 s; 45-60 s when the story needs it). Strong shorter
cuts are kept as separately labelled alternatives. Boundaries are whole transcript sentences (line numbers k of the frozen episode transcript).

    python scripts/serhant_prod_manifest.py          # print every cut's text for review and write runs/v35/prod/manifest.json
"""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_run as SR  # noqa: E402
import engine_run as ER  # noqa: E402
from clipcore import editorial as E  # noqa: E402

END_PAD = 0.35        # room tone after the last sentence's timestamp (sentence ends in the transcript can precede the real end of speech)
START_PAD = 0.10

# (prod_id, original diagnostic clip, start_k, end_k, role, change)
BATCH = [
    ("P01", "D12", 217, 223, "main", "boundaries unchanged (45.9 s): the strongest-duration clip as diagnosed"),
    ("P02", "D05", 186, 194, "main", "start moved 1 sentence earlier (+7.9 s): names the product and the agent before 'they don't just use the internet'"),
    ("P03", "D15", 449, 456, "main", "boundaries unchanged (38.2 s)"),
    ("P04", "D02", 364, 374, "main", "end moved 3 sentences later (+8 s): the 'weird salespeople should stay where they are' resolution (diagnostic ended on 'your reputation is weird')"),
    ("P05", "D10", 715, 725, "main", "start moved 3 sentences earlier (+13 s): the brother-in-law residency example that 'everyone should do that for three years' refers to"),
    ("P06", "D16", 394, 401, "main", "start moved 3 sentences earlier (+12 s): the host's 'you're in the media business' premise and question"),
    ("P07", "D20", 258, 271, "main", "end moved 7 sentences later (+12 s): 'master and commander of my own universe' resolution"),
    ("P08", "D09", 579, 584, "main", "boundaries unchanged (33.0 s)"),
    ("S1", "D01", 629, 631, "shorter_alternative", "unchanged 18.3 s: a self-contained punchline; its natural continuation is an unpunctuated run-on that cannot be cut cleanly"),
    ("S2", "D20", 258, 264, "shorter_alternative", "unchanged 20.9 s: the diagnostic cut, kept beside the 32.8 s extension"),
]


def build() -> dict:
    SR.bind()
    spec, aliases, words, sents, legacy, rules3 = SR.setup()
    dm = json.load(open(ROOT / "runs/v34/diag/manifest.json", encoding="utf-8"))
    by = {c["diag_id"]: c for c in dm["clips"]}
    clips = []
    for pid, did, a, b, role, change in BATCH:
        o = by[did]
        text = " ".join(sents[k]["text"] for k in range(a, b + 1))
        gap = (sents[b + 1]["start"] - sents[b]["end"]) if b + 1 < len(sents) else 1.0
        pad = min(END_PAD, max(0.08, gap - 0.05))      # never reach into the next sentence's first word
        start, end = round(sents[a]["start"] - START_PAD, 2), round(sents[b]["end"] + pad, 2)
        unchanged = (a, b) == (o["plan"]["start_k"], o["plan"]["end_k"])
        if unchanged:
            start, end = o["plan"]["start"], o["plan"]["end"]      # the diagnostic's exact times
        plan = {"start": start, "end": end, "duration": round(end - start, 2), "first_line": sents[a]["text"], "last_line": sents[b]["text"],
                "payoff_line": o["plan"]["payoff_line"] if a <= o["plan"]["payoff_k"] <= b else sents[a]["text"],
                "time_to_payoff_s": o["plan"].get("time_to_payoff_s", 0.0), "payoff_reveal_s": o["plan"].get("payoff_reveal_s", 0.0),
                "penalties": {}, "penalty_total": 0, "start_k": a, "end_k": b, "payoff_k": o["plan"]["payoff_k"] if a <= o["plan"]["payoff_k"] <= b else a,
                "start_reason": "production: " + change, "end_reason": "production: " + change}
        problems = E.ground(o["headline"], text, aliases)
        clips.append({"prod_id": pid, "diag_id": pid, "render_key": pid, "from_diag": did, "from_keys": o["represents"], "role": role, "change": change, "plan": plan,
                      "candidate_id": o["candidate_id"], "headline": o["headline"], "emphasis": o["emphasis"], "headline_grounding_problems": problems,
                      "original_reviewer": {"verdict": o["reviewer_verdict"], "reason": o["reviewer_reason"], "vetoes": o["reviewer_vetoes"]},
                      "speakers": sorted({sents[k]["speaker"] for k in range(a, b + 1)}), "n_sentences": b - a + 1})
    return {"note": "Production batch (serhant-v4). Cuts are existing diagnostic moments; boundaries changed only where stated.", "clips": clips}


def main() -> None:
    m = build()
    out = ROOT / "runs" / "v35" / "prod"
    out.mkdir(parents=True, exist_ok=True)
    ER.jdump(out / "manifest.json", m)
    for c in m["clips"]:
        p = c["plan"]
        print(f"{c['prod_id']} <- {c['from_diag']} [{c['role']}] {p['start']:.1f}-{p['end']:.1f} = {p['duration']:.1f}s  '{c['headline']}'  grounding={c['headline_grounding_problems']}")
        print("   FIRST:", p["first_line"][:120])
        print("   LAST :", p["last_line"][:120])


if __name__ == "__main__":
    main()
