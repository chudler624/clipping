"""Consolidated local review page for engine v3.

 A  previous benchmark results (model identities, human ratings, arms, duplicate-aware, approved/rejected, notes)
 B  targeted before/after corrections (six flagged clips)
 C  new autonomous clips (neutral ids, shuffled with a recorded seed, ratings empty, identities behind a reveal button)

    python scripts/v3_review.py --fresh runs/v3/fresh --regress runs/v3/regress --rules runs/v3/regress-rules --out runs/v3/REVIEW
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import engine_run as ER  # noqa: E402
from clipcore import campaign as C  # noqa: E402
from clipcore import entities as N  # noqa: E402
from clipcore import readiness as R  # noqa: E402

SEED = 20261214
DIMS = ["Moment selection", "Opening hook", "Headline quality", "Story completeness", "Caption quality",
        "Framing and visual presentation", "Audio quality", "Overall engagement"]
def e(x) -> str:
    return html.escape('' if x is None else str(x))


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def mmss(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def gates_for(card: dict, vis: dict, spec: dict) -> dict:
    gloss = spec.get("glossary", {})
    ev = json.loads((ROOT / "config/editorial/entity-evidence.json").read_text(encoding="utf-8"))["evidence"]
    raw = json.loads((ER.BASE_PREPARED / "transcript.json").read_text(encoding="utf-8"))
    from clipcore import editorial as E
    words = E.words_from_transcript(raw)
    text = " ".join(w["word"] for w in words if card["source_start"] - 0.2 <= w["start"] <= card["source_end"] + 0.2)
    ent = N.audit(text, gloss, ev, audio_confirmed={}, headline=card.get("headline") or "", hints={})
    v = vis.get(card["file"], {"problems": [], "watermark_in_ui_zone": []})
    disclosure = any(m.get("kind") == "disclosure" for m in v.get("_measured", []))
    return R.assess(card, v, ent, spec, card.get("headline") or "", disclosure) | {"entities": ent}


BADGE = {"pass": "ok", "pass_automated_items": "ok", "fail": "bad", "needs_review": "warn", "human_judgment_required": "human",
         "blocked": "bad", "awaiting_human_review": "warn"}


def badge(label: str, status: str) -> str:
    return f'<span class="b {BADGE.get(status.split(":")[0], "warn")}">{e(label)}: {e(status.replace("_", " "))}</span>'


def copy_clip(src: Path, dst_dir: Path, name: str) -> str:
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / name
    if not dst.exists() or sha(dst) != sha(src):
        shutil.copyfile(src, dst)
    return f"clips/{name}"


# ------------------------------------------------------------------ section A
def section_a(out: Path) -> str:
    an = json.loads((ROOT / "runs/v3/analysis/ratings_analysis.json").read_text(encoding="utf-8"))
    key = json.loads((ROOT / "runs/bench-creative-v1/REVIEW/answer_key.json").read_text(encoding="utf-8"))
    kmap = {c["neutral_id"]: c for c in key["clips"]}
    dup_of = {}
    for g in an["byte_identical_groups"]:
        for c in g[1:]:
            dup_of[c] = g[0]
    arm_rows = "".join(
        f"<tr><td>{a}</td><td>{an['chain'][a]['selection']}</td><td>{an['chain'][a]['cut']}</td><td>{an['chain'][a]['headline']}</td>"
        f"<td>{t['n']}</td>" + "".join(f"<td>{t['category_means'][d]}</td>" for d in DIMS) +
        f"<td><b>{t['mean_of_all_categories']}</b></td><td>{t['yes']} / {t['no']} / {t['undecided']}</td></tr>"
        for a, t in an["per_arm_raw"].items())
    uniq_rows = "".join(
        f"<tr><td>{k}</td><td>{t['n_unique_files']}</td><td><b>{t['mean_of_8']}</b></td><td>{t['yes_votes']} / {t['no_votes']}</td>"
        f"<td>{t['contradictory_files']}</td></tr>" for k, t in an["unique_file_groups"].items())
    cost_rows = "".join(
        f"<tr><td>{a}</td><td>{c['inference_s']:.0f}</td><td>{c['render_s']:.0f}</td><td>{c['finish_qa_s']:.0f}</td><td>{c['total_s']:.0f}</td>"
        f"<td>$0.00</td><td>{c['approved_as_is']}</td><td>{c['seconds_per_approved'] or 'n/a'}</td></tr>" for a, c in an["cost_time"].items())
    clip_cards = []
    for r in an["rows"]:
        if r["arm"] == "polish":
            continue
        cid = r["clip"]
        if cid in dup_of:
            continue
        twin = [c for c in dup_of if dup_of[c] == cid]
        src = Path(kmap[cid]["review_file"])
        rel = copy_clip(src, out / "clips", f"bench_{cid[-2:]}.mp4")
        rs = " · ".join(f"{d.split()[0]} {r[d] if r[d] is not None else '–'}" for d in DIMS)
        twin_txt = ""
        for t in twin:
            tr = next(x for x in an["rows"] if x["clip"] == t)
            twin_txt += (f"<p class='small'>Byte-identical file also appeared as <b>{t}</b> (arm {tr['arm']}): "
                         f"ratings {' · '.join(str(tr[d]) if tr[d] is not None else '–' for d in DIMS)}, publish <b>{tr['publish']}</b>"
                         f" — {e(tr['notes']) or 'no note'}</p>")
        tone = {"yes": "ok", "no": "bad", "undecided": "warn"}[r["publish"]]
        clip_cards.append(
            f'<div class="mini"><video controls preload="none" playsinline src="{rel}"></video><div><b>{cid}</b> · arm <b>{r["arm"]}</b> · '
            f'candidate {r["candidate"]} · {r["duration"]} s · <span class="b {tone}">publish: {r["publish"]}</span>'
            f"<br>“{e(r['headline'])}”<br><span class='small'>{rs}</span><br>owner note: <i>{e(r['notes']) or '—'}</i>"
            f"<br><span class='small'>defect classes: {', '.join(r['defects']) or 'none noted'}</span>{twin_txt}</div></div>")
    return f"""<h2>A — Previous benchmark results (owner's blind ratings, now de-blinded)</h2>
<p class="small">Source: <code>runs/v3/ratings.original.json</code> (unmodified) joined to <code>runs/bench-creative-v1/REVIEW/answer_key.json</code>. One rater, 20 clips,
5 per arm: not statistically conclusive. Missing ratings are shown as – and were not counted as zero; Clip 08's blank publication answer is “undecided”.
Byte-identical files (03/04, 12/20) are shown once.</p>
<h3>Decision chain per arm</h3><table><tr><th>Arm</th><th>Moment selection</th><th>Cut planning</th><th>Headline</th><th>n</th>{''.join(f'<th>{d.split()[0]}</th>' for d in DIMS)}<th>Mean of 8</th><th>Publish yes / no / undecided</th></tr>{arm_rows}</table>
<h3>Duplicate-aware (unique files by decision-maker)</h3><table><tr><th>Group</th><th>Unique files</th><th>Mean of 8</th><th>Yes / no votes</th><th>Files rated both ways</th></tr>{uniq_rows}</table>
<h3>Time and cost (incremental spend $0)</h3><table><tr><th>Arm</th><th>Inference s</th><th>Render s</th><th>Finish+QA s</th><th>Total s</th><th>USD</th><th>Approved as-is</th><th>s per approved</th></tr>{cost_rows}</table>
<p><b>Rater consistency on identical files:</b> Clip 12 (yes) vs Clip 20 (no, “very jumpy in beginning”) are the same bytes; Clip 03 vs 04 differ by up to 2 points. Clip 13 (yes) and Clip 17 (no, “ended mid thought”) are the same cut with different headlines.</p>
<h3>Clips (each unique file once)</h3><div class="minis">{''.join(clip_cards)}</div>"""


# ------------------------------------------------------------------ section B
def section_b(out: Path, reg: Path, rules: Path | None) -> tuple[str, list[dict]]:
    items = json.loads((reg / "regress.json").read_text(encoding="utf-8")) if (reg / "regress.json").exists() else []
    sel = json.loads((reg / "selection.json").read_text(encoding="utf-8"))
    ritems = {}
    if rules and (rules / "regress.json").exists():
        ritems = {i["clip"]: i for i in json.loads((rules / "regress.json").read_text(encoding="utf-8"))}
    if not items:
        items = sel["items"]
    parts, meta = [], []
    seen_after: dict = {}   # sha -> clip that first showed this file (byte-identical results are shown once)
    for it in items:
        d = it["decision"]
        old_rel = copy_clip(Path(it["old_file"]), out / "clips", f"before_{it['clip'][-2:]}.mp4")
        o = it["old"]
        head = f"<h3>{e(it['clip'])} (arm {it['arm']}) — “{e(it['headline'])}”</h3>"
        before = (f'<div><b>Before</b> (engine v2.1.1)<br><video controls preload="none" playsinline src="{old_rel}"></video>'
                  f"<p class='small'>{o['duration']:.1f} s · payoff at {o['time_to_payoff_s']} s · {it.get('old_opening_cuts_8s', '?')} cuts in first 8 s · {it.get('old_total_cuts', '?')} cuts total</p>"
                  f"<p>opens: “{e(o['first_line'][:110])}”<br>ends: “{e(o['last_line'][-110:])}”</p></div>")
        if d["status"] == "ok" and it.get("new_card"):
            c = it["new_card"]
            p = d["plan"]
            b = d["boundary"]
            h_after = sha(Path(c["path"]))
            twin = seen_after.get(h_after)
            seen_after.setdefault(h_after, it["clip"])
            rel = "" if twin else copy_clip(Path(c["path"]), out / "clips", f"after_{it['clip'][-2:]}.mp4")
            player = (f"<p class='small'>Same file as the After of {twin} (the two flagged clips share one source moment, so the engine "
                      f"made one cut; shown once, not counted as a second example).</p>" if twin else
                      f'<video controls preload="none" playsinline src="{rel}"></video>')
            after = (f'<div><b>After</b> (engine v3)<br>{player}'
                     f"<p class='small'>{c['duration_render_s']:.1f} s (Δ {c['duration_render_s'] - o['duration']:+.1f} s) · payoff at {p['time_to_payoff_s']} s · "
                     f"{c.get('opening_cuts_8s', '?')} cuts in first 8 s · {c.get('total_cuts', '?')} cuts total</p>"
                     f"<p>opens: “{e(p['first_line'][:110])}”<br>ends: “{e(p['last_line'][-110:])}”</p>"
                     f"<p class='small'>ending chosen by: {e(b['decided_by'])}; {e(p['end_reason'])}; alternatives considered: {len(b['menu'])}. "
                     f"Model's reason: {e(str((b['judge'] or {}).get('reason', ''))[:240])}</p></div>")
            changes = ("Same source moment and headline; boundaries derived by the v3 rules (not hand-set). "
                       "Ending resolved at a pause/turn/topic change instead of at the length target; duration chosen inside the campaign range; "
                       "preset higgsfield-v3 (polish typography + opening camera hold + energy margin); audio re-stamp.")
            remaining = "Needs human review of the ending and of names; creative judgment is yours."
        else:
            r = ritems.get(it["clip"])
            why = d.get("reject_reason", "")
            after = f"<div><b>After</b>: <span class='b bad'>rejected by the engine</span><p>{e(d.get('stage', ''))}: {e(why)}</p>"
            if r and r.get("new_card"):
                c = r["new_card"]
                rel = copy_clip(Path(c["path"]), out / "clips", f"rulesonly_{it['clip'][-2:]}.mp4")
                p = r["decision"]["plan"]
                after += (f"<p><b>Diagnostic only</b> (not offered for publication): the cut the rules alone would make if the model judge were ignored.</p>"
                          f'<video controls preload="none" playsinline src="{rel}"></video>'
                          f"<p class='small'>{c['duration_render_s']:.1f} s · payoff {p['time_to_payoff_s']} s · {c.get('opening_cuts_8s', '?')} cuts in first 8 s</p>"
                          f"<p>ends: “{e(p['last_line'][-110:])}”</p>")
            after += "</div>"
            changes = "The engine declined to export a cut: no ending was found that both the rules and the model accept."
            remaining = ("Likely source-specific: this stretch of the transcript is unpunctuated with zero-length word gaps, so endings must be inferred from meaning. "
                         "Smallest fix: re-transcribe such windows with punctuation and real word timing.")
        parts.append(f'<section class="pair">{head}<div class="ba">{before}{after}</div><p><b>Changes made:</b> {e(changes)}</p><p><b>Remaining issues:</b> {e(remaining)}</p></section>')
        meta.append({"clip": it["clip"], "status": d["status"]})
    note = ("<p class='small'>Development regression, not independent validation: the same flagged clips were used to tune the rules. "
            "Cut points come from the engine's rules and model judge; none was set by hand.</p>")
    return "<h2>B — Targeted corrections (before / after)</h2>" + note + "".join(parts), meta


# ------------------------------------------------------------------ section C
def section_c(out: Path, fresh: Path) -> tuple[str, list[dict]]:
    spec = C.load_spec(ER.SPEC_PATH)
    cards = json.loads((fresh / "cards.json").read_text(encoding="utf-8")) if (fresh / "cards.json").exists() else []
    vis = json.loads((fresh / "visual.json").read_text(encoding="utf-8")) if (fresh / "visual.json").exists() else {}
    sel = json.loads((fresh / "selection.json").read_text(encoding="utf-8"))
    dec = {d["candidate_id"]: d for d in sel["decisions"]}
    order = list(range(len(cards)))
    random.Random(SEED).shuffle(order)
    key, blocks = [], []
    seen: dict = {}
    for n, idx in enumerate(order, 1):
        c = cards[idx]
        h = sha(Path(c["path"]))
        if h in seen:
            continue
        seen[h] = n
        cid = f"New {n:02d}"
        rel = copy_clip(Path(c["path"]), out / "clips", f"new_{n:02d}.mp4")
        g = gates_for(c, vis, spec)
        d = dec.get(c["candidate_id"], {})
        rows = "".join(f'<label>{i + 1}. {e(nm)} <select data-k="{cid}|{i}"><option value="">-</option>' +
                       "".join(f"<option>{v}</option>" for v in range(1, 8)) + "</select></label>" for i, nm in enumerate(DIMS))
        pub = f'<label>9. Would publish as-is <select data-k="{cid}|9"><option value="">-</option><option>yes</option><option>no</option></select></label>'
        b = d.get("boundary", {})
        issues = g["gate3"]["reasons"] + [f"gate 1: {x['name']}: {x['detail']}" for x in g["gate1"]["checks"] if not x["ok"]] + \
            [f"gate 2: {x['name']}: {x['detail']}" for x in g["gate2"]["checks"] if not x["ok"]]
        warn = c["file_gate"].get("warnings") or []
        ent = "; ".join(f"{x['text']} [{x['status']}]" for x in g["entities"]["entities"]) or "none found"
        blocks.append(f'''<section class="clip" id="{cid}"><h3>{cid}</h3><div class="grid"><div><video controls preload="metadata" playsinline src="{rel}"></video>
<p class="small">file: {rel}</p></div><div>
<p><b>Headline (on screen):</b> {e(c.get('headline') or '(none)')}</p>
<p><b>Opens with:</b> “{e(c['first_spoken_line'])}”</p>
<p><b>Main payoff:</b> “{e(c['payoff_line'])}” at <b>{c['time_to_payoff_s']} s</b></p>
<p><b>Ends with:</b> “{e(c['last_line'])}”</p>
<p><b>Verified duration:</b> {c['duration_render_s']:.2f} s (A/V end {c['file_gate']['measured'].get('audio_end_s', 0):.2f}/{c['file_gate']['measured'].get('video_end_s', 0):.2f} s; Windows Media Player: {e(str(c.get('windows_media_player', {}).get('wmp_string', '?')))}) · camera cuts in first 8 s: {c.get('opening_cuts_8s', '?')} · total {c.get('total_cuts', '?')}</p>
<p><b>Names to check:</b> {e(ent)}</p>
<p>{badge('Technical', g['gate1']['status'])} {badge('Campaign', g['gate2']['status'])} {badge('Editorial', g['gate3']['status'])} {badge('Creative', g['gate4']['status'])} {badge('Publication', g['publication'])}</p>
<p><b>Known issues:</b></p><ul>{''.join(f'<li>{e(i)}</li>' for i in issues) or '<li>none detected by the automated checks</li>'}{''.join(f'<li>file gate warning: {e(w["problem"])}</li>' for w in warn)}</ul></div></div>
<div class="rate"><b>Your ratings (1 = very poor, 4 = acceptable, 7 = excellent):</b><div class="rgrid">{rows}{pub}</div>
<textarea data-k="{cid}|note" placeholder="notes / feedback"></textarea></div>
<div class="reveal" hidden><b>Identity:</b> candidate {c['candidate_id']} · source {mmss(c['source_start'])}–{mmss(c['source_end'])} · engine v3 (gpt-oss:20b editorial pass + boundary judge) ·
ending decided by: {e(b.get('decided_by', '?'))} · judge: {e(str((b.get('judge') or {}).get('reason', ''))[:300])} · rank score {c['rank_score']}</div></section>''')
        key.append({"id": cid, "candidate_id": c["candidate_id"], "file": c["path"], "sha256": h, "source_start": c["source_start"],
                    "source_end": c["source_end"], "headline": c.get("headline"), "decided_by": b.get("decided_by")})
    (out / "fresh_answer_key.json").write_text(json.dumps({"seed": SEED, "clips": key}, indent=1), encoding="utf-8")
    rej = sel.get("rejected", [])
    rej_rows = "".join(f"<tr><td>{r['candidate_id']}</td><td>{r['stage']}</td><td>{e(str(r['reject_reason'])[:220])}</td></tr>" for r in rej)
    head = (f"<h2>C — New autonomous clips ({len(blocks)})</h2><p class='small'>Generated without manual cut points, headlines or per-clip configuration. Evaluated "
            f"{sel['evaluated']} candidates; {len(rej)} rejected before rendering; {sel['ok']} usable; {len(cards)} rendered. This is development validation on the same "
            "episode, not independent generalization. Identities are behind the reveal button; order is shuffled (seed " + str(SEED) + ").</p>")
    tail = f"<details><summary>Rejected candidates and reasons ({len(rej)})</summary><table><tr><th>Candidate</th><th>Stage</th><th>Reason</th></tr>{rej_rows}</table></details>"
    return head + "".join(blocks) + tail, key


PAGE = """<!doctype html><meta charset="utf-8"><title>Engine v3 review</title>
<style>body{font:15px/1.45 system-ui,sans-serif;max-width:1240px;margin:20px auto;padding:0 14px;background:#101114;color:#e8e8ea}
.clip,.pair{border:1px solid #333;border-radius:8px;padding:14px;margin:18px 0;background:#181a1f}
.grid{display:grid;grid-template-columns:340px 1fr;gap:18px}video{width:340px;max-height:600px;background:#000;border-radius:6px}
.ba{display:flex;gap:24px;flex-wrap:wrap}.ba>div{max-width:520px}
.minis{display:grid;grid-template-columns:repeat(auto-fill,minmax(560px,1fr));gap:12px}.mini{display:flex;gap:10px;border:1px solid #333;border-radius:8px;padding:8px;background:#181a1f}.mini video{width:190px}
.b{display:inline-block;padding:2px 8px;border-radius:10px;margin:2px;font-size:12px}.ok{background:#14532d}.bad{background:#7f1d1d}.warn{background:#713f12}.human{background:#1e3a8a}
.rgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}textarea{width:100%;height:42px;margin-top:6px}select{margin-left:6px}
pre{white-space:pre-wrap;font-size:12px}.small{font-size:12px;color:#aaa}button{padding:8px 14px;margin:4px;cursor:pointer}
table{border-collapse:collapse;margin:6px 0}td,th{border:1px solid #444;padding:4px 8px;font-size:13px}h1,h2{margin-top:28px}code{color:#9cf}</style>
<h1>Clipping engine v3 — review</h1>
<p>Nothing here is pre-rated. Only <b>Section C</b> collects ratings (stay in this browser until exported). Automated badges describe technical and rule checks only;
they say nothing about whether a clip is good, and no clip is marked ready to publish: human approval is required.</p>
<p><a href="#A">A previous benchmark</a> · <a href="#B">B targeted corrections</a> · <a href="#C">C new clips</a>
<button onclick="exp('json')">Export ratings (JSON)</button><button onclick="exp('csv')">Export ratings (CSV)</button><button onclick="reveal()">Reveal identities (Section C)</button></p>
<div id="A">__A__</div><div id="B">__B__</div><div id="C">__C__</div>
<script>
const store=JSON.parse(localStorage.getItem('v3_ratings')||'{}');
document.querySelectorAll('[data-k]').forEach(e=>{const k=e.dataset.k;if(store[k])e.value=store[k];e.addEventListener('change',()=>{store[k]=e.value;localStorage.setItem('v3_ratings',JSON.stringify(store))});});
function exp(f){const names=__RN__;const ids=[...new Set(Object.keys(store).map(k=>k.split('|')[0]))];
 const rows=ids.map(i=>{const r={clip:i};names.forEach((n,j)=>r[n]=store[i+'|'+j]||'');r['Would publish as-is']=store[i+'|9']||'';r.notes=store[i+'|note']||'';return r;});
 const data=f==='json'?JSON.stringify(rows,null,1):[Object.keys(rows[0]||{}).join(',')].concat(rows.map(r=>Object.values(r).map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(','))).join('\\n');
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type:'text/plain'}));a.download='ratings_v3.'+f;a.click();}
function reveal(){document.querySelectorAll('.reveal').forEach(e=>e.hidden=false);}
</script>"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fresh", required=True)
    ap.add_argument("--regress", required=True)
    ap.add_argument("--rules")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sa = section_a(out)
    sb, _ = section_b(out, Path(a.regress), Path(a.rules) if a.rules else None)
    sc, key = section_c(out, Path(a.fresh))
    page = PAGE.replace("__A__", sa).replace("__B__", sb).replace("__C__", sc).replace("__RN__", json.dumps(DIMS))
    (out / "index.html").write_text(page, encoding="utf-8")
    print(out / "index.html", len(key), "new clips")


if __name__ == "__main__":
    main()
