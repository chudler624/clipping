"""Builds the owner's review folder for the exploratory Higgsfield clips and the post-selection comparison.

Run only AFTER the five clips are final. This is the only script that opens the 23 campaign-suggested moments
(reference-isolated/suggested_moments.json); selection, candidate generation and rendering never read them.

Writes <root>/REVIEW/: the five MP4s (copied), index.html, REVIEW.md, comparison.json.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EP = "hf20vc"
MOMENTS = ROOT / "campaigns" / "higgsfield-20vc" / "reference-isolated" / "suggested_moments.json"
RUBRIC_ORDER = ["hook", "comprehension", "coherence", "curiosity", "emotion", "audience", "specificity", "payoff",
                "context", "truthfulness", "shareability", "transformation"]


def mmss(s: float) -> str:
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def overlap_s(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def spoken_opening(srt: Path, n_words: int = 16) -> str:
    t = srt.read_text(encoding="utf-8")
    body = " ".join(re.sub(r"\d+\n[\d:,]+ --> [\d:,]+\n", "", t).split())
    return " ".join(body.split()[:n_words]) + " ..."


def compare(clips: list[dict], pool: list[dict], picks_votes: dict[int, int]) -> dict:
    ref = json.loads(MOMENTS.read_text(encoding="utf-8"))["moments"]
    rows, covered = [], set()
    for c in clips:
        hits = []
        for m in ref:
            ov = sum(overlap_s(c["start"], c["end"], s["start_s"], s["end_s"]) for s in m["segments"])
            mlen = sum(s["end_s"] - s["start_s"] for s in m["segments"])
            if ov > 0:
                hits.append({"campaign_moment": m["n"], "category": m["category"], "suggested_hook": m["suggested_hook"],
                             "overlap_s": round(ov, 1), "share_of_clip": round(ov / (c["end"] - c["start"]), 2),
                             "share_of_campaign_moment": round(ov / mlen, 2)})
                covered.add(m["n"])
        rows.append({"clip": c["n"], "start": c["start"], "end": c["end"], "overlaps": hits})
    pool_rows = []
    for m in ref:
        best, best_id = 0.0, None
        for cand in pool:
            ov = sum(overlap_s(cand["start"], cand["end"], s["start_s"], s["end_s"]) for s in m["segments"])
            mlen = sum(s["end_s"] - s["start_s"] for s in m["segments"])
            if ov / mlen > best:
                best, best_id = ov / mlen, cand["id"]
        in_pool = best >= 0.5
        pool_rows.append({"campaign_moment": m["n"], "category": m["category"], "suggested_hook": m["suggested_hook"],
                          "in_candidate_pool_30": in_pool, "best_pool_id": best_id if in_pool else None,
                          "best_pool_coverage": round(best, 2), "votes_of_that_candidate": picks_votes.get(best_id, 0) if in_pool else None})
    return {"clip_overlaps": rows, "campaign_moments_overlapped_by_a_selected_clip": sorted(covered),
            "clips_with_no_overlap": [r["clip"] for r in rows if not r["overlaps"]],
            "campaign_moments_vs_pool": pool_rows,
            "note": "Overlap is not quality or virality; selections were final before this file was read."}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="runs/explore-hf")
    a = ap.parse_args()
    root = (ROOT / a.root) if not Path(a.root).is_absolute() else Path(a.root)
    base = root / EP
    prod = base / "production"
    plan = json.loads((base / "production_plan.json").read_text(encoding="utf-8"))
    ver = json.loads((prod / "verification.json").read_text(encoding="utf-8"))
    sel = json.loads((base / "arm_D" / "selection_D.json").read_text(encoding="utf-8"))
    cands = json.loads((base / "prepared" / "candidates.json").read_text(encoding="utf-8"))["candidates"]
    timings = json.loads((base / "timings.json").read_text(encoding="utf-8"))
    rtime = json.loads((prod / "render_timing.json").read_text(encoding="utf-8"))
    issues = json.loads((base / "known_issues.json").read_text(encoding="utf-8"))
    picks = {p["id"]: p for p in sel["picks"]}
    votes = {int(k): v for k, v in sel["settings"]["votes"].items()}

    out = root / "REVIEW"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    cards, clip_rows = [], []
    for v in ver:
        n = v["n"]
        src = Path(v["file"])
        name = f"{n:02d}_{src.stem.split('_', 1)[1].rstrip('-')}.mp4"
        shutil.copy2(src, out / name)
        p = picks[v["pick_id"]]
        srt = next((prod / "ep" / "clips").glob(f"{n:02d}_*.srt"))
        scores = {k: p["rubric"][k]["score"] for k in RUBRIC_ORDER if k in p["rubric"]}
        clip_rows.append({"n": n, "start": v["source_start_s"], "end": v["source_end_s"]})
        wm = v["watermark"]
        card = {
            "n": n, "file": name, "path": str((out / name).resolve()), "duration_s": v["duration_s"],
            "source": f"{mmss(v['source_start_s'])} to {mmss(v['source_end_s'])} ({v['source_start_s']}s to {v['source_end_s']}s)",
            "spoken_opening": spoken_opening(srt), "hook": v["hook"], "pick_id": v["pick_id"], "votes": f"{p.get('votes', '?')} of 5 orders",
            "model_reason": p["reason"], "model_window": v["model_window"], "boundary_note": v["boundary_note"],
            "rubric": scores, "rubric_note": "Model-reported rubric scores with quotes; an AI score is not a probability of virality.",
            "checks": {
                "duration_30_60": "pass" if not v["duration_problems"] else v["duration_problems"],
                "watermark_frames": f"{wm['present_frames']}/{wm['frames']} sampled frames, lowest match {wm['min_ratio']}",
                "watermark_not_in_platform_corner": not v["watermark_in_corner"],
                "face_overlaps_watermark_at_s": v["face_overlaps_watermark_at_s"] or "none",
                "face_inside_hook_zone_at_s": v["face_in_hook_zone_at_s"] or "none",
                "loudness": f"{v['loudness']['integrated_lufs']} LUFS, true peak {v['loudness']['true_peak_dbtp']} dBTP",
                "caption_vs_independent_asr": f"{v['asr_check']['word_agreement']:.1%} word agreement",
                "caption_tag_check": "pass" if not v["caption_check"]["instagram"] and not v["caption_check"]["youtube_desc"] else v["caption_check"],
            },
            "known_issues": issues[str(n)], "instagram_caption": v["instagram_caption"],
            "youtube_title": v["youtube_title"], "youtube_description": v["youtube_description"],
        }
        cards.append(card)

    comp = compare(clip_rows, cands, votes)
    (out / "comparison.json").write_text(json.dumps(comp, indent=1), encoding="utf-8")
    (out / "cards.json").write_text(json.dumps(cards, indent=1), encoding="utf-8")

    # ---- REVIEW.md
    md = ["# Higgsfield x 20VC: five exploratory clips (owner review)", "",
          "Exploratory production test, NOT the formal benchmark. Nothing has been posted or submitted.",
          "Watch the MP4s in this folder; open `index.html` for players with all details side by side.", ""]
    for c in cards:
        md += [f"## Clip {c['n']}: {c['hook']}", "", f"- File: `{c['file']}` ({c['duration_s']} s)  \n- Full path: `{c['path']}`",
               f"- Source: {c['source']}", f"- Spoken opening: \"{c['spoken_opening']}\"", f"- On-screen hook: **{c['hook']}**",
               f"- Why selected: gpt-oss:20b skilled arm, chosen in {c['votes']}; model said: \"{c['model_reason']}\". "
               f"Editorial boundary check: {c['boundary_note']}",
               "- Rubric (model-reported, 1-5): " + ", ".join(f"{k} {s}" for k, s in c["rubric"].items()),
               "- Checks: " + "; ".join(f"{k}: {v}" for k, v in c["checks"].items()),
               "- Known issues:"] + [f"  - {i}" for i in c["known_issues"]] + [
               "", "Instagram caption:", "", "```", c["instagram_caption"], "```", "", f"YouTube title: {c['youtube_title']}", "",
               "YouTube description:", "", "```", c["youtube_description"], "```", ""]
    (out / "REVIEW.md").write_text("\n".join(md), encoding="utf-8")

    # ---- index.html
    def esc(x):
        return html.escape(str(x))
    parts = ["<!doctype html><meta charset=utf-8><title>Higgsfield x 20VC: five exploratory clips</title>",
             "<style>body{font:15px/1.45 system-ui;margin:24px;max-width:1500px;background:#111;color:#eee}"
             ".card{display:flex;gap:24px;margin:0 0 36px;padding:18px;background:#1b1b1b;border-radius:10px}"
             "video{height:640px;border-radius:8px;background:#000}h2{margin:0 0 6px}small,.dim{color:#9aa}"
             "pre{white-space:pre-wrap;background:#0d0d0d;padding:8px;border-radius:6px}td,th{padding:2px 10px 2px 0;text-align:left;vertical-align:top}"
             "li{margin:2px 0}.warn{color:#ffcc66}</style>",
             "<h1>Higgsfield x 20VC: five exploratory clips</h1>",
             "<p class=dim>Exploratory production test, not the formal benchmark. Nothing posted or submitted. "
             "Your reactions here are not part of the pilot dataset.</p>"]
    for c in cards:
        parts.append("<div class=card>")
        parts.append(f"<video controls preload=metadata src='{esc(c['file'])}'></video><div>")
        parts.append(f"<h2>Clip {c['n']}: {esc(c['hook'])}</h2><div class=dim>{esc(c['file'])} · {c['duration_s']} s · source {esc(c['source'])}</div>")
        parts.append(f"<p><b>Spoken opening:</b> &ldquo;{esc(c['spoken_opening'])}&rdquo;</p>")
        parts.append(f"<p><b>Why selected:</b> gpt-oss:20b skilled arm, chosen in {esc(c['votes'])}. Model said: &ldquo;{esc(c['model_reason'])}&rdquo;<br>"
                     f"<b>Editorial boundary check:</b> {esc(c['boundary_note'])}</p>")
        parts.append("<p><b>Rubric (model-reported, 1-5):</b> " + ", ".join(f"{esc(k)} {s}" for k, s in c["rubric"].items()) +
                     f"<br><small>{esc(c['rubric_note'])}</small></p>")
        parts.append("<table>" + "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in c["checks"].items()) + "</table>")
        parts.append("<p class=warn><b>Known issues</b></p><ul>" + "".join(f"<li>{esc(i)}</li>" for i in c["known_issues"]) + "</ul>")
        parts.append(f"<p><b>Instagram caption</b></p><pre>{esc(c['instagram_caption'])}</pre>")
        parts.append(f"<p><b>YouTube title:</b> {esc(c['youtube_title'])}</p><p><b>YouTube description</b></p><pre>{esc(c['youtube_description'])}</pre>")
        parts.append(f"<p class=dim>{esc(c['path'])}</p></div></div>")
    (out / "index.html").write_text("\n".join(parts), encoding="utf-8")

    run = {"timings_s": timings, "render_s": rtime["wall_s"], "render_resources": rtime["resources"]}
    (out / "run_summary.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
    print("review folder:", out)
    print("overlaps:", json.dumps({r["clip"]: [(h["campaign_moment"], h["overlap_s"]) for h in r["overlaps"]] for r in comp["clip_overlaps"]}))
    print("campaign moments overlapped:", comp["campaign_moments_overlapped_by_a_selected_clip"])
    print("campaign moments in pool of 30:", [r["campaign_moment"] for r in comp["campaign_moments_vs_pool"] if r["in_candidate_pool_30"]])


if __name__ == "__main__":
    main()
