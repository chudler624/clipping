"""Engine v3.1: story-first (ending-first) editorial planning + independent cold-viewer review.

  python scripts/engine_v31.py plan   --out runs/v31/plan      # six regression fixtures + two owner-approved controls; no render
  python scripts/engine_v31.py render --plan runs/v31/plan --pick 1,2,3 --out runs/v31/render
  python scripts/engine_v31.py freeze --out runs/v31/FREEZE.json   # hash the editorial configuration before an independent episode
  python scripts/engine_v31.py episode --prepared <dir> --out <dir>  # independent-episode run (refuses the Higgsfield episode)

Production (rendering, camera, captions, audio) is engine v3 unchanged: ``engine_v3.render_and_finish``.
Fixtures are DEVELOPMENT examples: the planner sees only the candidate window's transcript - no timestamps, headlines or
expected answers are passed in.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import engine_run as ER  # noqa: E402
import engine_v3 as V3  # noqa: E402
from clipcore import boundaries as B  # noqa: E402
from clipcore import editorial as E  # noqa: E402
from clipcore import editorial_pass as EP  # noqa: E402
from clipcore import story_plan as S  # noqa: E402
from clipcore.llm import unload  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402

ENGINE_VERSION = "3.1.0"
# Rendering uses the v3 preset unchanged: a v3.1 preset (smaller face, lower eye line) was tried and had NO effect on tight
# close-ups (the head is already at the top of the source frame, zoom stays 1.0), so it was not shipped (docs/25).
SPACK = ROOT / "skills" / "clip-story"
PLANNER_MODEL = "gpt-oss:20b"
REVIEWER_MODEL = "qwen3.5:9b"       # a different model from the planner (independence), the only other local text model that fits 8 GB
WINDOW_BEFORE_S, WINDOW_AFTER_S = 25.0, 35.0


# ------------------------------------------------------------------ fixtures (development examples)
def fixtures() -> list[dict]:
    """Six regression fixtures named by the brief plus two clips the owner explicitly approved (calibration controls)."""
    out = []
    fresh = json.loads((ROOT / "runs/v3/fresh/selection.json").read_text(encoding="utf-8"))
    cards = {c["candidate_id"]: c for c in json.loads((ROOT / "runs/v3/fresh/cards.json").read_text(encoding="utf-8"))}
    dec = {d["candidate_id"]: d for d in fresh["decisions"]}
    for cid, c in cards.items():
        out.append({"name": f"V3 fresh: {c['headline']}", "kind": "fixture", "candidate_id": cid,
                    "window": dec[cid]["candidate_window"],
                    "v3": {"duration_s": round(c["duration_render_s"], 1), "payoff_s": c["time_to_payoff_s"],
                           "post_payoff_s": round(c["duration_render_s"] - c["time_to_payoff_s"], 1), "headline": c["headline"],
                           "first": c["first_spoken_line"], "last": c["last_line"],
                           "file": c["path"]}})
    rr = json.loads((ROOT / "runs/v3/regress-rules/regress.json").read_text(encoding="utf-8"))
    ex = next(i for i in rr if i["clip"] == "Clip 20")
    c = ex["new_card"]
    out.append({"name": "V3 rerender: exit-money (shortened)", "kind": "fixture", "candidate_id": ex["decision"]["candidate_id"],
                "window": ex["decision"]["candidate_window"],
                "v3": {"duration_s": round(c["duration_render_s"], 1), "payoff_s": c["time_to_payoff_s"],
                       "post_payoff_s": round(c["duration_render_s"] - c["time_to_payoff_s"], 1), "headline": c["headline"],
                       "first": c["first_spoken_line"], "last": c["last_line"], "file": c["path"]}})
    import v3_replan as V
    key = json.loads((ROOT / "runs/bench-creative-v1/REVIEW/answer_key.json").read_text(encoding="utf-8"))
    for nid in ("Clip 06", "Clip 13"):
        k = next(x for x in key["clips"] if x["neutral_id"] == nid)
        old, _ = V.old_decision(k)
        p = old["plan"]
        out.append({"name": f"Approved by owner: {nid} ({k['headline']})", "kind": "control", "candidate_id": k["candidate_id"],
                    "window": old["candidate_window"],
                    "v3": {"duration_s": round(p["duration"], 1), "payoff_s": p["time_to_payoff_s"],
                           "post_payoff_s": round(p["duration"] - p["time_to_payoff_s"], 1), "headline": k["headline"],
                           "first": p["first_line"], "last": p["last_line"], "file": k["review_file"]}})
    return out


# ------------------------------------------------------------------ the decision (three stages so models load once each)
def stage_plan(fx: list[dict], sents, aliases, spec, call, self_names) -> None:
    """Planner pass (gpt-oss) + rule cut. Fills fx[i]['story'] and, when a cut exists, fx[i]['cut']."""
    lo, hi = spec["duration_s"]
    legacy = E.load_rules(ER.RULES_PATH)
    rules3 = B.default_rules()
    for f in fx:
        k0, k1 = ER.window_ks(sents, f["window"][0], f["window"][1], WINDOW_BEFORE_S, WINDOW_AFTER_S)
        f["moment_lines"] = list(ER.window_ks(sents, f["window"][0], f["window"][1], 0.0, 0.0))
        t0 = time.perf_counter()
        res = S.run_planner(call, SPACK, sents, k0, k1, aliases, notes=ER.NOTES, self_names=self_names,
                            max_line_chars=ER.HEADLINE_LINE_CHARS, moment=f["moment_lines"])
        f["lines"] = [k0, k1]
        f["story"] = res
        f["planner_s"] = round(time.perf_counter() - t0, 1)
        if not res["ok"]:
            f["decision"] = {"status": "rejected", "stage": "planner_invalid", "reject_reason": "; ".join(res["problems"][:3])}
            continue
        a = res["answer"]
        if not a["viable"] or not a["story_complete"]:
            f["decision"] = {"status": "rejected", "stage": "planner_not_viable",
                             "reject_reason": "the planner found no complete story here: " + str(a.get("reason", ""))[:240]}
            continue
        cut = S.build_cut(sents, a, rules3, legacy, lo, hi)
        f["cut"] = cut
        plan = cut.get("plan")
        head = None
        if plan:   # step 7: the headline is checked against (and if needed rewritten from) the finished cut
            cut_text = " ".join(sents[k]["text"] for k in range(plan["start_k"], plan["end_k"] + 1))
            head, hp = a["headline"], list(res.get("headline_problems", [])) + E.ground(a["headline"], cut_text, aliases)
            f["headline"] = {"planner": a["headline"], "planner_problems": hp, "final": head if not hp else None}
            if hp:
                hres = S.final_headline(call, ER.PACK, sents, plan, a["payoff_sentence"], aliases, ER.NOTES, self_names, ER.HEADLINE_LINE_CHARS)
                f["headline"]["regenerated"] = hres
                head = hres["answer"]["headline"] if hres["ok"] and not E.ground(hres["answer"]["headline"], cut_text, aliases) else None
                f["headline"]["final"] = head
                if head:
                    a["headline"] = head
                    a["emphasis_words"] = hres["answer"]["emphasis_words"]
        if cut["status"] != "ok":
            f["decision"] = {"status": "rejected", "stage": cut["stage"], "reject_reason": cut["reject_reason"],
                             "short_form": cut.get("short_form", False), "natural_duration_s": cut.get("natural_duration_s")}
            if cut.get("short_form") and not head:
                f["decision"]["short_form"] = False       # no supported headline: not even a usable short-form candidate
                f["decision"]["reject_reason"] += " Also: no headline that the cut supports."
            continue
        if not head:
            f["decision"] = {"status": "rejected", "stage": "headline",
                             "reject_reason": "no headline that the finished cut supports: " + "; ".join(hp[:2])}
            continue
        f["decision"] = {"status": "pending_review"}
        print(f"  {f['name']}: planned {plan['duration']:.1f}s payoff@{plan['time_to_payoff_s']}s ({f['planner_s']}s)", flush=True)


def stage_review(fx: list[dict], sents, call2) -> None:
    for f in fx:
        short = f["decision"].get("short_form") and (f.get("cut") or {}).get("plan")
        if f["decision"]["status"] != "pending_review" and not short:
            continue
        plan, a = f["cut"]["plan"], f["story"]["answer"]
        t0 = time.perf_counter()
        rv = S.run_reviewer(call2, SPACK, sents, plan, a["headline"])
        f["review"] = rv
        f["review_s"] = round(time.perf_counter() - t0, 1)
        vetoes = S.review_vetoes(rv, sents, plan)
        if short:      # a story the campaign range cannot hold: the review tells us whether it is at least a sound short-form story
            f["decision"]["short_form_review"] = {"vetoes": vetoes, "sound": not vetoes,
                                                  "ending_ok": not any(v.startswith(("ending leaves", "unrelated")) for v in vetoes)}
            continue
        if vetoes:
            f["decision"] = {"status": "rejected", "stage": "independent_review", "reject_reason": "; ".join(vetoes)}
        else:
            f["decision"] = {"status": "ok"}


def finalize(fx: list[dict], sents) -> None:
    """The editorial contract for every fixture, accepted or rejected, and the decision record used downstream."""
    for f in fx:
        d = f["decision"]
        if not f["story"]["ok"]:
            f["contract"] = {"decision": "rejected", "reject_reason": d["reject_reason"], "central_story": None}
            continue
        a = f["story"]["answer"]
        cut = f.get("cut") or {}
        vetoes = S.review_vetoes(f.get("review"), sents, cut.get("plan"))
        f["contract"] = S.make_contract(a, cut, f.get("review"), sents, vetoes if d["status"] != "ok" else [],
                                        "accepted" if d["status"] == "ok" else "rejected", d.get("reject_reason", ""))
        # a story under the campaign minimum whose ENDING the independent review accepts may be rendered as a labelled diagnostic
        sound_short = d.get("short_form") and (d.get("short_form_review") or {}).get("ending_ok") and cut.get("plan")
        if d["status"] == "ok" or sound_short:
            plan = cut["plan"]
            reveal = E.headline_reveal(sents, plan, a["headline"])
            f["render_decision"] = {"candidate_id": f["candidate_id"], "plan": plan, "headline": a["headline"], "headline_problems": [],
                                    "headline_reveal_s": reveal, "headline_late": False, "emphasis": a["emphasis_words"],
                                    "reason": a["reason"], "issues": a["weaknesses"], "editorial_score": 0, "rank_score": 0.0,
                                    "votes": 0, "reason_rejected": []}


def run_plan(args) -> None:
    spec, aliases, words, sents, legacy, rules3 = V3.setup()
    out = Path(args.out).resolve()
    fx = fixtures()
    self_names = tuple(spec.get("self_entities", []))
    t0 = time.perf_counter()
    with ResourceMonitor(2.0, default_sampler) as mon:
        stage_plan(fx, sents, aliases, spec, EP.make_ollama_editor(PLANNER_MODEL, think="medium"), self_names)
        unload(PLANNER_MODEL)
        stage_review(fx, sents, EP.make_ollama_editor(REVIEWER_MODEL, num_ctx=8192, think=False))
        unload(REVIEWER_MODEL)
    finalize(fx, sents)
    ER.jdump(out / "plan.json", {"engine": ENGINE_VERSION, "planner": PLANNER_MODEL, "reviewer": REVIEWER_MODEL, "skill": "clip-story 0.1.0",
                                 "campaign_duration_s": spec["duration_s"], "inference_s": round(time.perf_counter() - t0, 1),
                                 "resources": mon.summary(), "fixtures": fx})
    for f in fx:
        d, v3 = f["decision"], f["v3"]
        new = f"{f['cut']['plan']['duration']:.1f}s" if d["status"] == "ok" else d["stage"]
        print(f"{f['kind']:8} {f['name'][:55]:55} V3 {v3['duration_s']}s -> V3.1 {new}  {d.get('reject_reason', '')[:110]}")


def run_replay(args) -> None:
    """Re-apply the deterministic rule stages (cut, gates) to the stored planner/reviewer answers of an earlier ``plan`` run.
    No model is called; used when a rule changes (here: the late-payoff gate) so the same model outputs are re-judged."""
    spec, aliases, words, sents, legacy, rules3 = V3.setup()
    lo, hi = spec["duration_s"]
    src = json.loads((Path(args.plan) / "plan.json").read_text(encoding="utf-8"))
    fx = src["fixtures"]
    for f in fx:
        if not (f["story"]["ok"] and f["story"]["answer"].get("viable") and f["story"]["answer"].get("story_complete")):
            continue
        cut = S.build_cut(sents, f["story"]["answer"], rules3, legacy, lo, hi)
        old = f["cut"]
        f["cut"] = cut
        sr = f["decision"].get("short_form_review")
        if sr and "ending_ok" not in sr:    # runs made before this field existed
            sr["ending_ok"] = not any(v.startswith(("ending leaves", "unrelated")) for v in sr["vetoes"])
        if cut["status"] != "ok" and cut["stage"] in ("late_payoff", "opening", "no_natural_ending") and \
                f["decision"].get("stage") not in ("planner_invalid", "planner_not_viable", cut["stage"]):
            f["decision"] = {"status": "rejected", "stage": cut["stage"], "reject_reason": cut["reject_reason"]}
            f["replayed_rule"] = "late-payoff gate applied to the stored planner output"
    ER.jdump(Path(args.out) / "plan.json", {**src, "replay_of": str(args.plan), "fixtures": fx})
    finalize(fx, sents)
    ER.jdump(Path(args.out) / "plan.json", {**src, "replay_of": str(args.plan), "fixtures": fx})
    for f in fx:
        print(f"{f['kind']:8} {f['name'][:55]:55} -> {f['decision']['status']}/{f['decision'].get('stage', '')} {f['decision'].get('reject_reason', '')[:100]}")


def run_render(args) -> None:
    """Render accepted fixtures, or sound short-form stories as DIAGNOSTICS (under the campaign minimum: labelled, never for the campaign)."""
    spec, aliases, words, sents, legacy, rules3 = V3.setup()
    out = Path(args.out).resolve()
    plan = json.loads((Path(args.plan) / "plan.json").read_text(encoding="utf-8"))
    cards = []
    for n, i in enumerate([int(x) for x in args.pick.split(",")], 1):
        f = plan["fixtures"][i]
        d = f["decision"]
        diag = d["status"] != "ok"
        assert "render_decision" in f and (not diag or d.get("short_form")), f"fixture {i} is neither accepted nor a sound short-form story"
        sp = {**spec, "duration_s": [10, spec["duration_s"][1]]} if diag else spec
        c = V3.render_and_finish(out / f"r{n}", [f["render_decision"]], words, aliases, sp, sents)
        c[-1]["fixture"] = f["name"]
        c[-1]["diagnostic_short_form"] = diag
        cards += c
    ER.jdump(out / "cards.json", cards)


def run_preset_ab(args) -> None:
    """The exact V3 cut of one fresh-run clip re-rendered with the v3.1 preset (headline/face clearance); nothing else changes."""
    spec, aliases, words, sents, legacy, rules3 = V3.setup()
    out = Path(args.out).resolve()
    sel = json.loads((ROOT / "runs/v3/fresh/selection.json").read_text(encoding="utf-8"))
    d = next(x for x in sel["decisions"] if x["candidate_id"] == int(args.candidate))
    cards = V3.render_and_finish(out, [d], words, aliases, spec, sents)
    ER.jdump(out / "cards.json", cards)


def freeze_hashes() -> dict:
    def h(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    files = {"engine_v31.py": ROOT / "scripts/engine_v31.py", "engine_v3.py": ROOT / "scripts/engine_v3.py",
             "story_plan.py": ROOT / "clipcore/story_plan.py", "boundaries.py": ROOT / "clipcore/boundaries.py",
             "clip-story/prompt.md": SPACK / "prompt.md", "clip-story/reviewer.md": SPACK / "reviewer.md",
             "campaign-higgsfield-v3.yaml": ROOT / "config/clipsmith/campaign-higgsfield-v3.yaml",
             "preferences.json": ROOT / "config/feedback/preferences.json", "higgsfield-20vc.json": ROOT / "config/campaigns/higgsfield-20vc.json"}
    return {k: h(p) for k, p in files.items()}


def run_freeze(args) -> None:
    rec = {"engine": ENGINE_VERSION, "frozen_at": time.strftime("%Y-%m-%d %H:%M:%S"), "planner": PLANNER_MODEL, "reviewer": REVIEWER_MODEL,
           "window_s": [WINDOW_BEFORE_S, WINDOW_AFTER_S], "rules_version": B.default_rules()["version"], "sha256": freeze_hashes(),
           "note": "Hash of every file that decides editorial outcomes. Freeze BEFORE processing an independent episode; no edits afterwards."}
    Path(args.out).write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print(json.dumps(rec["sha256"], indent=1))


def run_episode(args) -> None:
    prepared = Path(args.prepared).resolve()
    if prepared == ER.BASE_PREPARED.resolve() or "hf20vc" in prepared.as_posix():
        sys.exit("refused: this is the Higgsfield x 20VC episode already used for development. An independent episode needs a "
                 "different, explicitly authorised source (see docs/25 section 'Independent validation').")
    sys.exit("independent-episode runner is intentionally not enabled until a different authorised episode exists and the "
             "configuration has been frozen with `freeze`.")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan"); p.add_argument("--out", required=True)
    r = sub.add_parser("render"); r.add_argument("--plan", required=True); r.add_argument("--pick", required=True); r.add_argument("--out", required=True)
    rp = sub.add_parser("replay"); rp.add_argument("--plan", required=True); rp.add_argument("--out", required=True)
    ab = sub.add_parser("preset-ab"); ab.add_argument("--candidate", required=True); ab.add_argument("--out", required=True)
    fz = sub.add_parser("freeze"); fz.add_argument("--out", required=True)
    e = sub.add_parser("episode"); e.add_argument("--prepared", required=True); e.add_argument("--out", required=True)
    a = ap.parse_args()
    {"plan": run_plan, "render": run_render, "preset-ab": run_preset_ab, "replay": run_replay, "freeze": run_freeze, "episode": run_episode}[a.cmd](a)


if __name__ == "__main__":
    main()
