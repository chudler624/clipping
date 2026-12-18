"""Automated creative pipeline (director -> assets -> plan -> render -> QA -> critic -> patch -> render), resumable, file-based.

    python -m creative.auto init JOB --campaign KEY --start S --end E --clip ID
    python -m creative.auto step JOB                 # advance as far as possible; stops with AWAITING <stage> when Claude is needed
    python -m creative.auto check JOB STAGE          # validate a response file (used by the Claude instance itself)
    python -m creative.auto revise JOB "request" [--at S] [--element ID]     # natural-language revision -> new version
    python -m creative.auto versions JOB | rollback JOB vN

Claude is reached only through creative.provider (session subagent by default; headless CLI / API are switchable). Every stage
is validated deterministically; nothing a model writes reaches the renderer without passing creative.build.validate.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from creative import assets as A
from creative import build as B
from creative import patch as P
from creative import prefs as PF
from creative import provider as PV
from creative.qa import qa
from creative.refscan import frame_at

ROOT = Path(__file__).resolve().parent.parent
LIB = json.loads((Path(__file__).resolve().parent / "director" / "library.json").read_text(encoding="utf-8"))
PROFILE = ROOT / "runs-poc" / "ref" / "house-style-higgsfield-20vc.json"


def rd(p: Path):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def wr(p: Path, x) -> None:
    p.write_text(json.dumps(x, indent=1, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ init
def sentences(transcript: Path, t0: float, t1: float) -> list[dict]:
    t = rd(transcript)
    return [{"k": i, "t0": round(s["start"], 2), "t1": round(s["end"], 2), "text": s["text"].strip()}
            for i, s in enumerate(t["segments"]) if s["end"] > t0 + 0.05 and s["start"] < t1 - 0.05]


def init(job: Path, campaign: str, start: float, end: float, clip: str) -> None:
    c = LIB["campaigns"][campaign]
    sents = sentences(Path(c["transcript"]), start, end)
    start, end = min(start, sents[0]["t0"] - 0.05), max(end, sents[-1]["t1"] + 0.3)      # whole sentences only
    words = B.load_words(Path(c["transcript"]), start, end)
    job.mkdir(parents=True, exist_ok=True)
    seg = {"clip": clip, "campaign": campaign, "source": c["source"], "transcript": c["transcript"], "start": round(start, 3), "end": round(end, 3)}
    wr(job / "segment.json", seg)
    store = PF.load()
    prefs = PF.resolve(store, campaign=campaign, clip=clip)
    techs = {k: {f: v[f] for f in ("use", "params", "constraints") if f in v} for k, v in B.TECHNIQUES.items()
             if not str(v.get("status", "")).startswith("superseded")}
    music_ok = []
    for m in LIB["music_library"]:
        ok, why, warn = B.music_gate({"campaign": {"platform": c["platform"], "music_rule": c["music_rule"]}, "audio": {"music": {"file": m["file"]}}},
                                     store["settings"])
        music_ok.append({**m, "allowed_here": ok, "why": why, "publication_warning": warn})
    req = {"stage": "read", "prompt_version": "creative-director/1.0.0",
           "segment": {"clip": clip, "speaker": c.get("speaker"), "sentences": sents, "words": [f"{w['w']}@{w['s']:.2f}" for w in words],
                       "duration_s_before_tightening": round(end - start, 2)},
           "campaign": {"key": campaign, "name": c["name"], "platform": c["platform"], "rules": c["rules"], "music_rule": c["music_rule"], "duration_s": c.get("duration_s"),
                        "music_allowed": any(m["allowed_here"] for m in music_ok), "glossary": c.get("glossary", {})},
           "preferences": [{k: p[k] for k in ("scope", "strength", "rule")} for p in prefs],
           "profile": rd(PROFILE) if PROFILE.exists() else None, "techniques": techs,
           "music_library": music_ok, "sfx_palette": LIB["sfx_palette"], "layout": LIB["layout"],
           "output": "response_read.json: {story:{promise,type,register,beats:[{from,to,beat}],payoff_line}, approach:{summary,why,split_use,music:{use,why}}, "
                     "hook:{frame1,text,why}, needs:[{need_id,words,subject,level_target,queries,must_show,must_not_imply,fallback}]}"}
    wr(job / "request_read.json", req)
    wr(job / "state.json", {"stage": "read", "created": time.strftime("%Y-%m-%d %H:%M:%S"), "versions": []})


# ------------------------------------------------------------------ what the source camera shows (the director must know)
def source_shots(job: Path) -> dict:
    """Camera shots of the source inside the window: times, a thumbnail sheet, face presence, and the diarized speaker turns,
    so the plan can cover a cutaway to the other person, move a boundary, or keep it deliberately."""
    seg = rd(job / "segment.json")
    face = B.face_track(Path(seg["source"]), seg["start"], seg["end"])
    cuts = [seg["start"]] + face["cuts_s"] + [seg["end"]]
    shots, tiles = [], []
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        mid = (a + b) / 2
        im = cv2.resize(frame_at(seg["source"], mid, 480), (320, 180))
        cv2.rectangle(im, (0, 0), (320, 22), (0, 0, 0), -1)
        cv2.putText(im, f"shot {i + 1}: {a:.1f}-{b:.1f}s", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
        tiles.append(im)
        shots.append({"shot": i + 1, "src_t0": round(a, 2), "src_t1": round(b, 2), "dur_s": round(b - a, 2)})
    while len(tiles) % 4:
        tiles.append(np.zeros_like(tiles[0]))
    sheet_p = job / "source_shots.jpg"
    cv2.imwrite(str(sheet_p), np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)]))
    spk = []
    sp = Path(seg["transcript"]).parent / "speakers.json"
    if sp.exists():
        for t in rd(sp).get("turns", []):
            if t["end"] > seg["start"] and t["start"] < seg["end"]:
                spk.append({"src_t0": round(t["start"], 2), "src_t1": round(t["end"], 2), "speaker": t["speaker"]})
    info = {"shots": shots, "sheet": str(sheet_p.resolve().relative_to(ROOT)).replace("\\", "/"), "speaker_turns": spk,
            "note": "Thumbnails show what the source camera shows. The plate follows the face IN SHOT: if the camera is on the other "
                    "person while the speaker talks, the clip shows that person. Cover such stretches with a visual, end/start the clip "
                    "elsewhere, or keep it deliberately (a reaction). Speaker labels come from automatic diarization (may be wrong)."}
    wr(job / "source_shots.json", info)
    return info


# ------------------------------------------------------------------ checks
def check_read(job: Path) -> list[str]:
    r = rd(job / "response_read.json")
    errs = []
    for k in ("story", "approach", "hook", "needs"):
        if k not in r:
            errs.append(f"missing {k}")
    words = B.load_words(Path(rd(job / "segment.json")["transcript"]), rd(job / "segment.json")["start"], rd(job / "segment.json")["end"])
    for n in r.get("needs", []):
        for k in ("need_id", "subject", "level_target", "queries", "must_show", "fallback"):
            if k not in n:
                errs.append(f"need {n.get('need_id')}: missing {k}")
        if n.get("level_target") not in (1, 2, 3, 4):
            errs.append(f"need {n.get('need_id')}: level_target must be 1-4 (5/6 are graphic/speaker: not a need)")
        if not (1 <= len(n.get("queries", [])) <= 3):
            errs.append(f"need {n.get('need_id')}: 1-3 queries")
        if n.get("words"):
            try:
                B.find(words, n["words"])
            except ValueError as e:
                errs.append(f"need {n.get('need_id')}: words: {e}")
    if len(r.get("needs", [])) > 8:
        errs.append("more than 8 needs: be selective")
    return errs


def assemble(job: Path, dp: dict, vid: str) -> dict:
    seg = rd(job / "segment.json")
    c = LIB["campaigns"][seg["campaign"]]
    caps = {**{"y": 945, "size": 80, "italic": True, "upper": False, "max_words": 2, "max_chars": 16, "kw_color": "#FFD21F"},
            **(dp.get("style", {}).get("captions") or {})}
    caps["fixes"] = {v.lower(): k for k, vs in c.get("glossary", {}).items() for v in vs}
    music = None
    m = (dp.get("audio") or {}).get("music")
    if m:
        tr = next((t for t in LIB["music_library"] if t["track_id"] == m.get("track_id")), None)
        if tr:
            music = {"file": tr["file"], "gain_db": m.get("gain_db", -7), "offset_s": m.get("offset_s", 0), "fade_in": m.get("fade_in", 0.4),
                     "fade_out": m.get("fade_out", 1.2), "duck_threshold": 0.03, "duck_ratio": 3, "duck_release_ms": 350, "track_id": tr["track_id"],
                     "target_margin_lu": m.get("target_margin_lu", 12.0)}
        else:
            music = {"file": f"<unknown track {m.get('track_id')}>"}
    return {"contract": "creative-plan/2", "id": f"{seg['clip']}-{vid}", "title": dp.get("story", {}).get("promise", ""),
            "author": {"by": "claude", "runner": PV.config().get("provider"), "prompt_version": "creative-director/1.0.0"},
            "source": {"path": seg["source"], "transcript": seg["transcript"], "start": seg["start"], "end": seg["end"]},
            "campaign": {"key": seg["campaign"], "platform": c["platform"], "music_rule": c["music_rule"], "watermark": c["watermark"], "disclosure": c["disclosure"]},
            "layout": "full", "limits": {"max_fullscreen_share": 0.30, "max_split_share": 0.45, "max_duration_s": c.get("max_duration_s", 90)},
            "edl": {k: v for k, v in (dp.get("edl") or {}).items() if v is not None},
            "style": {"captions": caps, "gradient": {"y0": 760, "y1": 1920, "alpha": 0.4}},
            "framing": dp.get("framing") or [{"at": "start", "zoom": 1.1}],
            "decisions": dp["decisions"], "audio": {"music": music, "lufs": -14.0},
            "story": dp.get("story"), "self_check": dp.get("self_check"), "_prefs": PF.load()["settings"]}


def candidate_paths(job: Path) -> set[str]:
    cp = job / "candidates.json"
    return {c["path"] for n in rd(cp) for c in n["candidates"]} if cp.exists() else set()


def check_plan_obj(job: Path, plan: dict) -> list[str]:
    errs = []
    pool = candidate_paths(job)
    for d in plan["decisions"]:
        photos = [d.get("params", {}).get("photo")] + [i.get("photo") for i in d.get("params", {}).get("items", []) if isinstance(i, dict)]
        for ph in filter(None, photos):
            if ph not in pool:
                errs.append(f"{d.get('id')}: photo {ph} is not one of the fetched candidates")
    try:
        words = B.words_for(plan)
        edl = B.build_edl(words, plan)
    except ValueError as e:
        return errs + [f"edl: {e}"]
    for f in plan.get("framing", []):
        if f["at"] != "start":
            try:
                B.find(words, f["at"])
            except ValueError as e:
                errs.append(f"framing: {e}")
    v = B.validate(json.loads(json.dumps(plan)), words, edl, plan.get("_prefs"))
    return errs + v["errors"]


def check(job: Path, stage: str) -> list[str]:
    if stage == "read":
        return check_read(job)
    if stage == "plan":
        dp = rd(job / "response_plan.json")
        if "decisions" not in dp:
            return ["missing decisions"]
        return check_plan_obj(job, assemble(job, dp, "check"))
    if stage in ("critic", "revise"):
        r = rd(job / f"response_{stage}.json")
        if stage == "revise" and r.get("needs_search"):
            return []
        cur = rd(job / "versions" / rd(job / "state.json")["versions"][-1] / "plan.json")
        try:
            new, _ = P.apply(cur, r.get("patch", []))
        except Exception as e:
            return [f"patch: {e}"]
        new["_prefs"] = PF.load()["settings"]
        return check_plan_obj(job, new)
    return [f"unknown stage {stage}"]


# ------------------------------------------------------------------ render a version
def out_words(plan: dict, edl: list[dict]) -> list[str]:
    words = B.words_for(plan)
    out = []
    for p in edl:
        for w in words:
            if p["src_in"] - 0.02 <= w["s"] < p["src_out"]:
                out.append(f"{w['w']}@{p['out_in'] + w['s'] - p['src_in']:.2f}")
    return out


def critic_frames(final: Path, decisions: list[dict], out_dir: Path) -> list[str]:
    from creative.sheet import sheet
    paths = [str(out_dir / "overview.png")]
    sheet(str(final), paths[0], n=16, w=240, cols=8)
    rows = []
    for d in decisions:
        if d.get("_t0") is None or d["technique"] in ("punch_in", "sfx_accent"):
            continue
        ts = [max(0.0, d["_t0"] - 0.3), d["_t0"] + 0.25, (d["_t0"] + d["_t1"]) / 2, max(d["_t0"], d["_t1"] - 0.2)]
        tiles = []
        for t in ts:
            im = cv2.resize(frame_at(str(final), t, 216), (216, 384))
            cv2.rectangle(im, (0, 0), (216, 20), (0, 0, 0), -1)
            cv2.putText(im, f"{d['id']} {t:.2f}s", (4, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
            tiles.append(im)
        rows.append(np.hstack(tiles))
    for i in range(0, len(rows), 4):
        p = out_dir / f"strips_{i // 4 + 1}.png"
        pair = rows[i:i + 4]
        cv2.imwrite(str(p), np.vstack([np.hstack(pair[j:j + 2]) if len(pair[j:j + 2]) == 2 else np.hstack([pair[j], np.zeros_like(pair[j])])
                                       for j in range(0, len(pair), 2)]))
        paths.append(str(p))
    return paths


def render_version(job: Path, plan: dict, vid: str, parent: str | None, why: dict) -> dict:
    vdir = job / "versions" / vid
    vdir.mkdir(parents=True, exist_ok=True)
    seg = rd(job / "segment.json")
    c = LIB["campaigns"][seg["campaign"]]
    # campaign layout (watermark, disclosure) is engine-owned: always the library's current values, never a plan's copy
    plan = {**plan, "id": f"{seg['clip']}-{vid}",
            "campaign": {**plan["campaign"], "watermark": c["watermark"], "disclosure": c["disclosure"]}}
    wr(vdir / "plan.json", plan)
    t = time.time()
    rep = B.build(vdir / "plan.json", vdir)
    if not rep["validation"]["ok"]:
        raise RuntimeError(f"validation failed for {vid}: {rep['validation']['errors']}")
    q = qa(vdir, plan)
    st = rd(job / "state.json")
    st["versions"].append(vid)
    entry = {"version": vid, "parent": parent, "why": why, "final": rep["final"], "qa_passed": q["passed"], "failed_checks": [k for k, v in q["checks"].items() if not v],
             "timings": rep["timings"], "wall_s": round(time.time() - t, 1), "plan_sha256": P.apply(plan, [])[1]["plan_sha256"]}
    hist = rd(job / "history.json") if (job / "history.json").exists() else []
    hist.append(entry)
    wr(job / "history.json", hist)
    wr(job / "state.json", st)
    return {"rep": rep, "qa": q, "vdir": vdir}


def write_critic_request(job: Path, vid: str) -> None:
    vdir = job / "versions" / vid
    b = rd(vdir / "build.json")
    q = rd(vdir / "qa.json")
    plan = rd(vdir / "plan.json")
    imgs = critic_frames(Path(b["final"]["path"]), b["decisions"], vdir)
    store = PF.load()
    seg = rd(job / "segment.json")
    req = {"stage": "critic", "version": vid, "frame_images": imgs, "qa": {k: q[k] for k in ("probe", "loudness", "checks", "face_overlap_events")},
           "audio_stems": b["audio"].get("stems"), "decisions": b["decisions"], "plan": {k: plan[k] for k in ("decisions", "framing", "audio", "style")},
           "transcript_out": out_words(plan, b["edl"]), "candidate_pool": rd(job / "candidates.json") if (job / "candidates.json").exists() else [],
           "preferences": [{k: p[k] for k in ("scope", "strength", "rule")} for p in PF.resolve(store, campaign=seg["campaign"], clip=seg["clip"])],
           "duration_s": b["validation"]["duration_s"]}
    wr(job / "request_critic.json", req)


# ------------------------------------------------------------------ the state machine
def step(job: Path) -> str:
    st = rd(job / "state.json")
    seg = rd(job / "segment.json")
    if not (job / "response_read.json").exists():
        PV.run(job, "read")
    if check_read(job):
        return f"response_read.json invalid: {check_read(job)}"
    if not (job / "candidates.json").exists():
        needs = rd(job / "response_read.json")["needs"]
        cands = A.fetch_needs(needs, job / "candidates", seg["clip"])
        wr(job / "candidates.json", cands)
        shots = source_shots(job) if not (job / "source_shots.json").exists() else rd(job / "source_shots.json")
        req = rd(job / "request_read.json") | {"stage": "plan", "director_read": rd(job / "response_read.json"), "source_camera": shots,
                                              "candidates": cands, "contact_sheets": [c["sheet"] for c in cands if c["sheet"]] + [shots["sheet"]],
                                              "output": "response_plan.json per the plan schema in your instructions"}
        wr(job / "request_plan.json", req)
    if not (job / "response_plan.json").exists():
        PV.run(job, "plan")
    if not st["versions"]:
        errs = check(job, "plan")
        if errs:
            return f"response_plan.json invalid: {errs}"
        plan = assemble(job, rd(job / "response_plan.json"), "v1")
        render_version(job, plan, "v1", None, {"by": "director"})
        write_critic_request(job, "v1")
        st = rd(job / "state.json")
    if not (job / "response_critic.json").exists():
        PV.run(job, "critic")
    if len(st["versions"]) == 1:
        cr = rd(job / "response_critic.json")
        if cr.get("patch") and cr.get("verdict") == "revise":
            errs = check(job, "critic")
            if errs:
                return f"response_critic.json invalid: {errs}"
            cur = rd(job / "versions" / "v1" / "plan.json")
            new, diff = P.apply(cur, cr["patch"])
            new["_prefs"] = PF.load()["settings"]
            render_version(job, new, "v2", "v1", {"by": "critic", "problems": cr.get("problems"), "diff": diff})
        else:
            wr(job / "history_note.json", {"critic": "ship_to_review, no patch"})
    st = rd(job / "state.json")
    final_plan = rd(job / "versions" / st["versions"][-1] / "plan.json")
    used = []
    for d in final_plan["decisions"]:
        for ph in filter(None, [d.get("params", {}).get("photo")] + [i.get("photo") for i in d.get("params", {}).get("items", []) if isinstance(i, dict)]):
            p, rec = B.resolve_asset(ph)
            if p is not None:
                used.append({"clip": seg["clip"], "sha256": rec["sha256"], "phash": B.phash(p), "path": ph})
    A.ledger_add(used)
    wr(job / "state.json", st | {"stage": "done"})
    return f"DONE {st['versions'][-1]}"


# ------------------------------------------------------------------ revisions
RULES = [
    (r"\b(lower|reduce|quieter|turn down)\b.*\bmusic\b|\bmusic\b.*\b(lower|quieter|down)\b", "music_down"),
    (r"\b(raise|louder|turn up|increase)\b.*\bmusic\b|\bmusic\b.*\b(louder|up)\b", "music_up"),
    (r"\b(remove|no|drop|kill)\b.*\bmusic\b", "music_off"),
    (r"\bremove\b.*\b(graphic|visual|b-?roll|photo|image|panel|insert|card|band)\b", "remove_at"),
]


def rules_ops(text: str, plan: dict, windows: list[dict], at: float | None) -> list[dict] | None:
    t = text.lower()
    amt = 6 if re.search(r"\b(a lot|much|way)\b", t) else 3
    for rx, kind in RULES:
        if re.search(rx, t):
            if kind.startswith("music"):
                m = (plan.get("audio") or {}).get("music")
                if not m:
                    return None
                if kind == "music_off":
                    return [{"op": "remove_music"}]
                return [{"op": "set_music", "key": "target_margin_lu", "value": round(m.get("target_margin_lu", 12.0) + (amt if kind == "music_down" else -amt), 1)}]
            if kind == "remove_at":
                mt = re.search(r"(\d+(?:\.\d+)?)\s*s(ec(ond)?s?)?\b", t)
                tt = float(mt.group(1)) if mt else at
                if tt is None:
                    return None
                hits = [w for w in windows if w["t0"] - 0.1 <= tt <= w["t1"] + 0.1 and w["technique"] not in ("punch_in", "sfx_accent")]
                return [{"op": "remove_decision", "id": hits[0]["id"]}] if hits else None
    return None


def revise(job: Path, text: str, at: float | None = None, element: str | None = None) -> str:
    st = rd(job / "state.json")
    cur_v = st["versions"][-1]
    vdir = job / "versions" / cur_v
    plan = rd(vdir / "plan.json")
    b = rd(vdir / "build.json")
    windows = [{"id": d["id"], "technique": d["technique"], "t0": d["_t0"], "t1": d["_t1"], "spoken": d["_spoken"]} for d in b["decisions"]]
    n = len(list(job.glob("revisions/r*"))) + 1
    rdir = job / "revisions" / f"r{n}"
    rdir.mkdir(parents=True, exist_ok=True)
    wr(rdir / "request.json", {"text": text, "at_s": at, "element": element, "base": cur_v})
    ops = None if element else rules_ops(text, plan, windows, at)
    interp = "rules"
    if ops is None:
        interp = "claude"
        if not (job / "response_revise.json").exists():
            seg = rd(job / "segment.json")
            wr(job / "request_revise.json", {"stage": "revise", "request": text, "at_s": at, "element": element, "version": cur_v,
                                              "windows": windows, "plan": {k: plan[k] for k in ("decisions", "framing", "audio", "style")},
                                              "transcript_out": out_words(plan, b["edl"]), "candidate_pool": rd(job / "candidates.json"),
                                              "contact_sheets": [c["sheet"] for c in rd(job / "candidates.json") if c["sheet"]],
                                              "preferences": [{k: p[k] for k in ("scope", "strength", "rule")} for p in PF.resolve(PF.load(), campaign=seg["campaign"], clip=seg["clip"])]})
            shutil.rmtree(rdir)
            PV.run(job, "revise")
        r = rd(job / "response_revise.json")
        if r.get("needs_search"):
            # the interpreter found nothing good enough in the pool: search for exactly what it asked for, then ask again
            ns = r["needs_search"]
            nid = f"R{len(list(job.glob('revisions/r*'))) + 1}"
            new = A.fetch_needs([{"need_id": nid, "subject": ns.get("subject"), "queries": ns.get("queries", [])[:3], "level_target": 2}],
                                job / "candidates", rd(job / "segment.json")["clip"])
            pool = rd(job / "candidates.json") + new
            wr(job / "candidates.json", pool)
            req = rd(job / "request_revise.json")
            req["candidate_pool"] = pool
            req["contact_sheets"] = [c["sheet"] for c in pool if c["sheet"]]
            req["search_done"] = {"need_id": nid, "found": len(new[0]["candidates"]), "errors": new[0]["source_errors"],
                                  "note": "A new search was run for your request; if still nothing fits, return an empty patch and say so."}
            wr(job / "request_revise.json", req)
            shutil.move(str(job / "response_revise.json"), str(job / f"response_revise.search_{nid}.json"))
            PV.run(job, "revise")
        ops = r["patch"]
        shutil.move(str(job / "response_revise.json"), str(rdir / "response_revise.json"))
        if (job / "request_revise.json").exists():
            shutil.move(str(job / "request_revise.json"), str(rdir / "request_revise.json"))
    if not ops:                                   # the interpreter found no change worth making: say why, keep the version
        why = rd(rdir / "response_revise.json") if (rdir / "response_revise.json").exists() else {}
        wr(rdir / "result.json", {"interpreter": interp, "ops": [], "no_change": True, "explanation": why.get("interpretation"), "kept": why.get("kept")})
        seg = rd(job / "segment.json")
        PF.record_feedback({"type": "revision", "clip": seg["clip"], "request": text, "kinds": ["no_change"], "version": cur_v, "at": time.strftime("%Y-%m-%d")})
        return f"NO CHANGE ({cur_v} stays current): {why.get('interpretation', '')}"
    new, diff = P.apply(plan, ops)
    new["_prefs"] = PF.load()["settings"]
    nv = f"v{len(st['versions']) + 1}"
    wr(rdir / "result.json", {"interpreter": interp, "ops": ops, "diff": diff, "new_version": nv})
    res = render_version(job, new, nv, cur_v, {"by": "owner_revision", "request": text, "interpreter": interp, "ops": ops, "diff": diff})
    seg = rd(job / "segment.json")
    PF.record_feedback({"type": "revision", "clip": seg["clip"], "request": text, "kinds": sorted({o["op"] for o in ops}), "version": nv, "at": time.strftime("%Y-%m-%d")})
    return f"{nv}: {diff} qa_passed={res['qa']['passed']}"


def rollback(job: Path, target: str) -> str:
    st = rd(job / "state.json")
    if target not in st["versions"]:
        raise SystemExit(f"unknown version {target}")
    plan = rd(job / "versions" / target / "plan.json")
    nv = f"v{len(st['versions']) + 1}"
    render_version(job, plan, nv, st["versions"][-1], {"by": "owner_rollback", "to": target})
    return f"{nv} = copy of {target} (history kept; nothing deleted)"


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sh = sub.add_parser("shots"); sh.add_argument("job")
    rr = sub.add_parser("rerender"); rr.add_argument("job"); rr.add_argument("--why", default="engine update")
    i = sub.add_parser("init"); i.add_argument("job"); i.add_argument("--campaign", required=True); i.add_argument("--start", type=float, required=True)
    i.add_argument("--end", type=float, required=True); i.add_argument("--clip", required=True)
    s = sub.add_parser("step"); s.add_argument("job")
    c = sub.add_parser("check"); c.add_argument("job"); c.add_argument("stage")
    r = sub.add_parser("revise"); r.add_argument("job"); r.add_argument("text"); r.add_argument("--at", type=float); r.add_argument("--element")
    v = sub.add_parser("versions"); v.add_argument("job")
    rb = sub.add_parser("rollback"); rb.add_argument("job"); rb.add_argument("version")
    a = ap.parse_args(argv)
    job = Path(a.job)
    try:
        if a.cmd == "rerender":
            st = rd(job / "state.json")
            cur = st["versions"][-1]
            plan = rd(job / "versions" / cur / "plan.json")
            plan["_prefs"] = PF.load()["settings"]
            nv = f"v{len(st['versions']) + 1}"
            r = render_version(job, plan, nv, cur, {"by": "engine_update", "note": a.why, "diff": P.apply(plan, [])[1]})
            print(nv, "qa", r["qa"]["passed"])
        elif a.cmd == "shots":
            info = source_shots(job)
            if (job / "request_plan.json").exists():
                req = rd(job / "request_plan.json")
                req["source_camera"] = info
                if info["sheet"] not in req["contact_sheets"]:
                    req["contact_sheets"].append(info["sheet"])
                wr(job / "request_plan.json", req)
            print(json.dumps({k: info[k] for k in ("shots", "speaker_turns")})[:800])
        elif a.cmd == "init":
            init(job, a.campaign, a.start, a.end, a.clip); print("initialised", job)
        elif a.cmd == "step":
            print(step(job))
        elif a.cmd == "check":
            errs = check(job, a.stage)
            print("OK" if not errs else "ERRORS:\n- " + "\n- ".join(errs))
            return 0 if not errs else 1
        elif a.cmd == "revise":
            print(revise(job, a.text, a.at, a.element))
        elif a.cmd == "versions":
            for h in rd(job / "history.json"):
                print(h["version"], "<-", h["parent"], h["why"].get("by"), h["why"].get("request", ""), "qa", h["qa_passed"], h["final"]["path"])
        elif a.cmd == "rollback":
            print(rollback(job, a.version))
    except PV.AwaitingClaude as e:
        print("AWAITING", e)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
