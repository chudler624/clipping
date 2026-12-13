"""Optional background music, gated by rights and campaign permission, ducked under dialogue.

Nothing is mixed unless (1) the campaign spec says ``music.allowed: true`` (``unknown`` is NOT permission) and (2) a rights
record for the exact music file (matching sha256) states a licence, commercial use, cross-platform use, no lyrics and no
attribution requirement. Otherwise ``MusicBlocked`` is raised and the clip stays dialogue only. The mix keeps one video and
one audio stream, fades the bed in/out, and ducks it with the dialogue as the side-chain key.
"""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from clipcore import deliverable as D


class MusicBlocked(Exception):
    pass


def check_rights(spec: dict, music: Path, rights: dict | None) -> list[str]:
    probs = []
    allowed = (spec.get("music") or {}).get("allowed")
    if allowed is not True:
        probs.append(f"campaign permission for music is {allowed!r}, not confirmed (dialogue only)")
    r = rights or {}
    if not str(r.get("license", "")).strip():
        probs.append("rights record has no licence")
    if r.get("commercial_use") is not True:
        probs.append("commercial use not confirmed")
    if r.get("cross_platform") is not True:
        probs.append("cross-platform (Instagram/YouTube/TikTok) use not confirmed")
    if r.get("has_lyrics") is not False:
        probs.append("track may have lyrics (must be instrumental)")
    if r.get("attribution_required") is not False:
        probs.append("attribution required or unknown")
    if not str(r.get("source", "")).strip():
        probs.append("no source recorded")
    if music.exists() and r.get("sha256") != hashlib.sha256(Path(music).read_bytes()).hexdigest():
        probs.append("rights record does not match this exact file (sha256)")
    return probs


def filter_graph(duration: float, music_db: float, fade_in: float, fade_out: float, duck_ratio: float = 8.0,
                 threshold: float = 0.02) -> str:
    st = max(0.0, duration - fade_out)
    return (f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[d][key];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={music_db}dB,"
            f"afade=t=in:st=0:d={fade_in},afade=t=out:st={st:.3f}:d={fade_out}[m];"
            f"[m][key]sidechaincompress=threshold={threshold}:ratio={duck_ratio}:attack=15:release=450:makeup=1[md];"
            f"[d][md]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")


def mix(video: Path, music: Path, out: Path, spec: dict, rights: dict | None, music_db: float = -22.0,
        fade_in: float = 1.0, fade_out: float = 1.5) -> Path:
    probs = check_rights(spec, Path(music), rights)
    if probs:
        raise MusicBlocked("; ".join(probs))
    dur = D.probe_all(Path(video))["format"]["duration"] if hasattr(D, "probe_all") else 0.0
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-stream_loop", "-1", "-i", str(music), "-filter_complex",
           filter_graph(float(dur), music_db, fade_in, fade_out), "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
           "-b:a", "192k", "-ar", "48000", *D.CLEAN_OUTPUT_ARGS, "-t", f"{float(dur):.3f}", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-600:])
    return Path(out)
