"""Creative-intelligence benchmark (diagnostic, not the frozen formal benchmark).

All arms share ONE source transcript + candidate pool (runs/explore-hf/hf20vc/prepared), one glossary, one renderer
configuration (config/clipsmith/campaign-higgsfield-v2.yaml) and one export path. Only the decision-maker differs:

  arm-a  gpt-oss:20b, the existing engine-v2.1.1 pipeline (recorded five-order vote -> shortlist -> editorial pass ->
         planned cut)
  arm-b  Claude Sonnet decisions (structured JSON produced in an isolated Claude Code subagent), mechanically validated
         with the same gates, then cut/rendered exactly like arm A
  arm-c  campaign-curated moment boundaries (human reference material; never shown to arms A/B), snapped to sentence
         boundaries by code; headline/emphasis from the same gpt-oss editorial pass

  python scripts/bench_run.py arm-a --out runs/bench-creative-v1/armA
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import engine_run as ER  # noqa: E402
from clipcore import campaign as C  # noqa: E402
from clipcore import editorial as E  # noqa: E402
from clipcore import editorial_pass as EP  # noqa: E402
from clipcore.llm import unload  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402

PREPARED = ER.BASE_PREPARED
VOTES = ROOT / "runs" / "explore-hf" / "hf20vc" / "arm_D" / "selection_D.json"
BENCH = ROOT / "runs" / "bench-creative-v1"


def setup():
    spec, rules = C.load_spec(ER.SPEC_PATH), E.load_rules(ER.RULES_PATH)
    aliases = E.glossary(spec)
    words, sents = ER.load_episode(PREPARED, aliases)
    pool = {c["id"]: c for c in ER.jload(PREPARED / "candidates.json")["candidates"]}
    return spec, rules, aliases, words, sents, pool


def run_arm_a(a) -> None:
    spec, rules, aliases, words, sents, pool = setup()
    out = Path(a.out).resolve()
    votes = {int(k): int(v) for k, v in ER.jload(VOTES)["settings"]["votes"].items()}
    shortlist = sorted(pool.values(), key=lambda c: (-votes.get(c["id"], 0), -c.get("score", 0)))[:a.shortlist]
    t0 = time.perf_counter()
    with ResourceMonitor(2.0, default_sampler) as mon:
        decisions = ER.decide(shortlist, sents, rules, aliases, EP.make_ollama_editor(ER.MODEL), votes,
                              self_names=tuple(spec.get("self_entities", [])))
    unload(ER.MODEL)
    timing = {"wall_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()}
    chosen = E.choose_non_overlapping(decisions, a.n, min_gap=1.0)
    ER.jdump(out / "selection.json", {"mode": "bench-arm-a", "pack": EP.pack_version(ER.PACK), "rules": rules,
                                      "votes_source": str(VOTES.relative_to(ROOT)), "votes": votes,
                                      "shortlist": [c["id"] for c in shortlist], "timing": timing,
                                      "decisions": decisions, "chosen": [d["candidate_id"] for d in chosen]})
    ER.render(out, PREPARED, chosen, words, aliases)
    ER.visual(out, ER.finish(out, chosen, sents, aliases, spec))


def _decision(cid, window, plan, headline, head_probs, reveal, late, emphasis, reason, issues, score, rank_score,
              extra=None) -> dict:
    d = {"candidate_id": cid, "candidate_window": window, "status": "ok", "plan": plan, "headline": headline,
         "headline_problems": head_probs, "headline_reveal_s": reveal, "headline_late": late, "emphasis": emphasis,
         "reason": reason, "issues": issues, "editorial_score": score, "rank_score": rank_score, "votes": 0,
         "reason_rejected": []}
    d.update(extra or {})
    return d


def validate_b_pick(pick: dict, sents, rules, aliases, self_names) -> tuple[list[str], dict | None]:
    """The same mechanical gates the local model's answers pass (indices, headline words/fit/brand-safety/grounding,
    figure ownership, verbatim emphasis, campaign duration), applied to Sonnet's structured answer."""
    probs: list[str] = []
    k0, k1, kp = pick.get("start_sentence"), pick.get("end_sentence"), pick.get("payoff_sentence")
    if not all(isinstance(x, int) for x in (k0, k1, kp)) or not (0 <= k0 <= kp <= k1 < len(sents)):
        return [f"sentence indices invalid: start {k0}, payoff {kp}, end {k1}"], None
    ans = {"payoff_sentence": kp, "context_sentence": k0, "headline": pick.get("headline", ""),
           "headline_basis": pick.get("headline_basis", []), "emphasis_words": list(pick.get("emphasis_words", [])),
           "editorial_score": pick.get("confidence_1_to_10"), "reason": pick.get("why_viewers_care", "")}
    dropped = EP.sanitize_emphasis(ans, sents, k0, k1)
    probs += EP.validate(ans, sents, k0, k1, aliases, (k0, k1), self_names, ER.HEADLINE_LINE_CHARS)
    plan = E.plan_from_bounds(sents, k0, k1, kp, rules,
                              start_reason="Sonnet's chosen opening: " + str(pick.get("opening_line_assessment", ""))[:160],
                              end_reason="Sonnet's chosen ending: " + str(pick.get("ending_assessment", ""))[:160])
    for bad in ("too_short", "too_long", "payoff_outside_cut"):
        if bad in plan["penalties"]:
            probs.append(f"cut is {plan['duration']:.1f}s ({bad}); the campaign needs {rules['min_s']:.0f}-{rules['max_s']:.0f}s")
    return probs, {"ans": ans, "plan": plan, "dropped_emphasis": dropped}


def run_arm_b(a) -> None:
    spec, rules, aliases, words, sents, pool = setup()
    out = Path(a.out).resolve()
    data = ER.jload(Path(a.decisions))
    self_names = tuple(spec.get("self_entities", []))
    decisions, report = [], []
    for pick in data["picks"]:
        probs, built = validate_b_pick(pick, sents, rules, aliases, self_names)
        report.append({"rank": pick.get("rank"), "candidate_id": pick.get("candidate_id"), "reserve": pick.get("reserve"),
                       "problems": probs})
        if built is None or probs:
            continue
        plan, ans = built["plan"], built["ans"]
        cut_text = " ".join(sents[k]["text"] for k in range(plan["start_k"], plan["end_k"] + 1))
        reveal = E.headline_reveal(sents, plan, ans["headline"])
        late = reveal is not None and reveal > rules.get("headline_reveal_max_share", 0.5) * plan["duration"]
        decisions.append(_decision(pick["candidate_id"], [plan["start"], plan["end"]], plan, ans["headline"], [], reveal,
                                   late, ans["emphasis_words"], ans.get("reason", ""), [], pick.get("confidence_1_to_10"),
                                   100 - pick.get("rank", 99) - (50 if pick.get("reserve") else 0),
                                   {"sonnet": pick, "dropped_emphasis": built["dropped_emphasis"]}))
    ER.jdump(out / "validation.json", report)
    ordered = sorted(decisions, key=lambda d: -d["rank_score"])
    chosen = E.choose_non_overlapping(ordered, a.n, min_gap=1.0)
    ER.jdump(out / "selection.json", {"mode": "bench-arm-b", "decisions_file": str(a.decisions), "rules": rules,
                                      "validation": report, "decisions": decisions,
                                      "chosen": [d["candidate_id"] for d in chosen],
                                      "timing": {"note": "decision time recorded separately in the report"}})
    if a.validate_only:
        print(json.dumps(report, indent=1))
        return
    bad = [r for r in report if r["problems"] and not r.get("reserve")]
    if bad or len(chosen) < a.n:
        print("VALIDATION PROBLEMS (send back to the decision-maker once):")
        for r in report:
            if r["problems"]:
                print(" ", r["candidate_id"], r["problems"])
        if not a.render_anyway:
            return
    ER.render(out, PREPARED, chosen, words, aliases)
    ER.visual(out, ER.finish(out, chosen, sents, aliases, spec))


def run_arm_b2(a) -> None:
    """Supplementary diagnostic: Sonnet's own payoff sentence, opening-context sentence and headline, but the boundaries
    are planned by the engine's plan_cut exactly as in arm A. Separates 'what the model chose' from 'how the cut is made'."""
    spec, rules, aliases, words, sents, pool = setup()
    out = Path(a.out).resolve()
    data = ER.jload(Path(a.decisions))
    self_names = tuple(spec.get("self_entities", []))
    decisions = []
    for pick in data["picks"]:
        probs, built = validate_b_pick(pick, sents, rules, aliases, self_names)
        if built is None:
            continue
        k0, k1, kp = pick["start_sentence"], pick["end_sentence"], pick["payoff_sentence"]
        plan = E.plan_cut(sents, kp, rules, latest_start_k=k0, end_speaker=E.main_speaker(sents, k0, k1))
        cut_text = " ".join(sents[k]["text"] for k in range(plan["start_k"], plan["end_k"] + 1))
        head = built["ans"]["headline"]
        hp = E.ground(head, cut_text, aliases)
        reveal = E.headline_reveal(sents, plan, head) if not hp else None
        late = reveal is not None and reveal > rules.get("headline_reveal_max_share", 0.5) * plan["duration"]
        decisions.append(_decision(pick["candidate_id"], [plan["start"], plan["end"]], plan, None if hp else head, hp, reveal,
                                   late, built["ans"]["emphasis_words"], pick.get("why_viewers_care", ""), [],
                                   pick.get("confidence_1_to_10"), 100 - pick.get("rank", 99) - (50 if pick.get("reserve") else 0),
                                   {"sonnet": pick}))
    chosen = E.choose_non_overlapping(sorted(decisions, key=lambda d: -d["rank_score"]), a.n, min_gap=1.0)
    ER.jdump(out / "selection.json", {"mode": "bench-arm-b2", "rules": rules, "decisions": decisions,
                                      "chosen": [d["candidate_id"] for d in chosen], "timing": {}})
    ER.render(out, PREPARED, chosen, words, aliases)
    ER.visual(out, ER.finish(out, chosen, sents, aliases, spec))


POLISH_YAML = ROOT / "config" / "clipsmith" / "campaign-higgsfield-v2-polish.yaml"


def run_polish(a) -> None:
    """Re-render chosen decisions of an existing arm with the polish config: identical source moment, cut points, words and
    headline text; only presentation settings differ (framing tightness, shot hold, caption/headline typography)."""
    spec, rules, aliases, words, sents, pool = setup()
    out = Path(a.out).resolve()
    sel = ER.jload(Path(a.from_arm) / "selection.json")
    ids = [int(x) for x in a.ids.split(",")]
    chosen = [d for d in sel["decisions"] if d["candidate_id"] in ids and d["status"] == "ok"]
    ER.jdump(out / "selection.json", {"mode": "bench-polish", "from": str(a.from_arm), "ids": ids, "decisions": chosen,
                                      "chosen": [d["candidate_id"] for d in chosen], "yaml": str(POLISH_YAML)})
    ER.render(out, PREPARED, sorted(chosen, key=lambda d: d["plan"]["start"]), words, aliases, yaml_path=POLISH_YAML)
    ER.visual(out, ER.finish(out, sorted(chosen, key=lambda d: d["plan"]["start"]), sents, aliases, spec))


ARM_C_MOMENTS = [2, 9, 12, 19, 20]   # chosen for variety (financial surprise, contrarian take, AI insight, two human stories)


def run_arm_c(a) -> None:
    spec, rules, aliases, words, sents, pool = setup()
    out = Path(a.out).resolve()
    ref = {m["n"]: m for m in ER.jload(ROOT / "campaigns/higgsfield-20vc/reference-isolated/suggested_moments.json")["moments"]}
    call = EP.make_ollama_editor(ER.MODEL)
    self_names = tuple(spec.get("self_entities", []))
    decisions = []
    t0 = time.perf_counter()
    with ResourceMonitor(2.0, default_sampler) as mon:
        for n in ARM_C_MOMENTS:
            m = ref[n]
            seg = m["segments"][0]
            k0, k1 = E.snap_to_sentences(sents, seg["start_s"], seg["end_s"], rules)
            res = EP.run_pass(call, ER.PACK, sents, k0, k1, aliases, notes=ER.NOTES, payoff_range=(k0, k1),
                              self_names=self_names, max_line_chars=ER.HEADLINE_LINE_CHARS)
            ans = res["answer"] if res["ok"] else {}
            kp = ans.get("payoff_sentence", E.payoff_index(sents, k0, k1))
            plan = E.plan_from_bounds(sents, k0, k1, kp, rules,
                                      start_reason="campaign-curated start, snapped to the sentence starting nearest "
                                                   f"{seg['start']}",
                                      end_reason=f"campaign-curated end, snapped to the complete sentence ending nearest {seg['end']}")
            head = ans.get("headline") if res["ok"] else None
            reveal = E.headline_reveal(sents, plan, head) if head else None
            late = reveal is not None and reveal > rules.get("headline_reveal_max_share", 0.5) * plan["duration"]
            decisions.append(_decision(1000 + n, [plan["start"], plan["end"]], plan, head,
                                       [] if res["ok"] else res["problems"], reveal, late, ans.get("emphasis_words", []),
                                       ans.get("reason", ""), ans.get("issues", []), ans.get("editorial_score"), 100 - n,
                                       {"campaign_moment": {"n": n, "category": m["category"],
                                                            "suggested_hook": m["suggested_hook"],
                                                            "segments": m["segments"],
                                                            "context_to_preserve": m["context_to_preserve"]},
                                        "pass_ok": res["ok"], "pass_problems": res["problems"]}))
            print(f"  moment {n}: {plan['start']:.1f}-{plan['end']:.1f} ({plan['duration']:.1f}s) headline={head!r} "
                  f"penalties={plan['penalties']}", flush=True)
    unload(ER.MODEL)
    timing = {"wall_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()}
    chosen = sorted(decisions, key=lambda d: d["plan"]["start"])
    ER.jdump(out / "selection.json", {"mode": "bench-arm-c", "campaign_moments": ARM_C_MOMENTS, "rules": rules,
                                      "timing": timing, "decisions": decisions,
                                      "chosen": [d["candidate_id"] for d in chosen]})
    ER.render(out, PREPARED, chosen, words, aliases)
    ER.visual(out, ER.finish(out, chosen, sents, aliases, spec))


def mmss(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def run_inputs_b(a) -> None:
    """Everything Sonnet may see, in one isolated folder: the shared transcript (sentence-indexed, neutral speaker
    labels), the full 30-candidate pool in the same format the local model gets, the campaign requirements and the two
    skill packs. It never contains arm A/C decisions, campaign-suggested moments or reference-edit analysis."""
    import shutil
    from clipcore import selection as S
    spec, rules, aliases, words, sents, pool = setup()
    out = Path(a.out).resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    labels: dict = {}
    lines = []
    for k, s in enumerate(sents):
        labels.setdefault(s["speaker"], f"Speaker {chr(ord('A') + len(labels))}")
        lines.append(f"[{k}] {mmss(s['start'])} {labels[s['speaker']]}: {s['text']}")
    (out / "transcript_sentences.txt").write_text(
        "SOURCE TRANSCRIPT (ASR output with the campaign's name glossary applied; may still contain errors).\n"
        "Format: [sentence index] m:ss speaker: text. Use the sentence indices in your answer.\n\n" + "\n".join(lines),
        encoding="utf-8")
    cands, _ = S.load_pool(PREPARED / "candidates.json")
    blocks = []
    for c in cands:
        k0, k1 = ER.window_ks(sents, c.start, c.end, 0.0, 0.0)
        blocks.append(f"(sentences {k0}-{k1} are this candidate's own lines)")
    text = S.format_pool(cands)
    parts = text.split("\n\n")
    (out / "candidate_pool.txt").write_text(
        "CANDIDATE POOL (30 windows found by the signal-based candidate generator; ids are stable).\n"
        "BEFORE/AFTER are surrounding context. The sentence indices of each window's own lines follow its id.\n\n"
        + "\n\n".join(f"{b}\n{p}" for b, p in zip(blocks, parts)), encoding="utf-8")
    brief = (ER.ROOT / "runs/explore-hf/hf20vc/brief_given_to_model.txt").read_text(encoding="utf-8")
    req = [brief, "", "HARD RULES CHECKED BY CODE AFTER YOUR ANSWER:",
           f"- Each clip is {rules['min_s']:.0f}-{rules['max_s']:.0f} seconds (sentence start of your first line to sentence end "
           "of your last line, plus about 0.4 s). Clips must not overlap each other and need >= 1 s between them.",
           f"- On-screen headline: at most {EP.MAX_HEADLINE_WORDS} words AND it must fit two lines of {ER.HEADLINE_LINE_CHARS} "
           "characters (about 44 characters total, split at a space). Sentence case. Brand-safe: no profanity.",
           "- Every number and name in the headline must be stated in the clip's own lines (numbers as spoken; you may write "
           "'4 million' as '4M'). Never attribute a figure to the wrong company or person. No invented quotes, no unsupported "
           "causal claims, no clickbait the clip does not pay off.",
           "- Never change what the speaker says. Do not suggest cutting words from inside a clip (silence shortening is automatic).",
           "- A clip must start at the beginning of a sentence and end at the end of a sentence."]
    (out / "campaign_requirements.txt").write_text("\n".join(req), encoding="utf-8")
    for pack in ("clip-selection", "clip-editorial"):
        for f in (ER.ROOT / "skills" / pack).glob("*.md"):
            d = out / "skill_packs" / pack
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, d / f.name)
    print("sentences:", len(sents), "pool:", len(cands), "->", out)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("arm-a")
    p.add_argument("--out", required=True)
    p.add_argument("--shortlist", type=int, default=9)
    p.add_argument("--n", type=int, default=5)
    p = sub.add_parser("arm-b")
    p.add_argument("--out", required=True)
    p.add_argument("--decisions", required=True)
    p.add_argument("--n", type=int, default=5)
    p.add_argument("--render-anyway", action="store_true")
    p.add_argument("--validate-only", action="store_true")
    p = sub.add_parser("arm-c")
    p.add_argument("--out", required=True)
    p = sub.add_parser("arm-b2")
    p.add_argument("--out", required=True)
    p.add_argument("--decisions", required=True)
    p.add_argument("--n", type=int, default=5)
    p = sub.add_parser("polish")
    p.add_argument("--out", required=True)
    p.add_argument("--from-arm", required=True)
    p.add_argument("--ids", required=True)
    p = sub.add_parser("inputs-b")
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    {"arm-a": run_arm_a, "arm-b": run_arm_b, "arm-c": run_arm_c, "polish": run_polish, "arm-b2": run_arm_b2, "inputs-b": run_inputs_b}[a.mode](a)


if __name__ == "__main__":
    main()
