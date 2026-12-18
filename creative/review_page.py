"""Build the local A/B/C review page from the actual run artefacts (QA, build reports, rights records).
    python -m creative.review_page --a A.mp4 --runs runs-poc/B runs-poc/C --out runs-poc/REVIEW
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--a-scan", required=True)
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--d-version", help="add Version D (runs-poc/auto/D/versions/<v>) as a fourth column")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    A = Path(a.a)
    shutil.copy(A, out / "A.mp4")
    cards = []
    a_prof = json.loads((Path(a.a_scan) / "profile.json").read_text(encoding="utf-8"))["measured"]
    cards.append({"id": "A", "title": "Version A: existing app output (approved P03 v1, unchanged)", "file": "A.mp4", "sha": sha(out / "A.mp4"),
                  "facts": [f"{a_prof['shots']} shot, {a_prof['cuts_per_10s']} cuts/10 s", f"{a_prof['audio']['integrated_lufs']} LUFS",
                            "single static face-tracked framing; red headline box 0-3.5 s; upper-case captions; watermark pill; #ad disclosure"],
                  "decisions": [], "qa": None})
    assets = {}
    for r in a.runs:
        r = Path(r)
        b = json.loads((r / "build.json").read_text(encoding="utf-8"))
        q = json.loads((r / "qa.json").read_text(encoding="utf-8"))
        prof = json.loads((r / "scan" / "profile.json").read_text(encoding="utf-8"))["measured"]
        plan = json.loads((ROOT / "runs-poc" / "plans" / f"{b['plan']}.json").read_text(encoding="utf-8"))
        vid = b["plan"].split("-")[-1]
        shutil.copy(Path(q["file"]), out / f"{vid}.mp4")
        st = b["audio"].get("stems", {})
        cards.append({"id": vid, "title": plan["title"], "file": f"{vid}.mp4", "sha": sha(out / f"{vid}.mp4"),
                      "facts": [f"{prof['shots']} shots, {prof['cuts_per_10s']} cuts/10 s (median shot {prof['shot_s']['median']} s)",
                                f"{q['loudness']['integrated_lufs']} LUFS, true peak {q['loudness']['true_peak_dbfs']} dBTP",
                                f"dialogue {st.get('dialogue_lufs')} LUFS vs music+SFX {st.get('background_lufs')} LUFS (margin {st.get('dialogue_minus_background_lu')} LU)",
                                f"{b['audio']['sfx_events']} SFX events, music: {'yes' if b['audio']['music'] else 'no'}",
                                f"build {b['timings']['total_s']} s on this laptop (plate {b['timings']['plate_s']} s, graphics {b['timings']['overlay_s']} s)"],
                      "decisions": b["decisions"], "qa": q})
        for d in plan["decisions"]:
            refs = [d.get("params", {}).get("photo")] + [it.get("photo") for it in d.get("params", {}).get("items", []) if isinstance(it, dict)]
            for ref in filter(None, refs):
                rp = ROOT / (ref + ".rights.json")
                if rp.exists():
                    assets[ref] = json.loads(rp.read_text(encoding="utf-8"))
        if plan["audio"].get("music"):
            m = plan["audio"]["music"]["file"]
            assets[m] = json.loads((ROOT / (m + ".rights.json")).read_text(encoding="utf-8"))
    if a.d_version:
        vd = ROOT / "runs-poc" / "auto" / "D" / "versions" / a.d_version
        q = json.loads((vd / "qa.json").read_text(encoding="utf-8"))
        b = json.loads((vd / "build.json").read_text(encoding="utf-8"))
        shutil.copy(Path(q["file"]), out / "D.mp4")
        st = b["audio"].get("stems") or {}
        cards.append({"id": "D", "title": "Version D: automated director + critic (B's flow, C's composition, your feedback)", "file": "D.mp4", "sha": sha(out / "D.mp4"),
                      "facts": [f"{len(b['decisions'])} director decisions; {q['loudness']['integrated_lufs']} LUFS, TP {q['loudness']['true_peak_dbfs']} dBTP",
                                f"music bed {st.get('dialogue_minus_background_lu')} LU under the voice (calibrated)",
                                "plan written by an automated director, reviewed by an automated critic; details and revisions on v2.html"],
                      "decisions": [], "qa": q})
    E = html.escape
    parts = ["""<!DOCTYPE html><html><head><meta charset="utf-8"><title>P03 A/B/C creative proof of concept</title>
<style>body{font:15px/1.45 system-ui,Segoe UI,Arial;background:#0e1116;color:#e8ecf1;margin:0;padding:24px 28px 60px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:26px 0 8px}.muted{color:#9aa4b2}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;align-items:start}
.card{background:#161b23;border:1px solid #232b37;border-radius:12px;padding:12px}
video{width:100%;border-radius:8px;background:#000;aspect-ratio:9/16}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-top:1px solid #232b37;padding:5px 6px;text-align:left;vertical-align:top}
.ok{color:#5bd38b}.bad{color:#ff6b6b}button{background:#2b6ef2;color:#fff;border:0;border-radius:8px;padding:8px 14px;font-weight:600;cursor:pointer}
code{font-size:12px;color:#b9c3d0;word-break:break-all}.warn{background:#2a2112;border:1px solid #5c4413;border-radius:10px;padding:10px 14px}</style></head><body>
<h1>P03 "20M watched our LA property tour": Version A vs B vs C vs D</h1><p><a href="v2.html" style="color:#8ab4ff">Version D in detail, revisions, and the automated generalization test (G1-G3)</a></p>
<div class="muted">Same source segment (Inside Deal, Ryan Serhant, 1832.12-1870.35 s). PRIVATE PROOF OF CONCEPT. NOT CAMPAIGN-READY. Do not post. Nobody has listened to B or C yet.</div>
<p><button onclick="document.querySelectorAll('video').forEach(v=>{v.currentTime=0;v.play()})">Play all from start</button>
<button onclick="document.querySelectorAll('video').forEach(v=>v.pause())">Pause all</button>
<span class="muted"> Each player has its own sound; mute two to compare audio.</span></p><div class="grid">"""]
    for c in cards:
        parts.append(f'<div class="card"><b>{E(c["title"])}</b><video src="{c["file"]}#t=0.6" controls preload="metadata"></video>'
                     f'<ul>{"".join(f"<li>{E(x)}</li>" for x in c["facts"])}</ul><div class="muted">sha256 <code>{c["sha"]}</code></div>')
        if c["qa"]:
            q = c["qa"]
            parts.append("<table>" + "".join(f'<tr><td>{E(k)}</td><td class="{"ok" if v else "bad"}">{"pass" if v else "FAIL"}</td></tr>' for k, v in q["checks"].items()) + "</table>")
        parts.append("</div>")
    parts.append("</div>")
    for c in cards[1:]:
        parts.append(f"<h2>Version {c['id']}: creative decisions (anchored to the spoken words, times in the output)</h2><table><tr><th>id</th><th>technique</th><th>time</th><th>spoken words</th><th>purpose</th><th>conf.</th></tr>")
        for d in c["decisions"]:
            parts.append(f"<tr><td>{E(d['id'])}</td><td>{E(d['technique'])}</td><td>{d['_t0']:.2f}-{d['_t1']:.2f}</td><td>{E(d['_spoken'] or '')}</td><td>{E(d.get('purpose') or '')}</td><td>{d.get('confidence')}</td></tr>")
        parts.append("</table>")
    parts.append("<h2>Assets used and their rights (local preview only)</h2><table><tr><th>file</th><th>licence</th><th>attribution / source</th></tr>")
    for ref, rec in sorted(assets.items()):
        parts.append(f"<tr><td><code>{E(ref)}</code></td><td>{E(rec.get('licence', ''))}</td><td>{E(rec.get('attribution') or rec.get('origin') or '')} <a href=\"{E(rec.get('page') or rec.get('licence_url') or '')}\">source</a></td></tr>")
    parts.append("<tr><td><code>assets-poc/sfx-cc0/*</code></td><td>CC0 1.0</td><td>Kenney packs and Freesound CC0 sounds (per-sound table in assets-poc/sfx-cc0/LICENSES.md)</td></tr></table>")
    parts.append("""<h2>Before any of this could be posted</h2><div class="warn"><ul>
<li>The Serhant brief says "Use real campaign footage. AI-generated footage is prohibited." The photos are real, licensed stills, not campaign footage. Whether stock B-roll is allowed is an open campaign question.</li>
<li>CC BY photos need an attribution line in the post caption. Some photos show third-party billboards or broadcaster branding (Times Square, a TV crew).</li>
<li>The music track (Meta Sound Collection) covers Instagram/Facebook only. The brief neither permits nor prohibits music.</li>
<li>"Founder, SERHANT." in Version B needs the owner to check it. The disclosure wording is the project default.</li></ul></div></body></html>""")
    (out / "index.html").write_text("".join(parts), encoding="utf-8")
    print(out / "index.html")


if __name__ == "__main__":
    main()
