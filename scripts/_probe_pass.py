import json, sys, time
sys.path.insert(0, ".")
from clipcore import editorial as E, editorial_pass as EP
from clipcore.llm import unload
P = "runs/explore-hf/hf20vc/prepared/"
words = E.attach_speakers(E.words_from_transcript(json.load(open(P + "transcript.json", encoding="utf-8"))),
                          json.load(open(P + "speakers.json", encoding="utf-8")))
sents = E.sentences(words)
cands = {c["id"]: c for c in json.load(open(P + "candidates.json", encoding="utf-8"))["candidates"]}
rules = json.load(open("config/editorial/rules.json"))["rules"]
aliases = {"Higgsfield": ["Hicksfield", "Higgs field", "Hixfield"], "AppLovin": ["App Lovin", "Applovin"], "20VC": ["20 VC"]}
call = EP.make_ollama_editor()
out = {}
for cid in (1, 15, 29, 23, 3):
    c = cands[cid]
    ks = [k for k, s in enumerate(sents) if s["end"] > c["start"] - 20 and s["start"] < c["end"] + 25]
    t0 = time.time()
    r = EP.run_pass(call, "skills/clip-editorial", sents, ks[0], ks[-1], aliases, notes="Campaign: Higgsfield x 20VC podcast clips (business / AI).")
    a = r["answer"]
    plan = E.plan_cut(sents, a["payoff_sentence"], rules, latest_start_k=a["context_sentence"]) if r["ok"] else None
    print(f"#{cid} ok={r['ok']} {time.time()-t0:.0f}s attempts={len(r['attempts'])} problems={r['problems'][:2]}")
    print(f"   payoff [{a.get('payoff_sentence')}] {sents[a['payoff_sentence']]['text'][:100] if r['ok'] else ''}")
    print(f"   context [{a.get('context_sentence')}] headline: {a.get('headline')} | emph {a.get('emphasis_words')} | score {a.get('editorial_score')}")
    print(f"   reason: {a.get('reason')}")
    if plan:
        print(f"   PLAN {plan['start']:.1f}-{plan['end']:.1f} ({plan['duration']:.1f}s) payoff@{plan['time_to_payoff_s']}s headline@{E.headline_reveal(sents, plan, a['headline'])}s pen {plan['penalties']}")
        print(f"   first: {plan['first_line'][:110]}\n   last: {plan['last_line'][-90:]}\n   {plan['start_reason']} | {plan['end_reason']}")
    out[cid] = {"pass": r, "plan": plan}
unload("gpt-oss:20b")
json.dump(out, open("runs/explore-hf/_probe_pass.json", "w", encoding="utf-8"), default=str, indent=1)
