"""Dialogue alignment of audio-enhanced exports against their dialogue-only control (cross-correlation of the decoded audio).
Run in the Clipsmith venv (numpy):  C:/dev/clipsmith/.venv/Scripts/python.exe scripts/av_sync_check.py runs/v32/audio/audio_results.json"""
import json
import subprocess
import sys

import numpy as np


def pcm(p):
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)


def streams(p):
    o = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,start_time,duration", "-of", "json", str(p)], capture_output=True, text=True).stdout)["streams"]
    return {s["codec_type"]: (s.get("start_time"), s.get("duration")) for s in o}


res = json.load(open(sys.argv[1], encoding="utf-8"))
out = []
for x in res:
    a = pcm(x["control"]["path"])
    row = {"id": x["id"], "control_streams": streams(x["control"]["path"])}
    for k in ("B", "C"):
        b = pcm(x[k]["path"])
        n = min(len(a), len(b))
        c = np.fft.irfft(np.conj(np.fft.rfft(a[:n], 2 * n)) * np.fft.rfft(b[:n], 2 * n))
        win = np.concatenate([c[-800:], c[:800]])
        lag = int(np.argmax(win)) - 800
        row[k] = {"streams": streams(x[k]["path"]), "dialogue_lag_ms": round(lag / 16, 2), "audio_len_diff_s": round((len(b) - len(a)) / 16000, 3)}
    out.append(row)
    print(json.dumps(row))
json.dump(out, open(sys.argv[1].replace("audio_results.json", "av_sync.json"), "w"), indent=1)
