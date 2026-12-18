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


def words_for(plan: dict) -> list[dict]:
    """The clip's words: the source window, narrowed to the director's chosen first/last words when edl.range is set."""
    src = plan["source"]
    words = load_words(ROOT / src["transcript"], src["start"], src["end"])
    rg = (plan.get("edl") or {}).get("range")
    if rg:
        i0, _ = find(words, rg["from"])
        _, i1 = find(words, rg["to"])
        if i1 <= i0:
            raise ValueError(f"edl.range: 'to' ({rg['to']!r}) comes before 'from' ({rg['from']!r})")
        words = words[i0:i1 + 1]
    return words


def find(words: list[dict], anchor: str) -> tuple[int, int]:
    """'phrase' or 'phrase#n' (n-th occurrence) -> (first word index, last word index). Raises if not spoken.
    Matching is on the normalized character stream, so ASR word splits ("go -to", "brother -in -law") do not break anchors;
    a match must start at a word start and end at a word end."""
    m = re.match(r"^(.*?)(?:#(\d+))?$", anchor.strip())
    phrase, nth = m.group(1), int(m.group(2) or 1)
    target = norm(phrase)
    if not target:
        raise ValueError(f"empty anchor {anchor!r}")
    starts, owner, stream = [], [], ""
    for i, w in enumerate(words):
        starts.append(len(stream))
        stream += w["n"]
        owner += [i] * len(w["n"])
    ends = {starts[i] + len(w["n"]) for i, w in enumerate(words)}
    start_set = set(starts)
    hits, pos = [], stream.find(target)
    while pos != -1:
        end = pos + len(target)
        if pos in start_set and end in ends:
            hits.append((owner[pos], owner[end - 1]))
        pos = stream.find(target, pos + 1)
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
    cur_s = max(src["start"], words[0]["s"] - pad) if not e.get("range") else words[0]["s"] - pad
    for i in range(len(words) - 1):
        gap = words[i + 1]["s"] - words[i]["e"]
        allowed = keep.get(i, max_gap)
        if gap > allowed:
            end = words[i]["e"] + (allowed / 2 if i in keep else pad)
            ranges.append((cur_s, end))
            cur_s = words[i + 1]["s"] - (allowed / 2 if i in keep else pad)
    ranges.append((cur_s, min(src["end"], words[-1]["e"] + e.get("tail", 0.35)) if not e.get("range") else words[-1]["e"] + e.get("tail", 0.35)))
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


PHOTO_TECHS = {"photo_card", "fullscreen_photo", "insert", "split_panel", "band", "lane"}
ZONE = {"split_panel": "lower", "band": "lower", "photo_card": "lower", "stat_counter": "lower", "list_build": "lower", "route_map": "lower",
        "lane": "lower", "insert": "full", "fullscreen_photo": "full"}
STOP = {"the", "a", "an", "every", "our", "his", "her", "in", "on", "at", "of", "and", "for", "to", "with", "one", "this", "that", "it", "its", "is",
        "was", "what", "why", "how", "from", "by", "as", "all", "new", "first", "after", "before", "then", "now", "inside", "into", "not", "no"}


def phash(path: Path) -> int:
    import cv2
    im = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    im = cv2.resize(im, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    d = cv2.dct(im)[:8, :8].flatten()
    bits = d[1:] > np.median(d[1:])
    return int("".join("1" if x else "0" for x in bits), 2)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def claim_terms(text: str) -> list[str]:
    """Proper nouns and numbers a visible label asserts (case-sensitive capitalised words, all-caps words, digits)."""
    out = []
    for tok in re.findall(r"[A-Za-z0-9][A-Za-z0-9'&.-]*", text or ""):
        t = tok.strip(".'-")
        if not t or t.lower() in STOP:
            continue
        if re.search(r"\d", t) or (t[0].isupper() and not t.isupper()) or (t.isupper() and len(t) > 1):
            out.append(t)
    return out


def metadata_text(rec: dict) -> str:
    return " ".join(str(rec.get(k, "")) for k in ("title", "description", "categories", "date", "tags", "depicts", "place")).lower()


def music_gate(plan: dict, prefs: dict | None = None) -> tuple[bool, str, str | None]:
    """(allowed, reason, publication_warning). Platform scope of the track must include the destination; campaign rule decides the rest."""
    a = plan.get("audio", {}).get("music")
    if not a:
        return True, "no music", None
    p, rec = resolve_asset(a["file"])
    if p is None or rec is None:
        return False, f"music file or rights record missing: {a['file']}", None
    dest = plan["campaign"].get("platform", "").lower()
    scope = [x.lower() for x in rec.get("platform_scope", [])]
    if scope and dest not in scope:
        return False, f"track licence covers {', '.join(rec['platform_scope'])}, not {plan['campaign'].get('platform')}", None
    rule = plan["campaign"].get("music_rule", "not_stated")
    if rule == "prohibited":
        return False, "campaign prohibits music", None
    if rule in ("not_stated", "unknown"):
        pref = (prefs or {}).get("music_when_campaign_silent", "preview_with_label")
        if pref == "never":
            return False, "campaign does not state a music rule and the preference is 'never'", None
        return True, "campaign silent on music; owner preference allows a labelled preview", "music not cleared for submission: the campaign brief does not state a music rule"
    return True, "campaign allows music and the licence covers the platform", None


def validate(plan: dict, words: list[dict], edl: list[dict], prefs: dict | None = None) -> dict:
    errors, warnings, log = [], [], []
    dur = edl[-1]["out_out"]
    full_t, split_t = 0.0, 0.0
    used = {}            # sha256 -> decision id
    hashes = []          # (phash, decision id, ref)
    spoken = " ".join(w["w"] for w in words).lower()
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
        prm = d.get("params", {})
        if tech == "photo_card" and not prm.get("deliberate_reason"):
            errors.append(f"{d['id']}: photo_card (small boxed photo) is restricted by owner preference; use split_panel/band/insert or give params.deliberate_reason")
        refs = []
        if prm.get("photo"):
            refs.append(("photo", prm["photo"]))
        for k, it in enumerate(prm.get("items", [])):
            if isinstance(it, dict) and it.get("photo"):
                refs.append((f"items[{k}].photo", it["photo"]))
        if refs and tech in PHOTO_TECHS:
            lvl = d.get("asset_level")
            if lvl not in (1, 2, 3, 4):
                errors.append(f"{d['id']}: photo decisions need asset_level 1-4 (1 exact subject, 2 exact person/company/product/property/place, "
                              f"3 exact event/context, 4 strongly relevant context); 5 = graphic, 6 = stay on speaker")
            if not d.get("relevance"):
                errors.append(f"{d['id']}: photo decisions need 'relevance': why this image shows what he is saying")
        for key, ref in refs:
            p, rec = resolve_asset(ref)
            if p is None or rec is None:
                fb = d.get("fallback")
                if fb:
                    log.append({"decision": d["id"], "asset": ref, "problem": "missing file or rights record", "fallback": fb})
                    d["_fallback"] = fb
                else:
                    errors.append(f"{d['id']}: asset {ref} missing or without rights record, and no fallback declared")
                continue
            if rec.get("licence") and re.search(r"\b(sa|nc|nd)\b", rec["licence"].lower().replace("-", " ")):
                errors.append(f"{d['id']}: asset {ref} licence {rec['licence']} not allowed")
            sha = rec.get("sha256")
            if sha in used:
                errors.append(f"{d['id']}: the same image is already used by {used[sha]} (each image once per clip)")
            used[sha] = d["id"]
            ph = phash(p)
            for oh, od, oref in hashes:
                if hamming(ph, oh) <= 10:
                    errors.append(f"{d['id']}: {ref} is a near-duplicate of {oref} used by {od} (perceptual distance {hamming(ph, oh)}); pick a visually different image")
            hashes.append((ph, d["id"], ref))
            # visible text may only name what the image's own metadata confirms (no implying a specific property/person/event)
            meta = metadata_text(rec)
            texts = [prm.get("label"), prm.get("title"), prm.get("kicker")] + ([prm["doc"].get("kicker"), prm["doc"].get("title")] if prm.get("doc") else [])
            if key.startswith("items["):
                it = prm["items"][int(key[6:key.index("]")])]
                texts = [it.get("label")] + ([it["doc"].get("kicker"), it["doc"].get("title")] if it.get("doc") else [])
            for tx in filter(None, texts):
                bad = [c for c in claim_terms(tx) if c.lower() not in meta]
                if bad:
                    errors.append(f"{d['id']}: on-screen text '{tx}' names {bad}, which the image's metadata does not confirm; "
                                  f"use generic wording, a graphic, or an image that really shows it")
        for k in ("purpose", "confidence"):
            if k not in d:
                errors.append(f"{d['id']}: missing {k}")
        # graphic text must be grounded in the words (numbers especially)
        if tech in ("band", "kinetic", "hook_pill", "stat_counter"):
            for tx in filter(None, [prm.get("text"), prm.get("sub")]):
                for num in re.findall(r"\d[\d,.]*", tx):
                    if num.replace(",", "") not in spoken.replace(",", "") and not any(w in spoken for w in ("million", "billion", "thousand")):
                        warnings.append(f"{d['id']}: number {num} in '{tx}' is not literally spoken; check grounding")
        zone = ZONE.get(tech)
        if not d.get("_fallback"):
            if zone == "full":
                full_t += d["_t1"] - d["_t0"]
            if tech == "split_panel":
                split_t += d["_t1"] - d["_t0"]
    # zone conflicts: one lower-frame element at a time; nothing else while a full-screen insert is up
    zs = sorted([d for d in plan["decisions"] if "_t0" in d and ZONE.get(d["technique"]) and not d.get("_fallback")], key=lambda d: d["_t0"])
    for i, a_ in enumerate(zs):
        for b_ in zs[i + 1:]:
            if b_["_t0"] >= a_["_t1"] - 0.05:
                break
            za, zb = ZONE[a_["technique"]], ZONE[b_["technique"]]
            if za == zb == "lower" or "full" in (za, zb):
                errors.append(f"{a_['id']} and {b_['id']} overlap in time ({a_['_t1']:.2f} > {b_['_t0']:.2f}) in the {za}/{zb} zones")
    # the speaker must not disappear for long without picture-in-picture (Herk playbook: never absent > ~3.5 s)
    for d in plan["decisions"]:
        if ZONE.get(d["technique"]) == "full" and "_t0" in d and not d.get("params", {}).get("pip") and d["_t1"] - d["_t0"] > 3.6:
            errors.append(f"{d['id']}: speaker absent {d['_t1'] - d['_t0']:.1f}s; keep inserts <= 3.5 s or add pip")
    share = full_t / dur if dur else 0
    lim = plan.get("limits", {}).get("max_fullscreen_share", 0.35)
    if share > lim:
        errors.append(f"full-screen inserts cover {share:.0%} of the clip (limit {lim:.0%}); the speaker must carry the clip")
    if dur and split_t / dur > plan.get("limits", {}).get("max_split_share", 0.45):
        errors.append(f"split-screen covers {split_t / dur:.0%} of the clip (limit {plan['limits'].get('max_split_share', 0.45):.0%}); split is a technique, not a template")
    if dur > plan.get("limits", {}).get("max_duration_s", 90):
        errors.append(f"duration {dur:.2f}s above limit")
    ok_m, why_m, warn_m = music_gate(plan, prefs)
    if not ok_m:
        errors.append(f"music: {why_m}")
    if warn_m:
        warnings.append(warn_m)
    return {"ok": not errors, "errors": errors, "warnings": warnings, "fallbacks": log, "duration_s": round(dur, 3),
            "fullscreen_share": round(share, 3), "split_share": round(split_t / dur, 3) if dur else 0, "decisions": len(plan["decisions"]),
            "music": {"allowed": ok_m, "why": why_m, "publication_warning": warn_m}}


# ------------------------------------------------------------------ plate
def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(cmd[:6])} ...\n{r.stderr[-1500:]}")
    return r


def face_track(src: Path, t0: float, t1: float, fps: float = 5.0) -> dict:
    """Face centre/size over the window, sampled at `fps` from one low-res decode. Source camera cuts are detected first and each
    shot is tracked and smoothed on its own (no camera sweep across a cut, no following the wrong person into the next shot);
    within a shot: largest face first, then the face closest to the previous one; gaps interpolated; Gaussian smoothing (0.6 s)."""
    import cv2
    cas = [cv2.CascadeClassifier(cv2.data.haarcascades + n) for n in ("haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml")]
    prof = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")
    W, H = 1280, 720
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(src), "-vf", f"fps={fps},scale={W}:{H}",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    n = len(raw) // (W * H)
    frames = [np.frombuffer(raw[i * W * H:(i + 1) * W * H], np.uint8).reshape(H, W) for i in range(n)]
    small = [cv2.resize(f, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32) for f in frames]
    cuts = [0] + [i for i in range(1, n) if float(np.abs(small[i] - small[i - 1]).mean()) > 22] + [n]
    ts = np.array([t0 + i / fps for i in range(n)])
    xs, ys, hs = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    nf = np.zeros(n)
    for a_, b_ in zip(cuts, cuts[1:]):
        prev = None
        for i in range(a_, b_):
            g = cv2.equalizeHist(frames[i])
            found = []
            for c in cas:
                found = c.detectMultiScale(g, 1.1, 5, minSize=(40, 40))
                if len(found):
                    break
            if not len(found):                       # people in profile (two-shots, side angles)
                found = prof.detectMultiScale(g, 1.1, 5, minSize=(40, 40))
                if not len(found):
                    fl = prof.detectMultiScale(cv2.flip(g, 1), 1.1, 5, minSize=(40, 40))
                    found = [(W - x - w, y, w, h) for (x, y, w, h) in fl]
            nf[i] = len(found)
            if len(found):
                if prev is not None:
                    x, y, w, h = min(found, key=lambda bb: abs((bb[0] + bb[2] / 2) / W - prev[0]) + abs((bb[1] + bb[3] / 2) / H - prev[1]))
                else:
                    x, y, w, h = max(found, key=lambda bb: bb[2] * bb[3])
                prev = ((x + w / 2) / W, (y + h / 2) / H)
                xs[i], ys[i], hs[i] = prev[0], prev[1], h / H
    if (~np.isnan(xs)).sum() < 3:
        raise RuntimeError("no face found in the segment; plate needs a manual framing")
    gx, gy = float(np.nanmedian(xs)), float(np.nanmedian(ys))
    def fill_smooth(v, default):
        out = np.empty(n)
        for a_, b_ in zip(cuts, cuts[1:]):
            seg, tt = v[a_:b_], ts[a_:b_]
            ok = ~np.isnan(seg)
            if ok.sum() == 0:
                out[a_:b_] = default                      # a shot with no detectable face (B-roll, back of head): centre on the episode median
                continue
            seg = np.interp(tt, tt[ok], seg[ok])
            k = np.exp(-0.5 * (np.arange(-6, 7) / (0.6 * fps)) ** 2); k /= k.sum()
            out[a_:b_] = np.convolve(np.pad(seg, 6, mode="edge"), k, mode="valid")
        return out
    return {"t": ts.tolist(), "cx": fill_smooth(xs, gx).tolist(), "cy": fill_smooth(ys, gy).tolist(), "h": float(np.nanmedian(hs)),
            "hs": fill_smooth(hs, float(np.nanmedian(hs))).tolist(), "det": (~np.isnan(xs)).tolist(), "nfaces": nf.tolist(), "cx_raw": [None if np.isnan(v) else float(v) for v in xs],
            "cuts_s": [round(float(ts[c]), 3) for c in cuts[1:-1]], "detected_share": round(float((~np.isnan(xs)).mean()), 3), "samples": int(n)}


def face_at(face: dict, t: float) -> tuple[float, float]:
    """Face position at source time t, interpolating only inside the shot that contains t."""
    ft = np.array(face["t"])
    cuts = [ft[0]] + list(face.get("cuts_s", [])) + [ft[-1] + 1e9]
    for a_, b_ in zip(cuts, cuts[1:]):
        if a_ <= t < b_:
            m = (ft >= a_) & (ft < b_)
            return float(np.interp(t, ft[m], np.array(face["cx"])[m])), float(np.interp(t, ft[m], np.array(face["cy"])[m]))
    return float(face["cx"][-1]), float(face["cy"][-1])


def crop_box(cxn: float, cyn: float, zoom: float, layout: str, sw: int = 3840, sh: int = 2160, target_y: float | None = None) -> tuple[int, int, int, int]:
    aspect = 9 / 16 if layout == "full" else 9 / 8
    target_y = target_y if target_y is not None else (0.30 if layout == "full" else 0.45)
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
        cam = [round((p["out_in"] + c - p["src_in"]) * FPS) / FPS for c in face.get("cuts_s", []) if p["src_in"] + 0.1 < c < p["src_out"] - 0.1]
        cuts = sorted({p["out_in"], p["out_out"], *[f["_t"] for f in framing if p["out_in"] < f["_t"] < p["out_out"]], *cam})
        for a, b in zip(cuts, cuts[1:]):
            fa = round(a * FPS)
            n = round(b * FPS) - fa
            if n <= 0:
                continue
            fr = [f for f in framing if f["_t"] <= a + 1e-6][-1] if framing else {"zoom": 1.0}
            z, ty = fr["zoom"], fr.get("target_y")
            if p["tag"] == "cold_open":
                z = plan.get("edl", {}).get("cold_open", {}).get("zoom", z)
            ss = p["src_in"] + (a - p["out_in"])
            seg_d = n / FPS
            # wide camera shot (small face): zoom in so the face reads and sits above captions/bands (multi-camera podcasts)
            mode = "crop"
            if face.get("hs"):
                ft_, hs_ = np.array(face["t"]), np.array(face["hs"])
                det_ = np.array(face.get("det", [True] * len(ft_)))
                msk = (ft_ >= ss) & (ft_ <= ss + seg_d)
                fh = float(np.median(hs_[msk])) if msk.any() else face["h"]
                share = float(det_[msk].mean()) if msk.any() else 1.0
                nfm = float(np.median(np.array(face.get("nfaces", [1] * len(ft_)))[msk])) if msk.any() else 1.0
                cxr = [v for v, m_ in zip(face.get("cx_raw", []), msk) if m_ and v is not None]
                edge = bool(cxr) and fh < 0.12 and (np.median(cxr) < 0.25 or np.median(cxr) > 0.75)
                two = len(cxr) >= 4 and (np.percentile(cxr, 90) - np.percentile(cxr, 10)) > 0.3     # detections alternate between two people
                if share < 0.5 or fh < 0.065 or nfm >= 2 or edge or two:
                    mode = "fit"                     # wide/two-shot/edge/no reliable face: show the whole frame over a blurred fill
                elif fh < 0.10:
                    z = max(z, min(1.7, z * 0.13 / fh))
            knots = set(np.round(np.arange(0, seg_d + 0.4, 0.4), 3).tolist())
            for c in face.get("cuts_s", []):          # hard switch at a source camera cut: knots just before and at the cut
                if 0 < c - ss < seg_d:
                    knots |= {round(c - ss - 0.01, 3), round(c - ss, 3)}
            knots_t = np.array(sorted(knots))
            pos = [face_at(face, ss + float(t)) for t in knots_t]
            # a framing change marked 'ramp' is rendered as a smooth reframe: the crop keeps the previous framing and zoompan
            # interpolates zoom and face height to the new framing (owner: no snapping; Herk playbook: 0.45-0.55 s, eased)
            ramp = fr.get("ramp_s") if fr.get("_t") is not None and abs(fr["_t"] - a) < 1e-3 else None
            prev = ([f for f in framing if f["_t"] < a - 1e-6] or [None])[-1] if ramp else None
            if ramp and prev:
                z_crop, ty_crop = prev["zoom"], prev.get("target_y")
            else:
                z_crop, ty_crop, ramp = z, ty, None
            boxes = [crop_box(x, y, z_crop, layout, target_y=ty_crop) for x, y in pos]
            cw, ch = boxes[0][0], boxes[0][1]
            xe = crop_expr([(float(t), b[2]) for t, b in zip(knots_t, boxes)])
            ye = crop_expr([(float(t), b[3]) for t, b in zip(knots_t, boxes)])
            cx, cy = boxes[0][2], boxes[0][3]
            f = work / f"plate_{k:03d}.mp4"
            if mode == "fit" and layout == "full":
                yc = 1920 * 0.36
                fgh = int(1080 * 9 / 16) // 2 * 2
                vf = (f"fps={FPS},split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=40:3,eq=brightness=-0.12[bg];"
                      f"[b]scale=1080:{fgh}:flags=lanczos[fg];[bg][fg]overlay=0:{int(yc - fgh / 2)},setsar=1")
            elif ramp:
                r_ = z / z_crop
                ty0 = ty_crop if ty_crop is not None else (0.30 if layout == "full" else 0.45)
                ty1 = ty if ty is not None else (0.30 if layout == "full" else 0.45)
                sm = f"(3*pow(min(1,on/{FPS}/{ramp}),2)-2*pow(min(1,on/{FPS}/{ramp}),3))"
                zexp = f"1+({r_ - 1:.4f})*{sm}"
                tyexp = f"({ty0:.4f}+({ty1 - ty0:.4f})*{sm})"
                vf = (f"crop={cw}:{ch}:'{xe}':'{ye}',fps={FPS},zoompan=z='{zexp}':x='iw/2-iw/zoom/2':"
                      f"y='max(0,min(ih-ih/zoom,{ty0:.4f}*ih-{tyexp}*ih/zoom))':d=1:s={vw}x{vh}:fps={FPS},setsar=1")
            else:
                vf = f"crop={cw}:{ch}:'{xe}':'{ye}',scale={vw}:{vh}:flags=lanczos,setsar=1,fps={FPS}"
            if layout != "full":
                vf += f",pad=1080:1920:0:0:black"
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{ss:.4f}", "-i", str(src), "-vf", vf, "-frames:v", str(n), "-an",
                 "-c:v", "libx264", "-preset", "fast", "-crf", "12", "-pix_fmt", "yuv420p", str(f)])
            parts.append(f)
            segs.append({"out_t0": round(a, 3), "out_t1": round(b, 3), "src_t0": round(ss, 3), "zoom": round(z, 3), "mode": mode, "target_y": ty, "crop": [cw, ch, cx, cy], "frames": n})
            k += 1
    lst = work / "plate.txt"
    lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in parts))
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    return {"segments": segs, "face": {k: face[k] for k in ("h", "detected_share", "samples", "cuts_s")}, "layout": layout}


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
    if music and music.get("_cal", 0) < 3:
        # calibrate the bed to the intended dialogue margin (owner preference ~11-13 LU); 'quieter/louder' revisions move the target
        tgt = music.get("target_margin_lu", 12.0)
        for _ in range(2):
            dl, bl = loudness(dlg)["input_i"], loudness(bg)["input_i"]
            delta = (dl - bl) - tgt
            if abs(delta) <= 0.7:
                break
            music = {**music, "gain_db": round(music.get("gain_db", -20) + delta, 2), "_cal": music.get("_cal", 0) + 1}
            a = {**a, "music": music}
            return mix({**plan, "audio": a}, dlg, sfx, dur, out, work)
    target = a.get("lufs", -14.0)
    m = loudness(pre)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(pre), "-af",
         f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
         f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample={SR}", "-ar", str(SR), str(out)])
    # stems for QA: how loud is everything that is not dialogue, relative to dialogue
    stems = {"dialogue_lufs": loudness(dlg)["input_i"], "background_lufs": loudness(bg)["input_i"] if sfx or music else None}
    if stems["background_lufs"] is not None:
        stems["dialogue_minus_background_lu"] = round(stems["dialogue_lufs"] - stems["background_lufs"], 1)
    return {"pre_mix": m, "target_lufs": target, "music": bool(music), "sfx_events": len(sfx), "stems": stems,
            "music_gain_db_used": music.get("gain_db") if music else None, "music_target_margin_lu": music.get("target_margin_lu", 12.0) if music else None}


# ------------------------------------------------------------------ overlay spec
def file_url(p: Path) -> str:
    return p.resolve().as_uri()


def captions(plan: dict, words: list[dict], edl: list[dict]) -> list[dict]:
    st = plan["style"]["captions"]
    kws = {norm(k) for k in st.get("keywords", [])}
    fixes = {norm(k): v for k, v in (st.get("fixes") or {}).items() if " " not in k}

    def shown(w: str) -> str:                       # campaign glossary: show the correct spelling of names ASR gets wrong
        core = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", w)
        return w.replace(core, fixes[norm(core)]) if core and norm(core) in fixes else w
    seq = []
    for p in edl:
        for w in words:
            if p["src_in"] - 0.02 <= w["s"] < p["src_out"]:
                seq.append({"w": shown(w["w"]), "t0": p["out_in"] + w["s"] - p["src_in"], "t1": p["out_in"] + min(w["e"], p["src_out"]) - p["src_in"],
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


def caption_zones_from_face(plan: dict, edl: list[dict], face: dict | None, cap: dict, ymax: float = 1095) -> list[dict]:
    """Lower the captions only where the speaker's chin would reach them (face track mapped through the planned crop)."""
    if not face or plan.get("layout", "full") != "full":
        return []
    fr = sorted([f for f in plan.get("framing", []) if "_t" in f], key=lambda f: f["_t"]) or [{"_t": 0.0, "zoom": 1.1}]
    top = cap["y"] - cap["size"] * 0.6
    zones, cur = [], None
    t = 0.0
    while t < edl[-1]["out_out"]:
        p = next((q for q in edl if q["out_in"] <= t < q["out_out"]), None)
        if p:
            ts = p["src_in"] + t - p["out_in"]
            f = [x for x in fr if x["_t"] <= t + 1e-6][-1]
            fx, fy = face_at(face, ts)
            fh = float(np.interp(ts, face["t"], face.get("hs", [face["h"]] * len(face["t"]))))
            cw, ch, cx, cy = crop_box(fx, fy, f["zoom"], "full", target_y=f.get("target_y"))
            y_out = (fy * 2160 - cy) / ch * 1920
            chin = y_out + 0.62 * fh * 2160 / ch * 1920
            need = chin + 40 > top
            if need:
                y_new = min(ymax, chin + 40 + cap["size"] * 0.6)
                if cur and abs(cur["t1"] - t) < 0.3:
                    cur["t1"], cur["y"] = round(t + 0.25, 3), max(cur["y"], round(y_new))
                else:
                    cur = {"t0": round(max(0, t - 0.15), 3), "t1": round(t + 0.25, 3), "y": round(y_new), "size": cap["size"], "why": "chin clearance"}
                    zones.append(cur)
        t += 0.25
    return zones


def overlay_spec(plan: dict, words: list[dict], edl: list[dict], dur: float, face: dict | None = None) -> tuple[dict, list[dict]]:
    camp = plan["campaign"]
    st = plan["style"]
    layers, sfx = [], []
    order = {"gradient": 0, "lane": 1, "split_panel": 1, "fullscreen_photo": 2, "insert": 2, "photo_card": 3, "stat_counter": 3, "list_build": 3,
             "route_map": 3, "band": 3, "stamps": 4, "name_title": 5, "hook_pill": 6, "kinetic": 6, "captions": 7, "flash": 8, "disclosure": 9, "watermark": 10}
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
        if tech == "band" and prm.get("items"):
            for it in prm["items"]:
                i0, _ = find(words, it.pop("at"))
                it["t"] = round(to_out(edl, words[i0]["s"], d.get("segment", "main")) - 0.08, 3)
            first = min(it["t"] for it in prm["items"])
            if first - L["t0"] > 0.8:                     # no empty band waiting for its first tile
                L["_layout_note"] = f"entry moved from {L['t0']} to {round(first - 0.35, 3)} (just before the first tile)"
                L["t0"] = round(first - 0.35, 3)
        if tech == "band" and prm.get("value") is not None and "count_dur" not in prm:
            # the counter LANDS on the spoken number (Herk: numbers get weight exactly when said)
            fa, fb = find(words, d["from"])[0], find(words, d["to"])[1]
            NUMW = {"million", "billion", "thousand", "hundred", "percent"}
            land = next((i for i in range(fa, fb + 1) if re.search(r"\d", words[i]["w"]) or words[i]["n"] in NUMW), fa)
            if prm.get("land_at"):
                land = find(words, prm["land_at"])[1]
            t_land = to_out(edl, words[land]["e"], d.get("segment", "main"))
            prm["count_delay"] = 0.05
            prm["count_dur"] = round(min(1.4, max(0.45, t_land - L["t0"] - 0.05)), 3)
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
        disc = camp.get("disclosure")
        if tech in ("hook_pill", "kinetic") and disc and L["t0"] < disc.get("seconds", 3.0) and L.get("y", 0) < disc["y"] + 62:
            L["_layout_note"] = f"moved from y {L.get('y')} to {disc['y'] + 62} (below the disclosure)"
            L["y"] = disc["y"] + 62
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
    zones = [{"t0": d["_t0"], "t1": d["_t1"], "y": cap.get("split_y", 962), "size": cap.get("split_size", min(cap["size"], 74))}
             for d in plan["decisions"] if d["technique"] == "split_panel" and "_t0" in d and not d.get("_fallback")]
    zones += [{"t0": d["_t0"], "t1": d["_t1"], "hide": True}
              for d in plan["decisions"] if d["technique"] == "kinetic" and "_t0" in d and not d.get("_fallback")]
    zones += [{"t0": d["_t0"], "t1": d["_t1"], "y": cap.get("band_y", cap["y"]), "size": cap["size"]}
              for d in plan["decisions"] if d["technique"] == "band" and "_t0" in d and cap.get("band_y")]
    import cv2
    _wm = cv2.imread(str(ROOT / camp["watermark"]["file"]), cv2.IMREAD_UNCHANGED)
    wm_top = camp["watermark"]["y"] - camp["watermark"]["w"] * _wm.shape[0] / _wm.shape[1] / 2
    zones += caption_zones_from_face(plan, edl, face, cap, ymax=wm_top - 10 - cap["size"] * 0.6)
    layers.append({"type": "captions", "t0": 0, "t1": dur, "groups": captions(plan, words, edl), "y": cap["y"], "size": cap["size"], "zones": zones,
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


def pip_graph(plan: dict, work: Path) -> tuple[str, list[str]]:
    """Compose graph: plate + overlay, then a rounded picture-in-picture of the speaker over any insert that asks for one."""
    pips = [d for d in plan["decisions"] if d["technique"] in ("insert", "fullscreen_photo") and d.get("params", {}).get("pip") and "_t0" in d and not d.get("_fallback")]
    if not pips:
        return "[0:v][1:v]overlay=0:0:format=auto:shortest=1,setsar=1,format=yuv420p[v]", []
    import cv2
    pw, ph_ = 360, 640
    mask = np.zeros((ph_, pw), np.uint8)
    cv2.rectangle(mask, (28, 0), (pw - 29, ph_ - 1), 255, -1); cv2.rectangle(mask, (0, 28), (pw - 1, ph_ - 29), 255, -1)
    for cx_, cy_ in ((28, 28), (pw - 29, 28), (28, ph_ - 29), (pw - 29, ph_ - 29)):
        cv2.circle(mask, (cx_, cy_), 28, 255, -1)
    cv2.imwrite(str(work / "pip_mask.png"), mask)
    parts = [f"[0:v]split={len(pips) + 1}[base]" + "".join(f"[p{i}]" for i in range(len(pips))),
             "[base][1:v]overlay=0:0:format=auto:shortest=1[o0]"]
    for i, d in enumerate(pips):
        corner = d["params"]["pip"].get("corner", "top_left")
        x = 54 if corner.endswith("left") else 1080 - pw - 54
        y = 210
        a, b = d["_t0"] + 0.15, d["_t1"] - 0.05
        parts.append(f"[3:v]format=gray,scale={pw}:{ph_},loop=-1:1:0[m{i}]")
        parts.append(f"[p{i}]crop=iw*0.62:ih*0.62:iw*0.19:ih*0.06,scale={pw}:{ph_},format=rgba[pc{i}];[pc{i}][m{i}]alphamerge,"
                     f"fade=t=in:st={a:.3f}:d=0.2:alpha=1,fade=t=out:st={max(a, b - 0.2):.3f}:d=0.2:alpha=1[pa{i}]")
        parts.append(f"[o{i}][pa{i}]overlay={x}:{y}:enable='between(t,{a:.3f},{b:.3f})':shortest=1[o{i + 1}]")
    parts.append(f"[o{len(pips)}]setsar=1,format=yuv420p[v]")
    return ";".join(parts), ["-loop", "1", "-i", str(work / "pip_mask.png")]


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
    words = words_for(plan)
    edl = build_edl(words, plan)
    dur = edl[-1]["out_out"]
    prefs = plan.get("_prefs") or {}
    val = validate(plan, words, edl, prefs)
    for f in plan.get("framing", []):
        if f["at"] == "start":
            f["_t"] = 0.0
        else:
            i0, _ = find(words, f["at"])
            f["_t"] = round(round(to_out(edl, words[i0]["s"], f.get("segment", "main")) * FPS - 2) / FPS, 4)
    # split panels reframe the speaker into the top half with an eased ramp that starts ~0.28 s before the panel, and back after it
    if val["ok"]:
        base = sorted([f for f in plan.get("framing", []) if "_t" in f], key=lambda f: f["_t"]) or [{"_t": 0.0, "zoom": 1.1}]
        auto = []
        for d in plan["decisions"]:
            if d["technique"] == "split_panel" and not d.get("_fallback"):
                t_in = max(0.0, round((d["_t0"] - 0.28) * FPS) / FPS)
                t_out = round((d["_t1"] - 0.05) * FPS) / FPS
                before = [f for f in base if f["_t"] <= t_in + 1e-6][-1]
                after = [f for f in base if f["_t"] <= t_out + 1e-6][-1]
                sz = plan.get("style", {}).get("split_framing", {"zoom": 1.32, "target_y": 0.24})
                auto.append({"_t": t_in, "zoom": sz["zoom"], "target_y": sz["target_y"], "ramp_s": 0.5, "why": f"auto: split {d['id']}"})
                auto.append({"_t": t_out, "zoom": after["zoom"], "target_y": after.get("target_y"), "ramp_s": 0.5, "why": f"auto: end split {d['id']}"})
                # plan framing changes inside the split window would fight the panel: drop them for the window
                base = [f for f in base if not (t_in < f["_t"] < t_out)]
        if auto:
            plan["framing"] = sorted(base + auto, key=lambda f: f["_t"])
    for f in plan.get("flashes", []):
        i0, _ = find(words, f["at"])
        f["_t"] = to_out(edl, words[i0]["s"], f.get("segment", "main")) + f.get("offset", 0)
    report = {"plan": plan["id"], "validation": val, "edl": edl, "framing": plan.get("framing", []),
              "decisions": [{k: d.get(k) for k in ("id", "technique", "_t0", "_t1", "_spoken", "purpose", "confidence", "_fallback", "asset_level", "relevance")}
                            | {"asset": d.get("params", {}).get("photo")} for d in plan["decisions"]]}
    (outdir / "validation.json").write_text(json.dumps(report, indent=1))
    if not val["ok"] or validate_only:
        return report
    face = None
    if not stills:
        face = face_track(ROOT / src["path"], src["start"], src["end"])
        # the head/tail pads must not cross a source camera cut (otherwise the first/last frames show another shot or person)
        cuts = face.get("cuts_s", [])
        first_w, last_w = words[0]["s"], words[-1]["e"]
        p0, p1 = edl[0], edl[-1]
        for c in cuts:
            if p1["src_in"] < c < p1["src_out"] and c > last_w:
                n = max(1, int((c - p1["src_in"]) * FPS) - 1)
                p1["src_out"], p1["frames"], p1["out_out"] = p1["src_in"] + n / FPS, n, p1["out_in"] + n / FPS
                report["trimmed_tail_at_camera_cut"] = round(c, 3)
            if p0["src_in"] < c < first_w and c < p0["src_out"]:
                shift = (int((c - p0["src_in"]) * FPS) + 1) / FPS
                p0["src_in"] += shift
                p0["frames"] -= int(round(shift * FPS))
                for q in edl:
                    q["out_in"] = round(q["out_in"] - (shift if q is not p0 else 0), 6)
                    q["out_out"] = round(q["out_out"] - shift, 6)
                report["trimmed_head_at_camera_cut"] = round(c, 3)
        dur = edl[-1]["out_out"]
    spec, sfx_events = overlay_spec(plan, words, edl, dur, face)
    if stills:
        report["stills"] = render_overlay(spec, dur, work, work / "unused.mov", stills)
        return report
    timings = {}
    t = time.time()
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
    fc, extra = pip_graph(plan, work)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(work / "plate.mp4"), "-i", str(work / "overlay.mov"), "-i", str(work / "mix.wav"), *extra,
         "-filter_complex", fc, "-map", "[v]", "-map", "2:a",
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
