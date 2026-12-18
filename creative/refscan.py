"""Reference-video scanner: measure HOW a finished short-form edit is built, from its pixels and audio.

Run with the renderer fork's Python (OpenCV + numpy + faster-whisper):
    C:\\dev\\clipsmith\\.venv\\Scripts\\python.exe -m creative.refscan VIDEO.mp4 --out DIR [--no-asr]

Writes DIR/profile.json plus evidence images (shot contact sheet, timeline strip, spectrogram) that a
multimodal reviewer (Claude) inspects to add the qualitative layer. Everything in profile.json["measured"]
is computed by code; nothing here is a model opinion. Heuristic fields say so in their name or note.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

AW, AH = 270, 480          # analysis frame size (9:16)
SR = 16000                 # analysis audio rate


# ---------------------------------------------------------------- io helpers
def probe(path: str) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration:stream=codec_type,width,height,r_frame_rate",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    return {"duration_s": float(j["format"]["duration"]), "width": v["width"], "height": v["height"],
            "fps": num / den, "has_audio": any(s["codec_type"] == "audio" for s in j["streams"])}


def read_frames(path: str):
    """Yield small RGB frames (AH x AW x 3, uint8) decoded by ffmpeg."""
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={AW}:{AH}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = AW * AH * 3
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(AH, AW, 3)
    p.wait()


def read_audio(path: str) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def frame_at(path: str, t: float, w: int = 540) -> np.ndarray:
    for tt in (t, t - 0.2, t - 0.5, max(0.0, t - 1.0)):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, tt):.3f}", "-i", path, "-frames:v", "1",
                              "-vf", f"scale={w}:-2", "-f", "image2pipe", "-vcodec", "png", "-"],
                             capture_output=True, check=True).stdout
        if raw:
            return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    raise RuntimeError(f"no frame near {t:.2f}s in {path}")


def loudness(path: str) -> dict:
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    tail = err[err.rfind("Summary:"):]
    def grab(key):
        for line in tail.splitlines():
            if line.strip().startswith(key):
                try:
                    return float(line.split(":")[1].split()[0])
                except (ValueError, IndexError):
                    return None
        return None
    return {"integrated_lufs": grab("I:"), "lra_lu": grab("LRA:"), "true_peak_dbfs": grab("Peak:")}


# ---------------------------------------------------------------- video analysis
def _cuts(d: np.ndarray, fps: float) -> list[int]:
    cuts = []
    for i in range(1, len(d)):
        lo, hi = max(0, i - 12), min(len(d), i + 13)
        neigh = np.median(np.r_[d[lo:i], d[i + 1:hi]]) if hi - lo > 1 else 0
        if d[i] > 0.28 and d[i] > 3.0 * neigh + 0.08 and (not cuts or i - cuts[-1] >= int(0.25 * fps)):
            cuts.append(i)
    return cuts


def _hist(img: np.ndarray) -> np.ndarray:
    h = cv2.calcHist([cv2.cvtColor(img, cv2.COLOR_RGB2HSV)], [0, 1, 2], None, [16, 8, 8], [0, 180, 0, 256, 0, 256])
    cv2.normalize(h, h)
    return h


def scan_video(path: str, fps: float) -> dict:
    hist_d, bright, motion, sat = [], [], [], []
    top_d, bot_d, row_prof = [], [], []
    prev_h = prev_g = prev_t = prev_b = None
    for f in read_frames(path):
        th, bh = _hist(f[: AH // 2]), _hist(f[AH // 2:])
        top_d.append(0.0 if prev_t is None else float(cv2.compareHist(prev_t, th, cv2.HISTCMP_BHATTACHARYYA)))
        bot_d.append(0.0 if prev_b is None else float(cv2.compareHist(prev_b, bh, cv2.HISTCMP_BHATTACHARYYA)))
        prev_t, prev_b = th, bh
        gg = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY).astype(np.float32)
        row_prof.append(np.abs(np.diff(gg, axis=0)).mean(axis=1))
        hsv = cv2.cvtColor(f, cv2.COLOR_RGB2HSV)
        h = cv2.calcHist([hsv], [0, 1, 2], None, [16, 8, 8], [0, 180, 0, 256, 0, 256])
        cv2.normalize(h, h)
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
        bright.append(float(g.mean()))
        sat.append(float(hsv[..., 1].mean()))
        if prev_h is None:
            hist_d.append(0.0)
            motion.append(0.0)
        else:
            hist_d.append(float(cv2.compareHist(prev_h, h, cv2.HISTCMP_BHATTACHARYYA)))
            motion.append(float(cv2.absdiff(g, prev_g).mean()))
        prev_h, prev_g = h, g
    d = np.array(hist_d)
    # cut = a histogram jump that is large in absolute terms AND a local spike against its neighbourhood
    cuts = _cuts(d, fps)
    top_cuts, bot_cuts = _cuts(np.array(top_d), fps), _cuts(np.array(bot_d), fps)
    # a persistent horizontal seam (stacked layout): a row whose edge strength is high in most frames
    rp = np.array(row_prof)                                   # (frames, rows-1)
    strong = (rp > np.percentile(rp, 97, axis=1, keepdims=True)).mean(axis=0)
    band = slice(int(AH * 0.2), int(AH * 0.8))
    seam_row = int(np.argmax(strong[band]) + band.start)
    seam = {"y": round(seam_row / AH, 3), "persistence": round(float(strong[seam_row]), 3)}
    independent = len(set(top_cuts) ^ set(bot_cuts)) / max(1, len(set(top_cuts) | set(bot_cuts)))
    # flashes: one-to-three frame brightness spikes (white flash transitions)
    b = np.array(bright)
    flashes = [i for i in range(2, len(b) - 3) if b[i] - np.median(b[max(0, i - 8):i]) > 45]
    return {"n_frames": len(d), "hist_diff": d, "brightness": b, "motion": np.array(motion), "sat": np.array(sat),
            "cut_frames": cuts, "flash_frames": flashes, "top_cut_frames": top_cuts, "bottom_cut_frames": bot_cuts,
            "seam": seam, "region_cut_independence": round(independent, 3)}


def shot_motion(path: str, t0: float, t1: float) -> dict:
    """Camera/zoom movement inside a shot: similarity transform between frames near its start and end."""
    if t1 - t0 < 0.5:
        return {"scale_change": None, "dx": None, "dy": None}
    a = cv2.cvtColor(frame_at(path, t0 + 0.1, 540), cv2.COLOR_BGR2GRAY)
    b = cv2.cvtColor(frame_at(path, t1 - 0.1, 540), cv2.COLOR_BGR2GRAY)
    orb = cv2.ORB_create(1500)
    ka, da = orb.detectAndCompute(a, None)
    kb, db = orb.detectAndCompute(b, None)
    if da is None or db is None or len(ka) < 20 or len(kb) < 20:
        return {"scale_change": None, "dx": None, "dy": None, "note": "too few features"}
    m = sorted(cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db), key=lambda x: x.distance)[:400]
    if len(m) < 20:
        return {"scale_change": None, "dx": None, "dy": None, "note": "too few matches"}
    pa = np.float32([ka[x.queryIdx].pt for x in m])
    pb = np.float32([kb[x.trainIdx].pt for x in m])
    M, inl = cv2.estimateAffinePartial2D(pa, pb, method=cv2.RANSAC, ransacReprojThreshold=4)
    if M is None or inl is None or inl.sum() < 15:
        return {"scale_change": None, "dx": None, "dy": None, "note": "no stable transform (content change, not camera move)"}
    s = math.hypot(M[0, 0], M[1, 0])
    return {"scale_change": round(s - 1, 4), "dx": round(float(M[0, 2]) / a.shape[1], 4),
            "dy": round(float(M[1, 2]) / a.shape[0], 4), "inliers": int(inl.sum())}


_CAS = None


def faces(img: np.ndarray) -> list[dict]:
    global _CAS
    if _CAS is None:
        _CAS = [cv2.CascadeClassifier(cv2.data.haarcascades + n)
                for n in ("haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml")]
    h, w = img.shape[:2]
    g = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    for c in _CAS:
        f = c.detectMultiScale(g, scaleFactor=1.1, minNeighbors=6, minSize=(int(w * 0.08), int(w * 0.08)))
        if len(f):
            return [{"x": round(x / w, 3), "y": round(y / h, 3), "w": round(fw / w, 3), "h": round(fh / h, 3)} for x, y, fw, fh in f]
    return []


def text_bands(img: np.ndarray) -> list[dict]:
    """HEURISTIC overlay-text finder: rows dense in small, high-contrast, near-white/yellow strokes."""
    h, w = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    bright = ((hsv[..., 2] > 215) & ((hsv[..., 1] < 60) | ((hsv[..., 0] > 18) & (hsv[..., 0] < 38))))
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edge = cv2.morphologyEx(g, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 90
    m = (bright & cv2.dilate(edge.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)).astype(np.float32)
    rows = cv2.blur(m, (w // 3, 1)).max(axis=1)
    on = rows > 0.18
    bands, start = [], None
    for y, v in enumerate(np.r_[on, False]):
        if v and start is None:
            start = y
        elif not v and start is not None:
            if y - start >= h * 0.012:
                bands.append({"y0": round(start / h, 3), "y1": round(y / h, 3)})
            start = None
    merged = []
    for bnd in bands:
        if merged and bnd["y0"] - merged[-1]["y1"] < 0.02:
            merged[-1]["y1"] = bnd["y1"]
        else:
            merged.append(bnd)
    return merged


# ---------------------------------------------------------------- audio analysis
def stft_mag(x: np.ndarray, n: int = 1024, hop: int = 320) -> np.ndarray:
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop]
    return np.abs(np.fft.rfft(frames * np.hanning(n), axis=1)).astype(np.float32)   # (T, F)


def scan_audio(x: np.ndarray, words: list[dict]) -> dict:
    hop = 320                       # 20 ms
    S = stft_mag(x, 1024, hop)
    t = np.arange(len(S)) * hop / SR
    n = len(S)
    xs = np.pad(x, (0, max(0, n * hop + 1024 - len(x))))
    db = np.array([20 * np.log10(np.sqrt(np.mean(xs[i * hop:i * hop + 1024] ** 2)) + 1e-9) for i in range(n)])   # dBFS per 20 ms
    flux = np.r_[0, np.maximum(np.diff(np.log1p(S), axis=0), 0).sum(axis=1)]
    fluxz = (flux - np.median(flux)) / (np.std(flux) + 1e-9)
    freqs = np.fft.rfftfreq(1024, 1 / SR)
    centroid = (S * freqs).sum(axis=1) / (S.sum(axis=1) + 1e-9)
    flat = np.exp(np.mean(np.log(S + 1e-9), axis=1)) / (np.mean(S, axis=1) + 1e-9)
    low = S[:, freqs < 150].sum(axis=1) / (S.sum(axis=1) + 1e-9)

    in_word = np.zeros(len(t), bool)
    for w in words:
        in_word[(t >= w["start"] - 0.03) & (t <= w["end"] + 0.03)] = True
    speech_db = float(np.median(db[in_word])) if in_word.any() else None
    gap = ~in_word & (t > 0.2) & (t < t[-1] - 0.2)
    gap_db = float(np.median(db[gap])) if gap.sum() > 10 else None

    # onsets: strong spectral-flux peaks
    onsets = []
    for i in range(2, len(fluxz) - 2):
        if fluxz[i] > 3.5 and fluxz[i] == fluxz[i - 2:i + 3].max():
            if not onsets or t[i] - onsets[-1]["t"] > 0.12:
                kind = "low_impact" if low[i:i + 6].mean() > 0.35 else ("bright_transient" if centroid[i] > 3500 else "transient")
                onsets.append({"t": round(float(t[i]), 3), "z": round(float(fluxz[i]), 1), "in_speech": bool(in_word[i]),
                               "kind_heuristic": kind})
    # risers: >=0.8 s of steadily rising energy+centroid outside dense speech
    risers = []
    win = int(0.8 * SR / hop)
    for i in range(0, len(db) - win, win // 2):
        seg_db, seg_c = db[i:i + win], centroid[i:i + win]
        if np.polyfit(np.arange(win), seg_db, 1)[0] * win > 9 and np.polyfit(np.arange(win), seg_c, 1)[0] * win > 1200:
            risers.append(round(float(t[i]), 2))
    # music-bed evidence: energy that persists in the gaps between words, and how tonal it is there
    return {"t": t, "db": db, "S": S, "onsets": onsets, "risers_heuristic": risers,
            "speech_median_db": speech_db, "gap_median_db": gap_db,
            "gap_minus_speech_db": None if speech_db is None or gap_db is None else round(gap_db - speech_db, 1),
            "gap_flatness_median": float(np.median(flat[gap])) if gap.sum() > 10 else None}


def _cuda_path() -> None:
    """Same as tools/clipper.py: put the pip-installed NVIDIA CUDA-12 DLL folders on PATH for CTranslate2."""
    import glob
    import os
    sp = Path(sys.executable).parent.parent / "Lib" / "site-packages"
    dirs = sorted(glob.glob(str(sp / "nvidia" / "*" / "bin")))
    os.environ["PATH"] = os.pathsep.join(dirs + [os.environ.get("PATH", "")])


def transcribe(audio: np.ndarray) -> list[dict]:
    _cuda_path()
    from faster_whisper import WhisperModel
    model = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
    segs, _ = model.transcribe(audio, word_timestamps=True, vad_filter=True, language="en")
    words = []
    for s in segs:
        for w in s.words or []:
            words.append({"start": round(w.start, 3), "end": round(w.end, 3), "word": w.word.strip()})
    return words


# ---------------------------------------------------------------- evidence images
def contact_sheet(path: str, shots: list[dict], out: Path, cols: int = 6, w: int = 216) -> None:
    tiles = []
    for s in shots:
        img = frame_at(path, s["mid_s"], w)
        img = cv2.resize(img, (w, int(w * 16 / 9)))
        cv2.rectangle(img, (0, 0), (w, 22), (0, 0, 0), -1)
        cv2.putText(img, f"#{s['i']} {s['start_s']:.1f}s {s['dur_s']:.1f}s", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
        tiles.append(img)
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
    cv2.imwrite(str(out), np.vstack(rows))


def timeline_strip(dur: float, shots, vid, aud, words, out: Path, W: int = 1800) -> None:
    H = 360
    img = np.full((H, W, 3), 255, np.uint8)
    X = lambda s: int(s / dur * (W - 1))
    pal = {"face_close": (60, 120, 230), "face_wide": (120, 170, 240), "multi_face": (90, 200, 120), "no_face": (40, 40, 40)}
    for s in shots:
        cv2.rectangle(img, (X(s["start_s"]), 10), (X(s["end_s"]), 60), pal[s["type"]], -1)
        cv2.line(img, (X(s["start_s"]), 0), (X(s["start_s"]), 70), (0, 0, 255), 1)
    for w in words:
        cv2.line(img, (X(w["start"]), 80), (X(w["start"]), 95), (0, 0, 0), 1)
    db = aud["db"]
    t = aud["t"]
    ys = np.interp(np.clip(db, -60, 0), [-60, 0], [H - 10, 110]).astype(int)
    pts = np.stack([np.array([X(v) for v in t]), ys], 1).astype(np.int32)
    cv2.polylines(img, [pts], False, (120, 120, 120), 1)
    for o in aud["onsets"]:
        col = (0, 0, 200) if not o["in_speech"] else (0, 160, 255)
        cv2.circle(img, (X(o["t"]), 105), 4, col, -1)
    for s in range(0, int(dur) + 1, 5):
        cv2.putText(img, f"{s}s", (X(s), H - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1)
    cv2.imwrite(str(out), img)


def spectrogram(aud: dict, out: Path) -> None:
    S = np.log1p(aud["S"][:, :400]).T[::-1]          # up to ~6.2 kHz
    S = (255 * (S - S.min()) / (np.ptp(S) + 1e-9)).astype(np.uint8)
    img = cv2.applyColorMap(cv2.resize(S, (min(2400, S.shape[1]), 400)), cv2.COLORMAP_MAGMA)
    cv2.imwrite(str(out), img)


# ---------------------------------------------------------------- main
def classify(fs: list[dict]) -> str:
    if not fs:
        return "no_face"
    if len(fs) >= 2:
        return "multi_face"
    return "face_close" if fs[0]["w"] >= 0.30 else "face_wide"


def scan(path: str, outdir: Path, asr: bool = True) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    meta = probe(path)
    fps, dur = meta["fps"], meta["duration_s"]
    vid = scan_video(path, fps)
    bounds = [0] + vid["cut_frames"] + [vid["n_frames"]]
    shots = []
    for i in range(len(bounds) - 1):
        s0, s1 = bounds[i] / fps, bounds[i + 1] / fps
        mid = (s0 + s1) / 2
        img = frame_at(path, mid, 540)
        fs = faces(img)
        shots.append({"i": i, "start_s": round(s0, 3), "end_s": round(s1, 3), "dur_s": round(s1 - s0, 3), "mid_s": round(mid, 3),
                      "faces": fs, "type": classify(fs), "text_bands_heuristic": text_bands(img),
                      "motion": shot_motion(path, s0, s1),
                      "mean_saturation": round(float(vid["sat"][bounds[i]:bounds[i + 1]].mean()), 1)})
    x = read_audio(path) if meta["has_audio"] else None
    words = transcribe(x) if asr and x is not None else []
    aud = scan_audio(x, words) if x is not None else None
    cut_t = [b / fps for b in vid["cut_frames"]]
    if aud:
        for o in aud["onsets"]:
            o["near_cut_s"] = round(min((abs(o["t"] - c) for c in cut_t), default=99), 3)
    durs = np.array([s["dur_s"] for s in shots])
    types = {k: int(sum(s["type"] == k for s in shots)) for k in ("face_close", "face_wide", "multi_face", "no_face")}
    zooms = [s["motion"]["scale_change"] for s in shots if s["motion"].get("scale_change") is not None]
    profile = {
        "contract": "reference-profile/1", "source": str(path), "meta": meta,
        "measured": {
            "shots": len(shots), "cuts_per_10s": round(len(cut_t) / dur * 10, 2),
            "shot_s": {"median": round(float(np.median(durs)), 2), "p10": round(float(np.percentile(durs, 10)), 2),
                       "p90": round(float(np.percentile(durs, 90)), 2), "max": round(float(durs.max()), 2)},
            "first_cut_s": round(cut_t[0], 2) if cut_t else None,
            "layout": {"seam": vid["seam"], "top_half_cuts": len(vid["top_cut_frames"]), "bottom_half_cuts": len(vid["bottom_cut_frames"]),
                       "region_cut_independence": vid["region_cut_independence"],
                       "top_cuts_s": [round(f / fps, 2) for f in vid["top_cut_frames"]],
                       "bottom_cuts_s": [round(f / fps, 2) for f in vid["bottom_cut_frames"]],
                       "note": "independence near 1 = top and bottom halves cut at different times (stacked split-screen lanes)"},
            "shot_types": types, "no_face_share_of_time": round(float(sum(s["dur_s"] for s in shots if s["type"] == "no_face")) / dur, 3),
            "shots_with_zoom_gt_3pct": int(sum(abs(z) > 0.03 for z in zooms)), "zoom_values": zooms,
            "flash_frames_s": [round(f / fps, 2) for f in vid["flash_frames"]],
            "words": len(words), "words_per_min": round(len(words) / dur * 60, 1) if words else None,
            "audio": None if not aud else {
                **loudness(path),
                "speech_median_db": aud["speech_median_db"], "gap_median_db": aud["gap_median_db"],
                "gap_minus_speech_db": aud["gap_minus_speech_db"], "gap_flatness_median": aud["gap_flatness_median"],
                "onsets_outside_speech": [o for o in aud["onsets"] if not o["in_speech"]],
                "onsets_near_cuts": [o for o in aud["onsets"] if o["near_cut_s"] < 0.15],
                "n_onsets": len(aud["onsets"]), "risers_heuristic_s": aud["risers_heuristic"]},
        },
        "shots": shots, "words": words,
        "evidence": {"contact_sheet": "contact_sheet.png", "timeline": "timeline.png", "spectrogram": "spectrogram.png"},
        "notes": ["face/shot types use OpenCV Haar cascades (misses profiles, stylised faces)",
                  "text bands are a pixel heuristic for white/yellow overlay text, not OCR",
                  "audio classes are spectral heuristics; nobody listened. Qualitative fields must come from a reviewer "
                  "who inspected the evidence images and frames"],
    }
    contact_sheet(path, shots, outdir / "contact_sheet.png")
    if aud:
        timeline_strip(dur, shots, vid, aud, words, outdir / "timeline.png")
        spectrogram(aud, outdir / "spectrogram.png")
    (outdir / "profile.json").write_text(json.dumps(profile, indent=1))
    return profile


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-asr", action="store_true")
    a = ap.parse_args(argv)
    p = scan(a.video, Path(a.out), asr=not a.no_asr)
    m = p["measured"]
    print(json.dumps({k: m[k] for k in ("shots", "cuts_per_10s", "shot_s", "first_cut_s", "layout", "shot_types", "no_face_share_of_time",
                                         "shots_with_zoom_gt_3pct", "words_per_min")}, indent=1))
    if m["audio"]:
        a_ = m["audio"]
        print(json.dumps({k: a_[k] for k in ("integrated_lufs", "true_peak_dbfs", "gap_minus_speech_db", "gap_flatness_median", "n_onsets")}))
        print("onsets outside speech:", len(a_["onsets_outside_speech"]), " near cuts:", len(a_["onsets_near_cuts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
