"""Review page v2: the original A/B/C comparison plus Version D and the automated generalization clips, with what the director
decided, which images it chose or rejected (and why), the critic's findings, revisions with their diffs, QA and audio stems.

    python -m creative.review_page2 --out runs-poc/REVIEW
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTO = ROOT / "runs-poc" / "auto"
E = html.escape


def rd(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def job_section(job: str, title: str, out: Path) -> str:
    jd = AUTO / job
    if not (jd / "history.json").exists():
        return f"<h2>{E(title)}</h2><p class='bad'>Not rendered.</p>"
    hist = rd(jd / "history.json")
    read = rd(jd / "response_read.json")
    cands = {c["path"]: c for n in rd(jd / "candidates.json") for c in n["candidates"]}
    needs = rd(jd / "candidates.json")
    plan_resp = rd(jd / "response_plan.json")
    critic = rd(jd / "response_critic.json") if (jd / "response_critic.json").exists() else None
    parts = [f"<h2>{E(title)}</h2>",
             f"<p><b>Director's read:</b> {E(read['story'].get('promise', ''))}<br><b>Type:</b> {E(str(read['story'].get('type')))} · "
             f"<b>Approach:</b> {E(read['approach'].get('summary', ''))}</p>"]
    parts.append('<div class="grid">')
    for h in hist:
        v = h["version"]
        src = Path(h["final"]["path"])
        src = src if src.is_absolute() else ROOT / src
        dst = f"{job}-{v}.mp4"
        shutil.copy(src, out / dst)
        q = rd(jd / "versions" / v / "qa.json")
        b = rd(jd / "versions" / v / "build.json")
        st = b["audio"].get("stems") or {}
        why = h["why"]
        label = {"director": "director's edit", "critic": "after the automated critic's fixes", "owner_revision": "owner revision: " + why.get("request", ""),
                 "owner_rollback": f"rollback to {why.get('to')}", "engine_update": "re-rendered with engine fixes, same plan"}.get(why.get("by"), why.get("by"))
        parts.append(f'<div class="card"><b>{E(job)} {v}</b> <span class="muted">({E(label)})</span><video src="{dst}#t=0.6" controls preload="metadata"></video>'
                     f'<ul><li>{q["probe"]["duration_s"]} s · {q["loudness"]["integrated_lufs"]} LUFS · TP {q["loudness"]["true_peak_dbfs"]} dBTP</li>'
                     f'<li>dialogue vs music+SFX margin: {st.get("dialogue_minus_background_lu")} LU · music {"yes" if b["audio"]["music"] else "no"} · {b["audio"]["sfx_events"]} SFX</li>'
                     f'<li>QA: <span class="{"ok" if q["passed"] else "bad"}">{"all checks pass" if q["passed"] else "FAILED " + ", ".join(k for k, x in q["checks"].items() if not x)}</span></li>'
                     f'<li>render {b["timings"]["total_s"]} s</li></ul>')
        if why.get("diff"):
            d = why["diff"]
            parts.append(f'<div class="muted">changed: {E(", ".join(d["changed_decisions"] + d["changed_parts"]) or "-")} · removed: {E(", ".join(d["removed_decisions"]) or "-")} · '
                         f'unchanged decisions: {len(d["unchanged_decisions"])} · music unchanged: {d.get("music_unchanged", d.get("music_kept"))} · music present: {d.get("music_present", True)}</div>')
        parts.append(f'<div class="muted">sha256 <code>{sha(out / dst)}</code></div></div>')
    parts.append("</div>")
    # images: chosen and rejected
    final_v = hist[-1]["version"]
    fb = rd(jd / "versions" / final_v / "build.json")
    parts.append("<h3>Decisions in the latest version</h3><table><tr><th>id</th><th>technique</th><th>time</th><th>spoken words</th><th>image (level)</th><th>purpose / relevance</th></tr>")
    for d in fb["decisions"]:
        img = d.get("asset")
        c = cands.get(img) if img else None
        imgtxt = f"{c['title'][:60]} [{c['licence']}] (L{d.get('asset_level')})" if c else ("-" if not img else img)
        parts.append(f"<tr><td>{E(d['id'])}</td><td>{E(d['technique'])}</td><td>{d['_t0']:.2f}-{d['_t1']:.2f}</td><td>{E(d['_spoken'] or '')}</td>"
                     f"<td>{E(imgtxt)}</td><td>{E(d.get('purpose') or '')}<br><span class='muted'>{E(d.get('relevance') or '')}</span></td></tr>")
    parts.append("</table>")
    parts.append("<h3>B-roll needs: what was searched, what was used, what was rejected</h3><table><tr><th>need</th><th>target level</th><th>candidates found</th><th>outcome</th></tr>")
    rej = {r.get("need_id"): r.get("why") for r in plan_resp.get("rejected", [])}
    used_by_need = {}
    for d in rd(jd / "versions" / final_v / "plan.json")["decisions"]:
        p = d.get("params", {}).get("photo")
        if p and p in cands:
            used_by_need.setdefault(p.split("/")[-2], []).append(d["id"])
    for n, nd in zip(read["needs"], needs):
        nid = n["need_id"]
        key = nid.lower()
        outcome = ("used by " + ", ".join(used_by_need[key])) if key in used_by_need else ("rejected: " + (rej.get(nid) or "no candidate chosen") + f" -> fallback {n.get('fallback')}")
        parts.append(f"<tr><td>{E(nid)}: {E(n['subject'])}</td><td>{n['level_target']}</td><td>{len(nd['candidates'])}"
                     + (f" <a href='../auto/{job}/{E(nd['sheet'].split(job + '/', 1)[1])}'>sheet</a>" if nd.get("sheet") else "") + f"</td><td>{E(outcome)}</td></tr>")
    parts.append("</table>")
    if critic:
        sc = critic.get("scores", {})
        parts.append(f"<h3>Automated critic (on {E(hist[0]['version'])}): verdict {E(critic.get('verdict', ''))}</h3><p>scores: "
                     + " · ".join(f"{E(k)} {v}" for k, v in sc.items()) + f"</p><p class='muted'>{E(critic.get('notes', ''))}</p><ul>"
                     + "".join(f"<li>{p.get('t')} s {E(str(p.get('decision') or ''))} [{E(p.get('severity', ''))}]: {E(p.get('what', ''))}</li>" for p in critic.get("problems", [])) + "</ul>")
    revs = sorted(jd.glob("revisions/r*/result.json"), key=lambda p: int(p.parent.name[1:]))
    if revs:
        parts.append("<h3>Natural-language revisions (owner-style requests)</h3><table><tr><th>request</th><th>interpreter</th><th>ops</th><th>outcome</th></tr>")
        for rp in revs:
            res = rd(rp)
            req = rd(rp.parent / "request.json")
            if res.get("no_change"):
                out = "no change: " + (res.get("explanation") or "")
            else:
                d = res["diff"]
                out = (f"{res['new_version']}: changed {', '.join(d['changed_decisions'] + d['changed_parts']) or '-'}; "
                       f"unchanged {', '.join(d['unchanged_decisions'])}; music present {d.get('music_present', True)}")
            parts.append(f"<tr><td>{E(req['text'])}{(' (at ' + str(req['at_s']) + ' s)') if req.get('at_s') else ''}</td><td>{E(res['interpreter'])}</td>"
                         f"<td><code>{E(json.dumps(res['ops']))}</code></td><td>{E(out)}</td></tr>")
        parts.append("</table>")
    return "".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    head = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Creative engine: D and generalization test</title>
<style>body{font:15px/1.45 system-ui,Segoe UI,Arial;background:#0e1116;color:#e8ecf1;margin:0;padding:24px 28px 60px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:19px;margin:34px 0 8px;border-top:1px solid #232b37;padding-top:18px}h3{font-size:15px;margin:18px 0 6px}
.muted{color:#9aa4b2;font-size:13px}.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;align-items:start}
.card{background:#161b23;border:1px solid #232b37;border-radius:12px;padding:10px}video{width:100%;border-radius:8px;background:#000;aspect-ratio:9/16}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-top:1px solid #232b37;padding:5px 6px;text-align:left;vertical-align:top}
.ok{color:#5bd38b}.bad{color:#ff6b6b}code{font-size:11px;color:#b9c3d0;word-break:break-all}a{color:#8ab4ff}
.warn{background:#2a2112;border:1px solid #5c4413;border-radius:10px;padding:10px 14px}</style></head><body>
<h1>Creative engine: Version D and the automated generalization test</h1>
<div class="muted">PRIVATE. NOT CAMPAIGN-READY. Do not post. Every plan below was written by an automated director (a separate Claude instance
with only the generic instructions), checked by deterministic validators, reviewed by an automated critic, and rendered locally.
Nobody hand-authored a clip-specific plan. A, B and C stay unchanged on <a href="index.html">the original page</a>.</div>
<div class="warn" style="margin-top:12px">Before posting anything: music is the owner's Meta Sound Collection track (Instagram/Facebook only),
and both briefs are silent on music. Licensed stock and Commons photos are not "campaign footage": an open question for Serhant. CC BY images
need attribution in the caption.</div>"""
    finals = {}
    for j in ("D", "G1", "G2", "G3"):
        hist = rd(AUTO / j / "history.json")
        auto_v = [h for h in hist if h["why"].get("by") in ("director", "critic", "engine_update")][-1]["version"]
        finals[j] = auto_v
    watch = ("<h2>Watch these first</h2><ul>"
             f"<li><b>Version D</b> (P03, automated): <a href='D-{finals['D']}.mp4'>D-{finals['D']}.mp4</a>, then the revision demos D-v4 to D-v6 below</li>"
             f"<li><b>G1</b> personal story / advice (Serhant): <a href='G1-{finals['G1']}.mp4'>G1-{finals['G1']}.mp4</a></li>"
             f"<li><b>G2</b> business insight (Higgsfield): <a href='G2-{finals['G2']}.mp4'>G2-{finals['G2']}.mp4</a></li>"
             f"<li><b>G3</b> numbers (Higgsfield): <a href='G3-{finals['G3']}.mp4'>G3-{finals['G3']}.mp4</a></li></ul>"
             "<p class='muted'>Earlier versions in each section show the pipeline at work: the director's first render (v1), the automated critic's fixes, and engine "
             "fixes the critics' findings led to. Every version is immutable; nothing was deleted.</p>")
    body = [watch, job_section("D", "Version D: P03 (Serhant), combining B's flow with C's composition", out),
            job_section("G1", "Generalization 1: personal story / advice (Serhant, P05 segment)", out),
            job_section("G2", "Generalization 2: business insight (Higgsfield: searching for product-market fit)", out),
            job_section("G3", "Generalization 3: numbers (Higgsfield: $99 a month to $6M a year)", out)]
    (out / "v2.html").write_text(head + "".join(body) + "</body></html>", encoding="utf-8")
    print(out / "v2.html")


if __name__ == "__main__":
    main()
