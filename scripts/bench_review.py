"""Assemble the blind review page + gate report + answer key for the creative-intelligence benchmark.

  python scripts/bench_review.py --out runs/bench-creative-v1/REVIEW [--retranscribe path] [--polish path] [--seed 20261213]

Neutral clip ids, order shuffled with a recorded seed, human ratings empty (1-7, stored only in the reviewer's browser
until exported), identities revealed only by the button. The answer key is also written to answer_key.json.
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
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import engine_run as ER  # noqa: E402
from clipcore import campaign as C  # noqa: E402
from clipcore import editorial as E  # noqa: E402
from clipcore import entities as N  # noqa: E402
from clipcore import readiness as R  # noqa: E402

BENCH = ROOT / "runs" / "bench-creative-v1"
ARMS = {"A": ("armA", "A: local gpt-oss:20b (existing engine v2.1.1 pipeline)"),
        "B": ("armB", "B: Claude Sonnet decisions (isolated Claude Code subagent, no API spend)"),
        "B2": ("armB2", "B2 (supplementary): Sonnet's payoff/headline choices, boundaries planned by the engine's plan_cut"),
        "C": ("armC", "C: campaign-curated moments (human reference), same engine/config")}
RATINGS = ["Moment selection", "Opening hook", "Headline quality", "Story completeness", "Caption quality",
           "Framing and visual presentation", "Audio quality", "Overall engagement"]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def mmss(t: float) -> str:
    t = int(round(t))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def evidence_map() -> dict:
    return json.loads((ROOT / "config/editorial/entity-evidence.json").read_text(encoding="utf-8"))["evidence"]


def audio_confirmations(rt: dict | None, glossary: dict) -> dict[str, dict]:
    """label -> {alias: canonical}: both vocabulary-biased re-transcriptions replace a plain-pass alias by the canonical
    name AND the alias resembles it. (Biasing can pull a decoder toward a prior, so this is supporting evidence only.)"""
    import difflib
    out: dict[str, dict] = {}
    for row in (rt or {}).get("rows", []):
        v = row["variants"]
        plain = v["plain"]["text"].lower()
        conf = {}
        for canon, aliases in glossary.items():
            for al in aliases:
                if al.lower() in plain and all(canon.lower() in v[k]["text"].lower() and al.lower() not in v[k]["text"].lower()
                                               for k in ("initial_prompt", "hotwords")) \
                        and difflib.SequenceMatcher(None, al.lower(), canon.lower()).ratio() >= 0.6:
                    conf[al] = canon
        out[row["label"]] = conf
    return out


def audio_hints(rt: dict | None, glossary: dict, evidence: dict) -> dict[str, dict]:
    """label -> {plain-pass entity: canonical name}: a canonical spelling appears in BOTH vocabulary-biased passes but not in
    the plain pass, and the plain pass has a similar-looking proper name that the biased passes do not. Hint only."""
    import difflib
    out: dict[str, dict] = {}
    for row in (rt or {}).get("rows", []):
        v = row["variants"]
        plain_ents = set(v["plain"]["entities"])
        biased_ents = set(v["initial_prompt"]["entities"]) | set(v["hotwords"]["entities"])
        hint = {}
        for canon in {*glossary, *evidence}:
            if canon.lower() in v["initial_prompt"]["text"].lower() and canon.lower() in v["hotwords"]["text"].lower() \
                    and canon.lower() not in v["plain"]["text"].lower():
                for tok in plain_ents - biased_ents:
                    if difflib.SequenceMatcher(None, tok.lower(), canon.lower()).ratio() >= 0.5 or canon.lower().startswith(tok.lower()[:4]):
                        hint[tok] = canon
        out[row["label"]] = hint
    return out


def window_label(arm: str, card: dict) -> str:
    return f"{arm}:{card['source_start']:.1f}-{card['source_end']:.1f}"


def records(rt: dict | None) -> list[dict]:
    spec = C.load_spec(ER.SPEC_PATH)
    gloss = spec.get("glossary", {})
    ev = evidence_map()
    raw = E.words_from_transcript(ER.jload(ER.BASE_PREPARED / "transcript.json"))
    conf_by = audio_confirmations(rt, gloss)
    hint_by = audio_hints(rt, gloss, ev)
    recs = []
    for arm, (folder, label) in ARMS.items():
        d = BENCH / folder
        if not (d / "cards.json").exists():
            continue
        cards, vis = ER.jload(d / "cards.json"), ER.jload(d / "visual.json")
        sel = ER.jload(d / "selection.json")
        for c in cards:
            v = vis.get(c["file"], {"problems": [], "watermark_in_ui_zone": []})
            text = " ".join(w["word"] for w in raw if c["source_start"] - 0.2 <= w["start"] <= c["source_end"] + 0.2)
            conf = conf_by.get(window_label(arm, c), {})
            ent = N.audit(text, gloss, ev, audio_confirmed=conf, headline=c.get("headline") or "",
                          hints=hint_by.get(window_label(arm, c), {}))
            disclosure = any(m.get("kind") == "disclosure" for m in v.get("_measured", []))
            gates = R.assess(c, v, ent, spec, c.get("headline") or "", disclosure)
            dec = next((x for x in sel["decisions"] if x["candidate_id"] == c["candidate_id"]), {})
            recs.append({"arm": arm, "arm_label": label, "card": c, "visual": v, "entities": ent, "gates": gates,
                         "audio_confirmed": conf, "decision": dec})
    return recs


def performance(recs: list[dict]) -> dict:
    """Per-arm timings, resource peaks, counts and cost, from the artefacts the runs wrote (nothing re-measured here)."""
    shared = {"transcription_s": "shared, not re-run: baseline prepare 471.2 s (runs/explore-hf/hf20vc/timings.json)",
              "candidate_generation_s": 4.0, "arm_D_vote_s": "shared, recorded vote reused (original 661.2 s)"}
    out = {"shared": shared, "incremental_cost_usd": 0.0, "arms": {}}
    sonnet = {"inference_wall_s": 655.99, "tokens_subagent": 198624, "note": "isolated Claude Code subagent (subscription session, no API spend); "
              "wall time includes reading the pack, deliberating and one 44 s validation-feedback round"}
    for arm, (folder, label) in ARMS.items():
        d = BENCH / folder
        if not (d / "selection.json").exists():
            continue
        sel = ER.jload(d / "selection.json")
        rt = ER.jload(d / "render_timing.json") if (d / "render_timing.json").exists() else {}
        timing = sel.get("timing") or {}
        vis = d / "visual.json"
        rec = [r for r in recs if r["arm"] == arm]
        qa_s = None
        if vis.exists() and (d / "render_timing.json").exists():
            qa_s = round(vis.stat().st_mtime - (d / "render_timing.json").stat().st_mtime, 0)
        res = lambda t: {k: (t.get("resources") or {}).get(k) for k in ("peak_vram_mib", "peak_ram_gb", "peak_temp_c")}
        out["arms"][arm] = {
            "decision_model": {"A": "gpt-oss:20b local", "B": "Claude Sonnet (Claude Code subagent)", "B2": "Claude Sonnet decisions + engine cut planner",
                               "C": "human-curated boundaries + gpt-oss:20b headlines"}[arm],
            "model_inference_s": sonnet["inference_wall_s"] if arm in ("B", "B2") else timing.get("wall_s"),
            "inference_resources_local": res(timing), "sonnet_detail": sonnet if arm in ("B", "B2") else None,
            "editorial_planning_s": "included in model_inference_s" if arm in ("A", "C") else "validation <1 s",
            "render_s": rt.get("wall_s"), "render_resources": res(rt), "finish_and_visual_qa_s_approx": qa_s,
            "human_intervention": {"A": "none per clip", "B": "one validation-feedback message (about 1 min), none per clip",
                                   "B2": "none per clip", "C": "choice of 5 of 23 moments (mixture rule), none per clip"}[arm],
            "attempted_clips": len(sel.get("decisions", [])),
            "rendered_clips": len(rec),
            "technically_valid_gate1": sum(r["gates"]["gate1"]["status"] == "pass" for r in rec),
            "editorially_pass_gate3_automated": sum(r["gates"]["gate3"]["status"] == "pass" for r in rec),
            "gate3_needs_review": sum(r["gates"]["gate3"]["status"] == "needs_review" for r in rec),
            "gate3_fail": sum(r["gates"]["gate3"]["status"] == "fail" for r in rec),
            "rejected_before_render": sum(1 for x in sel.get("decisions", []) if x.get("status") != "ok"),
            "cost_usd": 0.0}
    return out


def esc(x) -> str:
    return html.escape(str(x))


BADGE = {"pass": "ok", "pass_automated_items": "ok", "fail": "bad", "needs_review": "warn",
         "human_judgment_required": "human", "blocked": "bad", "awaiting_human_review": "warn"}


def badge(label: str, status: str) -> str:
    return f'<span class="b {BADGE.get(status.split(":")[0], "warn")}">{esc(label)}: {esc(status.replace("_", " "))}</span>'


def card_html(r: dict, cid: str, src: str) -> str:
    c, g = r["card"], r["gates"]
    issues = g["gate3"]["reasons"] + [f"gate 1: {x['name']}: {x['detail']}" for x in g["gate1"]["checks"] if not x["ok"]] + \
        [f"gate 2: {x['name']}: {x['detail']}" for x in g["gate2"]["checks"] if not x["ok"]]
    m = c["file_gate"].get("measured", {})
    wmp = c.get("windows_media_player", {}).get("wmp_string", "?")
    rows = "".join(f'<label>{i + 1}. {esc(n)} <select data-k="{esc(cid)}|{i}"><option value="">-</option>'
                   + "".join(f'<option>{v}</option>' for v in range(1, 8)) + "</select></label>" for i, n in enumerate(RATINGS))
    pr = (f'<label>9. Would publish as-is <select data-k="{esc(cid)}|9"><option value="">-</option><option>yes</option>'
          '<option>no</option></select></label>')
    detail = json.dumps({k: g[k] for k in ("gate1", "gate2", "gate3", "gate4")}, indent=1, ensure_ascii=False)
    ent = "; ".join(f"{e['text']} [{e['status']}]" for e in r["entities"]["entities"]) or "none found"
    return f'''<section class="clip" id="{esc(cid)}" data-arm="{r['arm']}"><h3>{esc(cid)}</h3>
<div class="grid"><div><video controls preload="metadata" playsinline src="{esc(src)}"></video>
<p class="small">file: {esc(src)}</p></div><div>
<p><b>Headline (on screen):</b> {esc(c.get('headline') or '(none)')}</p>
<p><b>Opens with:</b> “{esc(c['first_spoken_line'])}”</p>
<p><b>Main payoff:</b> “{esc(c['payoff_line'])}” at <b>{c['time_to_payoff_s']} s</b> (key figure spoken at {c['payoff_reveal_s']} s)</p>
<p><b>Ends with:</b> “{esc(c['last_line'])}”</p>
<p><b>Source:</b> {mmss(c['source_start'])}–{mmss(c['source_end'])} ({c['source_start']:.1f}–{c['source_end']:.1f} s) ·
<b>Duration:</b> {c['duration_render_s']:.2f} s (decoded end A/V {m.get('audio_end_s', 0):.2f}/{m.get('video_end_s', 0):.2f} s; Windows Media Player reads {esc(wmp)})</p>
<p><b>Names to check:</b> {esc(ent)}</p>
<p>{badge('Technical', g['gate1']['status'])} {badge('Campaign (automated items)', g['gate2']['status'])} {badge('Editorial', g['gate3']['status'])} {badge('Creative', g['gate4']['status'])} {badge('Publication', g['publication'])}</p>
<p><b>Known issues:</b></p><ul>{''.join(f'<li>{esc(i)}</li>' for i in issues) or '<li>none detected by the automated checks</li>'}</ul>
<details><summary>gate details</summary><pre>{esc(detail)}</pre></details></div></div>
<div class="rate"><b>Your ratings (1 = very poor, 4 = acceptable, 7 = excellent):</b><div class="rgrid">{rows}{pr}</div>
<textarea data-k="{esc(cid)}|note" placeholder="notes"></textarea></div>
<div class="reveal" hidden><b>Identity:</b> {esc(r['arm_label'])} · decision id {esc(c['candidate_id'])} · file {esc(c['file'])}</div></section>'''


PAGE = """<!doctype html><meta charset="utf-8"><title>Creative benchmark review</title>
<style>body{font:15px/1.45 system-ui,sans-serif;max-width:1180px;margin:20px auto;padding:0 14px;background:#101114;color:#e8e8ea}
.clip,.pair{border:1px solid #333;border-radius:8px;padding:14px;margin:18px 0;background:#181a1f}
.grid{display:grid;grid-template-columns:340px 1fr;gap:18px}video{width:340px;max-height:600px;background:#000;border-radius:6px}
.b{display:inline-block;padding:2px 8px;border-radius:10px;margin:2px;font-size:12px}.ok{background:#14532d}.bad{background:#7f1d1d}.warn{background:#713f12}.human{background:#1e3a8a}
.rgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}textarea{width:100%;height:42px;margin-top:6px}select{margin-left:6px}
pre{white-space:pre-wrap;font-size:12px}.small{font-size:12px;color:#999}button{padding:8px 14px;margin:4px;cursor:pointer}
table{border-collapse:collapse}td,th{border:1px solid #444;padding:4px 8px;font-size:13px}h1,h2{margin-top:24px}</style>
<h1>Creative-intelligence benchmark — blind review</h1>
<p>__NOTE__</p>
<p><b>How to use:</b> watch each clip, fill the ratings (nothing is pre-filled; ratings stay in this browser). When finished press
<i>Export ratings</i>, then <i>Reveal identities</i> to see which decision-maker produced which clip. Clip order is shuffled (seed __SEED__).
The automated badges describe technical and rule checks only; they say nothing about whether a clip is good.</p>
<p><button onclick="exp('json')">Export ratings (JSON)</button><button onclick="exp('csv')">Export ratings (CSV)</button>
<button onclick="reveal()">Reveal identities</button></p>
<h2>Blind comparison clips (__N__)</h2>__CLIPS__
<h2>Production-polish pairs (not blind; same moment, same words)</h2>__PAIRS__
<div id="key" hidden><h2>Identities, timings and costs</h2>__KEY__</div>
<script>
const store=JSON.parse(localStorage.getItem('bench_ratings')||'{}');
document.querySelectorAll('[data-k]').forEach(e=>{const k=e.dataset.k;if(store[k])e.value=store[k];e.addEventListener('change',()=>{store[k]=e.value;localStorage.setItem('bench_ratings',JSON.stringify(store))});});
function exp(f){const names=__RN__;const ids=[...new Set(Object.keys(store).map(k=>k.split('|')[0]))];
 const rows=ids.map(i=>{const r={clip:i};names.forEach((n,j)=>r[n]=store[i+'|'+j]||'');r['Would publish as-is']=store[i+'|9']||'';r.notes=store[i+'|note']||'';return r;});
 const data=f==='json'?JSON.stringify(rows,null,1):[Object.keys(rows[0]||{}).join(',')].concat(rows.map(r=>Object.values(r).map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(','))).join('\\n');
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type:'text/plain'}));a.download='ratings.'+f;a.click();}
function reveal(){document.querySelectorAll('.reveal').forEach(e=>e.hidden=false);document.getElementById('key').hidden=false;}
</script>"""


def pairs_html(pairs: list[dict], out: Path) -> tuple[str, list[dict]]:
    if not pairs:
        return "<p>(not produced)</p>", []
    parts, meta = [], []
    for i, p in enumerate(pairs, 1):
        refs = []
        for side in ("baseline", "improved"):
            src = Path(p[side]["path"])
            dst = out / "clips" / f"polish{i}_{side}.mp4"
            shutil.copyfile(src, dst)
            refs.append((side, f"clips/{dst.name}", p[side].get("gates")))
        meta.append({"pair": i, "kind": p["kind"], "baseline": p["baseline"]["path"], "improved": p["improved"]["path"]})
        vids = "".join(f'<div><b>{s} production</b><br><video controls preload="metadata" playsinline src="{esc(src)}"></video>'
                       f'<br>{badge("Technical", g["gate1"]["status"]) if g else ""}{badge("Editorial", g["gate3"]["status"]) if g else ""}</div>'
                       for s, src, g in refs)
        rate = "".join(f'<label>{n} <select data-k="polish{i}|{s}|{j}"><option value="">-</option>' +
                       "".join(f"<option>{v}</option>" for v in range(1, 8)) + "</select></label> "
                       for s in ("baseline", "improved") for j, n in enumerate(("Caption quality", "Framing", "Audio", "Overall")))
        parts.append(f'<section class="pair"><h3>Pair {i}: {esc(p["kind"])}</h3><div style="display:flex;gap:20px">{vids}</div>'
                     f'<p><b>What changed:</b></p><ul>{"".join(f"<li>{esc(x)}</li>" for x in p["changes"])}</ul>'
                     f'<p><b>Not changed:</b> {esc(p.get("unchanged", "source moment, spoken words, cut points, headline text"))}</p>'
                     f'<p class="small">{esc(p.get("measured", ""))}</p>'
                     f'<div class="rate">{rate}<textarea data-k="polish{i}|note" placeholder="notes"></textarea></div></section>')
    return "".join(parts), meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261213)
    ap.add_argument("--retranscribe")
    ap.add_argument("--polish")
    ap.add_argument("--note", default="Diagnostic experiment on one episode previously used in development; not statistically conclusive and not part of the frozen formal benchmark.")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    shutil.rmtree(out, ignore_errors=True)
    (out / "clips").mkdir(parents=True)
    rt = ER.jload(Path(a.retranscribe)) if a.retranscribe and Path(a.retranscribe).exists() else None
    recs = records(rt)
    order = list(range(len(recs)))
    random.Random(a.seed).shuffle(order)
    key, parts = [], []
    for n, idx in enumerate(order, 1):
        r = recs[idx]
        cid = f"Clip {n:02d}"
        dst = out / "clips" / f"clip_{n:02d}.mp4"
        shutil.copyfile(r["card"]["path"], dst)
        assert sha256(dst) == sha256(Path(r["card"]["path"]))
        r["neutral_id"], r["review_file"] = cid, str(dst)
        parts.append(card_html(r, cid, f"clips/{dst.name}"))
        key.append({"neutral_id": cid, "arm": r["arm"], "arm_label": r["arm_label"], "candidate_id": r["card"]["candidate_id"],
                    "source_file": r["card"]["path"], "review_file": str(dst), "sha256": sha256(dst),
                    "headline": r["card"]["headline"], "source_start": r["card"]["source_start"],
                    "source_end": r["card"]["source_end"], "publication": r["gates"]["publication"],
                    "gate_status": {k: r["gates"][k]["status"] for k in ("gate1", "gate2", "gate3", "gate4")},
                    "entity_verdict": r["entities"]["verdict"], "audio_confirmed": r["audio_confirmed"]})
    pairs = ER.jload(Path(a.polish)) if a.polish and Path(a.polish).exists() else []
    pairs_block, pair_meta = pairs_html(pairs, out)
    keytab = "<table><tr><th>Clip</th><th>Arm</th><th>Headline</th><th>Gates 1/2/3</th></tr>" + "".join(
        f"<tr><td>{esc(k['neutral_id'])}</td><td>{esc(k['arm_label'])}</td><td>{esc(k['headline'])}</td>"
        f"<td>{esc(k['gate_status']['gate1'])} / {esc(k['gate_status']['gate2'])} / {esc(k['gate_status']['gate3'])}</td></tr>"
        for k in sorted(key, key=lambda k: k["neutral_id"])) + "</table>"
    perf = BENCH / "performance.json"
    ER.jdump(perf, performance(recs))
    if perf.exists():
        keytab += "<h3>Performance and cost</h3><pre>" + esc(json.dumps(ER.jload(perf), indent=1)) + "</pre>"
    page = (PAGE.replace("__NOTE__", esc(a.note)).replace("__SEED__", str(a.seed)).replace("__N__", str(len(parts)))
            .replace("__CLIPS__", "".join(parts)).replace("__PAIRS__", pairs_block).replace("__KEY__", keytab)
            .replace("__RN__", json.dumps(RATINGS)))
    (out / "index.html").write_text(page, encoding="utf-8")
    ER.jdump(out / "answer_key.json", {"seed": a.seed, "clips": key, "polish_pairs": pair_meta})
    ER.jdump(out / "review.json", [{"neutral_id": r["neutral_id"], "arm": r["arm"], "gates": r["gates"],
                                    "entities": r["entities"], "card": {k: v for k, v in r["card"].items() if k != "file_gate"}}
                                   for r in sorted(recs, key=lambda r: r["neutral_id"])])
    missing = [k["review_file"] for k in key if not Path(k["review_file"]).exists()]
    print("clips:", len(key), "pairs:", len(pairs), "missing:", missing, "->", out / "index.html")


if __name__ == "__main__":
    main()
