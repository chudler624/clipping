"""Consolidated production-correction review page: runs/v35/REVIEW/index.html (+ clips/, frames/, verification.json).

Section A  before/after production corrections (actual frames at 0, 0.5, 1, 2, 3 s + measured headline/face/head-room numbers)
Section B  improved Serhant clips (P01-P08): player, duration, headline, spoken opening/ending, technical + campaign status, caption, approval
Section C  strong shorter alternatives (S1, S2): separate, need explicit owner approval (< 30 s)
Section D  music / sound-effect comparisons (the three completed experiments)
Notes      campaign status, remaining blockers, verification table

    python scripts/prod_review_page.py
"""
from __future__ import annotations
import html, json, re, shutil, subprocess, sys, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import serhant_review as SRV  # noqa: E402
import diag_review_page as DRP  # noqa: E402  (audio sets, labels, helpers)

OUT = ROOT / "runs" / "v35" / "REVIEW"
PROD = ROOT / "runs" / "v35" / "prod"
DIAG = ROOT / "runs" / "v34" / "diag"
DRP.OUT = OUT
e, jl, sha, probe_dur = DRP.e, DRP.jl, DRP.sha, DRP.probe_dur
PUB = ["Approve for posting (Instagram version)", "Approve after the changes I list", "Do not approve"]
DIMS = [("moment", "Moment / story"), ("hook", "Opening hook"), ("headline", "Headline"), ("complete", "Story completeness"), ("captions", "Caption quality"),
        ("visual", "Visual presentation (headline clear of face, head room)"), ("audio", "Audio quality"), ("overall", "Overall engagement")]
FRAME_TS = [0.05, 0.5, 1.0, 2.0, 3.0]


def copy(src: Path, name: str) -> str:
    return DRP.copy(src, name)


def strip(video: Path, name: str, w: int = 216) -> str:
    (OUT / "frames").mkdir(parents=True, exist_ok=True)
    dst = OUT / "frames" / name
    tmp = []
    for i, t in enumerate(FRAME_TS):
        f = OUT / "frames" / f"_t{i}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1", "-vf", f"scale={w}:-2", str(f)], check=True)
        tmp.append(f)
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for f in tmp:
        cmd += ["-i", str(f)]
    subprocess.run(cmd + ["-filter_complex", f"hstack=inputs={len(tmp)}", str(dst)], check=True)
    for f in tmp:
        f.unlink()
    return f"frames/{name}"


def caption(headline: str, platform: str = "Instagram") -> str:
    base = (f"#ad · {headline}. Ryan Serhant on The Inside Deal with Sam Schneider. Credit: The Inside Deal. ")
    if platform == "YouTube":
        base += "Watch the full Ryan Serhant episode on The Inside Deal's YouTube channel. "
    return base + "#TheInsideDeal #SamSchneider"


def compliance(card: dict, alt: bool = False) -> str:
    wm = card["platform_files"]["Instagram"]
    rows = [(wm["watermark_ok"], f"Instagram watermark (logo + @insidedealpodcast) present in {wm['watermark_present']} sampled frames, placed away from the corners (box {card['watermark_box']})"),
            (True, "On-screen “#ad · paid promotion” for the first 3 s (project default; the brief only says to preserve applicable disclosures)"),
            (True, "Real footage from the owner-supplied episode file (size and name match the brief's Drive file; no AI-generated footage)"),
            (None, "Caption: the suggested caption below carries #TheInsideDeal #SamSchneider, the credit and the #ad prefix, but nothing is posted; you paste it"),
            (None, "YouTube Shorts needs the watch-the-full-episode line (second caption below); this file is the Instagram version only"),
            (None, "Instagram submission needs your analytics screen recording; engagement 0.8%, 40% tier-1 views, 2,000 views and payout rules are POST-publication and cannot be known yet")]
    if alt:
        rows.append((False, "Shorter than 30 s: the brief sets no minimum, but this is your stated preference, so it needs your explicit approval as a separate alternative"))
    return "<ul class='comp'>" + "".join(f"<li>{SRV.chip(ok, t) if ok is not None else '<span class=\"b warn\">pending</span> ' + e(t)}</li>" for ok, t in rows) + "</ul>"


def clip_block(c: dict, card: dict, ver: dict, ecs: dict, vis: dict, frames: dict, rec: dict, before: dict | None, alt: bool) -> tuple[str, dict]:
    pid = c["prod_id"]
    v = ver.get(card["file"])
    ec = ecs.get(card["path"]) or {}
    rd, ok = SRV.readiness(card, v, ec, vis.get(card["file"], {}))
    rel = copy(Path(card["platform_files"]["Instagram"]["path"]), f"{pid}.mp4")
    dur = probe_dur(OUT / rel)
    fr = frames.get(card["path"], {})
    fchip = SRV.chip(not fr.get("headline_face_overlap_any", True) and fr.get("headline_visible_at_0", False),
                     f"actual frames: headline never touches the face (min gap to head {fr.get('min_headline_to_head_gap_px')} px), head fully in frame (head top {fr.get('min_head_top_px')} px from the top, band {fr.get('band_px')} px)")
    orig = c["original_reviewer"]
    mand = "".join(f"<li><b>{e(m['code'])}</b>: {e(m['detail'])}</li>" for m in rec["mandatory"]) or "<li>none</li>"
    flags = "".join(f"<li><b>{e(f['code'])}</b>: {e(f.get('text',''))}</li>" for f in rec["flags"]) or "<li>none</li>"
    rate = "".join(f'<label>{e(n)} <select data-k="{pid}|{k}"><option value="">-</option>' + "".join(f"<option>{i}</option>" for i in range(1, 8)) + "</select></label>" for k, n in DIMS)
    pub = f'<label>Publication approval <select data-k="{pid}|pub"><option value="">-</option>' + "".join(f"<option>{e(p)}</option>" for p in PUB) + "</select></label>"
    bef = ""
    if before:
        brel = copy(Path(before["path"]), f"{before['diag_id']}_before.mp4")
        bef = f"<details><summary>Original diagnostic export of this moment ({before['diag_id']}, {before['dur']:.1f} s) for comparison</summary><video controls preload='metadata' playsinline src='{brel}#t=0.1'></video></details>"
    h = f"""<section class="clip" id="{pid}"><h3>{pid}: {e(c['headline'])} {'<span class="b warn">shorter alternative: needs your approval</span>' if alt else ''}</h3>
<div class="row"><div><video controls preload="metadata" playsinline src="{rel}#t=0.1"></video><p class="small">1080x1920 MP4 · Instagram watermark · <b>{dur:.2f} s</b> · {('30 s or longer: meets your preference' if dur >= 30 else 'under 30 s')}</p>{bef}</div>
<div class="info"><p><b>Headline:</b> {e(c['headline'])}</p>
<p><b>Opening (re-transcribed from the MP4):</b> “{e(ec.get('spoken_opening', c['plan']['first_line'][:120]))}”</p>
<p><b>Ending (re-transcribed from the MP4):</b> “{e(ec.get('spoken_ending', c['plan']['last_line'][-120:]))}”</p>
<p class="small">Source {c['plan']['start']:.1f}-{c['plan']['end']:.1f} s · from diagnostic {c['from_diag']} · duration change: {e(c['change'])}</p>
<p><b>Revised creative recommendation:</b> <span class="b {'ok' if rec['recommendation'].startswith('publish') else 'bad'}">{e(rec['recommendation'].replace('_', ' '))}</span> · rank penalty {rec['rank_penalty']}</p>
<details><summary>Original reviewer rejection and review flags (reveal AFTER you have judged the clip)</summary>
<p class="small"><b>Original reviewer verdict for the diagnostic export {c['from_diag']}:</b> {e(orig['verdict'])}. <b>Reason:</b> {e(orig['reason'])}</p>
<p class="small">Mandatory (confirmed) conditions for this cut:</p><ul class="small">{mand}</ul><p class="small">Advisory review flags (kept visible, do not veto):</p><ul class="small">{flags}</ul></details>
<p><b>Suggested caption (Instagram):</b><br><code>{e(caption(c['headline']))}</code></p>
<details><summary>YouTube Shorts caption (with the required call to action)</summary><code>{e(caption(c['headline'], 'YouTube'))}</code></details></div></div>
<details class="tech" open><summary>Technical verification (automated; not a publication approval): {'all passed' if ok else 'ATTENTION: at least one check flagged'}</summary>{fchip} {rd}</details>
<details class="tech"><summary>Campaign compliance status</summary>{compliance(card, alt)}</details>
<div class="rate"><b>Your judgement</b> (1 = poor … 7 = excellent):<div class="rgrid">{rate}</div>{pub}
<textarea data-k="{pid}|note" placeholder="free-text feedback / changes you want"></textarea></div></section>"""
    tech = {"id": pid, "file": rel, "duration_s": round(dur, 3), "automated_checks_all_passed": ok, "frame_headline_clear_of_face": not fr.get("headline_face_overlap_any", True),
            "bytes": (OUT / rel).stat().st_size, "sha256": sha(OUT / rel), "source": card["platform_files"]["Instagram"]["path"], "meets_30s_preference": dur >= 30}
    return h, tech


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    man = jl(PROD / "manifest.json")
    cards = {(c.get("diag_id") or c["prod_id"]): c for c in jl(PROD / "cards_all.json")}
    ver, ecs, vis = jl(PROD / "verify.json"), jl(PROD / "export_check.json"), jl(PROD / "visual_all.json")
    frames = jl(PROD / "frames.json")
    recs = jl(PROD / "recalibration_prod.json")
    dman = {c["diag_id"]: c for c in jl(DIAG / "manifest.json")["clips"]}
    dcards = {c["diag_id"]: c for c in jl(DIAG / "cards_all.json")}
    techs, blocksB, blocksC, rowsA = [], [], [], []
    for c in man["clips"]:
        pid = c["prod_id"]
        if pid not in cards:
            continue
        d = dcards[c["from_diag"]]
        before = {"diag_id": c["from_diag"], "path": d["path"], "dur": d["duration_render_s"]}
        alt = c["role"] == "shorter_alternative"
        h, t = clip_block(c, cards[pid], ver, ecs, vis, frames, recs[pid], before, alt)
        (blocksC if alt else blocksB).append(h)
        t["section"] = "C" if alt else "B"
        techs.append(t)
        # Section A strips: before (diagnostic) vs after (this clip), actual frames
        if not alt:
            sb = strip(Path(d["path"]), f"{pid}_before.png")
            sa = strip(Path(cards[pid]["path"]), f"{pid}_after.png")
            fb = jl(ROOT / "runs/v35/frames_before.json").get(d["path"], {}) if (ROOT / "runs/v35/frames_before.json").exists() else {}
            fa = frames.get(cards[pid]["path"], {})
            rowsA.append(f"<tr><td><b>{pid}</b> ({c['from_diag']})</td><td><img src='{sb}'><br><span class='small'>before: headline over face = {fb.get('headline_face_overlap_any', 'n/a')}</span></td>"
                         f"<td><img src='{sa}'><br><span class='small'>after: headline over face = {fa.get('headline_face_overlap_any')}; min gap headline→head {fa.get('min_headline_to_head_gap_px')} px</span></td></tr>")
    # Section D (audio: the three completed experiments, preserved)
    blocksD = []
    for sid, title, style, asset in DRP.AUDIO_SETS:
        players = []
        for k, name, lab in DRP.AUDIO_FILES:
            src = DRP.AUDIO / sid / name
            rel = copy(src, f"audio_{sid}_{k}{'' if k == 'A' else '_EXPERIMENTAL'}.mp4")
            dur = probe_dur(OUT / rel)
            techs.append({"id": f"audio_{sid}_{k}", "section": "D", "file": rel, "duration_s": round(dur, 3), "bytes": (OUT / rel).stat().st_size, "sha256": sha(OUT / rel), "source": str(src)})
            sel = "".join(f'<label>{e(n)} <select data-k="aud|{sid}|{k}|{kk}"><option value="">-</option>' + "".join(f"<option>{i}</option>" for i in range(1, 8)) + "</select></label>"
                          for kk, n in (("dialogue", "Dialogue intelligibility"), ("fit", "Music fit"), ("sfx", "Effects taste (C)"), ("distract", "Distraction (7 = very)"), ("overall", "Overall")))
            tag = "" if k == "A" else f"<p class='b warn'>{e(DRP.LABEL)}</p>"
            players.append(f"<div class='aud'><b>{e(lab)}</b>{tag}<video controls preload='metadata' playsinline src='{rel}#t=0.1'></video><p class='small'>{dur:.2f} s</p><div class='rgrid1'>{sel}</div></div>")
        blocksD.append(f"<section class='clip' id='aud_{sid}'><h3>{e(title)}</h3><p class='small'>Style: {e(style)} · music asset: {e(asset)} (CC0, record in config/audio/rights/). Same video, captions, headline, framing and watermark in A, B, C; only the audio differs.</p>"
                       f"<div class='row'>{''.join(players)}</div><div class='rate'><label>Best version <select data-k='aud|{sid}|best'><option value=''>-</option><option>A</option><option>B</option><option>C</option><option>no real difference</option></select></label>"
                       f"<textarea data-k='aud|{sid}|note' placeholder='what did the music / effects add or damage?'></textarea></div></section>")
    blockers = jl(PROD / "blockers.json") if (PROD / "blockers.json").exists() else []
    trows = "".join(f"<tr><td>{e(t['id'])}</td><td>{t['section']}</td><td>{e(t['file'])}</td><td>{t['duration_s']}</td><td>{t['bytes']:,}</td><td>{'pass' if t.get('automated_checks_all_passed') else ('n/a' if 'automated_checks_all_passed' not in t else 'FLAG')}</td></tr>" for t in techs)
    page = TEMPLATE
    for k, v in {"@@A@@": "".join(rowsA), "@@B@@": "".join(blocksB), "@@C@@": "".join(blocksC) or "<p>No shorter alternatives.</p>", "@@D@@": "".join(blocksD),
                 "@@BLOCKERS@@": "".join(f"<li>{e(b)}</li>" for b in blockers), "@@TECH@@": trows, "@@NB@@": str(len(blocksB)), "@@NC@@": str(len(blocksC)),
                 "@@DIMS@@": json.dumps(DIMS), "@@PUB@@": json.dumps(PUB)}.items():
        page = page.replace(k, v)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    (OUT / "verification.json").write_text(json.dumps({"files": techs}, indent=1), encoding="utf-8")
    print(OUT / "index.html", "B:", len(blocksB), "C:", len(blocksC), "audio: 9", "mp4:", len(list((OUT / "clips").glob("*.mp4"))))


TEMPLATE = r"""<!doctype html><meta charset="utf-8"><title>Serhant production corrections: review</title>
<style>body{font:15px/1.45 system-ui,sans-serif;max-width:1300px;margin:20px auto;padding:0 14px;background:#101114;color:#e8e8ea}
nav{position:sticky;top:0;background:#101114;padding:6px 0;border-bottom:1px solid #333;z-index:5}nav a{margin-right:10px;color:#8cf}
.clip{border:1px solid #333;border-radius:8px;padding:14px;margin:18px 0;background:#181a1f}.row{display:flex;gap:22px;flex-wrap:wrap}.info{flex:1;min-width:300px}
video{width:300px;max-height:540px;background:#000;border-radius:6px}.aud{flex:1;min-width:300px}.b{display:inline-block;padding:2px 8px;border-radius:10px;margin:2px;font-size:12px}.ok{background:#14532d}.bad{background:#7f1d1d}.warn{background:#713f12}
.rgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:6px;margin:6px 0}.rgrid1{display:grid;gap:4px}textarea{width:100%;height:56px;margin-top:6px;background:#0d0e11;color:#eee}select{margin-left:6px;background:#0d0e11;color:#eee}
.small{font-size:12px;color:#aaa}.tech{background:#14161a;border:1px dashed #444;padding:6px;margin:6px 0;font-size:12px}.rate{margin-top:8px}button{padding:8px 14px;margin:4px;cursor:pointer}
table{border-collapse:collapse;margin:6px 0}td,th{border:1px solid #444;padding:4px 8px;font-size:13px;text-align:left;vertical-align:top}code{color:#9cf;white-space:pre-wrap}h2{border-top:2px solid #444;padding-top:14px}
.note{background:#1d2a3a;padding:8px 12px;border-radius:6px}.redbox{background:#3a1d1d;padding:8px 12px;border-radius:6px}img{max-width:100%}ul.comp{margin:4px 0;padding-left:18px}</style>
<h1>Ryan Serhant × The Inside Deal: production corrections</h1>
<p class="note">Nothing here is published, submitted or approved; <b>human review is mandatory before publication</b>. The 30-second minimum is <b>your preference, not a campaign rule</b> (the brief states no duration). Music and effects have no campaign permission. $0 spent. Your ratings are your preferences and perceived readiness, not audience performance.</p>
<nav><a href="#A">A Before / after</a><a href="#B">B Improved clips (@@NB@@)</a><a href="#C">C Shorter alternatives (@@NC@@)</a><a href="#D">D Music &amp; effects (9)</a><a href="#N">Notes &amp; blockers</a>
<button onclick="exportAll()">Export ratings and approvals (JSON)</button></nav>
<h2 id="A">Section A: before / after production corrections</h2>
<p>Real frames from the exported MP4s at 0, 0.5, 1, 2 and 3 s (the headline is on screen for 3.5 s). <b>Before</b> = the diagnostic export; <b>after</b> = the corrected export. Corrections: the speaker is cropped for the region below a band reserved for the disclosure and headline (so text never sits on the speaker); and the crop no longer starts below the speaker's hair.</p>
<table><tr><th>clip</th><th>before</th><th>after</th></tr>@@A@@</table>
<h2 id="B">Section B: improved Serhant clips</h2>@@B@@
<h2 id="C">Section C: strong shorter alternatives (separately labelled; need your explicit approval)</h2>@@C@@
<h2 id="D">Section D: music and sound-effect comparisons (completed earlier, preserved)</h2>
<p class="redbox"><b>Experimental audio - not cleared for campaign submission.</b> CC0 music with rights records; effects synthesised locally; campaign permission unknown; Content ID not ruled out. These three tests use the earlier reference clips, not the new batch.</p>@@D@@
<h2 id="N">Notes: remaining blockers and verification</h2><ul>@@BLOCKERS@@</ul>
<table><tr><th>id</th><th>section</th><th>file</th><th>seconds</th><th>bytes</th><th>automated checks</th></tr>@@TECH@@</table>
<script>
const DIMS=@@DIMS@@, PUB=@@PUB@@;
const store=JSON.parse(localStorage.getItem('serhant_prod_v35')||'{}');
document.querySelectorAll('[data-k]').forEach(el=>{const k=el.dataset.k;if(store[k])el.value=store[k];const f=()=>{store[k]=el.value;localStorage.setItem('serhant_prod_v35',JSON.stringify(store));};el.addEventListener('change',f);el.addEventListener('input',f);});
function exportAll(){const out={page:'serhant-production-v35',dimensions:DIMS,approval_options:PUB,ratings:store,exported:new Date().toISOString()};
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(out,null,1)],{type:'application/json'}));a.download='ratings_serhant_production.json';a.click();}
</script>"""

if __name__ == "__main__":
    main()
