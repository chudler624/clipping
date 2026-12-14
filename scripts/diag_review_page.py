"""Consolidated diagnostic review page (Sections A-E). Builds runs/v34/REVIEW/index.html + clips/ + answer_key.json + verification.json.

    python scripts/diag_review_page.py

Section A  blind reviewer-calibration diagnostics (20 clips; AI verdict, planner and model identity are NOT in the page: they are in answer_key.json,
           loaded only by the reconcile button / scripts/diag_reconcile.py AFTER ratings are exported)
Section B  story-first vs existing planner comparison (opens only on purpose: it names planners)
Section C  exploratory creative-model comparison clips (blind; model identity in answer_key.json)
Section D  music / sound-effect comparisons (labelled, experimental)
Section E  technical verification and known campaign blockers
"""
from __future__ import annotations

import hashlib
import html
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_review as SRV  # noqa: E402  (readiness chips only)

OUT = ROOT / "runs" / "v34" / "REVIEW"
DIAG = ROOT / "runs" / "v34" / "diag"
CMPR = ROOT / "runs" / "v34" / "cmp_render"
AUDIO = ROOT / "runs" / "v32" / "audio"
DIMS = [("moment", "Moment selection"), ("hook", "Opening hook"), ("headline", "Headline"), ("complete", "Story completeness"),
        ("captions", "Caption quality"), ("visual", "Visual presentation"), ("audio", "Audio quality"), ("overall", "Overall engagement")]
PUB = ["Would publish as-is", "Would publish after minor corrections", "Would publish after substantial corrections", "Would reject"]
AUDIO_SETS = [("burned", "Burned $10M of $16M seed (original, 31.2 s)", "cinematic tension", "holizna_burning-in-the-atmosphere"),
              ("exit_money", "Exit-money recut (23.3 s)", "emotional storytelling", "ishizaka_goldberg_01_aria"),
              ("model_spend", "4M+ monthly model spend (owner-approved business insight)", "business documentary", "holizna_boredom")]
AUDIO_FILES = [("A", "A_clean.mp4", "A. Dialogue only (control)"), ("B", "EXPERIMENTAL_B_music.mp4", "B. Background music"), ("C", "EXPERIMENTAL_C_music_sfx.mp4", "C. Same music + restrained sound effects")]
LABEL = "Experimental audio - not cleared for campaign submission."


def e(x) -> str:
    return html.escape("" if x is None else str(x))


def jl(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def copy(src: Path, name: str) -> str:
    (OUT / "clips").mkdir(parents=True, exist_ok=True)
    d = OUT / "clips" / name
    if not d.exists() or d.stat().st_size != Path(src).stat().st_size or sha(d) != sha(src):
        shutil.copyfile(src, d)
    return f"clips/{name}"


def probe_dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    return float(r.stdout.strip())


def load_set(base: Path):
    man = jl(base / "manifest.json")
    cards = {c["diag_id"]: c for c in jl(base / "cards_all.json")} if (base / "cards_all.json").exists() else {}
    ver = jl(base / "verify.json") if (base / "verify.json").exists() else {}
    ecs = jl(base / "export_check.json") if (base / "export_check.json").exists() else {}
    vis = jl(base / "visual_all.json") if (base / "visual_all.json").exists() else {}
    return man, cards, ver, ecs, vis


def clip_block(c, card, ver, ecs, vis, prefix_note="") -> tuple[str, dict]:
    """HTML for one blind clip + its technical row. Nothing here names a planner, model or reviewer verdict."""
    did = c["diag_id"]
    v = ver.get(card["file"])
    ec = ecs.get(card["path"]) or {}
    rd, ok = SRV.readiness(card, v, ec, vis.get(card["file"], {}))
    rel = copy(Path(card["platform_files"]["Instagram"]["path"]), f"{did}.mp4")
    dur = probe_dur(OUT / rel)
    cap = f"#ad · {c['headline']}\n\n#TheInsideDeal #SamSchneider · credit The Inside Deal"
    rate = "".join(f'<label>{e(n)} <select data-k="{did}|{k}"><option value="">-</option>' + "".join(f"<option>{i}</option>" for i in range(1, 8)) + "</select></label>" for k, n in DIMS)
    pub = f'<label>Publication decision <select data-k="{did}|pub"><option value="">-</option>' + "".join(f"<option>{e(p)}</option>" for p in PUB) + "</select></label>"
    teaser = ("<p class='b warn'>Cut from the episode's pre-roll teaser (the first 26 s), which the producer assembled from other parts of the conversation. "
              "It is not counted as an independently found interview moment.</p>") if c["plan"]["start"] < 26 else ""
    html_ = f"""<section class="clip" id="{did}"><h3>Clip {did}</h3>
<div class="row"><div><video controls preload="metadata" playsinline src="{rel}#t=0.1"></video><p class="small">1080x1920 MP4, Instagram watermark, {dur:.2f} s</p></div>
<div class="info"><p><b>Headline:</b> {e(c['headline'])}</p>
<p><b>Opening (re-transcribed from the MP4):</b> “{e(ec.get('spoken_opening', c['plan']['first_line'][:120]))}”</p>
<p><b>Ending (re-transcribed from the MP4):</b> “{e(ec.get('spoken_ending', c['plan']['last_line'][-120:]))}”</p>
<p class="small">Source {c['plan']['start']:.1f}-{c['plan']['end']:.1f} s (plan {c['plan']['duration']:.1f} s; the renderer tightens long pauses, so the file can be slightly shorter) · {prefix_note}<br>Caption to paste: <code>{e(cap)}</code></p>{teaser}</div></div>
<details class="tech"><summary>Technical checks (automated; not a publication approval): {'all passed' if ok else 'ATTENTION: at least one check flagged'}</summary>{rd}</details>
<div class="rate"><b>Your judgement</b> (1 = poor … 7 = excellent):<div class="rgrid">{rate}</div>{pub}
<textarea data-k="{did}|note" placeholder="free-text feedback: what works, what you would change"></textarea></div></section>"""
    tech = {"id": did, "file": rel, "duration_s": round(dur, 3), "automated_checks_all_passed": ok, "bytes": (OUT / rel).stat().st_size, "sha256": sha(OUT / rel),
            "source": str(card["platform_files"]["Instagram"]["path"])}
    return html_, tech


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    plan = jl(ROOT / "runs/v33/serhant/plan_merged.json")
    recs = {r["candidate_id"]: r for r in plan["records"]}
    cls = jl(ROOT / "runs/v34/audit/classification.json")["items"]
    techs, key = [], {"note": "AFTER rating only. Maps blind ids to planner path, reviewer verdict/reasons, model arm. reviewer_confidence: the reviewer schema has no confidence field, so none exists.",
                      "A": [], "C": []}
    # ---------------- Section A
    man, cards, ver, ecs, vis = load_set(DIAG)
    order = list(man["clips"])
    random.Random("serhant-diag-A-display").shuffle(order)
    blocksA = []
    for c in order:
        if c["diag_id"] not in cards:
            continue
        b, t = clip_block(c, cards[c["diag_id"]], ver, ecs, vis, "blind")
        blocksA.append(b)
        t["section"] = "A"
        techs.append(t)
        rk = c["represents"]
        ans = c.get("reviewer_answer") or {}
        mine = [i for i in cls if i["key"] in rk]
        key["A"].append({"id": c["diag_id"], "role": c["role"], "represents": rk, "planner_path": c["path_of_origin"], "candidate_id": c["candidate_id"],
                         "source_start": c["plan"]["start"], "source_end": c["plan"]["end"], "planned_duration_s": c["plan"]["duration"], "headline": c["headline"],
                         "opening_line": c["plan"]["first_line"], "ending_line": c["plan"]["last_line"], "reviewer_model": c["reviewer_model"], "reviewer_verdict": c["reviewer_verdict"],
                         "reviewer_reason": c["reviewer_reason"], "reviewer_vetoes": c["reviewer_vetoes"], "reviewer_confidence": None,
                         "flags": {"opening": ans.get("cold_open_clear") is False, "ending": ans.get("ending_complete") is False, "headline": ans.get("headline_delivered") is False},
                         "assistant_classification": mine, "technical_all_passed": t["automated_checks_all_passed"]})
    navA = " ".join(f'<a href="#{c["diag_id"]}">{c["diag_id"]}</a>' for c in sorted(order, key=lambda c: c["diag_id"]) if c["diag_id"] in cards)
    # ---------------- Section C
    blocksC, navC = [], ""
    if (CMPR / "manifest.json").exists():
        mC, cC, vC, eC, viC = load_set(CMPR)
        orderC = list(mC["clips"])
        random.Random("serhant-diag-C-display").shuffle(orderC)
        valid = jl(ROOT / "runs/v34/cmp/validated.json")
        scores = jl(ROOT / "runs/v34/cmp/rubric_scores.json") if (ROOT / "runs/v34/cmp/rubric_scores.json").exists() else {}
        arm_desc = {"A": "gpt-oss:20b + existing creative skills", "B": "Sonnet + existing creative skills", "C": "Sonnet + simple editorial brief"}
        for c in orderC:
            if c["diag_id"] not in cC:
                continue
            b, t = clip_block(c, cC[c["diag_id"]], vC, eC, viC, "blind; the cut is the proposer's own sentence range, unrepaired")
            blocksC.append(b)
            t["section"] = "C"
            techs.append(t)
            arms = c["represents"]
            vm = [next((m for m in valid[a[0]]["moments"] if m["n"] == int(a[1:])), {}) for a in arms]
            key["C"].append({"id": c["diag_id"], "represents": arms, "arms": [arm_desc[a[0]] for a in arms], "headlines_by_arm": c.get("alt_headlines"),
                             "source_start": c["plan"]["start"], "source_end": c["plan"]["end"], "planned_duration_s": c["plan"]["duration"],
                             "central_insight": [m.get("central_insight") for m in vm], "why_compelling": [m.get("why_compelling") for m in vm], "stated_weaknesses": [m.get("weaknesses") for m in vm],
                             "creative_weakness_score_local_rubric": scores.get(c["diag_id"]), "technical_all_passed": t["automated_checks_all_passed"]})
        navC = " ".join(f'<a href="#{c["diag_id"]}">{c["diag_id"]}</a>' for c in sorted(mC["clips"], key=lambda c: c["diag_id"]) if c["diag_id"] in cC)
    # ---------------- Section D
    blocksD = []
    for sid, title, style, asset in AUDIO_SETS:
        players = []
        for k, name, lab in AUDIO_FILES:
            src = AUDIO / sid / name
            rel = copy(src, f"audio_{sid}_{k}{'' if k == 'A' else '_EXPERIMENTAL'}.mp4")
            dur = probe_dur(OUT / rel)
            t = {"id": f"audio_{sid}_{k}", "section": "D", "file": rel, "duration_s": round(dur, 3), "bytes": (OUT / rel).stat().st_size, "sha256": sha(OUT / rel), "source": str(src)}
            techs.append(t)
            sel = "".join(f'<label>{e(n)} <select data-k="aud|{sid}|{k}|{kk}"><option value="">-</option>' + "".join(f"<option>{i}</option>" for i in range(1, 8)) + "</select></label>"
                          for kk, n in (("dialogue", "Dialogue intelligibility"), ("fit", "Music fit (n/a for A)"), ("sfx", "Effects taste (C only)"), ("distract", "Distraction (7 = very distracting)"), ("overall", "Overall")))
            tag = "" if k == "A" else f"<p class='b warn'>{e(LABEL)}</p>"
            players.append(f"""<div class="aud"><b>{e(lab)}</b>{tag}<video controls preload="metadata" playsinline src="{rel}#t=0.1"></video><p class="small">{dur:.2f} s</p><div class="rgrid1">{sel}</div></div>""")
        blocksD.append(f"""<section class="clip" id="aud_{sid}"><h3>{e(title)}</h3><p class="small">Style: {e(style)} · music asset: {e(asset)} (CC0, rights record in config/audio/rights/). Identical video, cuts, captions, headline, framing and watermark in A, B and C; only the audio differs.</p>
<div class="row">{''.join(players)}</div><div class="rate"><label>Best version for this story <select data-k="aud|{sid}|best"><option value="">-</option><option>A</option><option>B</option><option>C</option><option>no real difference</option></select></label>
<textarea data-k="aud|{sid}|note" placeholder="what did the music / effects add or damage?"></textarea></div></section>""")
    # ---------------- Section B (names planners; collapsed)
    rowsB = []
    for k in key["A"]:
        pass
    ordA = {k["id"]: k for k in key["A"]}
    pairs_html = []
    mapping = jl(DIAG / "manifest.json")
    for c in mapping["clips"]:
        if c["role"] != "reviewer_rejected":
            continue
        rowsB.append(f"<tr><td>{c['diag_id']}</td><td>{', '.join(c['represents'])}</td><td>{'V3 rule-based planner' if c['path_of_origin'] == 'v3' else 'story-first planner'}</td><td>{c['plan']['start']:.0f}-{c['plan']['end']:.0f} s ({c['plan']['duration']:.1f} s)</td>"
                     f"<td>{e(c['headline'])}</td><td>“{e(c['plan']['first_line'][:90])}”…“{e(c['plan']['last_line'][-70:])}”</td></tr>")
    comp = jl(ROOT / "runs/v34/audit/pairs.json") if (ROOT / "runs/v34/audit/pairs.json").exists() else []
    rowsP = "".join(f"<tr><td>{e(p['moment'])}</td><td>{e(p['v3'])}</td><td>{e(p['story'])}</td><td>{e(p['difference'])}</td></tr>" for p in comp)
    # ---------------- Section E
    freeze = jl(ROOT / "runs/v34/freeze_check_after.json") if (ROOT / "runs/v34/freeze_check_after.json").exists() else None
    fz = ("<table>" + "".join(f"<tr><td>{e(k)}</td><td>{SRV.chip(v, 'unchanged' if v else 'CHANGED')}</td></tr>" for k, v in freeze["same"].items()) + "</table>") if freeze else "<p class='small'>freeze check not yet run</p>"
    trows = "".join(f"<tr><td>{e(t['id'])}</td><td>{t['section']}</td><td>{e(t['file'])}</td><td>{t['duration_s']}</td><td>{t['bytes']:,}</td><td>{'pass' if t.get('automated_checks_all_passed') else ('n/a' if 'automated_checks_all_passed' not in t else 'FLAG')}</td></tr>" for t in techs)
    blockers = jl(ROOT / "runs/v34/blockers.json") if (ROOT / "runs/v34/blockers.json").exists() else []
    brows = "".join(f"<li>{e(b)}</li>" for b in blockers)
    (OUT / "answer_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    nA, nC = len(blocksA), len(blocksC)
    page = TEMPLATE
    for k, v in {"@@NA@@": str(nA), "@@NC@@": str(nC), "@@NAV_A@@": navA, "@@NAV_C@@": navC, "@@BLOCKS_A@@": "".join(blocksA), "@@BLOCKS_C@@": "".join(blocksC) or "<p>No model-comparison clips rendered.</p>",
                 "@@BLOCKS_D@@": "".join(blocksD), "@@ROWS_B@@": "".join(rowsB), "@@ROWS_P@@": rowsP, "@@FREEZE@@": fz, "@@TECH_ROWS@@": trows, "@@BLOCKERS@@": brows,
                 "@@DIMS@@": json.dumps(DIMS), "@@PUB@@": json.dumps(PUB), "@@LABEL@@": e(LABEL)}.items():
        page = page.replace(k, v)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    (OUT / "verification.json").write_text(json.dumps({"files": techs}, indent=1), encoding="utf-8")
    print(OUT / "index.html", "A:", nA, "C:", nC, "audio:", 9, "total mp4:", len(list((OUT / "clips").glob("*.mp4"))))


TEMPLATE = r"""<!doctype html><meta charset="utf-8"><title>Serhant diagnostic review (V3.2 calibration)</title>
<style>body{font:15px/1.45 system-ui,sans-serif;max-width:1300px;margin:20px auto;padding:0 14px;background:#101114;color:#e8e8ea}
nav{position:sticky;top:0;background:#101114;padding:6px 0;border-bottom:1px solid #333;z-index:5}nav a{margin-right:10px;color:#8cf}
.clip{border:1px solid #333;border-radius:8px;padding:14px;margin:18px 0;background:#181a1f}.row{display:flex;gap:22px;flex-wrap:wrap}.info{flex:1;min-width:300px}
video{width:300px;max-height:540px;background:#000;border-radius:6px}.aud{flex:1;min-width:300px}.b{display:inline-block;padding:2px 8px;border-radius:10px;margin:2px;font-size:12px}.ok{background:#14532d}.bad{background:#7f1d1d}.warn{background:#713f12}
.rgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:6px;margin:6px 0}.rgrid1{display:grid;gap:4px}textarea{width:100%;height:56px;margin-top:6px;background:#0d0e11;color:#eee}select{margin-left:6px;background:#0d0e11;color:#eee}
.small{font-size:12px;color:#aaa}.tech{background:#14161a;border:1px dashed #444;padding:6px;margin:6px 0;font-size:12px}.rate{margin-top:8px}button{padding:8px 14px;margin:4px;cursor:pointer}
table{border-collapse:collapse;margin:6px 0}td,th{border:1px solid #444;padding:4px 8px;font-size:13px;text-align:left;vertical-align:top}code{color:#9cf;white-space:pre-wrap}h2{border-top:2px solid #444;padding-top:14px}
.note{background:#1d2a3a;padding:8px 12px;border-radius:6px}.redbox{background:#3a1d1d;padding:8px 12px;border-radius:6px}</style>
<h1>Ryan Serhant × The Inside Deal: diagnostic review</h1>
<p class="note">Diagnostic phase, $0 spent. Nothing here is published, submitted or approved. <b>Every clip is a diagnostic export, not a publication-ready clip</b>: the campaign's Google Doc was transcribed by the owner (not read by the system) and no clip has human approval. Music / effects have no campaign permission.
Your ratings establish <i>your preferences and perceived publication readiness</i>; they are not audience performance. Section A and C are <b>blind</b>: the AI's verdicts, planners and models are in <code>answer_key.json</code>, loaded only at the end.</p>
<nav><a href="#A">A Blind reviewer calibration (@@NA@@)</a><a href="#B">B Story-first vs existing planner</a><a href="#C">C Creative model comparison (@@NC@@)</a><a href="#D">D Music &amp; effects (9)</a><a href="#E">E Technical &amp; campaign blockers</a>
<button onclick="exportAll()">Export ratings (JSON)</button><button onclick="document.getElementById('keyfile').click()">Reconcile with AI verdicts…</button><input type="file" id="keyfile" accept=".json" style="display:none"></nav>
<div id="recon" style="display:none" class="note"></div>

<h2 id="A">Section A: blind reviewer-calibration diagnostics</h2>
<p>These are candidate cuts from the independent test, rendered unchanged: original source timestamps, boundaries, headlines and production configuration. You are not told what any AI decided about them. Judge each as if you had just found it. Jump: @@NAV_A@@</p>
@@BLOCKS_A@@

<h2 id="B">Section B: story-first vs existing (V3) planner</h2>
<details><summary><b>Open only after rating A</b>: this names the planner behind each clip.</summary>
<p class="small">The same candidate window was cut by two planners. Identical cuts are rendered once and mapped to both; unrendered story-first variants are listed (cap: five additional story-first renders).</p>
<table><tr><th>moment</th><th>V3 (rule-based) cut</th><th>story-first cut</th><th>difference</th></tr>@@ROWS_P@@</table>
<table><tr><th>clip</th><th>represents</th><th>planner</th><th>source</th><th>headline</th><th>opening … ending</th></tr>@@ROWS_B@@</table></details>

<h2 id="C">Section C: exploratory creative-model comparison (development evidence only)</h2>
<p class="redbox">This episode was already processed and used during development, so this is <b>not independent generalization evidence</b>. Three arms each proposed up to five moments from the interview body; cuts are the proposers' own sentence ranges (unrepaired) and headlines as proposed. The AI reviewer is <b>not</b> applied as a veto here. Which arm proposed which clip is in <code>answer_key.json</code>. Jump: @@NAV_C@@</p>
@@BLOCKS_C@@

<h2 id="D">Section D: music and sound-effect comparisons</h2>
<p class="redbox"><b>@@LABEL@@</b> Music is CC0 with a rights record; the sound effects are synthesised locally. Campaign permission is unknown; CC0 does not rule out a Content ID claim. Nothing has been listened to by the assistant: judge dialogue clarity by ear.</p>
@@BLOCKS_D@@

<h2 id="E">Section E: technical verification and known campaign blockers</h2>
<h3>Known blockers before any clip could be submitted</h3><ul>@@BLOCKERS@@</ul>
<h3>Frozen V3.2 configuration (files hashed at freeze vs now)</h3>@@FREEZE@@
<h3>Every video on this page</h3><table><tr><th>id</th><th>section</th><th>file</th><th>seconds</th><th>bytes</th><th>automated checks</th></tr>@@TECH_ROWS@@</table>
<p class="small">Full machine-readable record: <code>verification.json</code>. Per-clip automated checks are shown inside each clip's “Technical checks” box in A and C.</p>

<script>
const DIMS=@@DIMS@@, PUB=@@PUB@@;
const store=JSON.parse(localStorage.getItem('serhant_diag_v34')||'{}');
document.querySelectorAll('[data-k]').forEach(el=>{const k=el.dataset.k;if(store[k])el.value=store[k];el.addEventListener('change',()=>{store[k]=el.value;localStorage.setItem('serhant_diag_v34',JSON.stringify(store));});el.addEventListener('input',()=>{store[k]=el.value;localStorage.setItem('serhant_diag_v34',JSON.stringify(store));});});
function exportAll(){const out={page:'serhant-diagnostic-v34',dimensions:DIMS,publication_options:PUB,ratings:store,exported:new Date().toISOString()};
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(out,null,1)],{type:'application/json'}));a.download='ratings_serhant_diagnostic.json';a.click();}
function mean(a){a=a.filter(x=>!isNaN(x));return a.length?(a.reduce((s,x)=>s+x,0)/a.length).toFixed(2):'n/a';}
document.getElementById('keyfile').addEventListener('change',async ev=>{
 const key=JSON.parse(await ev.target.files[0].text());const box=document.getElementById('recon');box.style.display='block';
 const rows=key.A.map(k=>({k,pub:store[k.id+'|pub']||'',r:Object.fromEntries(DIMS.map(d=>[d[0],+store[k.id+'|'+d[0]]]))}));
 const rated=rows.filter(r=>r.pub);const rej=rated.filter(r=>r.k.role==='reviewer_rejected');
 const n=(f)=>rej.filter(f).length;const asis=n(r=>r.pub===PUB[0]),minor=n(r=>r.pub===PUB[1]),subst=n(r=>r.pub===PUB[2]),rejd=n(r=>r.pub===PUB[3]);
 let h=`<b>Reconciliation (your judgements vs the AI reviewer)</b><p>Rated ${rated.length} of ${rows.length}. Of ${rej.length} reviewer-rejected clips you rated: <b>${asis}</b> publish as-is, <b>${minor}</b> after minor corrections, ${subst} after substantial corrections, ${rejd} reject. `+
 `Potential false rejections: strict (as-is) ${asis}/${rej.length}; lenient (as-is or minor) ${asis+minor}/${rej.length}.</p>`;
 const ctl=rows.filter(r=>r.k.role!=='reviewer_rejected');if(ctl.length)h+=`<p>Reviewer-accepted control ${ctl.map(c=>c.k.id).join(',')}: you chose “${ctl[0].pub||'-'}”.</p>`;
 const grp=(flag,dim,lab)=>{const a=rej.filter(r=>r.k.flags[flag]),b=rej.filter(r=>!r.k.flags[flag]);return `<tr><td>${lab}</td><td>${a.length}</td><td>${mean(a.map(r=>r.r[dim]))}</td><td>${b.length}</td><td>${mean(b.map(r=>r.r[dim]))}</td></tr>`;};
 h+=`<table><tr><th>reviewer objection</th><th>flagged (n)</th><th>your mean on that dimension</th><th>not flagged (n)</th><th>your mean</th></tr>${grp('opening','hook','opening unclear → Opening hook')}${grp('ending','complete','ending incomplete → Story completeness')}${grp('headline','headline','headline not delivered → Headline')}</table>`;
 h+=`<table><tr><th>clip</th><th>reviewer</th><th>your decision</th><th>overall</th><th>assistant's classification of the reviewer's reasons</th></tr>`+rows.map(r=>`<tr><td>${r.k.id}</td><td>${r.k.reviewer_verdict}</td><td>${r.pub}</td><td>${store[r.k.id+'|overall']||''}</td><td>${[...new Set(r.k.assistant_classification.map(c=>c.cat+':'+c.type+'('+c.supported+')'))].join(' ')}</td></tr>`).join('')+`</table>`;
 if(key.C&&key.C.length){h+=`<p><b>Section C key</b></p><table><tr><th>clip</th><th>arm(s)</th><th>your overall</th><th>your decision</th><th>local rubric (creative weakness)</th></tr>`+key.C.map(k=>`<tr><td>${k.id}</td><td>${k.arms.join(' + ')}</td><td>${store[k.id+'|overall']||''}</td><td>${store[k.id+'|pub']||''}</td><td>${k.creative_weakness_score_local_rubric??'n/a'}</td></tr>`).join('')+`</table>`;}
 box.innerHTML=h;});
</script>"""


if __name__ == "__main__":
    main()
