"""Serhant diagnostic renders (V3.2 frozen configuration, nothing improved).

Renders the exact near-miss cuts the independent reviewer vetoed, one clip per distinct cut, Instagram watermark only, with the SAME
frozen pipeline the independent test used (frozen v3 preset, headline placement check, visual check, export check, independent verify).
Source timestamps, boundaries and headlines come from runs/v33/serhant/plan_merged.json unchanged.

    python scripts/serhant_diag_render.py plan      # write runs/v34/diag/manifest.json (clips, dedup mapping, blind ids)
    python scripts/serhant_diag_render.py render    # render every clip in the manifest (resumable)
    python scripts/serhant_diag_render.py verify    # merged export check + independent verification
"""
from __future__ import annotations
import argparse, json, random, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_run as SR  # noqa: E402
import serhant_diag_manifest as M  # noqa: E402
import engine_run as ER  # noqa: E402
from clipcore import editorial as E  # noqa: E402
from clipcore import campaign as C  # noqa: E402

OUT = ROOT / "runs" / "v34" / "diag"
STORY_FIRST_RENDER = ["SF-15", "SF-26", "SF-1038", "SF-1053", "SF-24"]      # four distinct moments + one different-boundary comparison (cap: five)
SEED = 3407


def plan_manifest() -> dict:
    d, cands = M.build()
    by = {c["cand_key"]: c for c in cands}
    rel, _ = M.group(cands)
    mapping = {}      # render key -> every original candidate it stands for
    for k in [c["cand_key"] for c in cands if c["path"] == "v3" and c["cand_key"] != "V3-29"]:
        mapping[k] = [k]
    mapping["V3-19"].append("V3-29")      # byte-identical cut, different proposed headline
    for k in STORY_FIRST_RENDER:
        mapping[k] = [k]
    mapping["V3-14"].append("SF-14")      # identical cut and boundaries, different proposed headline
    unrendered = [k for k in by if k not in {x for v in mapping.values() for x in v} and k != "SF-1"]
    keys = list(mapping)
    keys.append("SF-1")      # the one clip the reviewer ACCEPTED: hidden control
    rng = random.Random(SEED)
    rng.shuffle(keys)
    clips = []
    for n, k in enumerate(keys, 1):
        c = by[k]
        clips.append({"diag_id": f"D{n:02d}", "render_key": k, "represents": mapping.get(k, [k]), "role": "control_reviewer_accepted" if k == "SF-1" else "reviewer_rejected",
                      "path_of_origin": c["path"], "candidate_id": c["candidate_id"], **{x: c[x] for x in ("plan", "headline", "emphasis", "reviewer_verdict", "reviewer_reason", "reviewer_vetoes", "reviewer_model", "reviewer_confidence")}})
    return {"note": "Diagnostic export manifest. Source of every cut: runs/v33/serhant/plan_merged.json (unchanged). Blind ids shuffled with a fixed seed.",
            "seed": SEED, "clips": clips, "not_rendered": unrendered, "overlap_relations": rel, "mapping": mapping}


def decision_of(c, sents, aliases, rules3) -> dict:
    plan = dict(c["plan"])
    plan.setdefault("start_reason", "diagnostic: planner's cut unchanged")
    plan.setdefault("end_reason", "diagnostic: planner's cut unchanged")
    reveal = E.headline_reveal(sents, plan, c["headline"])
    late = reveal is not None and reveal > rules3.get("headline_reveal_max_share", 0.5) * plan["duration"]
    return {"candidate_id": c["candidate_id"], "plan": plan, "headline": c["headline"], "headline_problems": [], "headline_reveal_s": reveal,
            "headline_late": bool(late), "emphasis": c["emphasis"], "reason": f"diagnostic export of {c['render_key']}", "issues": [], "editorial_score": 0,
            "rank_score": 0, "votes": 0, "reason_rejected": []}


def render_one(c, spec, aliases, words, sents, rules3) -> dict:
    out = OUT / "render" / c["diag_id"]
    if (out / "cards.json").exists() and (out / "DONE").exists():
        return json.loads((out / "cards.json").read_text(encoding="utf-8"))[0]
    if out.exists():
        shutil.rmtree(out)
    dec = decision_of(c, sents, aliases, rules3)
    cards = SR.render_pass(out, [dec], words, aliases, spec, sents)
    SR._venv("visual_check.py", "--cards", out / "cards.json", "--spec", SR.RUNTIME_SPEC, "--out", out / "visual.json")
    SR._venv("headline_fix.py", "--cards", out / "cards.json", "--spec", SR.RUNTIME_SPEC, "--yaml", out / "clipper.effective.yaml", "--out", out / "headline_layout.json")
    hl = ER.jload(out / "headline_layout.json")
    r = hl.get(cards[0]["file"], {})
    applied = False
    if r.get("status") == "ok" and r.get("layout"):
        dec["headline_layout"] = r["layout"]
        shutil.rmtree(out / "first_pass", ignore_errors=True)
        out2 = out / "layout_pass"
        cards = SR.render_pass(out2, [dec], words, aliases, spec, sents)
        applied = True
        out = out2
    card = cards[0]
    card["diag_id"], card["render_key"], card["headline_layout_applied"] = c["diag_id"], c["render_key"], applied
    card["platform_files"] = {"Instagram": {"path": card["path"], "watermark": "Instagram", "watermark_box": card["watermark_box"],
                                            "gate_ok": card["file_gate"]["ok"], "gate_problems": [p["check"] for p in card["file_gate"]["problems"]],
                                            "watermark_present": f"{card['watermark_presence']['present_frames']}/{card['watermark_presence']['frames']}",
                                            "watermark_ok": card["watermark_presence"]["ok"]}}
    ER.jdump(out / "cards.json", [card])
    SR._venv("visual_check.py", "--cards", out / "cards.json", "--spec", SR.RUNTIME_SPEC, "--out", out / "visual.json")
    SR._venv("headline_fix.py", "--cards", out / "cards.json", "--spec", SR.RUNTIME_SPEC, "--yaml", out / "clipper.effective.yaml", "--out", out / "headline_layout_check.json")
    base = OUT / "render" / c["diag_id"]
    (base / "DONE").write_text(str(out), encoding="utf-8")
    if out != base:
        shutil.copyfile(out / "cards.json", base / "cards.json")
    return card


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "render", "verify"])
    ap.add_argument("--only", default="")
    ap.add_argument("--base", default="", help="output folder (default runs/v34/diag); manifest.json is read from / written to it")
    a = ap.parse_args()
    global OUT
    if a.base:
        OUT = Path(a.base).resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    mf = OUT / "manifest.json"
    if a.cmd == "plan":
        if a.base:
            raise SystemExit("plan is only for the default diagnostic set; other manifests are written by their own builder")
        ER.jdump(mf, plan_manifest())
        m = json.loads(mf.read_text(encoding="utf-8"))
        print(len(m["clips"]), "clips;", "not rendered:", m["not_rendered"])
        return
    m = json.loads(mf.read_text(encoding="utf-8"))
    if a.cmd == "render":
        SR.bind()
        spec, aliases, words, sents, legacy, rules3 = SR.setup()
        only = {x for x in a.only.split(",") if x}
        t0 = time.perf_counter()
        for c in m["clips"]:
            if only and c["diag_id"] not in only:
                continue
            t1 = time.perf_counter()
            try:
                card = render_one(c, spec, aliases, words, sents, rules3)
                print(f"{c['diag_id']} {c['render_key']}: {card['duration_render_s']}s gate_ok={card['file_gate']['ok']} layout={card.get('headline_layout_applied')} ({time.perf_counter()-t1:.0f}s)", flush=True)
            except Exception as e:
                print(f"{c['diag_id']} {c['render_key']}: FAILED {type(e).__name__}: {str(e)[:400]}", flush=True)
        print("render wall", round(time.perf_counter() - t0, 1), flush=True)
    else:
        cards = []
        for c in m["clips"]:
            p = OUT / "render" / c["diag_id"] / "cards.json"
            if p.exists():
                card = json.loads(p.read_text(encoding="utf-8"))[0]
                cards.append(card)
        # The render gate was run with the engine's 15-90 s planning bounds as "the campaign duration". The brief states NO duration rule, so
        # re-gate every file with no duration window; the original result is kept in card["file_gate_engine_bounds"].
        from clipcore import deliverable as D
        spec_all = SR.runtime_spec()
        nb = D.export_spec({**spec_all, "duration_s": [0, 1e9]})
        for card in cards:
            card["file_gate_engine_bounds"] = card["file_gate"]
            g = D.check(Path(card["path"]), expected_s=float(card["duration_render_s"]), spec=nb)
            card["file_gate"] = g
            pf = card["platform_files"]["Instagram"]
            pf["gate_ok"], pf["gate_problems"] = g["ok"], [x["check"] for x in g["problems"]]
        ER.jdump(OUT / "cards_all.json", cards)
        vis = {}
        for c in m["clips"]:
            base = OUT / "render" / c["diag_id"]
            for cand in ("layout_pass", "."):
                vp = base / cand / "visual.json"
                if vp.exists():
                    vis.update(json.loads(vp.read_text(encoding="utf-8")))
                    break
        ER.jdump(OUT / "visual_all.json", vis)
        SR._venv("export_check.py", "--cards", OUT / "cards_all.json", "--out", OUT / "export_check.json")
        SR._venv("serhant_verify.py", "--cards", OUT / "cards_all.json", "--export-check", OUT / "export_check.json", "--visual", OUT / "visual_all.json",
                 "--source-audio", SR.PREPARED / "audio.wav", "--out", OUT / "verify.json")
        print("verified", len(cards))


if __name__ == "__main__":
    main()
