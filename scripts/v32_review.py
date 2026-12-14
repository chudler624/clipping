"""Consolidated local review page for engine V3.2: A editorial regression, B independent Serhant clips (blocked), C audio comparisons.

    python scripts/v32_review.py --out runs/v32/REVIEW
Videos are copied next to the page (clips/); the page is self-contained apart from them. Ratings live in the browser and export as JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "runs"
LABEL = "Experimental audio - not cleared for campaign submission."
AUDIO_DIMS = ["Dialogue clarity", "Music suitability", "Sound-effect suitability", "Emotional impact", "Professional production quality", "Overall engagement"]
CLIP_DIMS = ["Moment / story", "Opening", "Headline", "Story complete / ending", "Framing", "Overall"]


def e(x) -> str:
    return html.escape("" if x is None else str(x))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copy(src: Path, out: Path, name: str) -> str:
    (out / "clips").mkdir(parents=True, exist_ok=True)
    d = out / "clips" / name
    if not d.exists() or sha(d) != sha(src):
        shutil.copyfile(src, d)
    return f"clips/{name}"


def jl(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def sel(name: str, opts, k: str) -> str:
    return f'<label>{e(name)} <select data-k="{k}"><option value="">-</option>' + "".join(f"<option>{o}</option>" for o in opts) + "</select></label>"


def clip_ratings(cid: str) -> str:
    return ('<div class="rate"><div class="rgrid">' + "".join(sel(n, range(1, 8), f"{cid}|{i}") for i, n in enumerate(CLIP_DIMS)) +
            sel("Would publish as-is (human approval)", ["yes", "no"], f"{cid}|pub") + f'</div><textarea data-k="{cid}|note" placeholder="notes / feedback"></textarea></div>')


def audio_ratings(cid: str) -> str:
    return ('<div class="rate"><div class="rgrid">' + "".join(sel(n, range(1, 8), f"{cid}|{i}") for i, n in enumerate(AUDIO_DIMS)) +
            sel("Audio treatment is distracting", ["yes", "no"], f"{cid}|dist") + f'</div><textarea data-k="{cid}|note" placeholder="what did you hear?"></textarea></div>')


def vid(rel: str, extra: str = "") -> str:
    return f'<video controls preload="metadata" playsinline src="{rel}"></video>{extra}'


def checks_row(path: str, ec: dict) -> str:
    r = ec.get(path) or {}
    bad = [p["check"] for p in r.get("problems", [])]
    return (f"<p class='small'>exported opening (re-transcribed from the MP4): “{e(r.get('spoken_opening', '?'))}”<br>exported ending: “{e(r.get('spoken_ending', '?'))}”<br>"
            f"verified duration {r.get('duration_s', '?')} s · first face at {r.get('first_face_at_s')} s · "
            + (f"<span class='b bad'>boundary problems: {e(', '.join(bad))}</span>" if bad else "<span class='b ok'>no boundary problems found</span>") + "</p>")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "img").mkdir(exist_ok=True)
    shutil.copyfile(R / "v32/hl_compare.png", out / "img/headline_before_after.png")
    ec = {**jl(R / "v32/export_check_existing.json"), **jl(R / "v32/export_check_A.json")}
    cmp_ = jl(R / "v32/compare/compare.json")
    rerule = jl(R / "v32/rerule/rerule.json")
    audio = jl(R / "v32/audio/audio_results.json")
    vis_before = jl(R / "v31/preset_ab/visual.json")
    vis_after = jl(R / "v32/headline_burned/visual.json")
    pb = lambda v: [p["check"] for r in v.values() for p in r["problems"]]

    # ---------------- Section A
    refs = [("A1", "Burned $10M: original V3 cut (preferred reference)", R / "v3/fresh/final/01_burned-10m-of-16m-seed.mp4",
             "31.2 s. Ends with the speaker taking responsibility. Kept as the preferred cut; the headline sits over the speaker's eyes in this export."),
            ("A2", "Burned $10M: shorter V3.1 recut (NOT preferred)", R / "v31/render/r1/final/01_burned-10-million-found-one-last-chance.mp4",
             "25.2 s. The card said it ended on 'taking responsibility', but the exported file stops after 'one attempt left': the renderer re-snapped the planned end 1.3 s earlier, and the planner's own end already sat after 'And frankly,' inside a sentence."),
            ("A3", "Burned $10M: original cut, headline moved off the eyes (V3.2 render)", R / "v32/headline_burned/final/01_burned-10m-of-16m-seed.mp4",
             "Same story as A1, exported with the planned times honoured and the headline moved by the placement check (one compact line at 38 pt instead of two lines at 60 pt)."),
            ("A4", "Exit money: 23.3 s ending-first recut (positive reference, not a Higgsfield candidate)", R / "v31/render/r2/final/01_how-i-spent-a-million-on-family-homes.mp4",
             "Ends on 'it's just part of the culture to give back'. Below Higgsfield's 30 s minimum; kept for campaigns with shorter ranges.")]
    parts_a = []
    for cid, title, p, note in refs:
        rel = copy(p, out, f"{cid}.mp4")
        parts_a.append(f'<section class="clip" id="{cid}"><h3>{e(cid)} · {e(title)}</h3><p class="small">{e(note)}</p>{vid(rel, checks_row(str(p), ec))}{clip_ratings(cid)}</section>')
    plan_tables = ""
    for x in cmp_["results"]:
        rows = ""
        for p in x["plans"]:
            sc = sum(p["scores"].get(k, 0) * w for k, w in cmp_["weights"].items()) / (sum(cmp_["weights"].values()) * 5)
            rows += (f"<tr><td>{e(p['name'])}</td><td>{p['duration_s']}</td><td>{sc:.2f}</td><td>{e(', '.join(p['hard_problems']) or '-')}</td>"
                     f"<td>{e(p['last_line'][-70:])}</td><td>{e(p['weakest'][:110])}</td></tr>")
        notes = "".join(f"<li><b>{e(k)}</b>: selected <code>{e(x[k]['selected'])}</code>"
                        + (f" · {e(x[k]['regression_note']['verdict'])}" if x[k].get("regression_note") else "") + "</li>"
                        for k in ("selection_higgsfield_30_60", "selection_no_limit"))
        plan_tables += (f"<h4>{e(x['id'])}: {e(x['headline'])}</h4><p class='small'>protected reference: {e(x['protected'] or 'none')} ({e(x['protected_why'])})</p>"
                        f"<table><tr><th>plan</th><th>s</th><th>rubric</th><th>hard problems</th><th>ends</th><th>weakest (reviewer)</th></tr>{rows}</table><ul>{notes}</ul>")
    rr = "".join(f"<tr><td>{e(r['fixture'][:48])}</td><td>{e(r['old']['status'])}/{e(r['old']['stage'])} {r['old']['duration_s'] or ''}</td>"
                 f"<td>{e(r['new']['status'])}/{e(r['new']['stage'])} {r['new']['duration_s'] or ''}</td><td>{'CHANGED' if r['changed'] else ''}</td></tr>" for r in rerule["rows"])
    sec_a = f"""<h2 id="A">A Editorial regression checks</h2>
<p>Two contrasting references: the original Burned cut (preferred over its shorter recut) and the exit-money recut (a clear improvement). No timestamps are in the planning logic.</p>
{''.join(parts_a)}
<h3>Headline placement (rendered frames, not geometry)</h3>
<p>Left: V3 render, 2 s: headline over the eyes. Middle/right: V3.2 render at 0.5 s and 2.0 s: headline above the eyes, eyes and mouth clear; it now sits on the forehead and is smaller (38 pt). Automated check: face collision samples before <b>{e(len([c for c in pb(vis_before) if c == 'face_collision']))}</b>
(one moment sampled) -> after <b>{e(len([c for c in pb(vis_after) if c == 'face_collision']))}</b> (eight moments across the 3.5 s display). Whether the smaller headline still reads as strong enough is your call.</p>
<img src="img/headline_before_after.png" style="max-width:1080px;width:100%">
<h3>Competing plans (existing / ending-first / alternative boundaries)</h3>
<p class="small">Rubric scores come from a 9B local model reading only headline and transcript; differences below about 0.1 are noise. Plans with a boundary defect or outside the campaign range are excluded, never chosen for being short.
An approved cut is replaced only by a plan at least 0.10 better.</p>{plan_tables}
<h3>V3.1 ending-first planner after the sentence-end fix (same stored model answers, re-cut)</h3>
<table><tr><th>fixture</th><th>before fix</th><th>after fix</th><th></th></tr>{rr}</table>
<p class="small">The Burned story is now cut at a sentence end (31.4 s, ends “...wrong things.”); the cold-viewer reviewer still vetoed its opening (“so what happened when we launched?”). Treat that veto as a hypothesis.</p>"""

    # ---------------- Section B
    sec_b = """<h2 id="B">B Ryan Serhant independent clips: BLOCKED (no authorised source)</h2>
<div class="clip"><p><b>No Serhant clip was generated.</b> The campaign gives no source file or link: the public page shows no brief, and the owner's screenshots show a brief box, a Google Doc
and three watermark images only. Public availability on YouTube is not authorisation, no download tool is installed, and nothing else was substituted. The configuration is frozen (see FREEZE) so the test can run as soon as a source exists.</p>
<table><tr><th>Needed from the owner (one of)</th></tr>
<tr><td>1. The Inside Deal episode with Ryan Serhant and Sam Schneider as a video file placed in <code>campaigns/serhant-insidedeal/source/</code>, with where it came from (campaign-provided link, or an official download you are authorised to use).</td></tr>
<tr><td>2. Or the exact episode URL plus the campaign's statement (Google Doc line, Discord message or campaign chat) that clippers may use that source, and permission to fetch it by a named official method.</td></tr>
<tr><td>3. Or, if the Google Doc contains a source/footage link, the Google Doc link itself (it is not in the captured records).</td></tr></table>
<table><tr><th>Campaign requirement</th><th>Status</th></tr>
<tr><td>$1.25 per 1,000 valid views, min 2,000 views ($2.50), max $400 per clip</td><td>confirmed (owner screenshots 2026-12-12, public page 2026-12-13)</td></tr>
<tr><td>Correct platform watermark for the whole video, away from corners</td><td>confirmed; 3 watermarks mapped and stored</td></tr>
<tr><td>Caption includes #TheInsideDeal and #SamSchneider</td><td>confirmed</td></tr>
<tr><td>Real campaign footage, organic views, engagement at least 0.8%, 40% Tier-1 views (Instagram)</td><td>confirmed</td></tr>
<tr><td>Minimum / maximum clip duration</td><td><b>not stated</b>: Higgsfield's 30-60 s does not apply; no range is assumed</td></tr>
<tr><td>Music and sound effects</td><td><b>not stated</b>: not permitted or forbidden; permission unconfirmed</td></tr>
<tr><td>Disclosure, caption style, editing restrictions, source file</td><td><b>not stated / not provided</b></td></tr>
<tr><td>Budget</td><td>public page 2026-12-13: $1,661 of $5,000 left, 120 creators (2026-12-12 screenshots: $3,867, 71): the budget is being used quickly</td></tr></table>
<p class="small">Rating fields for Serhant clips are not shown because there are no clips; nothing here is a result.</p></div>"""

    # ---------------- Section C
    groups = []
    for st in audio:
        vs = [("A", "Clean podcast (control)", st["control"]), ("B", "Music", st["B"]), ("C", "Music + effects", st["C"])]
        items = []
        for key, nm, d in vs:
            rel = copy(Path(d["path"]), out, f"{st['id']}_{key}.mp4")
            items.append({"key": key, "name": nm, "rel": rel})
        eff = ", ".join(f"{x['kind']} at {x['t']} s ({x['gain_db']} dB)" for x in st["effects"]) or "none"
        tech = (f"<table class='small'><tr><th>loudness (LUFS)</th><th>true peak</th><th>video stream identical to control</th><th>audio timestamps</th><th>duration</th></tr>"
                + "".join(f"<tr><td>{d['loudness']['I'] if 'loudness' in d and 'I' in d['loudness'] else d['loudness']['I']}</td><td>{d['loudness']['TP']}</td>"
                          f"<td>{'-' if k == 'A' else e(d.get('video_md5_equals_control'))}</td><td>{'regular' if d['audio_packets']['ok'] else 'irregular (' + str(d['audio_packets']['n_irregular']) + ' gaps; pre-V3 render, inaudible per earlier check)'}</td><td>{d['duration_s']}</td></tr>"
                          for k, nm, d in vs) + "</table>")
        groups.append({"id": st["id"], "title": st["title"], "preset": st["preset"], "asset": st["asset"], "start": st["music_start_s"], "effects": eff, "stem": st["music_stem_lufs_ducked"],
                       "ctrl": st["control"]["loudness"]["I"], "items": items, "tech": tech})
    gjson = json.dumps([{"id": g["id"], "items": g["items"]} for g in groups])
    blocks = ""
    for g in groups:
        blocks += (f'<section class="clip" id="C_{g["id"]}" data-story="{g["id"]}"><h3>{e(g["title"])}</h3><p class="b warn">{e(LABEL)}</p>'
                   f'<p class="small">Preset <code>{e(g["preset"])}</code> · music <code>{e(g["asset"])}</code> from {g["start"]} s (CC0) · ducked music stem {g["stem"]} LUFS vs dialogue {g["ctrl"]} LUFS · effects (version 3 only): {e(g["effects"])}. '
                   f'Same video stream in all three; only the audio differs. Order is shuffled; reveal the key after rating.</p>'
                   f'<div class="ba" id="slot_{g["id"]}"></div>'
                   f'<details><summary>Technical measurements and answer key</summary><div id="key_{g["id"]}"></div>{g["tech"]}</details></section>')
    sec_c = f"""<h2 id="C">C Audio production comparisons</h2>
<p><b>{e(LABEL)}</b> The music is CC0 with a documented rights record, but the campaigns have not confirmed that music or effects are allowed. Technical measurements are not a substitute for listening: the assistant did not listen to any of these files.
Rate each version on its own, then pick your preferred version per story.</p>{blocks}"""

    gj_lines = json.dumps(AUDIO_DIMS)
    page = f"""<!doctype html><meta charset="utf-8"><title>Engine V3.2 review</title>
<style>body{{font:15px/1.45 system-ui,sans-serif;max-width:1240px;margin:20px auto;padding:0 14px;background:#101114;color:#e8e8ea}}
.clip{{border:1px solid #333;border-radius:8px;padding:14px;margin:18px 0;background:#181a1f}}.ba{{display:flex;gap:22px;flex-wrap:wrap}}.ba>div{{max-width:360px}}
video{{width:320px;max-height:570px;background:#000;border-radius:6px}}.b{{display:inline-block;padding:2px 8px;border-radius:10px;margin:2px;font-size:12px}}.ok{{background:#14532d}}.bad{{background:#7f1d1d}}.warn{{background:#713f12}}
.rgrid{{display:grid;grid-template-columns:repeat(2,1fr);gap:6px}}textarea{{width:100%;height:42px;margin-top:6px}}select{{margin-left:6px}}.small{{font-size:12px;color:#aaa}}
button{{padding:8px 14px;margin:4px;cursor:pointer}}table{{border-collapse:collapse;margin:6px 0}}td,th{{border:1px solid #444;padding:4px 8px;font-size:13px;text-align:left;vertical-align:top}}h1,h2{{margin-top:30px}}code{{color:#9cf}}</style>
<h1>Clipping engine V3.2: regression, independent test status, audio experiments</h1>
<p>Nothing is pre-rated and nothing is approved for publication. No claim is made that any change improves creative performance until you have rated these.
<a href="#A">A editorial regression</a> · <a href="#B">B Serhant clips (blocked)</a> · <a href="#C">C audio comparisons</a>
<button onclick="exp()">Export ratings (JSON)</button></p>
{sec_a}{sec_b}{sec_c}
<script>
const store=JSON.parse(localStorage.getItem('v32_ratings')||'{{}}');const G={gjson};const DIMS={gj_lines};
let order=JSON.parse(localStorage.getItem('v32_order')||'null');
if(!order){{order={{}};G.forEach(g=>{{const a=g.items.map((_,i)=>i);for(let i=a.length-1;i>0;i--){{const j=Math.floor(Math.random()*(i+1));[a[i],a[j]]=[a[j],a[i]];}}order[g.id]=a;}});localStorage.setItem('v32_order',JSON.stringify(order));}}
function sel(name,opts,k){{return '<label>'+name+' <select data-k="'+k+'"><option value="">-</option>'+opts.map(o=>'<option>'+o+'</option>').join('')+'</select></label>';}}
G.forEach(g=>{{const slot=document.getElementById('slot_'+g.id);const key=document.getElementById('key_'+g.id);let kt='<ul>';
 order[g.id].forEach((idx,pos)=>{{const it=g.items[idx];const cid='audio_'+g.id+'_v'+(pos+1);
  slot.insertAdjacentHTML('beforeend','<div><b>Version '+(pos+1)+'</b><br><video controls preload="metadata" playsinline src="'+it.rel+'"></video><div class="rate"><div class="rgrid">'+
   DIMS.map((n,i)=>sel(n,[1,2,3,4,5,6,7],cid+'|'+i)).join('')+sel('Audio treatment is distracting',['yes','no'],cid+'|dist')+'</div><textarea data-k="'+cid+'|note" placeholder="what did you hear?"></textarea></div></div>');
  kt+='<li>Version '+(pos+1)+' = '+it.name+' ('+it.key+')</li>';}});
 slot.insertAdjacentHTML('afterend','<div class="rate">'+sel('Preferred version',[1,2,3],'audio_'+g.id+'|pref')+'<textarea data-k="audio_'+g.id+'|story_note" placeholder="overall notes on this story"></textarea></div>');
 key.innerHTML=kt+'</ul>';}});
document.querySelectorAll('[data-k]').forEach(e=>{{const k=e.dataset.k;if(store[k])e.value=store[k];e.addEventListener('change',()=>{{store[k]=e.value;localStorage.setItem('v32_ratings',JSON.stringify(store));}});}});
function exp(){{const out={{order:order,ratings:store,labels:{json.dumps(LABEL)},exported:new Date().toISOString()}};
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(out,null,1)],{{type:'application/json'}}));a.download='ratings_v32.json';a.click();}}
</script>"""
    (out / "index.html").write_text(page, encoding="utf-8")
    print(out / "index.html")


if __name__ == "__main__":
    main()
