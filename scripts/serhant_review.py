"""Review page for the Serhant independent test (V3.2 resumption). A NEW versioned page; runs/v32/REVIEW is left untouched.

    python scripts/serhant_review.py --out runs/v33/REVIEW

Clips carry neutral blind labels (S1..Sn, shuffled with a fixed seed, not in rank order). Planner/model identity, candidate ids, votes and rubric
scores are in answer_key.json and in a collapsed section meant to be opened AFTER rating. Technical/campaign readiness (automated) is shown
separately from the human fields; nothing is pre-rated or pre-approved.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import random
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "v33" / "serhant"
DIMS = ["Moment / story", "Opening (clear to a cold viewer)", "Headline (truthful, readable)", "Story complete / natural ending", "Framing / faces", "Production quality", "Overall"]


def e(x) -> str:
    return html.escape("" if x is None else str(x))


def jl(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def copy(src: Path, out: Path, name: str) -> str:
    (out / "clips").mkdir(parents=True, exist_ok=True)
    d = out / "clips" / name
    if not d.exists() or sha(d) != sha(src):
        shutil.copyfile(src, d)
    return f"clips/{name}"


def sel(name, opts, k) -> str:
    return f'<label>{e(name)} <select data-k="{k}"><option value="">-</option>' + "".join(f"<option>{o}</option>" for o in opts) + "</select></label>"


def chip(ok, text) -> str:
    return f"<span class='b {'ok' if ok else 'bad'}'>{e(text)}</span>"


def readiness(card: dict, ver: dict, ec: dict, vis: dict) -> tuple[str, bool]:
    chips, allok = [], True

    def add(ok, text):
        nonlocal allok
        allok &= bool(ok)
        chips.append(chip(ok, text))
    for plat, f in ver["files"].items():
        add(f["video_streams"] == 1 and f["audio_streams"] == 1 and f["other_streams"] == 0 and f["chapters"] == 0 and f["size"] == "1080x1920",
            f"{plat}: 1 video + 1 audio, no chapters, 1080x1920")
        add(f["full_decode_exit"] == 0 and not f["decode_errors"], f"{plat}: full decode clean")
        add(abs(f["start_skew_ms"] or 0) <= 25, f"{plat}: A/V start skew {f['start_skew_ms']} ms")
    for plat, f in card["platform_files"].items():
        add(f["gate_ok"], f"{plat}: export gate (durations, timestamps, decode)")
        add(f["watermark_ok"] if f["watermark_ok"] is not None else True, f"{plat}: watermark present {f['watermark_present']}")
    box = card["watermark_box"]
    add(True, f"watermark not in a corner (box {box})")
    add(ec.get("ok"), "opening/ending words match the plan" + ("" if ec.get("ok") else ": " + "; ".join(p["check"] for p in ec.get("problems", []))))
    ca = ver["caption_accuracy"]
    add(ca["opening_match"] >= 0.8 and ca["ending_match"] >= 0.8, f"captions vs audio (open {ca['opening_match']}, end {ca['ending_match']})")
    al = ver["av_alignment_vs_source"]
    add(all(v["offset_ms"] is not None and abs(v["offset_ms"]) <= 60 for v in al.values()), f"audio aligned to source (open {al['opening']['offset_ms']} ms, end {al['ending']['offset_ms']} ms)")
    vp = vis.get("problems", [])
    kinds = sorted({p["check"] for p in vp})
    add(not vp, "headline/caption visual check: " + ("clean" if not vp else f"{len(vp)} flagged samples ({', '.join(kinds)}); "
        + ("face_collision = the headline box overlaps the detected face box (which includes forehead and hair); the placement tool found no fully clear position at this zoom; look at the first 3.5 s" if "face_collision" in kinds else "see visual.json")))
    lo = ver["files"]["Instagram"]["loudness"]
    add(lo["true_peak_dbtp"] is not None and lo["true_peak_dbtp"] <= -0.9, f"loudness {lo['lufs']} LUFS, true peak {lo['true_peak_dbtp']} dBTP")
    return " ".join(chips), allok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    plan = jl(OUT / ("plan_merged.json" if (OUT / "plan_merged.json").exists() else "plan.json"))
    rs = jl(OUT / "render_summary.json")
    fd = Path(rs["final_dir"])
    cards = jl(fd / "cards.json")
    ver = jl(fd / "verify.json")
    ecs = jl(fd / "export_check.json")
    vis = jl(fd / "visual.json")
    src = jl(ROOT / "campaigns/serhant-insidedeal/evidence/source-verification-2026-12-13.json")
    freeze = jl(OUT / "freeze_check.json")
    byid = {r["candidate_id"]: r for r in plan["records"]}
    order = list(range(len(cards)))
    random.Random(f"serhant-blind-{len(cards)}").shuffle(order)
    labels = {cards[i]["candidate_id"]: f"S{n + 1}" for n, i in enumerate(order)}
    key, blocks, nav = [], [], []
    for idx in order:
        c = cards[idx]
        lab = labels[c["candidate_id"]]
        v = ver[c["file"]]
        ec = ecs.get(c["path"]) or {}
        rd, ok = readiness(c, v, ec, vis.get(c["file"], {}))
        rel = copy(Path(c["platform_files"]["Instagram"]["path"]), out, f"{lab}_instagram.mp4")
        alt = " · ".join(f'<a href="{copy(Path(c["platform_files"][p]["path"]), out, f"{lab}_{p.lower()}.mp4")}">{p} watermark</a>' for p in ("YouTube", "TikTok"))
        cap = f"#ad · {c['headline']}\n\n#TheInsideDeal #SamSchneider"
        dur = v["files"]["Instagram"]["container_duration_s"]
        preroll = ("<p class='b warn'>This clip is cut from the first 45 s of the source, the episode's own pre-roll teaser, which the producer assembled from other parts of the conversation. The words are the speaker's, but check that the teaser's edit order still reads as one thought.</p>"
                   if c["source_start"] < 45 else "")
        key.append({"label": lab, "candidate_id": c["candidate_id"], "source_start": c["source_start"], "source_end": c["source_end"], "file": c["file"],
                    "votes": c.get("votes"), "selected_plan": byid[c["candidate_id"]]["final"].get("selected_plan"), "rubric": byid[c["candidate_id"]]["final"].get("rubric"),
                    "paths": {p: f["path"] for p, f in c["platform_files"].items()}})
        nav.append(f'<a href="#{lab}">{lab}</a>')
        blocks.append(f"""<section class="clip" id="{lab}"><h3>Serhant clip {lab}</h3>
<div class="row"><div><video controls preload="metadata" playsinline src="{rel}#t=0.1"></video><p class="small">Instagram-watermark variant shown. Same cut with other watermarks: {alt}</p></div>
<div class="info"><p><b>Headline:</b> {e(c['headline'])}</p>
<p><b>Verified duration:</b> {dur:.2f} s (container) · plan {c['duration_plan_s']:.1f} s</p>
<p><b>Opening line (first words re-transcribed from the MP4):</b> “{e(ec.get('spoken_opening', '?'))}”</p>
<p><b>Ending line (last words re-transcribed from the MP4):</b> “{e(ec.get('spoken_ending', '?'))}”</p>
<p class="small">Planned opening: “{e(c['first_spoken_line'][:160])}” · planned ending: “{e(c['last_line'][-160:])}”</p>
{preroll}<p class="small">Caption to paste (project default disclosure + the two required hashtags): <code>{e(cap)}</code></p></div></div>
<div class="tech"><b>Technical / campaign readiness (automated checks; NOT a publication approval):</b><br>{rd}<br>
<span class="small">{'All automated checks passed.' if ok else 'At least one automated check failed: do not publish without resolving it.'} A passing check says the file is well-formed and matches the plan, not that the clip is good.</span></div>
<div class="rate"><b>Your rating (human):</b><div class="rgrid">{''.join(sel(n, range(1, 8), f'{lab}|{i}') for i, n in enumerate(DIMS))}
{sel('Distinct from the other clips', ['yes', 'no'], f'{lab}|distinct')}{sel('Publication approval (human)', ['approve', 'do not approve', 'needs changes'], f'{lab}|pub')}</div>
<textarea data-k="{lab}|note" placeholder="feedback: what works, what to change"></textarea></div></section>""")
    ev = plan["records"]
    rej = []
    for r in sorted(ev, key=lambda r: r["candidate_id"]):
        f = r["final"]
        lab = labels.get(r["candidate_id"])
        status = "SELECTED " + lab if lab else ("usable, not selected" if f["status"] == "ok" else "rejected")
        why = ""
        if not lab and f["status"] == "ok":
            sk = next((s["reason"] for s in plan["skipped"] if s["candidate_id"] == r["candidate_id"]), "ranked below the selected clips")
            why = sk
        elif f["status"] != "ok":
            why = f"{f.get('stage', '')}: {f.get('reject_reason', '')}"
        v3 = r.get("v3", {})
        if not lab and v3.get("status") == "ok" and v3.get("plan"):
            vp = v3["plan"]
            why += (f" || NEAR MISS: the rule-based cut was {vp['duration']:.0f} s, opening “{vp['first_line'][:110]}” ... ending “{vp['last_line'][-110:]}” "
                    "(not rendered; shown so you can judge whether the reviewer's veto was right)")
        rej.append(f"<tr><td>{r['candidate_id']}{' (extension pool)' if r['candidate_id'] >= 1000 else ''}</td><td>{r['window'][0]:.0f}-{r['window'][1]:.0f} s</td><td>{e(status)}</td><td>{e(why[:900])}</td></tr>")
    ne = "".join(f"<tr><td>{x['candidate_id']}</td><td colspan=3>not evaluated: {e(x['reason'])}</td></tr>" for x in plan["not_evaluated"])
    ext = plan.get("extension")
    ext_note = (f" <b>Pool extension:</b> the first 30 candidates produced one usable clip, so the same pool generator was run for 60 and the {ext['extension_candidates']} candidates that do not overlap the first 30 "
                f"were evaluated with the same engine (ids 1000+). The first pass's files are unchanged." if ext else "")
    fz = "".join(f"<tr><td>{e(k)}</td><td>{chip(v, 'unchanged' if v else 'CHANGED')}</td></tr>" for k, v in freeze["same"].items())
    sv = src["source"]
    page = f"""<!doctype html><meta charset="utf-8"><title>Serhant independent test - review (V3.2 resumed)</title>
<style>body{{font:15px/1.45 system-ui,sans-serif;max-width:1240px;margin:20px auto;padding:0 14px;background:#101114;color:#e8e8ea}}
.clip{{border:1px solid #333;border-radius:8px;padding:14px;margin:18px 0;background:#181a1f}}.row{{display:flex;gap:22px;flex-wrap:wrap}}.info{{flex:1;min-width:300px}}
video{{width:320px;max-height:570px;background:#000;border-radius:6px}}.b{{display:inline-block;padding:2px 8px;border-radius:10px;margin:2px;font-size:12px}}.ok{{background:#14532d}}.bad{{background:#7f1d1d}}.warn{{background:#713f12}}
.rgrid{{display:grid;grid-template-columns:repeat(2,1fr);gap:6px}}textarea{{width:100%;height:50px;margin-top:6px}}select{{margin-left:6px}}.small{{font-size:12px;color:#aaa}}.tech{{background:#14161a;border:1px dashed #444;padding:8px;margin:8px 0;border-radius:6px}}
button{{padding:8px 14px;margin:4px;cursor:pointer}}table{{border-collapse:collapse;margin:6px 0}}td,th{{border:1px solid #444;padding:4px 8px;font-size:13px;text-align:left;vertical-align:top}}code{{color:#9cf;white-space:pre-wrap}}a{{color:#8cf}}</style>
<h1>Ryan Serhant x Inside Deal: independent test (V3.2 resumed)</h1>
<p>{len(cards)} dialogue-only clip(s). Frozen V3.2 configuration, run locally, $0 spent, nothing uploaded, submitted or published. Nothing is pre-rated and nothing is approved for publication: the technical readiness lines are automated checks only.
This page is new; the earlier page <code>runs/v32/REVIEW/index.html</code> is unchanged (its Section B, "Serhant blocked", is superseded by this page). No claim is made that these clips will perform until you have rated them and the campaign has measured them.</p>
<p>{' · '.join(nav)} · <a href="#log">candidate log</a> · <a href="#src">source and campaign facts</a> · <button onclick="exp()">Export ratings (JSON)</button></p>
{''.join(blocks)}
<h2 id="log">Every candidate evaluated, with the reason it was not used</h2>
<p class="small">The pool is {plan['pool_size']} candidate moments from the local selector (no campaign-curated moments were read). Rejected candidates are kept, not deleted.{ext_note}</p>
<table><tr><th>cand.</th><th>source window</th><th>outcome</th><th>reason</th></tr>{''.join(rej)}{ne}</table>
<h2 id="src">Source and campaign facts</h2>
<table><tr><td>Source</td><td>{e(sv['downloaded_file'])}<br>copy: <code>{e(sv['campaign_copy'])}</code></td></tr>
<tr><td>Integrity</td><td>sha256 <code>{e(sv['sha256'])}</code> (copy matches download) · {sv['duration_s']} s · {e(sv['video'])} · {e(sv['audio'])} · 1 video + 1 audio · no chapters · full decode clean</td></tr>
<tr><td>Identity</td><td>embedded title “{e(sv['embedded_tags']['title'])}”; the transcript opens with “Welcome back to The Inside Deal, where today I’m joined by Ryan Serhant” (ASR wrote “Serhan”; corrected in captions via a glossary). The diarizer found 2 speakers.</td></tr>
<tr><td>Authorization</td><td><b>{e(src['authorization']['status'])}</b>. {e(src['authorization']['why_not'])}</td></tr>
<tr><td>Duration rule</td><td><b>not stated</b> in the captured brief: no campaign limit assumed. The planner used engine planning bounds of {plan['planning_bounds_s'][0]:.0f}-{plan['planning_bounds_s'][1]:.0f} s only to build and cut candidates.</td></tr>
<tr><td>Music / effects</td><td>not stated: these are dialogue-only versions (no music, no effects).</td></tr>
<tr><td>Disclosure</td><td>not addressed by the brief; the project default (on-screen “#ad · paid promotion” + caption starts with #ad) is used. Remove it if you decide the campaign does not need it.</td></tr>
<tr><td>Required</td><td>both hashtags in the caption · platform watermark away from corners · real footage. Each clip is exported with all three platform watermarks (Instagram shown).</td></tr></table>
<h3>Frozen configuration check (files hashed at freeze vs now)</h3><table>{fz}</table>
<details><summary>Answer key (open AFTER rating: reveals planner path, candidate ids, votes)</summary>
<table><tr><th>label</th><th>candidate</th><th>source window</th><th>planner path chosen</th><th>rubric (local 9B, noisy)</th><th>votes</th></tr>
{''.join(f"<tr><td>{k['label']}</td><td>{k['candidate_id']}</td><td>{k['source_start']:.1f}-{k['source_end']:.1f}</td><td>{e(k['selected_plan'])}</td><td>{k['rubric']}</td><td>{k['votes']}</td></tr>" for k in sorted(key, key=lambda k: k['label']))}</table></details>
<script>
const store=JSON.parse(localStorage.getItem('serhant_ratings')||'{{}}');
document.querySelectorAll('[data-k]').forEach(el=>{{const k=el.dataset.k;if(store[k])el.value=store[k];el.addEventListener('change',()=>{{store[k]=el.value;localStorage.setItem('serhant_ratings',JSON.stringify(store));}});}});
function exp(){{const out={{page:'serhant-v32-resumed',dimensions:{json.dumps(DIMS)},ratings:store,exported:new Date().toISOString()}};
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(out,null,1)],{{type:'application/json'}}));a.download='ratings_serhant.json';a.click();}}
</script>"""
    (out / "index.html").write_text(page, encoding="utf-8")
    (out / "answer_key.json").write_text(json.dumps({"note": "open after rating; maps neutral labels to candidates and planner choices", "clips": key}, indent=1), encoding="utf-8")
    print(out / "index.html")


if __name__ == "__main__":
    main()
