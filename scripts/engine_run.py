"""Engine v2, end to end, with no per-clip intervention.

  # same five source selections as the rejected baseline, re-decided and re-rendered by the new engine
  python scripts/engine_run.py rerender --picks 1,15,29,23,3 --out runs/engine-v2/rerender
  # untouched holdout section: prepare -> candidates -> frozen arm D vote -> editorial pass -> rank -> render -> QA
  python scripts/engine_run.py holdout --out runs/engine-v2/holdout
  # (run with the project venv; Clipsmith and the visual checks run in the Clipsmith venv as subprocesses)

Stages per run: select (editorial pass + cut plan + headline grounding) -> render (Clipsmith fork, campaign v2 config,
exact cut points) -> finish (watermark export, final-file gate, Windows Media Player duration, visual text checks,
watermark presence, loudness, Clipsmith QA) -> review (REVIEW/index.html + report data). Every decision is written to
selection.json with its reasons. The 23 campaign-suggested moments are never read here.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clipcore import campaign as C  # noqa: E402
from clipcore import deliverable as D  # noqa: E402
from clipcore import e1_batch as B  # noqa: E402
from clipcore import e1_run as R  # noqa: E402
from clipcore import editorial as E  # noqa: E402
from clipcore import editorial_pass as EP  # noqa: E402
from clipcore.llm import unload  # noqa: E402
from clipcore.resources import ResourceMonitor, default_sampler  # noqa: E402

SOURCE = ROOT / "campaigns" / "higgsfield-20vc" / "source" / "higgsfield-mashrabov-4k.mp4"
SPEC_PATH = ROOT / "config" / "campaigns" / "higgsfield-20vc.json"
RULES_PATH = ROOT / "config" / "editorial" / "rules.json"
HOLDOUT_PATH = ROOT / "config" / "holdout" / "higgsfield-20vc.json"
YAML_V2 = ROOT / "config" / "clipsmith" / "campaign-higgsfield-v2.yaml"
PACK = ROOT / "skills" / "clip-editorial"
BASE_PREPARED = ROOT / "runs" / "explore-hf" / "hf20vc" / "prepared"
CLIPSMITH_PY = Path("C:/dev/clipsmith/.venv/Scripts/python.exe")
NOTES = "Campaign: Higgsfield x 20VC podcast clips (business / AI founders). Clips must keep the speaker's words."
MODEL = "gpt-oss:20b"
HEADLINE_LINE_CHARS = int(re.search(r"max_chars_per_line:\s*(\d+)", YAML_V2.read_text(encoding="utf-8")).group(1))


def jdump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


def jload(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def slug(text: str, n: int = 40) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", text.lower())).strip("-")[:n].strip("-")


# ------------------------------------------------------------------ inputs
def load_episode(prepared: Path, aliases: dict) -> tuple[list[dict], list[dict]]:
    tr = jload(prepared / "transcript.json")
    words = E.words_from_transcript(tr)
    spk = jload(prepared / "speakers.json") if (prepared / "speakers.json").exists() else None
    words = E.attach_speakers(words, spk)
    words = E.merge_split_tokens(E.apply_glossary(words, aliases))
    return words, E.sentences(words)


def window_ks(sents: list[dict], start: float, end: float, before: float = 20.0, after: float = 25.0) -> tuple[int, int]:
    ks = [k for k, s in enumerate(sents) if s["end"] > start - before and s["start"] < end + after]
    return ks[0], ks[-1]


def delivery(c: dict) -> float:
    """Small tie-break from what the signals can actually measure: loudness, pitch movement, on-screen animation."""
    f = c.get("features") or {}
    vals = [f.get(k) for k in ("loud", "pitch_jump", "animated") if isinstance(f.get(k), (int, float))]
    return round(max(-1.0, min(1.0, sum(vals) / len(vals))) * 0.5, 3) if vals else 0.0


# ------------------------------------------------------------------ select
def decide(cands: list[dict], sents: list[dict], rules: dict, aliases: dict, call, votes: dict | None = None,
           self_names: tuple = ()) -> list[dict]:
    out = []
    for c in cands:
        k0, k1 = window_ks(sents, c["start"], c["end"])
        core = window_ks(sents, c["start"], c["end"], 0.0, 0.0)  # the selected moment's own lines
        t0 = time.perf_counter()
        res = EP.run_pass(call, PACK, sents, k0, k1, aliases, notes=NOTES, payoff_range=core, self_names=self_names,
                          max_line_chars=HEADLINE_LINE_CHARS)
        entry = {"candidate_id": c["id"], "candidate_window": [c["start"], c["end"]], "lines": [k0, k1],
                 "moment_lines": list(core),
                 "votes": (votes or {}).get(c["id"], 0), "delivery_bonus": delivery(c),
                 "shot_cuts_feature": (c.get("features") or {}).get("cuts"), "pass": res,
                 "pass_seconds": round(time.perf_counter() - t0, 1)}
        if not res["ok"]:
            entry.update(status="dropped", why="editorial pass failed verification twice: " + "; ".join(res["problems"][:3]))
            out.append(entry)
            continue
        a = res["answer"]
        plan = E.plan_cut(sents, a["payoff_sentence"], rules, latest_start_k=a["context_sentence"],
                          end_speaker=E.main_speaker(sents, *core))
        cut_text = " ".join(sents[k]["text"] for k in range(plan["start_k"], plan["end_k"] + 1))
        head, head_probs = a["headline"], E.ground(a["headline"], cut_text, aliases)
        if head_probs:  # second chance: headline from the planned cut's own lines only
            res2 = EP.run_pass(call, PACK, sents, plan["start_k"], plan["end_k"], aliases, notes=NOTES,
                               payoff_range=(min(a["payoff_sentence"], plan["end_k"]), plan["end_k"]),
                               self_names=self_names, max_line_chars=HEADLINE_LINE_CHARS)
            if res2["ok"] and not E.ground(res2["answer"]["headline"], cut_text, aliases):
                head, head_probs = res2["answer"]["headline"], []
                entry["headline_retry"] = res2["answer"]["headline"]
            else:
                head = None
        reveal = E.headline_reveal(sents, plan, head) if head else None
        late = reveal is not None and reveal > rules.get("headline_reveal_max_share", 0.5) * plan["duration"]
        score = (a["editorial_score"] + 0.5 * entry["votes"] + entry["delivery_bonus"] - plan["score"]
                 - (2.0 if head is None else 0.0) - (2.0 if late else 0.0))
        entry.update(status="ok", plan=plan, reason_rejected=res.get("reason_rejected", []), headline=head, headline_problems=head_probs, headline_reveal_s=reveal,
                     headline_late=late, emphasis=a["emphasis_words"], reason=a["reason"], issues=a.get("issues", []),
                     editorial_score=a["editorial_score"], rank_score=round(score, 2))
        out.append(entry)
        print(f"  cand {c['id']}: {plan['start']:.1f}-{plan['end']:.1f} payoff@{plan['time_to_payoff_s']}s "
              f"headline={head!r} score={score:.2f}", flush=True)
    return out


# ------------------------------------------------------------------ render
def render(out: Path, prepared: Path, chosen: list[dict], words: list[dict], aliases: dict,
           yaml_path: Path = YAML_V2) -> dict:
    cfg = R.E1Config(root=out, sources={}, arms=["D"], k=5)
    work = B.make_arm_workdir(prepared, out / "ep")
    tr = jload(work / "transcript.json")
    for seg in tr["segments"]:  # same glossary and token merge the editorial pass saw, so captions match
        seg["words"] = E.merge_split_tokens(E.apply_glossary(seg["words"], aliases))
    jdump(work / "transcript.json", tr)
    moments = []
    for d in chosen:
        kw = list(dict.fromkeys(d["emphasis"]))
        moments.append({"start": d["plan"]["start"], "end": d["plan"]["end"], "keep_times": True,
                        "title": d["headline"] or d["plan"]["first_line"][:60], "headline": d["headline"] or "",
                        "keywords": kw})
        if d.get("headline_layout"):       # fork patch 8: a position/size chosen by the headline placement check
            moments[-1]["headline_layout"] = d["headline_layout"]
        if d.get("story"):                 # fork patch 11: Story Edit zooms and graphics (explicit clip times; validated by the fork)
            moments[-1]["story"] = d["story"]
    jdump(work / "moments.json", moments)
    shutil.copyfile(yaml_path, out / "clipper.yaml")
    R._unload_loaded()
    t0 = time.perf_counter()
    with ResourceMonitor(2.0, default_sampler) as mon:
        R._clipper(cfg, ["render", "ep", "--moments", "ep/moments.json"], out)
    timing = {"wall_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()}
    jdump(out / "render_timing.json", timing)
    return timing


# ------------------------------------------------------------------ finish
def wmp_durations(files: list[Path]) -> dict:
    """Duration as Windows Media Player's own engine reads it (WMPlayer.OCX), plus the shell's System.Media.Duration."""
    ps = ["$w = New-Object -ComObject WMPlayer.OCX; $sh = New-Object -ComObject Shell.Application; $r = @{}"]
    for f in files:
        p = str(f.resolve()).replace("'", "''")
        ps.append(f"$m = $w.newMedia('{p}'); $d = $sh.Namespace([IO.Path]::GetDirectoryName('{p}')).ParseName("
                  f"[IO.Path]::GetFileName('{p}')).ExtendedProperty('System.Media.Duration'); "
                  f"$r['{f.name}'] = @($m.duration, $m.durationString, $d)")
    ps.append("$r | ConvertTo-Json -Compress")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "; ".join(ps)], capture_output=True, text=True)
    try:
        raw = json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"error": (r.stderr or r.stdout)[-300:]}
    return {k: {"wmp_s": v[0], "wmp_string": v[1], "shell_s": (v[2] or 0) / 1e7} for k, v in raw.items()}


def loudness(path: Path) -> dict:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null",
                        "-"], capture_output=True, text=True)
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    return {"lufs": float(i[-1]) if i else None, "true_peak_dbtp": float(tp[-1]) if tp else None}


def finish(out: Path, chosen: list[dict], sents: list[dict], aliases: dict, spec: dict) -> list[dict]:
    clips = jload(out / "ep" / "clips.json")
    clips = clips["clips"] if isinstance(clips, dict) else clips
    qa = jload(out / "ep" / "qa.json") if (out / "ep" / "qa.json").exists() else {"clips": {}}
    wm = C.watermark_path(spec, "instagram", ROOT)
    final_dir = out / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    cards = []
    pairs = []  # match rendered clips to decisions by start time, never by position
    for c in clips:
        d = min(chosen, key=lambda d: abs(float(c.get("start", 0)) - d["plan"]["start"]))
        if abs(float(c.get("start", 0)) - d["plan"]["start"]) > 1.0:
            raise RuntimeError(f"rendered clip {c['file']} matches no decision")
        pairs.append((d, c))
    missing = [d["candidate_id"] for d in chosen if all(d is not x for x, _ in pairs)]
    if missing:
        print("WARNING: decided but not rendered:", missing, flush=True)
    for n, (d, c) in enumerate(pairs, 1):
        src = out / "ep" / c["file"]
        name = f"{n:02d}_{slug(d['headline'] or d['plan']['first_line'])}.mp4"
        dst = final_dir / name
        box = C.apply_watermark(src, dst, wm, spec)
        gate = D.check(dst, expected_s=float(c["duration"]), spec=D.export_spec(spec))
        pres = C.watermark_presence(dst, wm, box)
        cq = qa.get("clips", {}).get(c["file"], {}).get("result", {})
        cards.append({"n": n, "file": name, "path": str(dst), "candidate_id": d["candidate_id"],
                      "source_start": d["plan"]["start"], "source_end": d["plan"]["end"],
                      "duration_plan_s": d["plan"]["duration"], "duration_render_s": c["duration"],
                      "first_spoken_line": d["plan"]["first_line"], "last_line": d["plan"]["last_line"],
                      "payoff_line": d["plan"]["payoff_line"], "time_to_payoff_s": d["plan"]["time_to_payoff_s"],
                      "payoff_reveal_s": d["plan"]["payoff_reveal_s"], "start_reason": d["plan"]["start_reason"],
                      "end_reason": d["plan"]["end_reason"], "penalties": d["plan"]["penalties"],
                      "headline": d["headline"], "headline_reveal_s": d["headline_reveal_s"],
                      "headline_late": d["headline_late"], "emphasis": d["emphasis"], "model_reason": d["reason"], "reason_rejected": d.get("reason_rejected", []),
                      "model_issues": d["issues"], "editorial_score_model": d["editorial_score"],
                      "rank_score": d["rank_score"], "votes": d["votes"], "watermark_box": list(box),
                      "file_gate": gate, "watermark_presence": pres, "loudness": loudness(dst),
                      "clipsmith_qa": cq, "reframe_note": c.get("reframe_note"),
                      "tightened_s": round(float(c.get("source_seconds", c["duration"])) - float(c["duration"]), 2),
                      "ass": str(out / "ep" / "work" / (Path(c["file"]).stem + ".ass")),
                      "srt": str(out / "ep" / c["srt"]) if c.get("srt") else ""})
        print(f"  {name}: gate ok={gate['ok']} {[p['check'] for p in gate['problems']]} wm={pres['present_frames']}/{pres['frames']}",
              flush=True)
    wmp = wmp_durations([final_dir / c["file"] for c in cards])
    for c in cards:
        c["windows_media_player"] = wmp.get(c["file"], wmp)
    jdump(out / "cards.json", cards)
    return cards


def visual(out: Path, cards: list[dict], spec_path: Path = SPEC_PATH) -> None:
    """Rendered-text measurement runs in the Clipsmith venv (numpy, OpenCV, YuNet)."""
    r = subprocess.run([str(CLIPSMITH_PY), str(ROOT / "scripts" / "visual_check.py"), "--cards", str(out / "cards.json"),
                        "--spec", str(spec_path), "--out", str(out / "visual.json")], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("visual check failed: " + (r.stderr or r.stdout)[-800:])
    print(r.stdout[-1500:], flush=True)


# ------------------------------------------------------------------ modes
def run_rerender(a) -> None:
    spec, rules = C.load_spec(SPEC_PATH), E.load_rules(RULES_PATH)
    aliases = E.glossary(spec)
    out = Path(a.out).resolve()
    words, sents = load_episode(BASE_PREPARED, aliases)
    pool = {c["id"]: c for c in jload(BASE_PREPARED / "candidates.json")["candidates"]}
    picks = [int(x) for x in a.picks.split(",")]
    t0 = time.perf_counter()
    with ResourceMonitor(2.0, default_sampler) as mon:
        decisions = decide([pool[p] for p in picks], sents, rules, aliases, EP.make_ollama_editor(MODEL),
                           self_names=tuple(spec.get("self_entities", [])))
    unload(MODEL)
    sel_t = {"wall_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()}
    chosen = [d for d in decisions if d["status"] == "ok"]
    jdump(out / "selection.json", {"mode": "rerender", "picks": picks, "pack": EP.pack_version(PACK),
                                   "rules": rules, "timing": sel_t, "decisions": decisions})
    if len(chosen) < len(picks):
        print("WARNING: dropped:", [d["candidate_id"] for d in decisions if d["status"] != "ok"])
    render(out, BASE_PREPARED, chosen, words, aliases)
    cards = finish(out, chosen, sents, aliases, spec)
    visual(out, cards)


def run_holdout(a) -> None:
    spec, rules = C.load_spec(SPEC_PATH), E.load_rules(RULES_PATH)
    aliases = E.glossary(spec)
    hold = jload(HOLDOUT_PATH)
    lo, hi = hold["holdout_window_s"]
    out = Path(a.out).resolve()
    cfg = R.E1Config(root=out, sources={"ep": str(SOURCE)}, arms=["D"], k=5)
    prepared = out / "prepared"
    timings = {}
    R._unload_loaded()
    t0 = time.perf_counter()
    with ResourceMonitor(2.0, default_sampler) as mon:
        if a.reuse_prepared and not prepared.exists():
            shutil.copytree(a.reuse_prepared, prepared)
        if not (prepared / "transcript.json").exists():
            R._clipper(cfg, ["prepare", str(SOURCE), "--out", str(prepared), "--start", f"{lo:.2f}", "--end",
                             f"{hi:.2f}"], out)
        if not a.reuse_prepared:
            R._clipper(cfg, ["candidates", str(prepared), "--k", str(a.pool)], out)
    timings["prepare_candidates"] = {"wall_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()}
    if a.reuse_vote:  # post-fix re-run: the same pool and the same arm-D votes (the fix cannot change them)
        votes = {int(k): int(v) for k, v in jload(Path(a.reuse_vote))["votes"].items()}
        timings["arm_D_vote"] = {"reused_from": a.reuse_vote}
    else:
        from clipcore.run_selection import run_ollama_arm
        t0 = time.perf_counter()
        with ResourceMonitor(2.0, default_sampler) as mon:
            sel = run_ollama_arm("D", "skilled", MODEL, prepared, k=a.vote_k, out_dir=out / "arm_D", pack=cfg.pack,
                                 episode="holdout", orders=cfg.orders)
        timings["arm_D_vote"] = {"wall_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()}
        R.require_ok(sel, "D")
        votes = {int(k): int(v) for k, v in (sel.settings.get("votes") or {}).items()}
    pool = jload(prepared / "candidates.json")["candidates"]
    words, sents = load_episode(prepared, aliases)
    shortlist = sorted(pool, key=lambda c: (-votes.get(c["id"], 0), -c.get("score", 0)))[:a.shortlist]
    t0 = time.perf_counter()
    with ResourceMonitor(2.0, default_sampler) as mon:
        decisions = decide(shortlist, sents, rules, aliases, EP.make_ollama_editor(MODEL), votes,
                           self_names=tuple(spec.get("self_entities", [])))
    unload(MODEL)
    timings["editorial"] = {"wall_s": round(time.perf_counter() - t0, 1), "resources": mon.summary()}
    chosen = E.choose_non_overlapping(decisions, a.n, min_gap=1.0)
    jdump(out / "selection.json", {"mode": "holdout", "holdout": hold, "pack": EP.pack_version(PACK), "rules": rules,
                                   "pool_size": len(pool), "votes": votes, "shortlist": [c["id"] for c in shortlist],
                                   "timings": timings, "decisions": decisions,
                                   "chosen": [d["candidate_id"] for d in chosen]})
    render(out, prepared, chosen, words, aliases)
    cards = finish(out, chosen, sents, aliases, spec)
    visual(out, cards)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("rerender")
    p.add_argument("--picks", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--stage", choices=["all", "finish"], default="all")
    p = sub.add_parser("holdout")
    p.add_argument("--out", required=True)
    p.add_argument("--pool", type=int, default=15)
    p.add_argument("--vote-k", type=int, default=5)
    p.add_argument("--shortlist", type=int, default=9)
    p.add_argument("--n", type=int, default=5)
    p.add_argument("--reuse-prepared", help="copy this prepared folder (transcript + candidate pool) instead of rebuilding")
    p.add_argument("--reuse-vote", help="selection.json of an earlier holdout run: reuse its arm-D votes")
    a = ap.parse_args()
    if a.mode == "rerender" and a.stage == "finish":
        spec = C.load_spec(SPEC_PATH)
        aliases = E.glossary(spec)
        _, sents = load_episode(BASE_PREPARED, aliases)
        sel = jload(Path(a.out) / "selection.json")
        chosen = [d for d in sel["decisions"] if d["status"] == "ok"]
        visual(Path(a.out), finish(Path(a.out), chosen, sents, aliases, spec))
        return
    (run_rerender if a.mode == "rerender" else run_holdout)(a)


if __name__ == "__main__":
    main()
