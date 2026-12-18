"""Execute a creative-director plan (contract creative-plan/1) into a finished vertical MP4.

    C:\\dev\\clipsmith\\.venv\\Scripts\\python.exe -m creative.build PLAN.json --out DIR [--validate-only]

Pipeline (each step writes its evidence into DIR):
  1. validate   every decision is anchored to words actually spoken inside the clip; techniques exist; assets exist with a
                rights record, or the decision's declared fallback is used and logged (never a silent substitution)
  2. edl        source ranges after dead-air tightening (+ optional cold open); word times remapped to output time
  3. plate      speaker plate from the 4K source: per-segment face-centred crops (punch-ins), full or stacked layout
  4. overlay    motion-graphics page (creative/mograph) rendered by headless Chromium to RGBA MOV
  5. audio      dialogue from the same ranges, CC0 SFX on plan events, optional music ducked under speech, loudness target
  6. compose    plate + overlay + mix -> final.mp4 (H.264 High, 1080x1920, 30 fps, AAC 48 kHz)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MOGRAPH = Path(__file__).resolve().parent / "mograph"
FPS = 30
SR = 48000
TECHNIQUES = json.loads((Path(__file__).resolve().parent / "techniques.json").read_text(encoding="utf-8"))["techniques"]


# ------------------------------------------------------------------ words and anchors
def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", w.lower())


def load_words(transcript: Path, t0: float, t1: float) -> list[dict]:
    t = json.loads(transcript.read_text(encoding="utf-8"))
    out = []
    for s in t["segments"]:
        for w in s.get("words", []):
            if t0 - 0.05 <= w["start"] < t1:
                out.append({"w": w["word"].strip(), "n": norm(w["word"]), "s": float(w["start"]), "e": float(w["end"])})
    # whisper occasionally gives zero-length words; give them a minimum span
    for i, w in enumerate(out):
        if w["e"] <= w["s"]:
            w["e"] = min(w["s"] + 0.12, out[i + 1]["s"] if i + 1 < len(out) else w["s"] + 0.12)
    return out


def find(words: list[dict], anchor: str) -> tuple[int, int]:
    """'phrase' or 'phrase#n' (n-th occurrence) -> (first word index, last word index). Raises if not spoken."""
    m = re.match(r"^(.*?)(?:#(\d+))?$", anchor.strip())
    phrase, nth = m.group(1), int(m.group(2) or 1)
    toks = [norm(x) for x in phrase.split() if norm(x)]
    hits = []
    for i in range(len(words) - len(toks) + 1):
        if all(words[i + j]["n"] == toks[j] for j in range(len(toks))):
            hits.append((i, i + len(toks) - 1))
    if len(hits) < nth:
        raise ValueError(f"anchor not spoken in clip: {anchor!r} (found {len(hits)})")
    return hits[nth - 1]


# ------------------------------------------------------------------ EDL
def build_edl(words: list[dict], plan: dict) -> list[dict]:
    src = plan["source"]
    e = plan.get("edl", {})
    max_gap, pad = e.get("max_gap", 0.35), e.get("pad", 0.10)
    keep = {}
    for k in e.get("keep_pauses", []):
        i, j = find(words, k["after"])
        keep[j] = k["max"]
    ranges = []
    cur_s = max(src["start"], words[0]["s"] - pad)
    for i in range(len(words) - 1):
        gap = words[i + 1]["s"] - words[i]["e"]
        allowed = keep.get(i, max_gap)
        if gap > allowed:
            end = words[i]["e"] + (allowed / 2 if i in keep else pad)
            ranges.append((cur_s, end))
            cur_s = words[i + 1]["s"] - (allowed / 2 if i in keep else pad)
    ranges.append((cur_s, min(src["end"], words[-1]["e"] + e.get("tail", 0.35))))
    pieces = [{"tag": "main", "src_in": a, "src_out": b} for a, b in ranges if b - a > 0.05]
    if e.get("cold_open"):
        co = e["cold_open"]
        i, _ = find(words, co["from"])
        _, j = find(words, co["to"])
        pieces.insert(0, {"tag": "cold_open", "src_in": words[i]["s"] - 0.08, "src_out": words[j]["e"] + 0.18})
    # frame-exact durations at the output rate; output times are cumulative frame counts (audio uses the same)
    t = 0
    for p in pieces:
        n = max(1, round((p["src_out"] - p["src_in"]) * FPS))
        p["frames"] = n
        p["out_in"] = t / FPS
        t += n
        p["out_out"] = t / FPS
        p["src_out"] = p["src_in"] + n / FPS
    return pieces


def to_out(edl: list[dict], ts: float, prefer: str = "main") -> float:
    """Map a source time to output time (snap into the nearest kept piece if it falls in a removed gap)."""
    cands = [p for p in edl if p["tag"] == prefer] or edl
    best, bd = None, 1e9
    for p in cands:
        if p["src_in"] <= ts <= p["src_out"]:
            return p["out_in"] + ts - p["src_in"]
        d = min(abs(ts - p["src_in"]), abs(ts - p["src_out"]))
        if d < bd:
            bd, best = d, (p["out_in"] if ts < p["src_in"] else p["out_out"])
    return best


# ------------------------------------------------------------------ validation (deterministic)
def resolve_asset(ref: str | None) -> tuple[Path | None, dict | None]:
    if not ref:
        return None, None
    p = (ROOT / ref) if not Path(ref).is_absolute() else Path(ref)
    if not p.exists():
        return None, None
    rights = p.with_suffix(p.suffix + ".rights.json")
    rec = json.loads(rights.read_text(encoding="utf-8")) if rights.exists() else None
    return p, rec


def validate(plan: dict, words: list[dict], edl: list[dict]) -> dict:
    errors, warnings, log = [], [], []
    dur = edl[-1]["out_out"]
    full_t = 0.0
    for d in plan["decisions"]:
        tech = d["technique"]
        if tech not in TECHNIQUES:
            errors.append(f"{d['id']}: unknown technique {tech}")
            continue
        try:
            i0, _ = find(words, d["from"])
            _, i1 = find(words, d["to"])
        except ValueError as e:
            errors.append(f"{d['id']}: {e}")
            continue
        seg = d.get("segment", "main")
        t0 = to_out(edl, words[i0]["s"], seg) + d.get("lead", 0.0)
        t1 = to_out(edl, words[i1]["e"], d.get("to_segment", seg)) + d.get("lag", 0.0)
        d["_t0"], d["_t1"] = round(max(0.0, t0), 3), round(min(dur, t1), 3)
        d["_spoken"] = " ".join(w["w"] for w in words[i0:i1 + 1])
        if d["_t1"] - d["_t0"] < TECHNIQUES[tech].get("min_s", 0.3):
            errors.append(f"{d['id']}: {tech} lasts {d['_t1'] - d['_t0']:.2f}s, below {TECHNIQUES[tech].get('min_s')}s")
        if d["_t1"] - d["_t0"] > TECHNIQUES[tech].get("max_s", 99):
            warnings.append(f"{d['id']}: {tech} lasts {d['_t1'] - d['_t0']:.2f}s, above {TECHNIQUES[tech]['max_s']}s")
        # assets: photo / photos; missing or unlicensed -> declared fallback or error
        refs = []
        if d.get("params", {}).get("photo"):
            refs.append(("photo", d["params"]["photo"]))
        for k, it in enumerate(d.get("params", {}).get("items", [])):
            if isinstance(it, dict) and it.get("photo"):
                refs.append((f"items[{k}].photo", it["photo"]))
        for key, ref in refs:
            p, rec = resolve_asset(ref)
            if p is None or rec is None:
                fb = d.get("fallback")
                if fb:
                    log.append({"decision": d["id"], "asset": ref, "problem": "missing file or rights record", "fallback": fb})
                    d["_fallback"] = fb
                else:
                    errors.append(f"{d['id']}: asset {ref} missing or without rights record, and no fallback declared")
            elif rec.get("licence") and re.search(r"\b(sa|nc|nd)\b", rec["licence"].lower().replace("-", " ")):
                errors.append(f"{d['id']}: asset {ref} licence {rec['licence']} not allowed")
        if tech in ("fullscreen_photo",) and not d.get("_fallback"):
            full_t += d["_t1"] - d["_t0"]
        for k in ("purpose", "confidence"):
            if k not in d:
                errors.append(f"{d['id']}: missing {k}")
    # no two cards in the lower-half lane at once
    cards = sorted([d for d in plan["decisions"] if "_t0" in d and TECHNIQUES.get(d["technique"], {}).get("lane") == "card"
                    and not d.get("_fallback")], key=lambda d: d["_t0"])
    for a, b in zip(cards, cards[1:]):
        if b["_t0"] < a["_t1"] - 0.05:
            errors.append(f"{a['id']} and {b['id']} overlap in the card lane ({a['_t1']:.2f} > {b['_t0']:.2f})")
    share = full_t / dur if dur else 0
    if share > plan.get("limits", {}).get("max_fullscreen_share", 0.35):
        errors.append(f"full-screen cutaways cover {share:.0%} of the clip (limit {plan['limits'].get('max_fullscreen_share', 0.35):.0%}); the speaker must carry the clip")
    if dur > plan.get("limits", {}).get("max_duration_s", 90):
        errors.append(f"duration {dur:.2f}s above limit")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "fallbacks": log, "duration_s": round(dur, 3),
            "fullscreen_share": round(share, 3), "decisions": len(plan["decisions"])}


# ------------------------------------------------------------------ plate
def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd[:6])} ...\n{r.stderr[-1500:]}")
    return r


def face_track(src: Path, t0: float, t1: float, fps: float = 5.0) -> dict:
    """Face centre/size over the window, sampled at `fps` from one low-res decode; gaps interpolated, Gaussian-smoothed
    (sigma 0.6 s) so the virtual camera follows the speaker without jitter."""
    import cv2
    cas = [cv2.CascadeClassifier(cv2.data.haarcascades + n) for n in ("haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml")]
    W, H = 960, 540
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(src), "-vf", f"fps={fps},scale={W}:{H}",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    n = len(raw) // (W * H)
    ts, xs, ys, hs = [], [], [], []
    prev = None
    for i in range(n):
        g = cv2.equalizeHist(np.frombuffer(raw[i * W * H:(i + 1) * W * H], np.uint8).reshape(H, W))
        ts.append(t0 + i / fps)
        found = []
        for c in cas:
            found = c.detectMultiScale(g, 1.1, 5, minSize=(60, 60))
            if len(found):
                break
        if len(found):
            # keep the face closest to the previous one (one speaker), else the largest
            if prev is not None:
                x, y, w, h = min(found, key=lambda b: abs((b[0] + b[2] / 2) / W - prev[0]) + abs((b[1] + b[3] / 2) / H - prev[1]))
            else:
                x, y, w, h = max(found, key=lambda b: b[2] * b[3])
            prev = ((x + w / 2) / W, (y + h / 2) / H)
            xs.append(prev[0]); ys.append(prev[1]); hs.append(h / H)
        else:
            xs.append(np.nan); ys.append(np.nan); hs.append(np.nan)
    ts, xs, ys, hs = map(np.array, (ts, xs, ys, hs))
    ok = ~np.isnan(xs)
    if ok.sum() < 3:
        raise RuntimeError("no face found in the segment; plate needs a manual framing")
    def fill_smooth(v):
        v = np.interp(ts, ts[ok], v[ok])
        k = np.exp(-0.5 * (np.arange(-6, 7) / (0.6 * fps)) ** 2); k /= k.sum()
        return np.convolve(np.pad(v, 6, mode="edge"), k, mode="valid")
    return {"t": ts.tolist(), "cx": fill_smooth(xs).tolist(), "cy": fill_smooth(ys).tolist(), "h": float(np.nanmedian(hs)),
            "detected_share": round(float(ok.mean()), 3), "samples": int(n)}


def crop_box(cxn: float, cyn: float, zoom: float, layout: str, sw: int = 3840, sh: int = 2160) -> tuple[int, int, int, int]:
    aspect = 9 / 16 if layout == "full" else 9 / 8
    target_y = 0.30 if layout == "full" else 0.45
    ch = int(sh / zoom) // 2 * 2
    cw = int(ch * aspect) // 2 * 2
    if cw > sw:
        cw = sw // 2 * 2
        ch = int(cw / aspect) // 2 * 2
    cx = int(np.clip(cxn * sw - cw / 2, 0, sw - cw))
    cy = int(np.clip(cyn * sh - target_y * ch, 0, sh - ch))
    return cw, ch, cx, cy


def crop_expr(knots: list[tuple[float, float]]) -> str:
    """Piecewise-linear expression of t (segment-local seconds) through (t, value) knots, for FFmpeg crop x/y."""
    if len(knots) == 1:
        return str(int(knots[0][1]))
    e = str(int(knots[-1][1]))
    for (ta, va), (tb, vb) in reversed(list(zip(knots, knots[1:]))):
        e = f"if(lt(t,{tb:.3f}),{va:.1f}+({vb - va:.1f})*(t-{ta:.3f})/{max(1e-3, tb - ta):.3f},{e})"
    return e


def plate(plan: dict, edl: list[dict], framing: list[dict], face: dict, out: Path, work: Path) -> dict:
    src = ROOT / plan["source"]["path"]
    layout = plan.get("layout", "full")
    vw, vh = (1080, 1920) if layout == "full" else (1080, 960)
    parts, segs = [], []
    k = 0
    for p in edl:
        cuts = sorted({p["out_in"], p["out_out"], *[f["_t"] for f in framing if p["out_in"] < f["_t"] < p["out_out"]]})
        for a, b in zip(cuts, cuts[1:]):
            fa = round(a * FPS)
            n = round(b * FPS) - fa
            if n <= 0:
                continue
            z = [f for f in framing if f["_t"] <= a + 1e-6][-1]["zoom"] if framing else 1.0
            if p["tag"] == "cold_open":
                z = plan.get("edl", {}).get("cold_open", {}).get("zoom", z)
            ss = p["src_in"] + (a - p["out_in"])
            seg_d = n / FPS
            ft = np.array(face["t"])
            knots_t = np.arange(0, seg_d + 0.4, 0.4)
            xs = np.interp(ss + knots_t, ft, face["cx"])
            ys = np.interp(ss + knots_t, ft, face["cy"])
            boxes = [crop_box(x, y, z, layout) for x, y in zip(xs, ys)]
            cw, ch = boxes[0][0], boxes[0][1]
            xe = crop_expr([(float(t), b[2]) for t, b in zip(knots_t, boxes)])
            ye = crop_expr([(float(t), b[3]) for t, b in zip(knots_t, boxes)])
            cx, cy = boxes[0][2], boxes[0][3]
            f = work / f"plate_{k:03d}.mp4"
            vf = f"crop={cw}:{ch}:'{xe}':'{ye}',scale={vw}:{vh}:flags=lanczos,setsar=1,fps={FPS}"
            if layout != "full":
                vf += f",pad=1080:1920:0:0:black"
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{ss:.4f}", "-i", str(src), "-vf", vf, "-frames:v", str(n), "-an",
                 "-c:v", "libx264", "-preset", "fast", "-crf", "12", "-pix_fmt", "yuv420p", str(f)])
            parts.append(f)
            segs.append({"out_t0": round(a, 3), "out_t1": round(b, 3), "src_t0": round(ss, 3), "zoom": z, "crop": [cw, ch, cx, cy], "frames": n})
            k += 1
    lst = work / "plate.txt"
    lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in parts))
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    return {"segments": segs, "face": {k: face[k] for k in ("h", "detected_share", "samples")}, "layout": layout}


# ------------------------------------------------------------------ audio
def read_pcm(path: Path, ss: float | None = None, t: float | None = None, ch: int = 2) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error"] + (["-ss", f"{ss:.4f}"] if ss is not None else []) + ["-i", str(path)] + \
          (["-t", f"{t:.4f}"] if t is not None else []) + ["-ac", str(ch), "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, ch).copy()


def write_wav(path: Path, x: np.ndarray) -> None:
    import wave
    y = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(x.shape[1]); w.setsampwidth(2); w.setframerate(SR); w.writeframes(y.tobytes())


def dialogue(plan: dict, edl: list[dict], out: Path) -> None:
    src = ROOT / plan["source"]["path"]
    lo = min(p["src_in"] for p in edl) - 0.5
    hi = max(p["src_out"] for p in edl) + 0.5
    x = read_pcm(src, lo, hi - lo)
    fade = int(0.008 * SR)
    ramp = np.linspace(0, 1, fade, dtype=np.float32)[:, None]
    chunks = []
    for p in edl:
        a = int(round((p["src_in"] - lo) * SR))
        n = int(round(p["frames"] / FPS * SR))
        c = x[a:a + n].copy()
        if len(c) < n:
            c = np.pad(c, ((0, n - len(c)), (0, 0)))
        c[:fade] *= ramp
        c[-fade:] *= ramp[::-1]
        chunks.append(c)
    write_wav(out, np.concatenate(chunks))


def loudness(path: Path) -> dict:
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    j = json.loads(err[err.rfind("{"):err.rfind("}") + 1])
    return {k: float(j[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}


def mix(plan: dict, dlg: Path, sfx: list[dict], dur: float, out: Path, work: Path) -> dict:
    a = plan.get("audio", {})
    inputs = ["-i", str(dlg)]
    fc = [f"[0:a]aformat=sample_rates={SR}:channel_layouts=stereo,asplit=2[dlg][sc]"]
    mixin = ["[dlg]"]
    idx = 1
    music = a.get("music")
    if music:
        mp, rec = resolve_asset(music["file"])
        if mp is None:
            raise RuntimeError(f"music file missing: {music['file']}")
        inputs += ["-stream_loop", "-1", "-ss", str(music.get("offset_s", 0)), "-i", str(mp)]
        g = music.get("gain_db", -20)
        fc.append(f"[{idx}:a]aformat=sample_rates={SR}:channel_layouts=stereo,atrim=0:{dur:.3f},asetpts=N/SR/TB,highpass=f=90,"
                  f"equalizer=f=2500:t=q:w=1.2:g=-4,volume={g}dB,afade=t=in:d={music.get('fade_in', 0.6)},"
                  f"afade=t=out:st={max(0, dur - music.get('fade_out', 1.2)):.3f}:d={music.get('fade_out', 1.2)}[mus]")
        fc.append(f"[mus][sc]sidechaincompress=threshold={music.get('duck_threshold', 0.02)}:ratio={music.get('duck_ratio', 8)}:"
                  f"attack=12:release={music.get('duck_release_ms', 380)}:makeup=1[duck]")
        mixin.append("[duck]")
        idx += 1
    else:
        fc[0] = f"[0:a]aformat=sample_rates={SR}:channel_layouts=stereo[dlg]"
    for k, s in enumerate(sfx):
        inputs += ["-i", str(s["path"])]
        ms = max(0, int(round(s["t"] * 1000)))
        fc.append(f"[{idx}:a]aformat=sample_rates={SR}:channel_layouts=stereo,volume={s['gain_db']}dB,adelay={ms}|{ms}[s{k}]")
        mixin.append(f"[s{k}]")
        idx += 1
    fc.append(f"{''.join(mixin)}amix=inputs={len(mixin)}:normalize=0:duration=first,atrim=0:{dur:.3f},alimiter=limit=0.9:level=false[pre]")
    pre = work / "mix_pre.wav"
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[pre]", "-ar", str(SR), str(pre)])
    # background stem: identical graph, dialogue muted in the sum but still driving the ducking (honest music+SFX level)
    fc_bg = [x.replace("[dlg][sc]", "[dlg0][sc]") for x in fc]
    fc_bg = [x.replace("[dlg]", "[dlg0]") if x.startswith("[0:a]") else x for x in fc_bg]
    fc_bg.insert(1, "[dlg0]volume=0[dlg]")
    bg = work / "stem_background.wav"
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc_bg), "-map", "[pre]", "-ar", str(SR), str(bg)])
    target = a.get("lufs", -14.0)
    m = loudness(pre)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(pre), "-af",
         f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
         f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample={SR}", "-ar", str(SR), str(out)])
    # stems for QA: how loud is everything that is not dialogue, relative to dialogue
    stems = {"dialogue_lufs": loudness(dlg)["input_i"], "background_lufs": loudness(bg)["input_i"] if sfx or music else None}
    if stems["background_lufs"] is not None:
        stems["dialogue_minus_background_lu"] = round(stems["dialogue_lufs"] - stems["background_lufs"], 1)
    return {"pre_mix": m, "target_lufs": target, "music": bool(music), "sfx_events": len(sfx), "stems": stems}


# ------------------------------------------------------------------ overlay spec
def file_url(p: Path) -> str:
    return p.resolve().as_uri()


def captions(plan: dict, words: list[dict], edl: list[dict]) -> list[dict]:
    st = plan["style"]["captions"]
    kws = {norm(k) for k in st.get("keywords", [])}
    seq = []
    for p in edl:
        for w in words:
            if p["src_in"] - 0.02 <= w["s"] < p["src_out"]:
                seq.append({"w": w["w"], "t0": p["out_in"] + w["s"] - p["src_in"], "t1": p["out_in"] + min(w["e"], p["src_out"]) - p["src_in"],
                            "kw": norm(w["w"]) in kws or bool(re.search(r"\d", w["w"]))})
    groups, cur = [], []
    maxw, maxc = st.get("max_words", 2), st.get("max_chars", 16)
    for w in seq:
        text = " ".join(x["w"] for x in cur + [w])
        if cur and (len(cur) >= maxw or len(text) > maxc or w["t0"] - cur[-1]["t1"] > 0.35):
            groups.append(cur); cur = []
        cur.append(w)
        if re.search(r"[.,?!]$", w["w"]):
            groups.append(cur); cur = []
    if cur:
        groups.append(cur)
    out = []
    for i, g in enumerate(groups):
        t0 = g[0]["t0"] - 0.03
        nxt = groups[i + 1][0]["t0"] - 0.03 if i + 1 < len(groups) else g[-1]["t1"] + 0.3
        t1 = min(nxt, g[-1]["t1"] + 0.6)
        out.append({"t0": round(t0, 3), "t1": round(t1, 3), "words": [{"w": x["w"].replace("-to", "-to"), "t0": round(x["t0"], 3), "kw": x["kw"]} for x in g]})
    return out


def overlay_spec(plan: dict, words: list[dict], edl: list[dict], dur: float) -> tuple[dict, list[dict]]:
    camp = plan["campaign"]
    st = plan["style"]
    layers, sfx = [], []
    order = {"gradient": 0, "lane": 1, "fullscreen_photo": 2, "photo_card": 3, "stat_counter": 3, "list_build": 3, "route_map": 3,
             "stamps": 4, "name_title": 5, "hook_pill": 6, "captions": 7, "flash": 8, "disclosure": 9, "watermark": 10}
    if st.get("gradient"):
        layers.append({"type": "gradient", "t0": 0, "t1": dur, **st["gradient"]})
    for d in plan["decisions"]:
        tech = d["technique"]
        if d.get("_fallback"):
            fb = d["_fallback"]
            if fb.get("technique") == "skip":
                continue
            tech = fb.get("technique", tech)
            d = {**d, "params": {**d.get("params", {}), **fb.get("params", {})}}
        if TECHNIQUES[tech]["renderer"] in ("plate", "audio"):
            for s_ in d.get("sfx", []):                # framing/audio-only decisions still carry their sound events
                i0, _ = find(words, s_["at"]) if s_.get("at") not in ("start", "end", None) else (None, None)
                t = d["_t0"] if i0 is None else to_out(edl, words[i0]["s"], d.get("segment", "main"))
                sfx.append({"t": t + s_.get("offset", 0), "file": s_["file"], "gain_db": s_["gain_db"], "why": s_.get("why", d["id"])})
            continue
        L = {"type": tech, "t0": d["_t0"], "t1": d["_t1"], "id": d["id"]}
        prm = dict(d.get("params", {}))
        if "photo" in prm:
            prm["src"] = file_url(ROOT / prm.pop("photo"))
        if tech == "lane":
            items = []
            for it in prm.pop("items"):
                i0, _ = find(words, it["at"])
                items.append({"t0": round(to_out(edl, words[i0]["s"], it.get("segment", "main")) + it.get("lead", -0.08), 3),
                              "src": file_url(ROOT / it["photo"]), "label": it.get("label"), "kb": it.get("kb")})
            items.sort(key=lambda x: x["t0"])
            items[0]["t0"] = d["_t0"]
            prm["items"] = items
        if tech in ("list_build",):
            for it in prm["items"]:
                i0, _ = find(words, it.pop("at"))
                it["t"] = round(to_out(edl, words[i0]["s"]) - 0.05, 3)
        if tech == "stamps":
            for it in prm["items"]:
                i0, _ = find(words, it.pop("at"))
                it["t"] = round(to_out(edl, words[i0]["s"], d.get("segment", "main")) - 0.02, 3)
        if tech == "route_map":
            for key in ("a", "b"):
                i0, _ = find(words, prm[key].pop("at"))
                prm[key]["t"] = round(to_out(edl, words[i0]["s"]), 3)
        L.update(prm)
        layers.append(L)
        for s in d.get("sfx", []):
            if s.get("at") == "start":
                t = d["_t0"]
            elif s.get("at") == "end":
                t = d["_t1"]
            elif s.get("at") == "items":
                for it in L.get("items", []):
                    sfx.append({"t": it.get("t", it.get("t0")) + s.get("offset", 0), "file": s["file"], "gain_db": s["gain_db"], "why": s.get("why", d["id"])})
                continue
            else:
                i0, _ = find(words, s["at"])
                t = to_out(edl, words[i0]["s"], d.get("segment", "main"))
            sfx.append({"t": t + s.get("offset", 0), "file": s["file"], "gain_db": s["gain_db"], "why": s.get("why", d["id"])})
    cap = st["captions"]
    layers.append({"type": "captions", "t0": 0, "t1": dur, "groups": captions(plan, words, edl), "y": cap["y"], "size": cap["size"],
                   "italic": cap.get("italic", False), "upper": cap.get("upper", False), "kw_color": cap.get("kw_color", "#FFD21F"),
                   "reveal_all": cap.get("reveal_all", True), "font": cap.get("font")})
    for f in plan.get("flashes", []):
        layers.append({"type": "flash", "t0": 0, "t1": dur, "t": f["_t"], "dur": f.get("dur", 0.1), "peak": f.get("peak", 0.6)})
    if camp.get("disclosure"):
        layers.append({"type": "disclosure", "t0": 0, "t1": camp["disclosure"].get("seconds", 3.0), "text": camp["disclosure"]["text"], "y": camp["disclosure"]["y"]})
    wm = ROOT / camp["watermark"]["file"]
    import cv2
    im = cv2.imread(str(wm), cv2.IMREAD_UNCHANGED)
    w = camp["watermark"]["w"]
    layers.append({"type": "watermark", "t0": 0, "t1": dur, "src": file_url(wm), "w": w, "h": round(w * im.shape[0] / im.shape[1]), "y": camp["watermark"]["y"]})
    layers.sort(key=lambda L: order.get(L["type"], 5))
    return {"layers": layers}, sfx


def render_overlay(spec: dict, dur: float, work: Path, out: Path, stills: list[float] | None = None) -> dict:
    ow = work / "mograph"
    ow.mkdir(parents=True, exist_ok=True)
    shutil.copy(MOGRAPH / "page.html", ow / "page.html")
    shutil.copy(MOGRAPH / "runtime.js", ow / "runtime.js")
    (ow / "spec.js").write_text("window.SPEC = " + json.dumps(spec) + ";", encoding="utf-8")
    args = ["node", str(MOGRAPH / "render.cjs"), str(ow), str(out), str(FPS), f"{dur:.4f}"]
    if stills:
        args += ["--still", ",".join(f"{t:.2f}" for t in stills), "--still-dir", str(work / "stills")]
    r = run(args, timeout=3600)
    return json.loads(r.stdout.strip().splitlines()[-1])


# ------------------------------------------------------------------ main
def build(plan_path: Path, outdir: Path, validate_only: bool = False, stills: list[float] | None = None) -> dict:
    t_start = time.time()
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    outdir.mkdir(parents=True, exist_ok=True)
    work = outdir / "work"
    work.mkdir(exist_ok=True)
    src = plan["source"]
    words = load_words(ROOT / src["transcript"], src["start"], src["end"])
    edl = build_edl(words, plan)
    dur = edl[-1]["out_out"]
    val = validate(plan, words, edl)
    for f in plan.get("framing", []):
        if f["at"] == "start":
            f["_t"] = 0.0
        else:
            i0, _ = find(words, f["at"])
            f["_t"] = round(round(to_out(edl, words[i0]["s"], f.get("segment", "main")) * FPS - 2) / FPS, 4)
    for f in plan.get("flashes", []):
        i0, _ = find(words, f["at"])
        f["_t"] = to_out(edl, words[i0]["s"], f.get("segment", "main")) + f.get("offset", 0)
    report = {"plan": plan["id"], "validation": val, "edl": edl,
              "decisions": [{k: d.get(k) for k in ("id", "technique", "_t0", "_t1", "_spoken", "purpose", "confidence", "_fallback")} for d in plan["decisions"]]}
    (outdir / "validation.json").write_text(json.dumps(report, indent=1))
    if not val["ok"] or validate_only:
        return report
    spec, sfx_events = overlay_spec(plan, words, edl, dur)
    if stills:
        report["stills"] = render_overlay(spec, dur, work, work / "unused.mov", stills)
        return report
    timings = {}
    t = time.time()
    face = face_track(ROOT / src["path"], src["start"], src["end"])
    framing = sorted(plan.get("framing", []), key=lambda f: f["_t"])
    report["plate"] = plate(plan, edl, framing, face, work / "plate.mp4", work)
    timings["plate_s"] = round(time.time() - t, 1)
    t = time.time()
    report["overlay"] = render_overlay(spec, dur, work, work / "overlay.mov")
    timings["overlay_s"] = round(time.time() - t, 1)
    t = time.time()
    dialogue(plan, edl, work / "dialogue.wav")
    sfx = []
    for s in sfx_events:
        p, rec = resolve_asset(s["file"])
        if p is None:
            raise RuntimeError(f"sfx missing: {s['file']}")
        sfx.append({**s, "path": p})
    report["audio"] = mix(plan, work / "dialogue.wav", sfx, dur, work / "mix.wav", work)
    report["sfx"] = [{k: v for k, v in s.items() if k != "path"} for s in sfx]
    timings["audio_s"] = round(time.time() - t, 1)
    t = time.time()
    final = outdir / f"{plan['id']}.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-i", str(work / "plate.mp4"), "-i", str(work / "overlay.mov"), "-i", str(work / "mix.wav"),
         "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto:shortest=1,setsar=1,format=yuv420p[v]", "-map", "[v]", "-map", "2:a",
         "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-profile:v", "high", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-movflags", "+faststart", "-shortest", str(final)])
    timings["compose_s"] = round(time.time() - t, 1)
    timings["total_s"] = round(time.time() - t_start, 1)
    report["timings"] = timings
    report["final"] = {"path": str(final), "sha256": hashlib.sha256(final.read_bytes()).hexdigest()}
    (outdir / "build.json").write_text(json.dumps({**report, "overlay_spec_layers": [L["type"] for L in spec["layers"]]}, indent=1, default=str))
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", required=True)
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--stills", type=float, nargs="*")
    a = ap.parse_args(argv)
    r = build(Path(a.plan), Path(a.out), a.validate_only, a.stills)
    v = r["validation"]
    print(json.dumps({"ok": v["ok"], "errors": v["errors"], "warnings": v["warnings"], "fallbacks": v["fallbacks"],
                      "duration_s": v["duration_s"], "fullscreen_share": v["fullscreen_share"], "timings": r.get("timings"),
                      "final": r.get("final")}, indent=1))
    return 0 if v["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
