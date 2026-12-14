"""Independent verification of the music / sound-effect comparison set (run with the Clipsmith venv python: needs numpy).

For each story: A (dialogue-only control), B (music), C (music + effects).
 - streams, durations, chapters, full decode, A/V sync
 - video stream byte-identical (md5 of the copied video packets) across A, B, C
 - loudness (EBU R128) and true peak
 - music level relative to the dialogue DURING SPEECH: residual = B - g*A (g fitted by least squares) -> RMS ratio on frames where A is active
 - rights records: file exists and sha256 matches the record
"""
from __future__ import annotations
import hashlib, json, subprocess, sys, re
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SETS = {"burned": ("Burned $10M of $16M seed (original ~31.2 s cut)", "cinematic_tension"),
        "exit_money": ("Exit-money recut (~23.3 s)", "emotional_storytelling"),
        "model_spend": ("Clip 06 4M+ monthly model spend (owner-approved business insight)", "business_documentary")}
FILES = {"A": "A_clean.mp4", "B": "EXPERIMENTAL_B_music.mp4", "C": "EXPERIMENTAL_C_music_sfx.mp4"}


def run(*a):
    return subprocess.run(a, capture_output=True, text=True, encoding="utf-8", errors="replace")


def probe(p):
    r = run("ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", "-show_chapters", str(p))
    return json.loads(r.stdout)


def vmd5(p):
    r = run("ffmpeg", "-v", "error", "-i", str(p), "-map", "0:v:0", "-c", "copy", "-f", "md5", "-")
    return r.stdout.strip()


def decode_ok(p):
    r = run("ffmpeg", "-v", "error", "-i", str(p), "-f", "null", "-")
    return r.returncode == 0 and not r.stderr.strip()


def loud(p):
    r = run("ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-af", "ebur128=peak=true", "-f", "null", "-")
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    return float(i[-1]), float(tp[-1])


def pcm(p):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-vn", "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], capture_output=True)
    return np.frombuffer(r.stdout, dtype=np.float32)


def main():
    out = {}
    for sid, (title, preset) in SETS.items():
        d = ROOT / "runs" / "v32" / "audio" / sid
        row = {"title": title, "preset": preset, "files": {}}
        md5s = {}
        for k, name in FILES.items():
            p = d / name
            info = probe(p)
            st = info["streams"]
            v = [s for s in st if s["codec_type"] == "video"]
            a = [s for s in st if s["codec_type"] == "audio"]
            md5s[k] = vmd5(p)
            lufs, tp = loud(p)
            row["files"][k] = {"path": str(p), "bytes": p.stat().st_size, "duration_s": round(float(info["format"]["duration"]), 3), "video_streams": len(v), "audio_streams": len(a),
                               "other_streams": len(st) - len(v) - len(a), "chapters": len(info.get("chapters", [])), "size": f"{v[0]['width']}x{v[0]['height']}", "full_decode_clean": decode_ok(p),
                               "lufs": lufs, "true_peak_dbfs": tp, "video_start_s": float(v[0].get("start_time", 0)), "audio_start_s": float(a[0].get("start_time", 0)),
                               "video_md5": md5s[k]}
        row["video_identical_across_A_B_C"] = len(set(md5s.values())) == 1
        A = pcm(d / FILES["A"])
        for k in "BC":
            B = pcm(d / FILES[k])
            # the mix is delayed by a few ms against the control: estimate the lag by FFT cross-correlation (+-200 ms), then align
            m = min(len(A), len(B))
            fa, fb = np.fft.rfft(A[:m], 2 * m), np.fft.rfft(B[:m], 2 * m)
            cc = np.fft.irfft(fb * np.conj(fa))
            lags = np.concatenate([np.arange(0, 9600), np.arange(-9600, 0)])
            cand = np.concatenate([cc[:9600], cc[-9600:]])
            lag = int(lags[int(np.argmax(cand))])
            a0, b0 = (A[:m], B[:m])
            if lag > 0:
                a0, b0 = A[:m - lag], B[lag:m]
            elif lag < 0:
                a0, b0 = A[-lag:m], B[:m + lag]
            n = min(len(a0), len(b0))
            a, b = a0[:n].astype(np.float64), b0[:n].astype(np.float64)
            row["files"][k]["dialogue_lag_ms_vs_control"] = round(1000 * lag / 48000, 2)
            g = float(np.dot(a, b) / max(1e-12, np.dot(a, a)))
            res = b - g * a
            hop = 4800
            frames = n // hop
            ar = np.sqrt((a[:frames * hop].reshape(frames, hop) ** 2).mean(1))
            rr = np.sqrt((res[:frames * hop].reshape(frames, hop) ** 2).mean(1))
            speech = ar > 0.02
            ratio_db = 20 * np.log10((np.sqrt((ar[speech] ** 2).mean()) + 1e-12) / (np.sqrt((rr[speech] ** 2).mean()) + 1e-12))
            row["files"][k]["dialogue_gain_in_mix"] = round(g, 3)
            row["files"][k]["speech_to_music_effects_db_during_speech"] = round(float(ratio_db), 1)
            row["files"][k]["speech_frames_pct"] = round(100 * float(speech.mean()), 1)
            row["files"][k]["music_effects_rms_in_silence_dbfs"] = round(float(20 * np.log10(np.sqrt((res[:frames * hop].reshape(frames, hop)[~speech] ** 2).mean()) + 1e-12)), 1) if (~speech).any() else None
        out[sid] = row
    rights = {}
    for p in sorted((ROOT / "config" / "audio" / "rights").glob("*.json")):
        r = json.load(open(p, encoding="utf-8"))
        f = ROOT / r["file"] if r.get("file") else None
        ok = None
        if f and f.exists():
            ok = hashlib.sha256(f.read_bytes()).hexdigest() == r.get("sha256")
        rights[r["id"]] = {"asset": r.get("asset_name"), "creator": r.get("creator"), "license": r.get("license"), "source_url": r.get("source_url"), "file_exists": bool(f and f.exists()),
                           "sha256_matches_record": ok, "commercial_use": r.get("commercial_use"), "sync": r.get("synchronization_allowed"), "content_id_risk": r.get("content_id_risk"), "mood": r.get("mood")}
    out["_rights"] = rights
    Path(ROOT / "runs/v34/audio_verify.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for sid in SETS:
        r = out[sid]
        print(sid, "video identical:", r["video_identical_across_A_B_C"])
        for k, f in r["files"].items():
            print("  ", k, f["duration_s"], f"{f['video_streams']}v{f['audio_streams']}a ch{f['chapters']} decode={f['full_decode_clean']} {f['lufs']} LUFS tp {f['true_peak_dbfs']}", {x: f.get(x) for x in ("speech_to_music_effects_db_during_speech", "dialogue_gain_in_mix")})
    print(json.dumps(rights, indent=0)[:1500])


if __name__ == "__main__":
    main()
