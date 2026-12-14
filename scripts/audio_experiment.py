"""Controlled audio comparison: for each story, A = the existing dialogue-only clip (copied, unchanged), B = music, C = the same music
plus restrained effects. Only the audio stream differs; the video stream is copied bit-for-bit.

    python scripts/audio_experiment.py make-sfx            # regenerate the three synthesised effects
    python scripts/audio_experiment.py run --out runs/v32/audio
Every output is labelled EXPERIMENTAL (campaign permission for music is unknown) and measured technically; nothing is listened to here.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from clipcore import audio_mix as A  # noqa: E402

PRESETS = json.loads((ROOT / "config/audio/presets.json").read_text(encoding="utf-8"))
LABEL = PRESETS["common"]["label"]
HEADLINE_S = 3.5
SFX_DIR = ROOT / "assets/audio/sfx"
SFX_CMDS = {
    "headline_in": ["-f", "lavfi", "-i", "anoisesrc=color=pink:d=0.55:a=0.7:r=48000", "-af",
                    "highpass=f=400,lowpass=f=5500,afade=t=in:st=0:d=0.22,afade=t=out:st=0.22:d=0.33,aformat=channel_layouts=stereo"],
    "figure_hit": ["-f", "lavfi", "-i", "aevalsrc='(sin(2*PI*52*t)*exp(-7*t)*0.85+sin(2*PI*104*t)*exp(-11*t)*0.25)*min(1,t*400)':d=0.9:s=48000",
                   "-af", "lowpass=f=400,aformat=channel_layouts=stereo"],
    "payoff_soft": ["-f", "lavfi", "-i", "aevalsrc='(sin(2*PI*440*t)+0.5*sin(2*PI*659.25*t))*pow(sin(PI*t/1.3),2)*0.35':d=1.3:s=48000",
                    "-af", "lowpass=f=2500,aformat=channel_layouts=stereo"],
}
STORIES = [
    {"id": "burned", "title": "Burned $10M of $16M seed (original V3 cut)", "preset": "cinematic_tension",
     "control": "runs/v3/fresh/final/01_burned-10m-of-16m-seed.mp4", "cards": "runs/v3/fresh/cards.json", "card_file": "01_burned-10m-of-16m-seed.mp4"},
    {"id": "exit_money", "title": "How I spent a million on family homes (23.3 s recut, not a Higgsfield candidate)", "preset": "emotional_storytelling",
     "control": "runs/v31/render/r2/final/01_how-i-spent-a-million-on-family-homes.mp4", "cards": "runs/v31/render/cards.json",
     "card_file": "01_how-i-spent-a-million-on-family-homes.mp4"},
    {"id": "model_spend", "title": "4M+ monthly model spend (owner-approved Clip 06)", "preset": "business_documentary",
     "control": "runs/bench-creative-v1/REVIEW/clips/clip_06.mp4", "srt": "runs/bench-creative-v1/armA/ep/clips/05_4m-monthly-model-spend.srt"},
]


def make_sfx() -> None:
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    for name, args in SFX_CMDS.items():
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(SFX_DIR / f"{name}.wav")], check=True)
        print(name, A.sha256(SFX_DIR / f"{name}.wav")[:12])


def srt_cues(path: Path) -> list[dict]:
    cues = []
    for blk in re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()):
        lines = blk.strip().splitlines()
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+) -->", lines[1]) if len(lines) >= 3 else None
        if m:
            h, mi, s, ms = map(int, m.groups())
            cues.append({"start": h * 3600 + mi * 60 + s + ms / 1000, "text": " ".join(lines[2:])})
    return cues


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,sample_rate,channels,duration:format=duration:chapters",
                        "-show_chapters", "-of", "json", str(path)], capture_output=True, text=True)
    j = json.loads(r.stdout)
    dec = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"], capture_output=True, text=True)
    return {"streams": [{k: s.get(k) for k in ("codec_type", "codec_name", "width", "height", "sample_rate", "channels")} for s in j["streams"]],
            "duration_s": round(float(j["format"]["duration"]), 3), "chapters": len(j.get("chapters", [])), "decode_clean": not dec.stderr.strip()}


def run(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    rights_sfx = json.loads((ROOT / "config/audio/rights/generated_sfx_v1.json").read_text(encoding="utf-8"))
    for n, f in rights_sfx["files"].items():
        assert A.sha256(ROOT / f["file"]) == f["sha256"], f"effect {n} does not match its record; run make-sfx"
    results = []
    for st in STORIES:
        t0 = time.perf_counter()
        preset = PRESETS["presets"][st["preset"]]
        rights = json.loads((ROOT / f"config/audio/rights/{preset['asset']}.json").read_text(encoding="utf-8"))
        music = ROOT / rights["file"]
        control = ROOT / st["control"]
        d = out / st["id"]
        d.mkdir(parents=True, exist_ok=True)
        a_path = d / "A_clean.mp4"
        shutil.copyfile(control, a_path)
        ctrl = probe(a_path)
        dur = ctrl["duration_s"]
        cues = srt_cues(ROOT / (st.get("srt") or json.loads((ROOT / st["cards"]).read_text(encoding="utf-8"))[0 if "card_file" not in st else
                        next(i for i, c in enumerate(json.loads((ROOT / st["cards"]).read_text(encoding="utf-8"))) if c["file"] == st["card_file"])]["srt"]))
        lc = A.loudness(a_path)
        events = A.pick_sfx_events(preset, HEADLINE_S, cues, None, dur)
        sfx = [{**e, "path": ROOT / rights_sfx["files"][e["kind"]]["file"], "db": preset["effects"]["gain_db"][e["kind"]]} for e in events]
        b_path, c_path = d / "EXPERIMENTAL_B_music.mp4", d / "EXPERIMENTAL_C_music_sfx.mp4"
        rb = A.mix(a_path, music, b_path, preset, preset["music_start_s"], [], rights, dur, target_lufs=lc["I"])
        rc = A.mix(a_path, music, c_path, preset, preset["music_start_s"], sfx, rights, dur, target_lufs=lc["I"])
        mg = A.music_gain(preset, rights, lc["I"])
        stem = A.music_stem_lufs(a_path, music, preset, preset["music_start_s"], dur, mg)
        vm = A.video_md5(a_path)
        rec = {"id": st["id"], "title": st["title"], "preset": st["preset"], "asset": preset["asset"], "music_start_s": preset["music_start_s"],
               "effects": [{"t": e["t"], "kind": e["kind"], "why": e["why"], "gain_db": e["db"]} for e in sfx], "label": LABEL,
               "music_stem_lufs_ducked": stem, "control": {"path": str(a_path), "source": st["control"], **ctrl, "loudness": lc, "audio_packets": A.audio_packet_check(a_path)},
               "B": {"path": str(b_path), **probe(b_path), **rb, "video_md5_equals_control": A.video_md5(b_path) == vm, "audio_packets": A.audio_packet_check(b_path)},
               "C": {"path": str(c_path), **probe(c_path), **rc, "video_md5_equals_control": A.video_md5(c_path) == vm, "audio_packets": A.audio_packet_check(c_path)},
               "seconds": round(time.perf_counter() - t0, 1)}
        results.append(rec)
        print(f"{st['id']}: control {lc['I']} LUFS; B {rb['loudness']}; C {rc['loudness']}; effects {[ (e['t'], e['kind']) for e in sfx]}; "
              f"video identical B/C: {rec['B']['video_md5_equals_control']}/{rec['C']['video_md5_equals_control']}", flush=True)
    (out / "audio_results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("make-sfx")
    r = sub.add_parser("run"); r.add_argument("--out", required=True)
    a = ap.parse_args()
    make_sfx() if a.cmd == "make-sfx" else run(Path(a.out))


if __name__ == "__main__":
    main()
