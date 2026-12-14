"""Engine V3.2 tools: headline placement re-render, export-boundary verification, plan comparison, audio presets.

  python scripts/engine_v32.py headline --candidate 17 --layout runs/v32/headline_layout.json --out runs/v32/headline_burned
Production (rendering, camera, captions) is engine v3 unchanged; only a moment's headline layout may differ (fork patch 8).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import engine_run as ER  # noqa: E402
import engine_v3 as V3  # noqa: E402

from clipcore import boundaries as B  # noqa: E402
from clipcore import editorial_pass as EP  # noqa: E402
from clipcore import plan_compare as PC  # noqa: E402
from clipcore import story_plan as S  # noqa: E402
from clipcore.llm import unload  # noqa: E402

ENGINE_VERSION = "3.2.0"
SPACK = ROOT / "skills" / "clip-story"
RUBRIC_MODEL = "qwen3.5:9b"      # the same independent reviewer model as V3.1 (a different model from the planner)


def run_headline(a) -> None:
    spec, aliases, words, sents, legacy, rules3 = V3.setup()
    out = Path(a.out).resolve()
    sel = json.loads((ROOT / "runs/v3/fresh/selection.json").read_text(encoding="utf-8"))
    d = dict(next(x for x in sel["decisions"] if x["candidate_id"] == int(a.candidate)))
    lay = json.loads(Path(a.layout).read_text(encoding="utf-8"))
    entry = next(iter(lay.values()))
    if entry.get("status") not in ("ok", "unchanged"):
        sys.exit(f"no layout to apply: {entry.get('status')}")
    d["headline_layout"] = entry["layout"]
    cards = V3.render_and_finish(out, [d], words, aliases, spec, sents)
    for c in cards:
        c["headline_layout"] = entry["layout"]
    ER.jdump(out / "cards.json", cards)


def _anchor(name: str, p: dict, fl: list[dict]) -> dict:
    """end_i: the last flat word of the plan (its end time minus the tail pad), so mid-sentence natural boundaries are represented exactly."""
    end_i = max(i for i, w in enumerate(fl) if w["end"] <= p["end"] + 1e-6)
    return {"name": name, "start_k": p["start_k"], "end_i": end_i}


def compare_fixtures() -> list[dict]:
    """The two contrasting regression references: both existing plan and ending-first plan are recorded in earlier runs (no timestamps are
    written into logic; they come from those records)."""
    plan5 = json.loads((ROOT / "runs/v31/plan5/plan.json").read_text(encoding="utf-8"))["fixtures"]
    sel = json.loads((ROOT / "runs/v3/fresh/selection.json").read_text(encoding="utf-8"))
    burned = next(x for x in sel["decisions"] if x["candidate_id"] == 17)
    rr = json.loads((ROOT / "runs/v3/regress-rules/regress.json").read_text(encoding="utf-8"))
    exitm = next(i for i in rr if i["clip"] == "Clip 20")["decision"]
    return [
        {"id": "burned", "headline": burned["headline"], "existing": burned["plan"], "ending_first": plan5[0]["cut"]["plan"],
         "protected": "existing", "protected_why": "reviewer (Phil) judged the original ~31 s cut preferable to the shorter recut: it ends on the speaker taking responsibility"},
        {"id": "exit_money", "headline": exitm["headline"], "existing": exitm["plan"], "ending_first": plan5[5]["cut"]["plan"],
         "protected": None, "protected_why": "reviewer judged the 23 s ending-first recut a clear improvement on the V3 cut that stopped on 'Then when it comes to the family'"},
    ]


def run_compare(a) -> None:
    import time
    spec, aliases, words, sents, legacy, rules3 = V3.setup()
    call = EP.make_ollama_editor(RUBRIC_MODEL, num_ctx=8192, think=False)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    result, t0 = [], time.perf_counter()
    for fx in compare_fixtures():
        fl = B.flat(sents)
        anchors = [_anchor("existing", fx["existing"], fl), _anchor("ending_first", fx["ending_first"], fl)]
        payoff_k = min(fx["existing"]["payoff_k"], fx["ending_first"]["payoff_k"])
        alts = PC.alternatives(sents, anchors, payoff_k, legacy, rules3, S._cut, B.end_options, B.flat)
        plans = []
        for alt in alts:
            p = alt["plan"]
            rub = PC.run_rubric(call, SPACK, sents, alt["start_k"], alt["end_k"], fx["headline"], alt["duration_s"])
            hard = S._opening_problems(sents, alt["start_k"], rules3)
            pen = p.get("penalties") or {}
            if "mid_thought_end" in pen:
                hard.append("mid_thought_end")
            plans.append({"name": alt["name"], "source": alt["source"], "duration_s": round(alt["duration_s"], 2), "start": p["start"], "end": p["end"],
                          "first_line": p["first_line"], "last_line": p["last_line"], "scores": rub["answer"] if rub["ok"] else {k: 0 for k in PC.WEIGHTS},
                          "rubric_ok": rub["ok"], "summary": (rub["answer"] or {}).get("summary", ""), "weakest": (rub["answer"] or {}).get("weakest", ""),
                          "hard_problems": hard})
            print(f"{fx['id']}: {alt['name']:<26} {alt['duration_s']:5.1f}s score={PC.rubric_score(plans[-1]['scores']):.2f} hard={hard}", flush=True)
        ok = [p for p in plans if p["rubric_ok"]]
        hf = PC.select(ok, (30.0, 60.0), protected=fx["protected"])
        nl = PC.select(ok, (None, None), protected=fx["protected"])
        result.append({"id": fx["id"], "headline": fx["headline"], "protected": fx["protected"], "protected_why": fx["protected_why"], "plans": plans,
                       "selection_higgsfield_30_60": hf, "selection_no_limit": nl})
    unload(RUBRIC_MODEL)
    (out / "compare.json").write_text(json.dumps({"engine": ENGINE_VERSION, "rubric_model": RUBRIC_MODEL, "weights": PC.WEIGHTS, "inference_s": round(time.perf_counter() - t0, 1),
                                                  "results": result}, indent=1), encoding="utf-8")


def run_rerule(a) -> None:
    """Re-apply the (fixed) V3.1 cut rules to the stored planner answers of a V3.1 plan run; review only the cuts that changed.
    No planner call: the same model answers are re-cut."""
    import time
    spec, aliases, words, sents, legacy, rules3 = V3.setup()
    lo, hi = spec["duration_s"]
    src = json.loads((Path(a.plan) / "plan.json").read_text(encoding="utf-8"))
    call2 = EP.make_ollama_editor("qwen3.5:9b", num_ctx=8192, think=False)
    rows, t0 = [], time.perf_counter()
    for f in src["fixtures"]:
        st = f["story"]
        if not (st["ok"] and st["answer"].get("viable") and st["answer"].get("story_complete")):
            continue
        new = S.build_cut(sents, st["answer"], rules3, legacy, lo, hi)
        old = f["cut"]
        po, pn = old.get("plan"), new.get("plan")
        changed = old["status"] != new["status"] or old.get("stage") != new.get("stage") or bool(po and pn and (round(po["end"], 1) != round(pn["end"], 1) or round(po["start"], 1) != round(pn["start"], 1)))
        row = {"fixture": f["name"], "kind": f["kind"], "changed": changed, "old": {"status": old["status"], "stage": old.get("stage"), "duration_s": round(po["duration"], 1) if po else None},
               "new": {"status": new["status"], "stage": new.get("stage"), "duration_s": round(pn["duration"], 1) if pn else None,
                       "first_line": pn["first_line"] if pn else None, "last_line": pn["last_line"] if pn else None, "reject_reason": new.get("reject_reason")}}
        if changed and new["status"] == "ok":
            headline = st["answer"]["headline"]
            rv = S.run_reviewer(call2, SPACK, sents, pn, headline)
            vet = S.review_vetoes(rv, sents, pn)
            row["new"]["review"] = {"ok": rv["ok"], "answer": rv["answer"], "vetoes": vet, "accepted": rv["ok"] and not vet or (not rv["ok"])}
        rows.append(row)
        print(f"{f['name'][:40]:40} old {row['old']['status']}/{row['old']['stage']} {row['old']['duration_s']} -> new {row['new']['status']}/{row['new']['stage']} {row['new']['duration_s']}"
              + (f" review vetoes={row['new']['review']['vetoes']}" if 'review' in row['new'] else ""), flush=True)
    unload("qwen3.5:9b")
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / "rerule.json").write_text(json.dumps({"engine": ENGINE_VERSION, "from": str(a.plan), "inference_s": round(time.perf_counter() - t0, 1), "rows": rows}, indent=1), encoding="utf-8")


def freeze(a) -> None:
    """Record every file that decides editorial or production outcomes, before an independent episode is processed."""
    import hashlib
    import subprocess
    import time
    from clipcore import boundaries as _b

    def h(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    files = {"scripts/engine_v3.py": "engine_v3", "scripts/engine_v31.py": "engine_v31", "scripts/engine_v32.py": "engine_v32", "scripts/engine_run.py": "engine_run",
             "clipcore/story_plan.py": "story_plan", "clipcore/boundaries.py": "boundaries", "clipcore/plan_compare.py": "plan_compare",
             "clipcore/export_verify.py": "export_verify", "clipcore/headline_place.py": "headline_place", "clipcore/audio_mix.py": "audio_mix",
             "skills/clip-story/prompt.md": "clip-story/prompt", "skills/clip-story/reviewer.md": "clip-story/reviewer", "skills/clip-story/rubric.md": "clip-story/rubric",
             "config/clipsmith/campaign-higgsfield-v3.yaml": "production_preset", "config/audio/presets.json": "audio_presets",
             "config/campaigns/higgsfield-20vc.json": "spec_higgsfield", "config/campaigns/serhant-insidedeal.json": "spec_serhant",
             "config/feedback/preferences.json": "preferences"}
    fork = subprocess.run(["git", "-C", "C:/dev/clipsmith", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    rec = {"engine": ENGINE_VERSION, "frozen_at": time.strftime("%Y-%m-%d %H:%M:%S"), "planner_model": "gpt-oss:20b (think=medium)",
           "reviewer_and_rubric_model": RUBRIC_MODEL + " (think=False, num_ctx 8192)", "skill_pack": {"clip-story": "0.2.0", "clip-editorial": "0.1.0", "clip-boundaries": "0.1.0"},
           "editorial_planner": "story_plan (ending-first, V3.1 + V3.2 sentence-end snap fix) + plan_compare (rubric, protected approvals)", "rules_version": _b.default_rules()["version"],
           "production_preset": "campaign-higgsfield-v3.yaml (v3, unchanged) + per-moment headline layout (fork patch 8)", "clipsmith_fork_commit": fork,
           "sha256": {name: h(ROOT / rel) for rel, name in files.items()},
           "status": "FROZEN for the Serhant independent test. No Serhant source has been processed; any later change must be labelled post-validation development."}
    Path(a.out).write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in rec.items() if k != "sha256"}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("headline"); h.add_argument("--candidate", required=True); h.add_argument("--layout", required=True); h.add_argument("--out", required=True)
    c = sub.add_parser("compare"); c.add_argument("--out", required=True)
    r = sub.add_parser("rerule"); r.add_argument("--plan", required=True); r.add_argument("--out", required=True)
    f = sub.add_parser("freeze"); f.add_argument("--out", required=True)
    a = ap.parse_args()
    {"headline": run_headline, "compare": run_compare, "rerule": run_rerule, "freeze": freeze}[a.cmd](a)


if __name__ == "__main__":
    main()
