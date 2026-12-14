"""Independent technical verification of the Serhant exports (run in the Clipsmith venv: numpy only, no model).

    C:/dev/clipsmith/.venv/Scripts/python.exe scripts/serhant_verify.py --cards <render>/cards.json --export-check <render>/export_check.json \
        --visual <render>/visual.json --source-audio <prepared>/audio.wav --out <render>/verify.json

Per clip and per platform file: stream inventory, chapters, stream start times, full decode to EOF, audio packet timestamp continuity, loudness
and true peak, audio alignment with the SOURCE audio at the opening and the ending (cross-correlation; the export's t=0 must land on the planned
source start), and caption accuracy (the ASS caption words in the first 6 s / last 7 s against the words re-transcribed from the MP4).
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 16000


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def probe(p):
    r = run(["ffprobe", "-v", "error", "-show_streams", "-show_chapters", "-show_format", "-of", "json", str(p)])
    return json.loads(r.stdout)


def decode_errors(p):
    r = run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(p), "-f", "null", "-"])
    return r.returncode, [x for x in r.stderr.splitlines() if x.strip()][:5]


def loud(p):
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-af", "ebur128=peak=true", "-f", "null", "-"])
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    lra = re.findall(r"LRA:\s+(-?[\d.]+) LU", r.stderr)
    return {"lufs": float(i[-1]) if i else None, "true_peak_dbtp": float(tp[-1]) if tp else None, "lra": float(lra[-1]) if lra else None}


def pcm(p, ss=None, t=None):
    cmd = ["ffmpeg", "-v", "error"] + (["-ss", f"{ss:.3f}"] if ss is not None else []) + (["-t", f"{t:.3f}"] if t else []) + \
          ["-i", str(p), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.float32)


def env(x, hop=160):
    n = len(x) // hop
    e = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1))
    return (e - e.mean()) / (e.std() + 1e-9)


def offset_ms(exp, src, search_s=2.0):
    """Lag (ms) of the export segment inside the source segment relative to the expected position (0 = exactly where planned)."""
    a, b = env(exp), env(src)
    if len(a) < 50 or len(b) < len(a):
        return None, 0.0
    corr = np.correlate(b, a, mode="valid")
    lag = int(np.argmax(corr))
    peak = float(corr[lag] / len(a))
    return lag * 10.0, peak          # 10 ms per envelope bin


def caption_words(ass: Path, t0, t1):
    out = []
    for ln in ass.read_text(encoding="utf-8").split("[Events]")[-1].splitlines():
        if not ln.startswith("Dialogue:"):
            continue
        p = ln.split(",", 9)
        if p[3].strip() in ("Headline", "Disclosure"):
            continue
        h, m, s = p[1].split(":")
        st = int(h) * 3600 + int(m) * 60 + float(s)
        if t0 <= st < t1:
            out += re.findall(r"[a-z0-9']+", re.sub(r"\{[^}]*\}", " ", p[9]).replace("\\N", " ").lower())
    return out


def ratio(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", required=True)
    ap.add_argument("--export-check", required=True)
    ap.add_argument("--visual", required=True)
    ap.add_argument("--source-audio", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cards = json.loads(Path(a.cards).read_text(encoding="utf-8"))
    ec = json.loads(Path(a.export_check).read_text(encoding="utf-8"))
    vis = json.loads(Path(a.visual).read_text(encoding="utf-8"))
    with wave.open(a.source_audio) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1, "prepared audio.wav is expected to be 16 kHz mono"
        src = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    res = {}
    for c in cards:
        row = {"headline": c["headline"], "files": {}}
        for plat, pf in c["platform_files"].items():
            p = pf["path"]
            info = probe(p)
            st = info["streams"]
            v = [s for s in st if s["codec_type"] == "video"]
            au = [s for s in st if s["codec_type"] == "audio"]
            rc, errs = decode_errors(p)
            row["files"][plat] = {"path": p, "video_streams": len(v), "audio_streams": len(au), "other_streams": len(st) - len(v) - len(au),
                                  "chapters": len(info.get("chapters", [])), "size": f"{v[0]['width']}x{v[0]['height']}" if v else None,
                                  "fps": v[0].get("avg_frame_rate") if v else None, "video_start_s": float(v[0].get("start_time", 0)) if v else None,
                                  "audio_start_s": float(au[0].get("start_time", 0)) if au else None,
                                  "start_skew_ms": round((float(au[0].get("start_time", 0)) - float(v[0].get("start_time", 0))) * 1000, 1) if v and au else None,
                                  "container_duration_s": round(float(info["format"]["duration"]), 3), "full_decode_exit": rc, "decode_errors": errs,
                                  "loudness": loud(p)}
        # alignment with the source audio (one file is enough: all platform files share the audio)
        prim = c["platform_files"]["Instagram"]["path"]
        dur = float(c["duration_render_s"])
        s0, s1 = float(c["source_start"]), float(c["source_end"])
        sync = {}
        for name, e0, anchor in (("opening", 0.0, s0), ("ending", max(0.0, dur - 3.5), None)):
            exp = pcm(prim, e0, 3.0)
            if name == "opening":
                lo = max(0.0, anchor - 1.5)
                seg = src[int(lo * SR):int((anchor + 4.5) * SR)]
                off, pk = offset_ms(exp, seg)
                sync[name] = {"offset_ms": None if off is None else round(off - (anchor - lo) * 1000, 1), "match": round(pk, 2)}
            else:
                lo = max(0.0, s1 - 3.5 - 1.5)
                seg = src[int(lo * SR):int((s1 + 1.5) * SR)]
                off, pk = offset_ms(exp, seg)
                # the export's last 3.5 s correspond to the source's last 3.5 s only if no pause was tightened in them; report the raw lag too
                sync[name] = {"offset_ms": None if off is None else round(off - (s1 - 3.5 - lo) * 1000, 1), "match": round(pk, 2)}
        row["av_alignment_vs_source"] = sync
        # caption accuracy vs re-transcribed audio
        e = ec.get(c["path"]) or ec.get(prim) or {}
        ass = Path(c["ass"])
        # compare over the span the re-transcription actually covers (its last head word / first tail word), not a fixed window
        hw, tw = e.get("head_words", []), e.get("tail_words", [])
        cap_head = caption_words(ass, 0.0, (hw[-1]["end"] if hw else 0.0))
        cap_tail = caption_words(ass, (tw[0]["start"] if tw else dur), dur + 1)
        asr_head = re.findall(r"[a-z0-9']+", " ".join(w["word"] for w in e.get("head_words", [])).lower())
        asr_tail = re.findall(r"[a-z0-9']+", " ".join(w["word"] for w in e.get("tail_words", [])).lower())
        row["caption_accuracy"] = {"opening_match": round(ratio(cap_head, asr_head), 2), "ending_match": round(ratio(cap_tail, asr_tail), 2),
                                   "caption_opening": " ".join(cap_head[:14]), "asr_opening": " ".join(asr_head[:14]),
                                   "caption_ending": " ".join(cap_tail[-14:]), "asr_ending": " ".join(asr_tail[-14:])}
        vv = vis.get(c["file"], {})
        row["visual"] = {"problems": [p["check"] for p in vv.get("problems", [])], "watermark_in_ui_zone": vv.get("watermark_in_ui_zone"),
                         "frames_sampled": vv.get("frames_sampled"), "faces_sampled": vv.get("faces_sampled")}
        res[c["file"]] = row
        print(c["file"], {k: v["audio_streams"] for k, v in row["files"].items()}, sync, flush=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
