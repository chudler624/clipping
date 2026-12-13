"""Engine v3: natural endings, story-driven duration, speaker-aware openings, candidate rejection with reasons.

  # targeted before/after: the benchmark moments the owner flagged, same source moment and headline, new cut planner
  python scripts/engine_v3.py regress --clips "Clip 02,Clip 10,Clip 14,Clip 17,Clip 19,Clip 20" --out runs/v3/regress
  # autonomous run over the whole candidate pool of the current episode (no manual cut points, headlines or config)
  python scripts/engine_v3.py fresh --n 5 --out runs/v3/fresh

What changed against engine v2.1.1 (clipcore.boundaries / clipcore.boundary_pass / preset higgsfield-v3 / fork patch 6):
the planner enumerates valid endings (resolved idea, not just a sentence end), picks the shortest cut that carries
opening, context, idea, payoff and ending inside the CAMPAIGN's duration range (read from the spec, not hard-coded),
a local model may choose among those valid cuts or reject all, and every rejected candidate is recorded with its reason.
The 23 campaign-suggested moments are never read here.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import engine_run as ER  # noqa: E402
from clipcore import boundaries as B  # noqa: E402
from clipcore import boundary_pass as BP  # noqa: E402
from clipcore import campaign as C  # noqa: E402
from clipcore import editorial as E  # noqa: E402
from clipcore import editorial_pass as EP  # noqa: E402
from clipcore import feedback as F  # noqa: E402
from clipcore.llm import unload  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402

YAML_V3 = ROOT / "config" / "clipsmith" / "campaign-higgsfield-v3.yaml"
BPACK = ROOT / "skills" / "clip-boundaries"
VOTES = ROOT / "runs" / "explore-hf" / "hf20vc" / "arm_D" / "selection_D.json"
PREPARED = ER.BASE_PREPARED
ENGINE_VERSION = "3.0.0"
PREFS = ROOT / "config" / "feedback" / "preferences.json"
SOURCE_ID = "hf20vc"
CAMPAIGN_KEY = "higgsfield-20vc"


def effective_yaml(spec: dict, out: Path) -> Path:
    """The v3 preset with min/max seconds taken from the campaign spec (duration rules are campaign-configurable)."""
    lo, hi = spec["duration_s"]
    t = YAML_V3.read_text(encoding="utf-8")
    t = re.sub(r"(?m)^min_seconds:.*$", f"min_seconds: {lo}", t)
    t = re.sub(r"(?m)^max_seconds:.*$", f"max_seconds: {hi}", t)
    out.mkdir(parents=True, exist_ok=True)
    p = out / "clipper.effective.yaml"
    p.write_text(t, encoding="utf-8")
    return p


def plan_decision(sents, aliases, rules3, legacy, spec, call, *, payoff_k, ctx_k, headline, emphasis, reason, issues,
                  editorial_score, candidate_id, window, votes=0, delivery_bonus=0.0, core=None, use_judge=True,
                  extra=None) -> dict:
    """From a payoff/context/headline (model or reference) to a decision: planned cut, judged ending, grounded headline.
    Returns a decision with status 'ok' or 'rejected' (with stage and reason)."""
    lo, hi = spec["duration_s"]
    rec = {"candidate_id": candidate_id, "candidate_window": window, "votes": votes, "delivery_bonus": delivery_bonus,
           "headline_proposed": headline, "payoff_sentence": payoff_k, "context_sentence": ctx_k}
    rec.update(extra or {})
    spk = E.main_speaker(sents, *core) if core else sents[payoff_k]["speaker"]
    anchor = B.payoff_anchor(sents, payoff_k, headline, ctx_k)
    o = B.plan_options(sents, payoff_k, rules3, lo, hi, latest_start_k=ctx_k, end_speaker=spk, legacy_rules=legacy, anchor_k=anchor)
    rec["delivery_profile"] = o.get("delivery")
    if o["status"] != "ok":
        rec.update(status="rejected", stage="boundaries", reject_reason=o["reject_reason"])
        return rec
    acceptable, first_why = [], None
    for opt in o["options"]:
        why = B.quality_gate(opt, rules3)
        if why:
            first_why = first_why or why
        else:
            acceptable.append(opt)
    rec["options_total"], rec["options_acceptable"] = len(o["options"]), len(acceptable)
    if not acceptable:
        rec.update(status="rejected", stage="quality_gate", reject_reason="; ".join(first_why))
        return rec
    menu = BP.pick_menu(acceptable)
    judge = None
    if use_judge and len(menu) >= 1:
        judge = BP.run_judge(call, BPACK, sents, menu, notes=ER.NOTES)
    ch = BP.choose(menu, judge)
    rec["boundary"] = {"menu": [{k: m[k] for k in ("start_k", "end_k", "start", "end", "duration", "score", "first_line",
                                                   "last_line", "end_reason", "time_to_payoff_s", "post_payoff_s")} for m in menu],
                       "decided_by": ch["decided_by"], "agreement": ch["agreement"],
                       "judge": (judge or {}).get("answer"), "judge_ok": (judge or {}).get("ok")}
    if ch["option"] is None:
        rec.update(status="rejected", stage="boundary_judge", reject_reason=ch["reject_reason"])
        return rec
    plan = dict(ch["option"])
    cut_text = " ".join(sents[k]["text"] for k in range(plan["start_k"], plan["end_k"] + 1))
    probs = E.ground(headline, cut_text, aliases) if headline else ["no headline"]
    if probs:
        rec.update(status="rejected", stage="headline", reject_reason="headline not stated in the final cut: " + "; ".join(probs[:2]),
                   plan=plan)
        return rec
    reveal = E.headline_reveal(sents, plan, headline)
    late = reveal is not None and reveal > rules3.get("headline_reveal_max_share", 0.5) * plan["duration"]
    score = editorial_score + 0.5 * votes + delivery_bonus - plan["score"] - (2.0 if late else 0.0)
    rec.update(status="ok", plan=plan, headline=headline, headline_problems=[], headline_reveal_s=reveal, headline_late=late,
               emphasis=emphasis, reason=reason, issues=issues, editorial_score=editorial_score, rank_score=round(score, 2),
               reason_rejected=[])
    return rec


def decide_v3(cands, sents, rules3, legacy, aliases, call, spec, votes, self_names, use_judge=True) -> list[dict]:
    out = []
    for c in cands:
        t0 = time.perf_counter()
        k0, k1 = ER.window_ks(sents, c["start"], c["end"])
        core = ER.window_ks(sents, c["start"], c["end"], 0.0, 0.0)
        res = EP.run_pass(call, ER.PACK, sents, k0, k1, aliases, notes=ER.NOTES, payoff_range=core, self_names=self_names,
                          max_line_chars=ER.HEADLINE_LINE_CHARS)
        base = {"candidate_id": c["id"], "candidate_window": [c["start"], c["end"]], "lines": [k0, k1],
                "moment_lines": list(core), "votes": (votes or {}).get(c["id"], 0)}
        if not res["ok"]:
            out.append({**base, "status": "rejected", "stage": "editorial_pass",
                        "reject_reason": "editorial pass failed verification twice: " + "; ".join(res["problems"][:3])})
            continue
        a = res["answer"]
        d = plan_decision(sents, aliases, rules3, legacy, spec, call, payoff_k=a["payoff_sentence"],
                          ctx_k=a["context_sentence"], headline=a["headline"], emphasis=a["emphasis_words"], reason=a["reason"],
                          issues=a.get("issues", []), editorial_score=a["editorial_score"], candidate_id=c["id"],
                          window=[c["start"], c["end"]], votes=(votes or {}).get(c["id"], 0), delivery_bonus=ER.delivery(c),
                          core=core, use_judge=use_judge, extra={"lines": [k0, k1], "moment_lines": list(core)})
        d["seconds"] = round(time.perf_counter() - t0, 1)
        if d["status"] == "rejected" and d["stage"] == "headline":   # v2's second chance: headline from the planned cut's own lines
            plan = d["plan"]
            cut_text = " ".join(sents[k]["text"] for k in range(plan["start_k"], plan["end_k"] + 1))
            res2 = EP.run_pass(call, ER.PACK, sents, plan["start_k"], plan["end_k"], aliases, notes=ER.NOTES,
                               payoff_range=(min(a["payoff_sentence"], plan["end_k"]), plan["end_k"]), self_names=self_names,
                               max_line_chars=ER.HEADLINE_LINE_CHARS)
            if res2["ok"] and not E.ground(res2["answer"]["headline"], cut_text, aliases):
                h = res2["answer"]["headline"]
                reveal = E.headline_reveal(sents, plan, h)
                late = reveal is not None and reveal > rules3.get("headline_reveal_max_share", 0.5) * plan["duration"]
                score = a["editorial_score"] + 0.5 * base["votes"] + ER.delivery(c) - plan["score"] - (2.0 if late else 0.0)
                d.update(status="ok", headline=h, headline_retry=h, headline_problems=[], headline_reveal_s=reveal,
                         headline_late=late, emphasis=res2["answer"]["emphasis_words"], reason=res2["answer"]["reason"],
                         issues=res2["answer"].get("issues", []), editorial_score=a["editorial_score"],
                         rank_score=round(score, 2), reason_rejected=[])
                d.pop("stage", None)
                d.pop("reject_reason", None)
        tag = (f"{d['plan']['start']:.1f}-{d['plan']['end']:.1f} ({d['plan']['duration']:.0f}s) pay@{d['plan']['time_to_payoff_s']}s "
               f"rank {d['rank_score']}") if d["status"] == "ok" else f"REJECT [{d['stage']}] {d['reject_reason'][:90]}"
        print(f"  cand {c['id']}: {tag} ({d['seconds']}s)", flush=True)
        out.append(d)
    return out


def opening_cuts(mp4: Path, window: float = 8.0, thresh: float = 0.25) -> int:
    """Visible camera/shot changes in the first ``window`` seconds of a rendered clip (FFmpeg scene score)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-t", str(window), "-i", str(mp4), "-vf",
                        f"select='gt(scene,{thresh})',showinfo", "-an", "-f", "null", "-"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return len(re.findall(r"pts_time:", r.stderr))


def total_cuts(mp4: Path, thresh: float = 0.25) -> int:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(mp4), "-vf", f"select='gt(scene,{thresh})',showinfo", "-an",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return len(re.findall(r"pts_time:", r.stderr))


def setup():
    spec = C.load_spec(ER.SPEC_PATH)
    aliases = E.glossary(spec)
    words, sents = ER.load_episode(PREPARED, aliases)
    legacy = E.load_rules(ER.RULES_PATH)
    prefs = F.applicable(F.load_preferences(PREFS), CAMPAIGN_KEY, SOURCE_ID)
    rules3, applied = F.apply(B.default_rules(), prefs)
    rules3["preferences_applied"] = applied
    return spec, aliases, words, sents, legacy, rules3


def render_and_finish(out: Path, chosen, words, aliases, spec, sents) -> list[dict]:
    yml = effective_yaml(spec, out)
    ER.render(out, PREPARED, chosen, words, aliases, yaml_path=yml)
    cards = ER.finish(out, chosen, sents, aliases, spec)
    for c in cards:
        p = Path(c["path"])
        c["opening_cuts_8s"], c["total_cuts"] = opening_cuts(p), total_cuts(p)
    ER.jdump(out / "cards.json", cards)
    ER.visual(out, cards)
    return cards


# ------------------------------------------------------------------ regression (targeted before/after)
def run_regress(a) -> None:
    import v3_replan as V
    spec, aliases, words, sents, legacy, rules3 = setup()
    out = Path(a.out).resolve()
    key = json.loads((ROOT / "runs/bench-creative-v1/REVIEW/answer_key.json").read_text(encoding="utf-8"))
    wanted = [x.strip() for x in a.clips.split(",")]
    call = EP.make_ollama_editor(ER.MODEL)
    t0 = time.perf_counter()
    items, uniq = [], {}
    with ResourceMonitor(2.0, default_sampler) as mon:
        for nid in wanted:
            c = next(x for x in key["clips"] if x["neutral_id"] == nid)
            old, ctx = V.old_decision(c)
            op = old["plan"]
            ans = ((old.get("pass") or {}).get("answer")) or {}
            sonnet = old.get("sonnet") or {}
            d = plan_decision(sents, aliases, rules3, legacy, spec, call, payoff_k=op["payoff_k"], ctx_k=ctx, headline=old["headline"],
                              emphasis=old["emphasis"], reason=old.get("reason", ""), issues=old.get("issues", []),
                              editorial_score=old.get("editorial_score") or 5, candidate_id=c["candidate_id"],
                              window=old["candidate_window"], core=(op["start_k"], op["end_k"]), use_judge=not a.no_judge,
                              extra={"regression_of": nid})
            print(f"{nid}: old {op['duration']:.1f}s -> " + (f"new {d['plan']['duration']:.1f}s" if d["status"] == "ok"
                                                              else f"REJECT [{d['stage']}] {d['reject_reason'][:100]}"), flush=True)
            items.append({"clip": nid, "arm": c["arm"], "old": {k: op[k] for k in ("start", "end", "duration", "first_line", "last_line",
                                                                                    "time_to_payoff_s", "end_reason")},
                          "old_file": c["review_file"], "headline": old["headline"], "decision": d})
            if d["status"] == "ok":
                uniq.setdefault((round(d["plan"]["start"], 1), round(d["plan"]["end"], 1), d["headline"]), d)
    unload(ER.MODEL)
    inference_s = round(time.perf_counter() - t0, 1)
    ER.jdump(out / "selection.json", {"engine": ENGINE_VERSION, "rules": rules3, "items": items, "inference_s": inference_s,
                                      "resources": mon.summary()})
    chosen = sorted(uniq.values(), key=lambda d: d["plan"]["start"])
    if chosen and not a.no_render:
        cards = []   # one render per cut: the renderer drops moments that overlap, and these regression cuts do
        for i, d in enumerate(chosen, 1):
            cards += render_and_finish(out / f"b{i}", [d], words, aliases, spec, sents)
        by_start = {round(c["source_start"], 1): c for c in cards}
        for it in items:
            if it["decision"]["status"] == "ok":
                p = it["decision"]["plan"]
                it["new_card"] = next((c for c in cards if abs(c["source_start"] - p["start"]) < 0.6), None)
            old_p = Path(it["old_file"])
            it["old_opening_cuts_8s"], it["old_total_cuts"] = opening_cuts(old_p), total_cuts(old_p)
        ER.jdump(out / "regress.json", items)


# ------------------------------------------------------------------ fresh autonomous run
def run_fresh(a) -> None:
    spec, aliases, words, sents, legacy, rules3 = setup()
    out = Path(a.out).resolve()
    votes = {int(k): int(v) for k, v in ER.jload(VOTES)["settings"]["votes"].items()}
    pool = ER.jload(PREPARED / "candidates.json")["candidates"]
    cands = sorted(pool, key=lambda c: (-votes.get(c["id"], 0), -c.get("score", 0)))
    if a.limit:
        cands = cands[:a.limit]
    call = EP.make_ollama_editor(ER.MODEL)
    t0 = time.perf_counter()
    with ResourceMonitor(2.0, default_sampler) as mon:
        decisions = decide_v3(cands, sents, rules3, legacy, aliases, call, spec, votes, tuple(spec.get("self_entities", [])),
                              use_judge=not a.no_judge)
    unload(ER.MODEL)
    timing = {"wall_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()}
    ok = [d for d in decisions if d["status"] == "ok"]
    chosen = E.choose_non_overlapping(ok, a.n, min_gap=1.0)
    ER.jdump(out / "selection.json", {"engine": ENGINE_VERSION, "rules": rules3, "evaluated": len(decisions),
                                      "rejected": [{k: d.get(k) for k in ("candidate_id", "candidate_window", "stage", "reject_reason")}
                                                   for d in decisions if d["status"] != "ok"],
                                      "ok": len(ok), "chosen": [d["candidate_id"] for d in chosen], "timing": timing,
                                      "decisions": decisions})
    print(f"evaluated {len(decisions)}, rejected {len(decisions) - len(ok)}, usable {len(ok)}, rendering {len(chosen)}", flush=True)
    if chosen and not a.no_render:
        render_and_finish(out, chosen, words, aliases, spec, sents)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("regress")
    r.add_argument("--clips", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--no-judge", action="store_true")
    r.add_argument("--no-render", action="store_true")
    f = sub.add_parser("fresh")
    f.add_argument("--n", type=int, default=5)
    f.add_argument("--limit", type=int, default=0)
    f.add_argument("--out", required=True)
    f.add_argument("--no-judge", action="store_true")
    f.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    {"regress": run_regress, "fresh": run_fresh}[a.cmd](a)


if __name__ == "__main__":
    main()
