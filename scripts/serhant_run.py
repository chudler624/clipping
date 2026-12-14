"""Serhant x Inside Deal independent test: the FROZEN V3.2 configuration run over a new episode (no frozen file is edited).

    python scripts/serhant_run.py prepare   # transcribe + candidate pool (Clipsmith, whisper large-v3-turbo)
    python scripts/serhant_run.py select    # skilled local arm (gpt-oss:20b, 5-order voting), brief WITHOUT any duration
    python scripts/serhant_run.py plan      # V3 planner + V3.1 story-first planner + independent review + plan comparison
    python scripts/serhant_run.py render    # frozen v3 preset, Serhant watermarks, finish + visual check

The campaign-curated moments (if the full brief lists any) are never read. Nothing here uploads, spends or publishes.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import engine_run as ER  # noqa: E402
import engine_v3 as V3  # noqa: E402
import engine_v31 as V31  # noqa: E402
from clipcore import boundaries as B  # noqa: E402
from clipcore import e1_batch as BB  # noqa: E402
from clipcore import e1_run as E1  # noqa: E402
from clipcore import editorial as E  # noqa: E402
from clipcore import editorial_pass as EP  # noqa: E402
from clipcore import feedback as F  # noqa: E402
from clipcore import plan_compare as PC  # noqa: E402
from clipcore import selection as S  # noqa: E402
from clipcore import story_plan as SP  # noqa: E402
from clipcore import campaign as C  # noqa: E402
from clipcore.llm import unload  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402
from clipcore.run_selection import run_ollama_arm  # noqa: E402

EP_ID = "serhant"
CAMPAIGN_KEY = "serhant-insidedeal"
SOURCE = ROOT / "campaigns" / "serhant-insidedeal" / "source" / "idp-serhant-release-4k.mp4"
SPEC_PATH = ROOT / "config" / "campaigns" / "serhant-insidedeal.json"
POOL_YAML = ROOT / "config" / "clipsmith" / "serhant-selection.yaml"
OUT = ROOT / "runs" / "v33" / "serhant"
PREPARED = OUT / EP_ID / "prepared"
SHORT_FLOOR_S = 8.0           # lower engine floor used only in the retry pass (see run_retry)
PLAN_BOUNDS = (15.0, 90.0)     # engine planning bounds for cutting (NOT a campaign limit; the brief states none)
NOTES = ("Campaign: The Inside Deal podcast, Ryan Serhant in conversation with host Sam Schneider (real estate, sales, "
         "business). Clips must keep the speaker's words.")
BRIEF = """CAMPAIGN (general requirements only): short vertical clips of the strongest moments from the Inside Deal podcast conversation between Ryan Serhant and host Sam Schneider.
No length is stated for this campaign: let each moment be as long as its story needs and no longer.
Each clip must tell ONE complete idea or story with enough setup for a cold viewer and end on its payoff.
Open with the speaker's best line or the host's short question; no introductions.
Never change what the speaker says and never make it look as if he endorses a product. Keep his corrections, qualifications and contrasts.
Keep the host's genuine reactions only when they help the story. No NSFW, violent or off-topic material.
Prefer variety: personal stories, sales and business lessons, bold opinions with the reasoning, and moments of humour. Do not favour clips only because they contain a number."""


def jdump(p, d):
    ER.jdump(Path(p), d)


def cfg() -> E1.E1Config:
    return E1.E1Config(root=OUT, sources={EP_ID: str(SOURCE)}, arms=["D"], k=5, mock_premium=True, benchmark_yaml=POOL_YAML)


def run_prepare(a) -> None:
    c = cfg()
    run = E1.make_runner(c)
    times = {}
    for kind in ["prepare", "candidates"]:
        t = time.perf_counter()
        with ResourceMonitor(2.0, default_sampler) as mon:
            run(BB.Job(kind, EP_ID, "", gpu=True))
        times[kind] = round(time.perf_counter() - t, 1)
        jdump(OUT / EP_ID / f"resources_{kind}.json", mon.summary())
        print(kind, times[kind], "s", flush=True)
    jdump(OUT / EP_ID / "timings_prepare.json", times)


def run_select(a) -> None:
    c = cfg()
    t = time.perf_counter()
    out = OUT / EP_ID / "arm_D"
    sel = run_ollama_arm("D", "skilled", c.local_model, c.prepared(EP_ID), k=5, out_dir=out, pack=c.pack, episode=EP_ID,
                         num_ctx=c.num_ctx, orders=c.orders, brief=BRIEF, sampler=default_sampler)
    E1.require_ok(sel, "D")
    pool, _ = S.load_pool(c.prepared(EP_ID) / "candidates.json")
    S.write_moments(sel, pool, out / "moments_D.json")
    (OUT / EP_ID / "brief_given_to_model.txt").write_text(BRIEF, encoding="utf-8")
    jdump(OUT / EP_ID / "timings_select.json", {"select_D": round(time.perf_counter() - t, 1)})
    print("picks", [(p["id"], p["rank"]) for p in sel.picks], flush=True)


# ------------------------------------------------------------------ the frozen engine, pointed at this episode
ASR_VARIANTS = {"Serhant": ["Serhan", "Sirhan", "Surhand", "Sarhant"]}      # seen in this transcript (Serhant: 8 correct, 7 variants)
RUNTIME_SPEC = OUT / "serhant-run-spec.json"
PLATFORMS = ("Instagram", "YouTube", "TikTok")      # Instagram is the review/primary variant; all three are rendered and gated


def runtime_spec() -> dict:
    """The campaign spec in the structure the frozen watermark/gate code reads. The original spec file is NOT edited (it is in the
    freeze hash set); this derived copy adds only what the code needs: a glossary of ASR spellings, the watermark layout numbers the
    Higgsfield spec used (same safe zones), the export format, and the engine planning bounds as the duration window."""
    spec = C.load_spec(SPEC_PATH)
    files = {k: v["converted_png"] for k, v in spec["watermark"]["files"].items()}
    spec = {**spec, "duration_s": list(PLAN_BOUNDS), "export": {"width": 1080, "height": 1920, "fps": 30},
            "glossary": {"_note": "ASR spellings seen in this episode's transcript", **ASR_VARIANTS},
            "self_entities": [],
            "tags": {"instagram": spec["caption_required"], "youtube": spec["caption_required"], "tiktok": spec["caption_required"]},
            "disclosure": {"overlay_text": "#ad · paid promotion", "caption_prefix": "#ad",
                           "platform_toggle": "Turn on the platform's paid-promotion label when posting",
                           "note": "project default; the captured brief does not address disclosure"},
            "watermark": {"default": files["Instagram"], "by_platform": {k.lower(): v for k, v in files.items()},
                          "width_frac": 0.62, "y_center_frac": 0.69, "min_present_ratio": 0.8,
                          "required": spec["watermark"]["required"], "position": spec["watermark"]["position"]}}
    jdump(RUNTIME_SPEC, spec)
    return spec


def setup():
    """Same as engine_v3.setup() but for the Serhant spec/episode: the owner preference file is the frozen one, filtered to this
    campaign/source (none of the Higgsfield-specific preferences apply)."""
    spec = runtime_spec()
    aliases = E.glossary(spec)
    words, sents = ER.load_episode(PREPARED, aliases)
    legacy = E.load_rules(ER.RULES_PATH)
    prefs = F.applicable(F.load_preferences(V3.PREFS), CAMPAIGN_KEY, EP_ID)
    rules3, applied = F.apply(B.default_rules(), prefs)
    rules3["preferences_applied"] = applied
    return spec, aliases, words, sents, legacy, rules3


def bind() -> None:
    """Point the frozen modules' module-level paths at this episode (in memory only; no file is edited)."""
    from clipcore import watermark_presence as WP
    C.watermark_presence = WP.watermark_presence      # the frozen check looks for the Higgsfield lime banner; Serhant's watermarks are not lime
    ER.NOTES = NOTES
    V3.PREPARED = PREPARED
    ER.BASE_PREPARED = PREPARED


def bounded_spec(spec: dict) -> dict:
    """The spec with the engine planning bounds in place of the (absent) campaign duration; recorded in every artifact."""
    return {**spec, "duration_s": list(PLAN_BOUNDS)}


# ------------------------------------------------------------------ plan: the frozen planners, reviewer and plan comparison
import engine_v32 as V32  # noqa: E402  (imported only for its _anchor helper)
import re  # noqa: E402

SPACK = ROOT / "skills" / "clip-story"
NUM_RX = re.compile(r"[\d$%]")
STOP = set("the a an and or but of to in on at for with is are was were be been it that this i you we they he she as so if not no do "
           "have has had just very really like about from by my your our their his her what when how why which who there then than".split())


def words_of(text: str) -> set:
    return {w for w in re.findall(r"[a-z']+", text.lower()) if w not in STOP and len(w) > 2}


def similar(a: str, b: str) -> float:
    x, y = words_of(a), words_of(b)
    return len(x & y) / max(1, len(x | y))


def plan_text(sents, plan) -> str:
    return " ".join(sents[k]["text"] for k in range(plan["start_k"], plan["end_k"] + 1))


def stage_a(batch, ctx, recs, story_attempts: int = 1) -> None:
    """gpt-oss:20b: the V3 planner (editorial pass + boundary judge) and the V3.1 story-first planner, per candidate."""
    sents, aliases, legacy, rules3, pspec, votes, self_names = (ctx[k] for k in ("sents", "aliases", "legacy", "rules3", "pspec", "votes", "self_names"))
    call_v3 = EP.make_ollama_editor(ER.MODEL)
    call_story = EP.make_ollama_editor(V31.PLANNER_MODEL, think="medium")
    for c in batch:
        t0 = time.perf_counter()
        rec = {"candidate_id": c["id"], "window": [c["start"], c["end"]], "votes": votes.get(c["id"], 0), "pool_score": c.get("score"),
               "pool_text_preview": (c.get("text") or "")[:240]}
        try:
            rec["v3"] = V3.decide_v3([c], sents, rules3, legacy, aliases, call_v3, pspec, votes, self_names)[0]
        except Exception as e:      # recorded, never silent
            rec["v3"] = {"status": "rejected", "stage": "error", "reject_reason": f"{type(e).__name__}: {e}"[:300]}
        attempts = []
        for n_try in range(1, story_attempts + 1):
            fx = {"name": f"cand {c['id']}", "kind": "candidate", "candidate_id": c["id"], "window": [c["start"], c["end"]], "v3": {}}
            try:
                V31.stage_plan([fx], sents, aliases, pspec, call_story, self_names)
            except Exception as e:
                fx["decision"] = {"status": "rejected", "stage": "error", "reject_reason": f"{type(e).__name__}: {e}"[:300]}
                fx.setdefault("story", {"ok": False, "problems": [str(e)[:200]]})
            attempts.append({"attempt": n_try, "decision": fx["decision"]})
            if fx["decision"].get("stage") != "error":
                break
        if len(attempts) > 1:
            rec["story_attempts"] = attempts
        rec["story"] = fx
        rec["stage_a_s"] = round(time.perf_counter() - t0, 1)
        recs.append(rec)


def _score_plan(call2, sents, rules3, alt, headline) -> dict:
    p = alt["plan"]
    rub = PC.run_rubric(call2, SPACK, sents, alt["start_k"], alt["end_k"], headline, alt["duration_s"])
    hard = S_opening(sents, alt["start_k"], rules3)
    if "mid_thought_end" in (p.get("penalties") or {}):
        hard.append("mid_thought_end")
    return {"name": alt["name"], "source": alt["source"], "duration_s": round(alt["duration_s"], 2), "start": p["start"], "end": p["end"],
            "start_k": alt["start_k"], "end_k": alt["end_k"], "first_line": p["first_line"], "last_line": p["last_line"],
            "scores": rub["answer"] if rub["ok"] else {k: 0 for k in PC.WEIGHTS}, "rubric_ok": rub["ok"],
            "summary": (rub["answer"] or {}).get("summary", ""), "weakest": (rub["answer"] or {}).get("weakest", ""), "hard_problems": hard}


def S_opening(sents, start_k, rules3):
    return SP._opening_problems(sents, start_k, rules3)


def stage_b(recs, ctx) -> None:
    """qwen3.5:9b: independent review of every plan, rubric scoring of competing cuts, final plan + grounded headline."""
    sents, aliases, legacy, rules3 = (ctx[k] for k in ("sents", "aliases", "legacy", "rules3"))
    call2 = EP.make_ollama_editor(V31.REVIEWER_MODEL, num_ctx=8192, think=False)
    fl = B.flat(sents)
    todo = [r for r in recs if "final" not in r]
    fxs = [r["story"] for r in todo]
    V31.stage_review(fxs, sents, call2)
    V31.finalize(fxs, sents)
    for r in todo:
        t0 = time.perf_counter()
        fx, v3 = r["story"], r["v3"]
        story_ok = fx["decision"]["status"] == "ok" and "render_decision" in fx
        v3_ok = v3.get("status") == "ok"
        if v3_ok:
            rv = S_review(call2, sents, v3["plan"], v3["headline"])
            r["v3_review"] = {"ok": rv["ok"], "answer": rv["answer"], "vetoes": S_vetoes(rv, sents, v3["plan"])}
            if r["v3_review"]["vetoes"]:
                v3_ok = False
        anchors, headlines = [], {}
        if v3_ok:
            anchors.append(V32._anchor("existing", v3["plan"], fl))
            headlines["existing"] = {"headline": v3["headline"], "emphasis": v3["emphasis"], "reason": v3.get("reason", ""), "issues": v3.get("issues", []),
                                     "editorial_score": v3.get("editorial_score", 0)}
        if story_ok:
            rd = fx["render_decision"]
            anchors.append(V32._anchor("ending_first", rd["plan"], fl))
            headlines["ending_first"] = {"headline": rd["headline"], "emphasis": rd["emphasis"], "reason": rd.get("reason", ""), "issues": rd.get("issues", []),
                                         "editorial_score": rd.get("editorial_score", 0)}
        reviewed_ok = {n for n in headlines}
        if not anchors:
            r["final"] = {"status": "rejected", "stage": "no_valid_plan",
                          "reject_reason": "V3 planner: " + (v3.get("reject_reason") or ("independent review: " + "; ".join(r.get("v3_review", {}).get("vetoes", []))) or "none")[:200]
                          + " | story-first planner: " + str(fx["decision"].get("reject_reason", ""))[:200]}
            continue
        payoff_k = min(([v3["plan"]["payoff_k"]] if v3_ok else []) + ([fx["render_decision"]["plan"]["payoff_k"]] if story_ok else []))
        head_cmp = (headlines.get("ending_first") or headlines["existing"])["headline"]
        alts = PC.alternatives(sents, anchors, payoff_k, legacy, rules3, SP._cut, B.end_options, B.flat)
        plans = [_score_plan(call2, sents, rules3, a, head_cmp) for a in alts]
        for a, p in zip(alts, plans):
            p["_alt"] = a
        ok = [p for p in plans if p["rubric_ok"]]
        r["compare"] = {"headline_used_for_scoring": head_cmp, "plans": [{k: v for k, v in p.items() if k != "_alt"} for p in plans]}
        final, tried = None, []
        while ok:
            sel = PC.select(ok, (None, None), protected=None)
            if not sel["selected"]:
                r["compare"]["selection"] = sel
                break
            r["compare"]["selection"] = sel
            win = next(p for p in ok if p["name"] == sel["selected"])
            plan = win["_alt"]["plan"]
            names = set(win["name"].split("+"))
            reviewed = bool(names & reviewed_ok)
            vet = []
            if not reviewed:
                head0 = (headlines.get("ending_first") or headlines["existing"])["headline"]
                rv = S_review(call2, sents, {**plan, "duration": plan["duration"]}, head0)
                vet = S_vetoes(rv, sents, plan)
                tried.append({"name": win["name"], "independent_review_vetoes": vet, "review": rv["answer"]})
            if vet:
                ok = [p for p in ok if p["name"] != win["name"]]
                continue
            text = plan_text(sents, plan)
            chosen_head = None
            for key in ("ending_first", "existing"):
                h = headlines.get(key)
                if h and not E.ground(h["headline"], text, aliases):
                    chosen_head = h
                    break
            if not chosen_head:
                ok = [p for p in ok if p["name"] != win["name"]]
                tried.append({"name": win["name"], "rejected": "no headline from either planner is stated in this exact cut"})
                continue
            plan = dict(plan)
            plan.setdefault("start_reason", f"plan comparison: {win['name']} (rubric {PC.rubric_score(win['scores']):.2f})")
            plan.setdefault("end_reason", f"plan comparison: {win['name']}")
            reveal = E.headline_reveal(sents, plan, chosen_head["headline"])
            late = reveal is not None and reveal > rules3.get("headline_reveal_max_share", 0.5) * plan["duration"]
            score = PC.rubric_score(win["scores"])
            final = {"status": "ok", "selected_plan": win["name"], "rubric": round(score, 4), "rank_score": round(score + 0.04 * r["votes"], 4),
                     "render_decision": {"candidate_id": r["candidate_id"], "plan": plan, "headline": chosen_head["headline"], "headline_problems": [],
                                         "headline_reveal_s": reveal, "headline_late": bool(late), "emphasis": chosen_head["emphasis"],
                                         "reason": chosen_head["reason"], "issues": chosen_head["issues"],
                                         "editorial_score": chosen_head["editorial_score"], "rank_score": round(score, 4), "votes": r["votes"],
                                         "reason_rejected": []}}
            break
        r["final"] = final or {"status": "rejected", "stage": "plan_comparison", "reject_reason": "every competing cut had a hard problem, a review veto or no supported headline",
                               "tried": tried}
        if tried:
            r["final"]["tried"] = tried
        r["stage_b_s"] = round(time.perf_counter() - t0, 1)
        print(f"  cand {r['candidate_id']}: {r['final']['status']} "
              + (f"{r['final']['selected_plan']} {r['final']['render_decision']['plan']['duration']:.0f}s rubric {r['final']['rubric']}" if final else r["final"]["reject_reason"][:120]), flush=True)


def S_review(call2, sents, plan, headline):
    return SP.run_reviewer(call2, SPACK, sents, plan, headline)


def S_vetoes(rv, sents, plan):
    return SP.review_vetoes(rv, sents, plan)


def choose_distinct(recs, sents, n=5, min_gap_s=30.0, max_numeric=2) -> tuple[list, list]:
    """Greedy by rank. A clip is skipped when it is too close in the source to a chosen one, tells the same story (word overlap), or would
    make more than ``max_numeric`` of the set number-led. Every skip is recorded with its reason."""
    ok = sorted([r for r in recs if r["final"]["status"] == "ok"], key=lambda r: -r["final"]["rank_score"])
    chosen, skipped = [], []
    for r in ok:
        d = r["final"]["render_decision"]
        why = None
        for q in chosen:
            qd = q["final"]["render_decision"]
            if d["plan"]["start"] < qd["plan"]["end"] + min_gap_s and qd["plan"]["start"] < d["plan"]["end"] + min_gap_s:
                why = f"too close in the source to candidate {q['candidate_id']} (<{min_gap_s:.0f}s apart or overlapping)"
                break
            sim = similar(plan_text(sents, d["plan"]), plan_text(sents, qd["plan"]))
            if sim >= 0.30 or similar(d["headline"], qd["headline"]) >= 0.5:
                why = f"same story as candidate {q['candidate_id']} (word overlap {sim:.2f})"
                break
        if not why and NUM_RX.search(d["headline"]) and sum(1 for q in chosen if NUM_RX.search(q["final"]["render_decision"]["headline"])) >= max_numeric:
            why = f"diversity: {max_numeric} number-led clips already chosen"
        if why:
            skipped.append({"candidate_id": r["candidate_id"], "reason": why})
        else:
            chosen.append(r)
        if len(chosen) >= n:
            break
    return chosen, skipped


def run_plan(a) -> None:
    bind()
    spec, aliases, words, sents, legacy, rules3 = setup()
    pspec = bounded_spec(spec)
    votes = {int(k): int(v) for k, v in ER.jload(OUT / EP_ID / "arm_D" / "selection_D.json")["settings"]["votes"].items()}
    pool = ER.jload(PREPARED / "candidates.json")["candidates"]
    ranked = sorted(pool, key=lambda c: (-votes.get(c["id"], 0), -c.get("score", 0)))
    ctx = {"sents": sents, "aliases": aliases, "legacy": legacy, "rules3": rules3, "pspec": pspec, "votes": votes,
           "self_names": tuple(spec.get("self_entities", []))}
    recs, t0, cursor = [], time.perf_counter(), 0
    with ResourceMonitor(2.0, default_sampler) as mon:
        while cursor < min(len(ranked), a.max_eval):
            batch = ranked[cursor:cursor + a.batch]
            cursor += len(batch)
            print(f"batch: candidates {[c['id'] for c in batch]}", flush=True)
            stage_a(batch, ctx, recs)
            unload(ER.MODEL)
            stage_b(recs, ctx)
            unload(V31.REVIEWER_MODEL)
            chosen, skipped = choose_distinct(recs, sents, n=a.n)
            ER.jdump(OUT / "plan.json", {"engine": "3.2.0 (frozen) via scripts/serhant_run.py", "planning_bounds_s": list(PLAN_BOUNDS),
                                          "bounds_note": "engine planning bounds only; the campaign duration is NOT STATED", "evaluated": len(recs),
                                          "pool_size": len(pool), "records": recs, "chosen": [r["candidate_id"] for r in chosen], "skipped": skipped,
                                          "not_evaluated": [{"candidate_id": c["id"], "reason": "stopped: enough distinct usable clips were found before reaching it"}
                                                            for c in ranked[cursor:]],
                                          "inference_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()})
            usable = sum(1 for r in recs if r["final"]["status"] == "ok")
            print(f"  evaluated {len(recs)}, usable {usable}, distinct chosen {len(chosen)}", flush=True)
            if len(chosen) >= a.n and usable >= a.n + 1:
                break
    print("chosen candidates:", [r["candidate_id"] for r in chosen], "skipped:", skipped, flush=True)


# ------------------------------------------------------------------ render
import shutil  # noqa: E402
import subprocess  # noqa: E402

CPY = str(ER.CLIPSMITH_PY)


def _venv(script: str, *args) -> str:
    r = subprocess.run([CPY, str(ROOT / "scripts" / script), *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(f"{script} failed: {(r.stderr or r.stdout)[-800:]}")
    return r.stdout


def render_pass(out: Path, decisions, words, aliases, spec, sents) -> list[dict]:
    yml = V3.effective_yaml(spec, out)
    ER.render(out, PREPARED, decisions, words, aliases, yaml_path=yml)
    cards = ER.finish(out, decisions, sents, aliases, spec)
    for c in cards:
        p = Path(c["path"])
        c["opening_cuts_8s"], c["total_cuts"] = V3.opening_cuts(p), V3.total_cuts(p)
    ER.jdump(out / "cards.json", cards)
    return cards


def platform_variants(out: Path, cards: list[dict], spec: dict) -> None:
    """The same render with each platform's own watermark (one extra encode each), gated the same way."""
    from clipcore import deliverable as D
    for c in cards:
        c["platform_files"] = {}
        src = out / "ep" / next(x["file"] for x in ER.jload(out / "ep" / "clips.json")["clips"] if abs(float(x["start"]) - c["source_start"]) < 1.0)
        for plat in PLATFORMS:
            wm = C.watermark_path(spec, plat.lower(), ROOT)
            d = out / "final_platform" / plat
            d.mkdir(parents=True, exist_ok=True)
            dst = d / c["file"]
            if plat == "Instagram":
                shutil.copyfile(c["path"], dst)
                box = tuple(c["watermark_box"])
            else:
                box = C.apply_watermark(src, dst, wm, spec)
            gate = D.check(dst, expected_s=float(c["duration_render_s"]), spec=D.export_spec(spec))
            pres = C.watermark_presence(dst, wm, box)
            c["platform_files"][plat] = {"path": str(dst), "watermark": wm.name, "watermark_box": list(box), "gate_ok": gate["ok"],
                                         "gate_problems": [f"{p['check']}: {p['problem']}" for p in gate["problems"]], "gate_warnings": [w["check"] for w in gate.get("warnings", [])],
                                         "watermark_present": f"{pres['present_frames']}/{pres['frames']}", "watermark_ok": pres.get("ok", None)}
    ER.jdump(out / "cards.json", cards)


def run_render(a) -> None:
    bind()
    spec, aliases, words, sents, legacy, rules3 = setup()
    t0 = time.perf_counter()
    plan = ER.jload(OUT / ("plan_merged.json" if (OUT / "plan_merged.json").exists() else "plan.json"))
    byid = {r["candidate_id"]: r for r in plan["records"]}
    decisions = [byid[i]["final"]["render_decision"] for i in plan["chosen"]]
    if a.only:
        keep = {int(x) for x in a.only.split(",")}
        decisions = [d for d in decisions if d["candidate_id"] in keep]
    out1 = OUT / "render_pass1"
    with ResourceMonitor(2.0, default_sampler) as mon:
        cards = render_pass(out1, decisions, words, aliases, spec, sents)
        _venv("visual_check.py", "--cards", out1 / "cards.json", "--spec", RUNTIME_SPEC, "--out", out1 / "visual.json")
        _venv("headline_fix.py", "--cards", out1 / "cards.json", "--spec", RUNTIME_SPEC, "--yaml", out1 / "clipper.effective.yaml", "--out", out1 / "headline_layout.json")
        hl = ER.jload(out1 / "headline_layout.json")
        by_file = {c["file"]: c for c in cards}
        changed = []
        for d in decisions:
            card = next(c for c in cards if c["candidate_id"] == d["candidate_id"])
            r = hl.get(card["file"], {})
            if r.get("status") == "ok" and r.get("layout"):
                d["headline_layout"] = r["layout"]
                changed.append(card["file"])
        final_out = out1
        if changed:
            final_out = OUT / "render_final"
            cards = render_pass(final_out, decisions, words, aliases, spec, sents)
        platform_variants(final_out, cards, spec)
        _venv("visual_check.py", "--cards", final_out / "cards.json", "--spec", RUNTIME_SPEC, "--out", final_out / "visual.json")
        _venv("headline_fix.py", "--cards", final_out / "cards.json", "--spec", RUNTIME_SPEC, "--yaml", final_out / "clipper.effective.yaml", "--out", final_out / "headline_layout_check.json")
        _venv("export_check.py", "--cards", final_out / "cards.json", "--out", final_out / "export_check.json")
        _venv("serhant_verify.py", "--cards", final_out / "cards.json", "--export-check", final_out / "export_check.json", "--visual", final_out / "visual.json",
              "--source-audio", PREPARED / "audio.wav", "--out", final_out / "verify.json")
    ER.jdump(OUT / "render_summary.json", {"final_dir": str(final_out), "layout_applied_to": changed, "wall_s": round(time.perf_counter() - t0, 1),
                                           "resources": mon.summary(), "clips": [c["file"] for c in cards]})
    print("final render:", final_out, flush=True)


EXT = OUT / "ext"
EXT_ID_OFFSET = 1000      # candidate ids of the extended pool are shifted so they never collide with the first pool's ids


def run_extend(a) -> None:
    """LABELLED EXTENSION. The first 30 candidates produced a single usable clip, so the same pool generator is asked for 60 and ONLY the
    candidates whose windows do not overlap the first 30 are evaluated, with the same arm, planners, reviewer and comparison. The first
    pass's files are untouched; the merged result is plan_merged.json."""
    import shutil as _sh
    bind()
    spec, aliases, words, sents, legacy, rules3 = setup()
    ext_prep = EXT / EP_ID / "prepared"
    if not ext_prep.exists():
        _sh.copytree(PREPARED, ext_prep)
        (EXT / EP_ID).mkdir(parents=True, exist_ok=True)
        _sh.copyfile(OUT / EP_ID / "clipper.yaml", EXT / EP_ID / "clipper.yaml")
    c60 = E1.E1Config(root=EXT, sources={EP_ID: str(SOURCE)}, arms=["D"], k=5, mock_premium=True, benchmark_yaml=POOL_YAML)
    c60.pool_k = 60
    E1._clipper(c60, ["candidates", ext_prep, "--k", 60], EXT / EP_ID)
    full = ER.jload(ext_prep / "candidates.json")
    first = ER.jload(PREPARED / "candidates.json")["candidates"]
    new = [c for c in full["candidates"] if not any(c["start"] < f["end"] and f["start"] < c["end"] for f in first)]
    print(f"pool of 60: {len(full['candidates'])} candidates; {len(new)} do not overlap the first 30", flush=True)
    ER.jdump(ext_prep / "candidates_full60.json", full)
    ER.jdump(ext_prep / "candidates.json", {**full, "candidates": new[:30], "note": "only the candidates not overlapping the first pool (max 30)"})
    t0 = time.perf_counter()
    c = c60
    c.pool_k = 30
    sel = run_ollama_arm("D", "skilled", c.local_model, c.prepared(EP_ID), k=5, out_dir=EXT / EP_ID / "arm_D", pack=c.pack, episode=EP_ID,
                         num_ctx=c.num_ctx, orders=c.orders, brief=BRIEF, sampler=default_sampler)
    E1.require_ok(sel, "D")
    votes = {int(k): int(v) for k, v in ER.jload(EXT / EP_ID / "arm_D" / "selection_D.json")["settings"]["votes"].items()}
    pool = ER.jload(ext_prep / "candidates.json")["candidates"]
    ranked = sorted(pool, key=lambda x: (-votes.get(x["id"], 0), -x.get("score", 0)))
    ranked = [{**x, "ext_pool_id": x["id"], "id": x["id"] + EXT_ID_OFFSET} for x in ranked]
    votes = {k + EXT_ID_OFFSET: v for k, v in votes.items()}
    pspec = {**bounded_spec(spec), "duration_s": [SHORT_FLOOR_S, PLAN_BOUNDS[1]]}
    ctx = {"sents": sents, "aliases": aliases, "legacy": legacy, "rules3": rules3, "pspec": pspec, "votes": votes, "self_names": tuple(spec.get("self_entities", []))}
    base = ER.jload(OUT / "plan.json")
    recs, cursor = [], 0
    with ResourceMonitor(2.0, default_sampler) as mon:
        while cursor < len(ranked):
            batch = ranked[cursor:cursor + a.batch]
            cursor += len(batch)
            print(f"batch: ext candidates {[x['id'] for x in batch]}", flush=True)
            stage_a(batch, ctx, recs, story_attempts=3)
            unload(ER.MODEL)
            stage_b(recs, ctx)
            unload(V31.REVIEWER_MODEL)
            ER.jdump(EXT / "plan_ext.json", {"records": recs, "votes_source": "arm D run on the extended candidates", "inference_s": round(time.perf_counter() - t0, 1)})
            merged = base["records"] + recs
            chosen, skipped = choose_distinct(merged, sents, n=a.n)
            usable = sum(1 for r in merged if r["final"]["status"] == "ok")
            print(f"  merged: evaluated {len(merged)}, usable {usable}, distinct chosen {len(chosen)}", flush=True)
            if len(chosen) >= a.n and usable >= a.n + 1:
                break
    merged = base["records"] + recs
    chosen, skipped = choose_distinct(merged, sents, n=a.n)
    ER.jdump(OUT / "plan_merged.json", {**base, "records": merged, "chosen": [r["candidate_id"] for r in chosen], "skipped": skipped,
                                         "evaluated": len(merged), "pool_size": base["pool_size"] + len(ranked),
                                         "not_evaluated": [{"candidate_id": x["id"], "reason": "stopped: enough distinct usable clips were found before reaching it"} for x in ranked[cursor:]],
                                         "extension": {"note": "pool extended from 30 to up to 60 because the first 30 gave one usable clip; same engine; ids offset by 1000",
                                                       "extension_floor_s": SHORT_FLOOR_S, "extension_candidates": len(ranked), "wall_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()}})
    print("chosen candidates:", [r["candidate_id"] for r in chosen], "skipped:", skipped, flush=True)


def run_freeze_check(a) -> None:
    """Compare the current hashes of every frozen file (and the fork commit) with config/freeze/v3.2-FREEZE.json."""
    import hashlib
    fz = ER.jload(ROOT / "config" / "freeze" / "v3.2-FREEZE.json")
    files = {"scripts/engine_v3.py": "engine_v3", "scripts/engine_v31.py": "engine_v31", "scripts/engine_v32.py": "engine_v32", "scripts/engine_run.py": "engine_run",
             "clipcore/story_plan.py": "story_plan", "clipcore/boundaries.py": "boundaries", "clipcore/plan_compare.py": "plan_compare",
             "clipcore/export_verify.py": "export_verify", "clipcore/headline_place.py": "headline_place", "clipcore/audio_mix.py": "audio_mix",
             "skills/clip-story/prompt.md": "clip-story/prompt", "skills/clip-story/reviewer.md": "clip-story/reviewer", "skills/clip-story/rubric.md": "clip-story/rubric",
             "config/clipsmith/campaign-higgsfield-v3.yaml": "production_preset", "config/audio/presets.json": "audio_presets",
             "config/campaigns/higgsfield-20vc.json": "spec_higgsfield", "config/campaigns/serhant-insidedeal.json": "spec_serhant",
             "config/feedback/preferences.json": "preferences"}
    same = {name: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == fz["sha256"][name] for rel, name in files.items()}
    fork = subprocess.run(["git", "-C", "C:/dev/clipsmith", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    same["clipsmith_fork_commit"] = fork == fz["clipsmith_fork_commit"]
    res = {"checked_at": time.strftime("%Y-%m-%d %H:%M:%S"), "freeze_file": "config/freeze/v3.2-FREEZE.json", "same": same, "all_unchanged": all(same.values())}
    ER.jdump(OUT / a.name, res)
    print(json.dumps(res, indent=1))


def run_retry(a) -> None:
    """Re-run ONLY the story-first planner, with the identical frozen settings, for candidates whose planner call failed for an infrastructure
    reason (OutputTruncated: the model's reasoning hit the output limit). Not an editorial decision: the failure is recorded, each attempt is
    kept, and the settings are not raised (that would be a change to the frozen configuration)."""
    import shutil as _sh
    bind()
    spec, aliases, words, sents, legacy, rules3 = setup()
    pspec = bounded_spec(spec)
    pj = OUT / "plan.json"
    _sh.copyfile(pj, OUT / "plan_before_retry.json")
    plan = ER.jload(pj)
    recs = plan["records"]
    pool = {c["id"]: c for c in ER.jload(PREPARED / "candidates.json")["candidates"]}
    votes = {int(k): int(v) for k, v in ER.jload(OUT / EP_ID / "arm_D" / "selection_D.json")["settings"]["votes"].items()}
    ctx = {"sents": sents, "aliases": aliases, "legacy": legacy, "rules3": rules3, "pspec": pspec, "votes": votes, "self_names": tuple(spec.get("self_entities", []))}
    short = [r for r in recs if (r["story"].get("decision") or {}).get("stage") == "shorter_than_campaign_minimum"]
    errs = [r for r in recs if (r["story"].get("decision") or {}).get("stage") == "error"] + short
    # The 15 s floor of the first pass is an engine planning bound, not a campaign rule (none is stated). Stories the planner judged
    # complete but shorter than that floor are re-cut with a lower engine floor (still reviewed independently); nothing is padded.
    pspec = {**pspec, "duration_s": [SHORT_FLOOR_S, PLAN_BOUNDS[1]]}
    print("story-planner errors to retry:", [r["candidate_id"] for r in errs if r not in short], "short stories re-cut with floor", SHORT_FLOOR_S, [r["candidate_id"] for r in short], flush=True)
    call_story = EP.make_ollama_editor(V31.PLANNER_MODEL, think="medium")
    t0 = time.perf_counter()
    for attempt in range(1, a.attempts + 1):
        for r in errs:
            if (r["story"].get("decision") or {}).get("stage") not in ("error", "shorter_than_campaign_minimum") or (attempt > 1 and r in short):
                continue
            c = pool[r["candidate_id"]]
            fx = {"name": f"cand {c['id']}", "kind": "candidate", "candidate_id": c["id"], "window": [c["start"], c["end"]], "v3": {}}
            try:
                V31.stage_plan([fx], sents, aliases, pspec, call_story, ctx["self_names"])
            except Exception as e:
                fx["decision"] = {"status": "rejected", "stage": "error", "reject_reason": f"{type(e).__name__}: {e}"[:300]}
                fx.setdefault("story", {"ok": False, "problems": [str(e)[:200]]})
            r.setdefault("story_attempts", []).append({"attempt": attempt + 1, "decision": fx["decision"]})
            if fx["decision"].get("stage") != "error":
                r["story"] = fx
                r["retry_floor_s"] = SHORT_FLOOR_S
                for k in ("final", "compare", "v3_review"):
                    r.pop(k, None)
            print(f"  attempt {attempt + 1} cand {c['id']}: {fx['decision'].get('status')} {fx['decision'].get('stage', '')}", flush=True)
    unload(ER.MODEL)
    redo = [r for r in errs if "final" not in r]
    for r in errs:
        if "final" in r and (r["story"].get("decision") or {}).get("stage") == "error":
            r["final"]["infrastructure_failure"] = "story-first planner failed on every attempt (OutputTruncated); only the V3 planner's verdict counts for this candidate"
    stage_b(recs, ctx)
    unload(V31.REVIEWER_MODEL)
    chosen, skipped = choose_distinct(recs, sents, n=a.n)
    plan.update(records=recs, chosen=[r["candidate_id"] for r in chosen], skipped=skipped, retry={"attempts": a.attempts, "candidates": [r["candidate_id"] for r in errs],
                "wall_s": round(time.perf_counter() - t0, 1)})
    ER.jdump(pj, plan)
    print("chosen candidates:", plan["chosen"], flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("prepare", run_prepare), ("select", run_select)):
        sub.add_parser(name).set_defaults(fn=fn)
    pl = sub.add_parser("plan")
    pl.add_argument("--n", type=int, default=5)
    pl.add_argument("--batch", type=int, default=6)
    pl.add_argument("--max-eval", type=int, default=30)
    pl.set_defaults(fn=run_plan)
    rt = sub.add_parser("retry")
    rt.add_argument("--attempts", type=int, default=2)
    rt.add_argument("--n", type=int, default=5)
    rt.set_defaults(fn=run_retry)
    ex = sub.add_parser("extend")
    ex.add_argument("--n", type=int, default=5)
    ex.add_argument("--batch", type=int, default=6)
    ex.set_defaults(fn=run_extend)
    fc = sub.add_parser("freeze-check")
    fc.add_argument("--name", default="freeze_check.json")
    fc.set_defaults(fn=run_freeze_check)
    rn = sub.add_parser("render")
    rn.add_argument("--only", default="")
    rn.set_defaults(fn=run_render)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
