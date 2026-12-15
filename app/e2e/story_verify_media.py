"""Media verification of the Story Edit proof renders (reads e2e/story-render-proof.json; writes e2e/story-media-verification.json and frames under e2e/story-frames/).
Measured, not asserted: probe, full decode, frame/audio counts, frame difference inside vs outside each edit window (A vs B), audio identity A vs B, video identity B vs C,
loudness / true peak of A and C, and audio sync (cross-correlation of A's and C's speech).
    app/.venv/Scripts/python.exe app/e2e/story_verify_media.py"""
from __future__ import annotations
import array, json, re, subprocess, sys
from pathlib import Path
APP = Path(__file__).resolve().parents[1]
IN = APP / "e2e" / "story-render-proof.json"; OUT = APP / "e2e" / "story-media-verification.json"; FR = APP / "e2e" / "story-frames"


def run(cmd, **k):
    return subprocess.run(cmd, capture_output=True, text=True, **k)


def probe(p):
    d = json.loads(run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate,nb_read_frames,nb_read_packets,sample_rate,channels", "-of", "json", str(p)]).stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video"); a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    return {"duration_s": float(d["format"]["duration"]), "video": {k: v.get(k) for k in ("codec_name", "width", "height", "r_frame_rate", "nb_read_frames")}, "audio": {k: a.get(k) for k in ("codec_name", "sample_rate", "channels", "nb_read_packets")} if a else None}


def decode_clean(p):
    r = run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "null", "-"])
    return r.returncode == 0 and not r.stderr.strip()


def stream_md5(p, kind):
    r = run(["ffmpeg", "-v", "error", "-i", str(p), "-map", f"0:{kind}", "-c", "copy", "-f", "md5", "-"])
    return r.stdout.strip()


def pcm_md5(p):
    r = run(["ffmpeg", "-v", "error", "-i", str(p), "-map", "0:a", "-f", "md5", "-"])
    return r.stdout.strip()


def loudness(p):
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-af", "ebur128=peak=true", "-f", "null", "-"])
    t = r.stderr[r.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", t); tp = re.search(r"Peak:\s+(-?[\d.]+) dBFS", t)
    return {"integrated_lufs": float(i.group(1)) if i else None, "true_peak_dbfs": float(tp.group(1)) if tp else None}


def ssim_psnr(a, b, t0, t1):
    """Mean luma PSNR / SSIM between two files over [t0, t1) seconds (same timeline). Two separate runs: one filter graph cannot reuse a label."""
    def one(name):
        flt = f"[0:v]trim={t0}:{t1},setpts=PTS-STARTPTS[a];[1:v]trim={t0}:{t1},setpts=PTS-STARTPTS[b];[a][b]{name}"
        return run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(a), "-i", str(b), "-filter_complex", flt, "-f", "null", "-"]).stderr
    s = re.search(r"SSIM Y:[\d.]+ \([^)]*\) U:[\d.]+ \([^)]*\) V:[\d.]+ \([^)]*\) All:([\d.]+)", one("ssim"))
    ps = re.search(r"PSNR y:(\S+)", one("psnr"))
    return {"ssim_all": float(s.group(1)) if s else None, "psnr_y": (float("inf") if ps and "inf" in ps.group(1) else float(ps.group(1))) if ps else None}


def audio_diff_db(a, b):
    """Residual (A minus B, both channels) relative to full scale: RMS and peak in dB. -inf / very low = the audio is the same signal."""
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(a), "-i", str(b), "-filter_complex", "[0:a][1:a]amerge=inputs=2,pan=stereo|c0=c0-c2|c1=c1-c3,astats=measure_perchannel=none:measure_overall=RMS_level+Peak_level", "-f", "null", "-"]).stderr
    rms = re.findall(r"RMS level dB:\s*(\S+)", r); pk = re.findall(r"Peak level dB:\s*(\S+)", r)
    f = lambda x: float("-inf") if x and "inf" in x[-1] else (float(x[-1]) if x else None)
    return {"residual_rms_db": f(rms), "residual_peak_db": f(pk)}


def pcm(p, t0, t1, rate=2000):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t0), "-t", str(t1 - t0), "-i", str(p), "-map", "0:a", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"], capture_output=True)
    a = array.array("h"); a.frombytes(r.stdout[: len(r.stdout) // 2 * 2]); return a


def sync_lag_ms(a_path, c_path, t0, t1, rate=2000, max_lag_ms=250):
    """Lag (ms) at which C's audio best matches A's (positive = C later). 0 means the speech is aligned."""
    x, y = pcm(a_path, t0, t1, rate), pcm(c_path, t0, t1, rate)
    n = min(len(x), len(y)); x, y = x[:n], y[:n]
    best, best_lag = None, 0
    L = int(max_lag_ms * rate / 1000)
    for lag in range(-L, L + 1, 2):
        s = 0
        if lag >= 0: s = sum(map(int.__mul__, x[: n - lag], y[lag:]))
        else: s = sum(map(int.__mul__, x[-lag:], y[: n + lag]))
        if best is None or s > best: best, best_lag = s, lag
    return round(best_lag * 1000 / rate, 1)


def frame(p, t, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(p), "-frames:v", "1", "-vf", "scale=270:-1", str(out)])


def sheet(files, out, cols):
    n = len(files); inputs = sum([["-i", str(f)] for f in files], [])
    rows = [files[i:i + cols] for i in range(0, n, cols)]
    lay = "|".join(f"{(i % cols) * 270}_{(i // cols) * 480}" for i in range(n))
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", f"xstack=inputs={n}:layout={lay}:fill=black", "-frames:v", "1", str(out)])


def main():
    d = json.loads(IN.read_text(encoding="utf-8")); res = {}
    for code, rec in d["clips"].items():
        A = Path(rec["mp4_a"]) if rec.get("mp4_a") else None
        if not A:
            import sqlite3
            con = sqlite3.connect(APP / "data-e2e-story" / "clipops.sqlite3")
            A = Path(con.execute("select mp4_path from clip_version where id=?", (rec["version_a"]["id"],)).fetchone()[0]); con.close()
        files = {"A": A, "B": Path(rec["visuals"]["mp4"]) if rec.get("visuals", {}).get("mp4") else None, "C": Path(rec["visuals_audio"]["mp4"]) if rec.get("visuals_audio", {}).get("mp4") else None}
        r = {"files": {k: str(v) for k, v in files.items() if v}, "probe": {}, "decode_clean": {}, "edits": [], "checks": {}}
        for k, p in files.items():
            if p: r["probe"][k] = probe(p); r["decode_clean"][k] = decode_clean(p)
        if files["B"]:
            pa, pb = r["probe"]["A"], r["probe"]["B"]
            r["checks"]["same_resolution_fps_A_B"] = pa["video"]["width"] == pb["video"]["width"] and pa["video"]["height"] == pb["video"]["height"] and pa["video"]["r_frame_rate"] == pb["video"]["r_frame_rate"]
            r["checks"]["same_frame_count_A_B"] = pa["video"]["nb_read_frames"] == pb["video"]["nb_read_frames"]
            r["checks"]["audio_pcm_identical_A_B"] = pcm_md5(files["A"]) == pcm_md5(files["B"])
            r["audio_residual_A_B"] = audio_diff_db(files["A"], files["B"])
            r["sync_lag_ms_A_vs_B"] = [sync_lag_ms(files["A"], files["B"], t0, t0 + 8, rate=8000, max_lag_ms=100) for t0 in (1.0, 14.0)]
            plan = rec["plan"]; dur = min(pa["duration_s"], pb["duration_s"])
            applied = {e["edit_id"]: e for e in (rec["visuals"].get("story_edit") or {}).get("applied_edits", [])} or {e["edit_id"]: e for e in plan["edits"]}
            wins = sorted((e["start_s"], e["end_s"]) for e in applied.values())
            outside = []
            t = 0.0
            for a, b in wins + [(dur, dur)]:
                if a - 0.4 > t + 0.3: outside.append((round(t + 0.2, 2), round(a - 0.2, 2)))
                t = b
            r["outside_edit_windows"] = [dict(window=w, **ssim_psnr(files["A"], files["B"], *w)) for w in outside]
            for eid, e in applied.items():
                a, b = e["start_s"], e["end_s"]
                mid = ssim_psnr(files["A"], files["B"], a + 0.5, min(b - 0.3, a + 1.5))
                r["edits"].append({"edit_id": eid, "technique_id": e["technique_id"], "window": [a, b], "during_edit": mid, "changed": (mid["ssim_all"] or 1) < 0.985})
                fs = []
                for tag, tt in (("before", max(0.2, a - 0.6)), ("during", (a + b) / 2), ("after", min(dur - 0.2, b + 0.6))):
                    for k in ("A", "B"):
                        fp = FR / f"{code}-{eid}-{k}-{tag}.png"; frame(files[k], tt, fp); fs.append(fp)
                sheet([fs[i] for i in (0, 2, 4, 1, 3, 5)], FR / f"{code}-{eid}-sheet.png", 3)       # top row clean (before/during/after), bottom row Story Edit
        if files["C"]:
            r["checks"]["video_identical_B_C"] = stream_md5(files["B"], "v") == stream_md5(files["C"], "v") if files["B"] else None
            pc = r["probe"]["C"]; r["checks"]["audio_present_C"] = bool(pc["audio"])
            r["checks"]["av_duration_gap_C_s"] = round(abs(pc["duration_s"] - r["probe"]["A"]["duration_s"]), 3)
            r["loudness"] = {"A": loudness(files["A"]), "C": loudness(files["C"])}
            dd = min(r["probe"]["A"]["duration_s"], pc["duration_s"])
            r["sync_lag_ms_A_vs_C"] = [sync_lag_ms(files["A"], files["C"], t0, min(dd, t0 + 8)) for t0 in (1.0, max(1.0, dd / 2 - 4))]
            r["audio_measurement_recorded"] = (rec["visuals_audio"].get("story_edit") or {}).get("audio_measurement")
        res[code] = r
        print(code, json.dumps({k: r.get(k) for k in ("checks", "loudness", "sync_lag_ms_A_vs_C")}, indent=1), flush=True)
    OUT.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
