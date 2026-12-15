"""Measured verification of the Story Edit comparison versions as the RUNNING app serves them (not a test database).

For each clip A (clean, untouched), B (pictures only) and C (pictures + audio):
  * the bytes the app's own /media route returns are hashed and compared with the stored hash and with the file on disk; A, B and C must all differ; a Range request must answer 206
  * probe, full decode, frame counts, resolution, fps, duration
  * a clean control re-render (same spec, no story, scratch folder outside the data dir) separates "re-rendering today differs from the original" from "the Story Edit changed something else"
  * B vs the control: frames outside every edit window are (near) identical, frames inside differ, the dialogue is bit-identical, sync lag 0
  * before / during / after frames of every edit (A over B) as a contact sheet, for a person to look at
  * C: video stream identical to B, loudness, true peak, level of what was added (music, effect) against the dialogue in speech and in gaps, effect-to-dialogue ratio
It cannot listen. Nothing here is registered, approved or posted.

    app/.venv/Scripts/python.exe app/e2e/owner_verify_media.py --port 8771 --data app/data-rehearsal P03 P05
"""
from __future__ import annotations
import argparse, array, hashlib, json, math, os, re, shutil, sqlite3, subprocess, sys
from pathlib import Path
import httpx
APP = Path(__file__).resolve().parents[1]; ROOT = APP.parent
sys.path[:0] = [str(APP), str(ROOT), str(APP / "e2e")]
import story_verify_media as V                                                  # noqa: E402
from backend.settings import Settings                                           # noqa: E402
ADAPTER = Settings().adapter_command()

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, required=True); ap.add_argument("--data", required=True); ap.add_argument("--snapshot", default="")
ap.add_argument("codes", nargs="*", default=["P03", "P05"])
a = ap.parse_args()
DATA = Path(a.data).resolve(); BASE = f"http://127.0.0.1:{a.port}"
FR = APP / "e2e" / "story-frames-owner"; FR.mkdir(parents=True, exist_ok=True)
CTRL = APP / "data-controls"; CTRL.mkdir(exist_ok=True)
tok = (DATA / "auth" / "session-token").read_text().strip()
c = httpx.Client(base_url=BASE, headers={"x-clipops": "1"}, timeout=300)
assert c.get(f"/auth/{tok}").status_code in (302, 303)
made = json.loads((DATA / "story-versions-made.json").read_text(encoding="utf-8"))
snap = json.loads(Path(a.snapshot).read_text()) if a.snapshot else None
con = sqlite3.connect(f"file:{DATA / 'clipops.sqlite3'}?mode=ro", uri=True)


def row(vid):
    r = con.execute("select mp4_path, sha256, spec_json, duration_s from clip_version where id=?", (vid,)).fetchone()
    return {"path": Path(r[0]), "sha256": r[1], "spec": json.loads(r[2]), "duration_s": r[3]}


def route_hash(vid):
    h = hashlib.sha256(); n = 0
    with c.stream("GET", f"/media/versions/{vid}") as r:
        assert r.status_code == 200, r.status_code
        ctype = r.headers.get("content-type")
        for b in r.iter_bytes(1 << 20): h.update(b); n += len(b)
    rr = c.get(f"/media/versions/{vid}", headers={"Range": "bytes=0-99"})
    return {"sha256": h.hexdigest(), "bytes": n, "content_type": ctype, "range_status": rr.status_code}


def file_sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def control(code, a_vid):
    ra = row(a_vid); out = CTRL / f"{code}-clean-rerender"
    if (out / "clip.mp4").exists(): return out / "clip.mp4"
    spec = {k: ra["spec"][k] for k in ("start_k", "end_k", "payoff_k", "headline", "emphasis", "headline_layout", "trim_start_s", "trim_end_s", "caption_fixes", "style") if k in ra["spec"]}
    req = {"contract": "engine-adapter/1", "command": "render-version", "request_id": f"control-{code}", "profile": ra["spec"]["profile"], "preset": ra["spec"]["preset"], "out_dir": str(out), "spec": spec}
    rp = CTRL / f"{code}-req.json"; rp.write_text(json.dumps(req), encoding="utf-8")
    r = subprocess.run([*ADAPTER, "render-version", "--request", str(rp), "--storage-root", str(CTRL)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=APP)
    res = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{") and '"event": "result"' in l]
    assert res and res[-1].get("status") == "rendered", (r.stdout[-600:], r.stderr[-600:])
    return out / "clip.mp4"


def pcm_block(p, t0, t1, rate=8000):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0}", "-t", f"{t1 - t0}", "-i", str(p), "-map", "0:a", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"], capture_output=True)
    x = array.array("h"); x.frombytes(r.stdout[: len(r.stdout) // 2 * 2]); return x


def rms_db(x):
    if not len(x): return None
    m = math.sqrt(sum(v * v for v in x) / len(x)) / 32768
    return round(20 * math.log10(m), 1) if m > 0 else float("-inf")


def level_report(B, C, speech_win, gap_win, sfx):
    """What C added to B (music, effect), against the dialogue. C = g*B + added; g fitted by least squares over the clip."""
    dur = min(V.probe(B)["duration_s"], V.probe(C)["duration_s"]) - 0.1
    xb, xc = pcm_block(B, 0, dur), pcm_block(C, 0, dur)
    lag = int(round(V.sync_lag_ms(B, C, 1.0, 9.0, rate=8000, max_lag_ms=100) * 8000 / 1000))       # C is a few ms later than B (encoder delay): align first
    if lag > 0: xc = xc[lag:]
    elif lag < 0: xb = xb[-lag:]
    n = min(len(xb), len(xc)); xb, xc = xb[:n], xc[:n]
    num = sum(map(int.__mul__, xb, xc)); den = sum(v * v for v in xb) or 1
    g = num / den
    add = array.array("h", [max(-32768, min(32767, int(cv - g * bv))) for bv, cv in zip(xb, xc)])
    rate = 8000
    sl = lambda x, w: x[int(w[0] * rate): int(w[1] * rate)]
    rep = {"dialogue_gain_applied_db": round(20 * math.log10(abs(g)), 2) if g else None, "added_rms_db_whole": rms_db(add), "dialogue_rms_db_whole": rms_db(xb)}
    rep["speech"] = {"window_s": speech_win, "dialogue_rms_db": rms_db(sl(xb, speech_win)), "added_rms_db": rms_db(sl(add, speech_win))}
    rep["gap"] = {"window_s": gap_win, "dialogue_rms_db": rms_db(sl(xb, gap_win)), "added_rms_db": rms_db(sl(add, gap_win))} if gap_win else None
    for s in sfx:
        w = (s["t"], s["t"] + 0.7)
        rep.setdefault("sfx", []).append({"title": s["title"], "t": s["t"], "window_dialogue_rms_db": rms_db(sl(xb, w)), "window_added_rms_db": rms_db(sl(add, w)), "added_peak_db": round(20 * math.log10(max(1, max(abs(v) for v in sl(add, w))) / 32768), 1)})
    for k in ("speech", "gap"):
        if rep.get(k) and rep[k]["dialogue_rms_db"] is not None and rep[k]["added_rms_db"] is not None:
            rep[k]["dialogue_over_added_db"] = round(rep[k]["dialogue_rms_db"] - rep[k]["added_rms_db"], 1)
    return rep


def speech_windows(code, vid):
    d = c.get(f"/api/clips/{vid['clip_id']}").json()
    ver = next(v for v in d["versions"] if v["id"] == vid["id"])
    cues = [(l["start"] - ver["source_start"], l["end"] - ver["source_start"]) for l in d["transcript"] if l["end"] > ver["source_start"] and l["start"] < ver["source_start"] + ver["duration_s"]]
    return cues


results = {}
for code in a.codes:
    m = made[code]; A_id = m["clean_version"]; B_id = m["visuals"]["version_id"]; C_id = m["visuals_audio"]["version_id"]
    ids = {"A": A_id, "B": B_id, "C": C_id}; R = {k: row(v) for k, v in ids.items()}
    rec = {"ids": ids, "plan_id": m["plan_id"], "checks": {}}
    rec["route"] = {k: route_hash(v) for k, v in ids.items()}
    for k in ids:
        rec["checks"][f"{k}_route_hash_equals_stored_hash"] = rec["route"][k]["sha256"] == R[k]["sha256"]
        rec["checks"][f"{k}_file_on_disk_equals_stored_hash"] = file_sha(R[k]["path"]) == R[k]["sha256"]
        rec["checks"][f"{k}_range_request_206"] = rec["route"][k]["range_status"] == 206
    rec["checks"]["A_B_C_hashes_all_distinct"] = len({R[k]["sha256"] for k in ids}) == 3
    if snap:
        orig = next(v for v in snap["versions"] if v["id"] == A_id)
        rec["checks"]["A_equals_pre_change_snapshot_hash"] = orig["file_sha256"] == R["A"]["sha256"] == rec["route"]["A"]["sha256"]
    P = {k: V.probe(R[k]["path"]) for k in ids}; rec["probe"] = P
    rec["decode_clean"] = {k: V.decode_clean(R[k]["path"]) for k in ids}
    rec["checks"]["same_resolution_fps_frames_A_B_C"] = len({(p["video"]["width"], p["video"]["height"], p["video"]["r_frame_rate"], p["video"]["nb_read_frames"]) for p in P.values()}) == 1
    rec["checks"]["video_stream_identical_B_C"] = V.stream_md5(R["B"]["path"], "v") == V.stream_md5(R["C"]["path"], "v")
    ctrl = control(code, A_id); rec["control"] = str(ctrl)
    dur = min(P["A"]["duration_s"], P["B"]["duration_s"]) - 0.1
    plan = m["plan"]; edits = [(e["edit_id"], e["technique_id"], e["start_s"], e["end_s"]) for e in plan["edits"]]
    wins = sorted((s, e) for _, _, s, e in edits); outside, t = [], 0.0
    for s, e in wins + [(dur, dur)]:
        if s - 0.4 > t + 0.3: outside.append((round(t + 0.2, 2), round(s - 0.2, 2)))
        t = e
    rec["control_vs_original"] = {"video_whole": V.ssim_psnr(R["A"]["path"], ctrl, 0.2, dur), "audio_pcm_identical": V.pcm_md5(R["A"]["path"]) == V.pcm_md5(ctrl), "audio_residual": V.audio_diff_db(R["A"]["path"], ctrl)}
    rec["B_vs_control"] = {"outside_edit_windows": [dict(window=w, **V.ssim_psnr(ctrl, R["B"]["path"], *w)) for w in outside],
                          "audio_pcm_identical_to_clean_control": V.pcm_md5(ctrl) == V.pcm_md5(R["B"]["path"]), "audio_residual": V.audio_diff_db(ctrl, R["B"]["path"]),
                          "sync_lag_ms_vs_control": [V.sync_lag_ms(ctrl, R["B"]["path"], t0, t0 + 8, rate=8000, max_lag_ms=100) for t0 in (1.0, max(1.0, dur / 2 - 4))]}
    rec["edits"] = []
    for eid, tech, s, e in edits:
        inside = V.ssim_psnr(ctrl, R["B"]["path"], s + 0.2, e - 0.15)
        rec["edits"].append({"edit_id": eid, "technique_id": tech, "clip_window_s": [s, e], "inside_vs_control": inside, "picture_changed": (inside["ssim_all"] or 1) < 0.95})
        fs = []
        for tag, tt in (("before", max(0.2, s - 0.5)), ("during", (s + e) / 2), ("after", min(dur - 0.2, e + 0.5))):
            for k, p in (("A", ctrl), ("B", R["B"]["path"])):
                fp = FR / f"{code}-{eid}-{tech}-{k}-{tag}.png"; V.frame(p, tt, fp); fs.append(fp)
        V.sheet([fs[i] for i in (0, 2, 4, 1, 3, 5)], FR / f"{code}-{eid}-{tech}-sheet.png", 3)
    cues = speech_windows(code, {"clip_id": c.get("/api/clips").json()["clips"][0]["id"] if False else next(x["id"] for x in c.get("/api/clips").json()["clips"] if x["code"] == code), "id": A_id})
    sp = max(cues, key=lambda w: w[1] - w[0]) if cues else (2.0, 8.0)
    gaps = [(cues[i][1], cues[i + 1][0]) for i in range(len(cues) - 1) if cues[i + 1][0] - cues[i][1] > 0.5]
    gap = max(gaps, key=lambda w: w[1] - w[0]) if gaps else None
    sfx = [{"title": s["title"], "t": s["t"]} for s in plan["audio"]["sfx"]]
    rec["levels"] = level_report(R["B"]["path"], R["C"]["path"], (round(sp[0], 2), round(min(sp[1], sp[0] + 6), 2)), (round(gap[0], 2), round(gap[1], 2)) if gap else None, sfx)
    rec["loudness"] = {"A": V.loudness(R["A"]["path"]), "B": V.loudness(R["B"]["path"]), "C": V.loudness(R["C"]["path"])}
    rec["sync_lag_ms_B_vs_C"] = [V.sync_lag_ms(R["B"]["path"], R["C"]["path"], t0, t0 + 8, rate=8000, max_lag_ms=100) for t0 in (1.0, max(1.0, dur / 2 - 4))]
    rec["recorded_by_the_render"] = {"B_story": (json.loads(con.execute("select meta_json from clip_version where id=?", (B_id,)).fetchone()[0]).get("story_edit") or {}).get("applied_edits"),
                                     "C_audio_measurement": (json.loads(con.execute("select meta_json from clip_version where id=?", (C_id,)).fetchone()[0]).get("story_edit") or {}).get("audio_measurement")}
    results[code] = rec
    print(code, json.dumps({"checks": rec["checks"], "B_vs_control": {k: rec["B_vs_control"][k] for k in ("audio_pcm_identical_to_clean_control", "sync_lag_ms_vs_control")},
                            "edits": rec["edits"], "levels": rec["levels"], "loudness": rec["loudness"]}, indent=1, default=str), flush=True)
out = DATA / "story-media-verification.json"
out.write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
print("wrote", out)
