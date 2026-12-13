import json, sys
sys.path.insert(0, ".")
from clipcore import editorial as E
P = "runs/explore-hf/hf20vc/prepared/"
words = E.attach_speakers(E.words_from_transcript(json.load(open(P + "transcript.json", encoding="utf-8"))),
                          json.load(open(P + "speakers.json", encoding="utf-8")))
sents = E.sentences(words)
cands = {c["id"]: c for c in json.load(open(P + "candidates.json", encoding="utf-8"))["candidates"]}
RULES = {"min_s": 30.0, "max_s": 60.0, "margin_s": 1.0, "max_setup_s": 10.0, "question_lookback_s": 20.0,
         "natural_end_pause_s": 0.6, "lead_in_s": 0.12, "tail_s": 0.25}
print("words", len(words), "speaker-labelled", sum(1 for w in words if w.get("speaker")), "sentences", len(sents))
for cid in (1, 15, 29, 23, 3):
    c = cands[cid]
    ks = [k for k, s in enumerate(sents) if s["end"] > c["start"] and s["start"] < c["end"]]
    pk = E.payoff_index(sents, ks[0], ks[-1])
    old = E.evaluate_cut(sents, c["start"], c["end"], pk, RULES)
    plan = E.plan_cut(sents, pk, RULES)
    print(f"\n#{cid} payoff: [{sents[pk]['speaker']}] {sents[pk]['text'][:110]}")
    print(f"  model window {c['start']:.1f}-{c['end']:.1f}: payoff at {old['time_to_payoff_s']}s pen {old['penalties']}")
    print(f"  plan {plan['start']:.1f}-{plan['end']:.1f} ({plan['duration']:.1f}s) payoff at {plan['time_to_payoff_s']}s reveal {plan['payoff_reveal_s']}s pen {plan['penalties']} score {plan['score']}")
    print(f"  first: [{sents[plan['start_k']]['speaker']}] {plan['first_line'][:120]}\n  last: {plan['last_line'][-100:]}\n  {plan['start_reason']} | {plan['end_reason']}")
