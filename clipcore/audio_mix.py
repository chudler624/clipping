"""Audio production for finished clips: background music with dialogue-aware ducking and sparing sound effects.

The video stream is copied untouched (``-c:v copy``); only the audio stream is replaced. The dialogue-only export is the control:
the mix is loudness-matched to it (within 0.5 LU) so the music version is never simply "louder", peaks are limited, and the audio
timestamps are rebuilt sample-exact (``asetpts=N/SR/TB``, the V3 timestamp fix). Music is only mixed with a per-file rights
record (see ``check_rights``); campaign permission is reported separately and never assumed.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

LIMIT = 0.84            # alimiter ceiling, about -1.5 dBFS
LUFS_TOL = 0.5


class RightsBlocked(Exception):
    pass


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_rights(music: Path, rec: dict | None) -> list[str]:
    """Problems that stop a local experiment. (Campaign permission is a separate, explicit label, not checked here.)"""
    r = rec or {}
    probs = []
    for k in ("license", "source_url", "creator", "acquired", "sha256"):
        if not str(r.get(k, "")).strip():
            probs.append(f"rights record has no {k}")
    if r.get("commercial_use") is not True:
        probs.append("commercial use not confirmed")
    if r.get("synchronization_allowed") is not True:
        probs.append("synchronization / editing into video not confirmed")
    if r.get("attribution_required") is not False:
        probs.append("attribution required or unknown")
    if r.get("has_lyrics") is not False:
        probs.append("track may have lyrics")
    if Path(music).exists() and r.get("sha256") and r["sha256"] != sha256(music):
        probs.append("rights record does not match this exact file (sha256)")
    return probs


def pick_sfx_events(preset: dict, headline_s: float, cues: list[dict], payoff_s: float | None, duration: float) -> list[dict]:
    """Sparing effects: the headline entrance, the first stated figure after the headline, the payoff, never more than the preset's
    max_count, never within 2 s of each other, never in the last 1.5 s. cues: [{'start', 'text'}] in clip time."""
    eff = preset.get("effects") or {}
    allowed, cap = set(eff.get("allowed", [])), int(eff.get("max_count", 0))
    ev = []
    if "headline_in" in allowed:
        ev.append({"t": 0.12, "kind": "headline_in", "why": "headline entrance"})
    if "figure_hit" in allowed:
        fig = next((c for c in cues if c["start"] >= max(headline_s, 1.0)
                    and re.search(r"\$\s?\d|\b\d[\d,.]*\s?(%|percent|million|billion|thousand|k\b|x\b)|\b(million|billion)\b", c["text"], re.I)), None)
        if fig:
            ev.append({"t": round(fig["start"], 2), "kind": "figure_hit", "why": f"first stated figure: {fig['text'][:40]!r}"})
    if "payoff_soft" in allowed and payoff_s:
        ev.append({"t": round(float(payoff_s), 2), "kind": "payoff_soft", "why": "payoff"})
    ev.sort(key=lambda e: e["t"])
    out = []
    for e in ev:
        if e["t"] > duration - 1.5 or (out and e["t"] - out[-1]["t"] < 2.0):
            continue
        out.append(e)
    return out[:cap]


def build_graph(duration: float, preset: dict, music_start: float, sfx: list[dict], gain_trim_db: float = 0.0, stem_only: bool = False,
                music_gain_db: float | None = None) -> str:
    """Filter graph: input 0 = dialogue video, input 1 = music (looped), inputs 2.. = one per effect (in ``sfx`` order).
    music_gain_db: gain applied to the track (default: the preset's level, i.e. the track is assumed to sit at the dialogue level)."""
    m, dk = preset["music"], preset["ducking"]
    fo = max(0.0, duration - m["fade_out_s"])
    fmt = "aformat=sample_rates=48000:channel_layouts=stereo"
    g = [f"[0:a]{fmt},asplit=2[d][key]",
         f"[1:a]{fmt},atrim=start={music_start:.3f}:duration={duration:.3f},asetpts=PTS-STARTPTS,volume={m['level_db_under_dialogue'] if music_gain_db is None else round(music_gain_db, 2)}dB,"
         f"afade=t=in:st=0:d={m['fade_in_s']},afade=t=out:st={fo:.3f}:d={m['fade_out_s']}[m]",
         f"[m][key]sidechaincompress=threshold={dk['threshold']}:ratio={dk['ratio']}:attack={dk['attack_ms']}:release={dk['release_ms']}:makeup=1[md]"]
    labels = ["[d]", "[md]"]
    for i, e in enumerate(sfx):
        ms = int(round(e["t"] * 1000))
        g.append(f"[{i + 2}:a]{fmt},volume={e['db']}dB,adelay={ms}|{ms},atrim=duration={duration:.3f}[s{i}]")
        labels.append(f"[s{i}]")
    if stem_only:
        g.append("[d]anullsink")
        g.append("[md]ebur128[a]")
        return ";".join(g)
    g.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0:dropout_transition=0,volume={gain_trim_db:.3f}dB,"
             f"alimiter=limit={LIMIT}:level=disabled,aresample=48000,asetpts=N/SR/TB[a]")
    return ";".join(g)


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def loudness(path: Path) -> dict:
    r = _run(["ffmpeg", "-nostats", "-v", "info", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"])
    t = r.stderr
    sm = t[t.rfind("Summary:"):] if "Summary:" in t else t
    g = lambda pat: float(m.group(1)) if (m := re.search(pat, sm)) else None
    return {"I": g(r"I:\s+(-?[\d.]+) LUFS"), "LRA": g(r"LRA:\s+(-?[\d.]+) LU"), "TP": g(r"Peak:\s+(-?[\d.]+) dBFS")}


def _inputs(video: Path, music: Path, sfx: list[dict]) -> list[str]:
    cmd = ["-i", str(video), "-stream_loop", "-1", "-i", str(music)]
    for e in sfx:
        cmd += ["-i", str(e["path"])]
    return cmd


def music_gain(preset: dict, rights: dict, target_lufs: float) -> float:
    """Gain that puts the track ``level_db_under_dialogue`` LU below the dialogue loudness (the track's own loudness is in the rights record)."""
    return target_lufs + preset['music']['level_db_under_dialogue'] - float(rights['integrated_lufs'])


def mix(video: Path, music: Path, out: Path, preset: dict, music_start: float, sfx: list[dict], rights: dict | None, duration: float,
        target_lufs: float | None = None) -> dict:
    """Write ``out`` = video stream copied + new audio. Loudness is matched to ``target_lufs`` (the dialogue-only control) by a measured
    gain trim; returns the measurements."""
    probs = check_rights(music, rights)
    if probs:
        raise RightsBlocked("; ".join(probs))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    mg = music_gain(preset, rights, target_lufs) if target_lufs is not None and rights.get("integrated_lufs") is not None else None

    def render(trim: float) -> None:
        cmd = ["ffmpeg", "-v", "error", "-y", *_inputs(video, music, sfx), "-filter_complex",
               build_graph(duration, preset, music_start, sfx, trim, music_gain_db=mg),
               "-map", "0:v:0", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{duration:.3f}",
               "-map_chapters", "-1", "-map_metadata", "-1", "-dn", "-sn", "-movflags", "+faststart", str(out)]
        r = _run(cmd)
        if r.returncode:
            raise RuntimeError(r.stderr[-600:])
    trim = 0.0
    render(trim)
    m = loudness(out)
    for _ in range(2):
        if target_lufs is None or m["I"] is None or abs(m["I"] - target_lufs) <= LUFS_TOL / 2:
            break
        trim += target_lufs - m["I"]
        render(trim)
        m = loudness(out)
    return {"loudness": m, "gain_trim_db": round(trim, 2)}


def music_stem_lufs(video: Path, music: Path, preset: dict, music_start: float, duration: float, music_gain_db: float | None = None) -> float | None:
    """Integrated loudness of the ducked music stem alone (what the music contributes under the dialogue)."""
    cmd = ["ffmpeg", "-nostats", "-v", "info", *_inputs(video, music, []), "-filter_complex", build_graph(duration, preset, music_start, [], 0.0, True, music_gain_db),
           "-map", "[a]", "-t", f"{duration:.3f}", "-f", "null", "-"]
    t = _run(cmd).stderr
    m = re.search(r"I:\s+(-?[\d.]+) LUFS", t[t.rfind("Summary:"):]) if "Summary:" in t else None
    return float(m.group(1)) if m else None


def video_md5(path: Path) -> str:
    r = _run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "md5", "-"])
    return r.stdout.strip().replace("MD5=", "")


def audio_packet_check(path: Path) -> dict:
    """Audio packet timestamps: monotonic, regular spacing, no jump (the V3 timestamp-discontinuity check)."""
    r = _run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "packet=pts_time,duration_time", "-of", "json", str(path)])
    pk = json.loads(r.stdout)["packets"]
    pts = [float(p["pts_time"]) for p in pk if "pts_time" in p]
    gaps = [b - a for a, b in zip(pts, pts[1:])]
    nominal = sorted(gaps)[len(gaps) // 2] if gaps else 0.0
    bad = [round(g, 4) for g in gaps if abs(g - nominal) > 0.005]
    return {"packets": len(pts), "first_pts": pts[0] if pts else None, "nominal_gap": round(nominal, 4), "irregular_gaps": bad[:5],
            "n_irregular": len(bad), "monotonic": all(g > 0 for g in gaps), "ok": bool(pts) and not bad and all(g > 0 for g in gaps)}
