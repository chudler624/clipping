"""Consolidated local review page for engine v3.1.

 1  Targeted before/after (V3 export vs V3.1 editorial decision, with the structured contract and the independent review)
 2  Diagnostic renders (short-form stories the campaign minimum rejects; NOT for Higgsfield) with rating fields
 3  Production correction (same V3 cut, v3 preset vs v3.1 preset)
 4  Independent episode (none available) and audio comparison (deferred): exact requirements
 5  Duplicate / overlap report, known remaining issues

    python scripts/v31_review.py --plan runs/v31/plan5 --render runs/v31/render --ab runs/v31/preset_ab --overlap runs/v31/overlap_v3_fresh.json --out runs/v31/REVIEW
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIMS = ["Moment / story", "Opening", "Headline matches content", "Story complete / ending", "Captions", "Framing", "Audio", "Overall"]


def e(x) -> str:
    return html.escape("" if x is None else str(x))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copy(src: Path, dst_dir: Path, name: str) -> str:
    dst_dir.mkdir(parents=True, exist_ok=True)
    d = dst_dir / name
    if not d.exists() or sha(d) != sha(src):
        shutil.copyfile(src, d)
    return f"clips/{name}"


def rating_fields(cid: str) -> str:
    rows = "".join(f'<label>{i + 1}. {e(n)} <select data-k="{cid}|{i}"><option value="">-</option>' +
                   "".join(f"<option>{v}</option>" for v in range(1, 8)) + "</select></label>" for i, n in enumerate(DIMS))
    return (f'<div class="rate"><b>Your ratings (1 = very poor, 4 = acceptable, 7 = excellent):</b><div class="rgrid">{rows}'
            f'<label>9. Would publish as-is <select data-k="{cid}|9"><option value="">-</option><option>yes</option><option>no</option></select></label></div>'
            f'<textarea data-k="{cid}|note" placeholder="notes / feedback"></textarea></div>')


def contract_html(c: dict) -> str:
    if not c or not c.get("central_story"):
        return f"<p class='small'>No contract: {e((c or {}).get('reject_reason'))}</p>"
    rows = [("Central story", c["central_story"]), ("Audience / reason to watch", f"{c['audience']} / {c['reason_to_watch']}"),
            ("Headline promise", c["headline_promise"]), ("Opening line", c["opening_line"]), ("Opening context", c["opening_context"]),
            ("Main payoff", c["main_payoff"]), ("Concluding statement", c["concluding_statement"]),
            ("Proposed duration", f"{c['proposed_duration_s']} s" if c.get("proposed_duration_s") else "-"),
            ("Qualifications", "; ".join(c.get("qualifications") or []) or "none"),
            ("Why material before the payoff", c["why_material_before_payoff"]), ("Why material after the payoff", c["why_material_after_payoff"]),
            ("Known weaknesses", "; ".join(c.get("known_weaknesses") or []) or "none recorded"),
            ("Independent review", json.dumps({k: v for k, v in (c.get("independent_review") or {}).items() if k in
                                                ("headline_delivered", "cold_open_clear", "ending_complete", "unrelated_tail", "verdict")})),
            ("Decision", f"{c['decision']}: {c.get('reject_reason') or ''}")]
    return "<table class='ct'>" + "".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in rows) + "</table>"


PAGE = """<!doctype html><meta charset="utf-8"><title>Engine v3.1 review</title>
<style>body{font:15px/1.45 system-ui,sans-serif;max-width:1240px;margin:20px auto;padding:0 14px;background:#101114;color:#e8e8ea}
.clip,.pair{border:1px solid #333;border-radius:8px;padding:14px;margin:18px 0;background:#181a1f}
.ba{display:flex;gap:24px;flex-wrap:wrap}.ba>div{max-width:560px}video{width:320px;max-height:570px;background:#000;border-radius:6px}
.b{display:inline-block;padding:2px 8px;border-radius:10px;margin:2px;font-size:12px}.ok{background:#14532d}.bad{background:#7f1d1d}.warn{background:#713f12}
.rgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}textarea{width:100%;height:42px;margin-top:6px}select{margin-left:6px}
.small{font-size:12px;color:#aaa}button{padding:8px 14px;margin:4px;cursor:pointer}table{border-collapse:collapse;margin:6px 0}
td,th{border:1px solid #444;padding:4px 8px;font-size:13px;text-align:left;vertical-align:top}.ct th{width:210px}h1,h2{margin-top:28px}code{color:#9cf}</style>
<h1>Clipping engine v3.1 - editorial precision</h1>
<p>Nothing here is pre-rated and nothing is approved for publication. The V3.1 planner <b>rejected every fixture for the Higgsfield 30-60 s range</b>;
this page shows why, what the story-first cuts look like when the campaign minimum is set aside (diagnostics, labelled), and what is missing for an
independent-episode test. Automated verdicts describe rules and a second local model, not whether a clip is good: that is your call.</p>
<p><a href="#S1">1 before/after</a> · <a href="#S2">2 diagnostics</a> · <a href="#S3">3 production</a> · <a href="#S4">4 independent episode and audio</a> · <a href="#S5">5 overlap and issues</a>
<button onclick="exp('json')">Export ratings (JSON)</button><button onclick="exp('csv')">Export ratings (CSV)</button></p>
__BODY__
<script>
const store=JSON.parse(localStorage.getItem('v31_ratings')||'{}');
document.querySelectorAll('[data-k]').forEach(e=>{const k=e.dataset.k;if(store[k])e.value=store[k];e.addEventListener('change',()=>{store[k]=e.value;localStorage.setItem('v31_ratings',JSON.stringify(store));});});
function exp(f){const names=__RN__;const ids=[...new Set(Object.keys(store).map(k=>k.split('|')[0]))];
 const rows=ids.map(i=>{const r={clip:i};names.forEach((n,j)=>r[n]=store[i+'|'+j]||'');r['Would publish as-is']=store[i+'|9']||'';r.notes=store[i+'|note']||'';return r;});
 const data=f==='json'?JSON.stringify(rows,null,1):[Object.keys(rows[0]||{}).join(',')].concat(rows.map(r=>Object.values(r).map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(','))).join('\\n');
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type:'text/plain'}));a.download='ratings_v31.'+f;a.click();}
</script>"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--ab", required=True)
    ap.add_argument("--overlap", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    plan = json.loads((Path(a.plan) / "plan.json").read_text(encoding="utf-8"))
    rcards = {c["fixture"]: c for c in json.loads((Path(a.render) / "cards.json").read_text(encoding="utf-8"))} \
        if (Path(a.render) / "cards.json").exists() else {}
    seen_before: dict = {}
    s1, s2 = [], []
    for i, f in enumerate(plan["fixtures"]):
        v3, d = f["v3"], f["decision"]
        h = sha(Path(v3["file"]))
        if h in seen_before:
            continue
        seen_before[h] = i
        old = copy(Path(v3["file"]), out / "clips", f"v3_{i}.mp4")
        tone = "ok" if d["status"] == "ok" else "bad"
        cut = f.get("cut") or {}
        nat = (f"natural story length <b>{cut['natural_duration_s']:.1f} s</b>" if cut.get("natural_duration_s") else "")
        new = (f'<div><b>V3.1 decision</b>: <span class="b {tone}">{e(d["status"])}{(": " + e(d.get("stage"))) if d.get("stage") else ""}</span> {nat}'
               f"<p>{e(d.get('reject_reason', ''))}</p>")
        sf = d.get("short_form_review")
        if sf:
            new += (f"<p class='small'>Short-form story review: {'sound' if sf['sound'] else 'objections: ' + e('; '.join(sf['vetoes']))}. "
                    "Kept as a candidate for a campaign with a shorter duration range.</p>")
        card = rcards.get(f["name"])
        if card:
            rel = copy(Path(card["path"]), out / "clips", f"v31_diag_{i}.mp4")
            new += (f'<p><b>Diagnostic render</b> (under the campaign minimum; NOT valid for Higgsfield; shows where the story-first cut ends)</p>'
                    f'<video controls preload="none" playsinline src="{rel}"></video>'
                    f"<p class='small'>verified {card['duration_render_s']:.2f} s · opens: “{e(card['first_spoken_line'][:100])}” · "
                    f"ends: “{e(card['last_line'][-100:])}” · headline “{e(card['headline'])}” · cuts in first 8 s {card.get('opening_cuts_8s', '?')} · "
                    f"technical gate {'ok' if card['file_gate']['ok'] else 'FAILED'}</p>")
            s2.append(f'<section class="clip" id="D{i}"><h3>Diagnostic {i}: {e(card["headline"])}</h3>{rating_fields(f"Diag {i}")}</section>')
        new += "</div>"
        s1.append(f'<section class="pair"><h3>{e(f["name"])} <span class="small">({e(f["kind"])})</span></h3><div class="ba">'
                  f'<div><b>V3 export</b><br><video controls preload="none" playsinline src="{old}"></video>'
                  f"<p class='small'>{v3['duration_s']} s · payoff at {v3['payoff_s']} s · <b>{v3['post_payoff_s']} s after the payoff</b> · headline “{e(v3['headline'])}”</p>"
                  f"<p class='small'>opens: “{e(v3['first'][:110])}”<br>ends: “{e(v3['last'][-110:])}”</p></div>{new}</div>"
                  f"<details><summary>Editorial contract and independent review</summary>{contract_html(f.get('contract'))}</details></section>")
    ab_cards = json.loads((Path(a.ab) / "cards.json").read_text(encoding="utf-8")) if (Path(a.ab) / "cards.json").exists() else []
    s3 = "<h2 id='S3'>3 Production correction attempt: headline kept clear of the face (NOT FIXED)</h2>"
    if ab_cards:
        c = ab_cards[0]
        vis = json.loads((Path(a.ab) / "visual.json").read_text(encoding="utf-8")) if (Path(a.ab) / "visual.json").exists() else {}
        probs = (vis.get(c["file"]) or {}).get("problems", [])
        rel = copy(Path(c["path"]), out / "clips", "v31_ab.mp4")
        s3 += (f"<p>The exact V3 cut “{e(c['headline'])}” re-rendered with an experimental preset (smaller face fraction, lower eye line; not shipped). "
               f"Result: frames identical to the V3 render and the same rendered-text problem(s): "
               f"{e(json.dumps([p['kind'] if isinstance(p, dict) and 'kind' in p else p for p in probs])) if probs else 'none reported'}. "
               f"The preset values do not change framing on this tight close-up, so the experimental preset was dropped. "
               f"Technical gate {'ok' if c['file_gate']['ok'] else 'FAILED'}; verified {c['duration_render_s']:.2f} s. Kept as evidence of a negative result, not as a correction.</p>"
               f'<video controls preload="none" playsinline src="{rel}"></video>' + rating_fields("PresetAB"))
    ov = json.loads(Path(a.overlap).read_text(encoding="utf-8"))
    ov_rows = "".join(f"<tr><td>{e(i['id'])}</td><td>{e(i['class'])}</td><td>{e(i['closest'])}</td></tr>" for i in ov["items"])
    s5 = (f"<h2 id='S5'>5 Overlap and known issues</h2><p>Each of the five V3 clips compared with {ov['prior_clips_compared']} earlier exports (source-time overlap, headline, bytes): "
          f"<b>{ov['distinct_new']} of {len(ov['items'])} are distinct new moments</b>; by class {e(json.dumps(ov['by_class']))}.</p>"
          f"<table><tr><th>V3 clip</th><th>Strongest relation</th><th>Closest earlier export</th></tr>{ov_rows}</table>"
          "<ul><li>Unpunctuated transcript stretches with zero-length word gaps remain (the planner cannot find a natural ending there).</li>"
          "<li>The empty-desk first frame of one V3 clip (opening on a camera cutaway) is diagnosed, not fixed.</li>"
          "<li>Headline-over-face on extreme close-ups (e.g. “Burned $10M”) is NOT fixed: the preset lever tried had no effect.</li>"
          "<li>The independent reviewer is a 9B local model: it rejected two clips you approved when they were planned from their windows. Treat its objections as hypotheses.</li></ul>")
    s4 = f"""<h2 id='S4'>4 Independent episode and audio</h2>
<p><b>Independent episode: not available.</b> The only authorised source on disk is the Higgsfield x 20VC episode already used for development; the Serhant source folder is empty.
The runner refuses to treat it as independent. To proceed, the owner supplies one <i>different</i>, explicitly authorised episode with a more conversational delivery and a different main speaker
(source file, URL, authorisation evidence, campaign brief or a statement that it is for a duration range already in the spec). Then: `engine_v31.py freeze`, then the episode run.</p>
<p><b>Audio comparison: deferred.</b> No music or effect file with verified rights is on disk and the campaign spec says <code>music.allowed: unknown</code>. Three draft presets
(documentary/business, cinematic tension, emotional storytelling) are in <code>config/audio/presets.json</code>; each needs: a track file placed on disk by the owner, a rights record
(licence, commercial use, cross-platform use, no lyrics, no attribution, source, sha256), campaign permission, and a paired render of the same cut (dialogue-only vs music + restrained effects).</p>"""
    body = ("<h2 id='S1'>1 Targeted before/after (development examples, not validation)</h2>" + "".join(s1) +
            "<h2 id='S2'>2 Diagnostic renders (rate these)</h2>" + ("".join(s2) or "<p>None.</p>") + s3 + s4 + s5)
    page = PAGE.replace("__BODY__", body).replace("__RN__", json.dumps(DIMS))
    (out / "index.html").write_text(page, encoding="utf-8")
    print(out / "index.html")


if __name__ == "__main__":
    main()
