"""Final-file QA for an exported MP4: what a player sees, not what the pipeline intended.

Why: on 2026-12-12 four clips decoded as 36-52 s but declared 28-61 min in the MP4 movie header, because the source's
chapter track was copied in. ffprobe's ``format=duration`` ignores chapter tracks, so a check built on it passed. This
module reads the movie header and every track header itself (``mp4_durations``), lists every stream and chapter, and
decodes through EOF.

Tolerances (documented, used by ``check``):
- ``TOL_PLAN`` 0.10 s: video end and audio end vs the edit plan's cut length (3 frames at 30 fps; AAC packets are 21 ms).
- ``TOL_AV`` 0.10 s: audio end vs video end.
- ``TOL_CONTAINER`` 0.10 s: movie header and every track header vs the real media end (AAC priming adds ~40 ms).
Stdlib + ffmpeg/ffprobe only.
"""
from __future__ import annotations

import json
import struct
import subprocess
from pathlib import Path

TOL_PLAN = 0.10
TOL_AV = 0.10
TOL_CONTAINER = 0.10

# Output options every export must carry: no chapters, no inherited metadata, no data or subtitle tracks.
CLEAN_OUTPUT_ARGS = ["-map_chapters", "-1", "-map_metadata", "-1", "-dn", "-sn"]

_CONTAINERS = {"moov", "trak", "mdia", "minf", "stbl", "edts", "udta"}


# ------------------------------------------------------------------ MP4 boxes
def _boxes(f, start: int, end: int):
    f.seek(start)
    while f.tell() + 8 <= end:
        pos = f.tell()
        size, typ = struct.unpack(">I4s", f.read(8))
        head = 8
        if size == 1:
            size, head = struct.unpack(">Q", f.read(8))[0], 16
        elif size == 0:
            size = end - pos
        if size < head:
            raise ValueError(f"corrupt box at {pos}")
        yield typ.decode("latin1"), pos + head, pos + size
        f.seek(pos + size)


def _full_box_times(b: bytes, kind: str) -> tuple[int, int]:
    """(timescale_or_track_id, duration) from mvhd/mdhd/tkhd, version 0 or 1."""
    v = b[0]
    if kind == "tkhd":
        return (struct.unpack(">I", b[12:16])[0], struct.unpack(">I", b[20:24])[0]) if v == 0 else \
               (struct.unpack(">I", b[20:24])[0], struct.unpack(">Q", b[28:36])[0])
    return (struct.unpack(">I", b[12:16])[0], struct.unpack(">I", b[16:20])[0]) if v == 0 else \
           (struct.unpack(">I", b[20:24])[0], struct.unpack(">Q", b[24:32])[0])


def mp4_durations(path: Path) -> dict:
    """{'movie_s': float, 'tracks': [{'id', 'handler', 'tkhd_s', 'mdhd_s'}]} read from the file's own headers."""
    path = Path(path)
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        moov = next(((s, e) for t, s, e in _boxes(f, 0, size) if t == "moov"), None)
        if moov is None:
            raise ValueError("no moov box")
        movie_scale = movie_dur = None
        tracks = []
        for t, s, e in list(_boxes(f, *moov)):
            if t == "mvhd":
                f.seek(s)
                movie_scale, movie_dur = _full_box_times(f.read(min(e - s, 40)), "mvhd")
            elif t == "trak":
                tracks.append(_trak(f, s, e))
    if not movie_scale:
        raise ValueError("no mvhd")
    for tr in tracks:
        tr["tkhd_s"] = round(tr.pop("tkhd_dur") / movie_scale, 4)
    return {"movie_s": round(movie_dur / movie_scale, 4), "tracks": tracks}


def _trak(f, start: int, end: int) -> dict:
    out = {"id": None, "handler": "", "tkhd_dur": 0, "mdhd_s": None}

    def walk(s, e):
        for t, bs, be in list(_boxes(f, s, e)):
            if t in _CONTAINERS:
                walk(bs, be)
            elif t in ("tkhd", "mdhd", "hdlr"):
                f.seek(bs)
                b = f.read(min(be - bs, 40))
                if t == "tkhd":
                    out["id"], out["tkhd_dur"] = _full_box_times(b, "tkhd")
                elif t == "mdhd":
                    scale, dur = _full_box_times(b, "mdhd")
                    out["mdhd_s"] = round(dur / scale, 4) if scale else None
                elif not out["handler"]:
                    out["handler"] = b[8:12].decode("latin1")
    walk(start, end)
    return out


# ------------------------------------------------------------------ ffprobe / decode
def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def probe_all(path: Path) -> dict:
    r = _run(["ffprobe", "-v", "error", "-show_streams", "-show_chapters", "-show_format", "-of", "json", str(path)])
    if r.returncode != 0:
        raise ValueError(r.stderr.strip()[-300:] or "ffprobe failed")
    return json.loads(r.stdout)


def stream_end(path: Path, selector: str) -> float | None:
    """End time of the last packet (pts + duration) of one stream, from the packets actually in the file."""
    r = _run(["ffprobe", "-v", "error", "-select_streams", selector, "-show_entries", "packet=pts_time,duration_time",
              "-of", "csv=p=0", str(path)])
    end = None
    for line in r.stdout.splitlines():
        parts = line.strip().split(",")
        try:
            t = float(parts[0]) + (float(parts[1]) if len(parts) > 1 and parts[1] not in ("", "N/A") else 0.0)
        except ValueError:
            continue
        end = t if end is None else max(end, t)
    return end


def pts_irregularities(pts: list[int], frame: int = 1024, tol: int = 8) -> dict:
    """AAC packets are stamped one frame (1024 samples) apart. Deltas that differ are timestamp jitter or jumps (found in
    engine-v2 exports: loudnorm's irregular output stamps written straight into the MP4 sample table, harmless to a
    player that plays packets in order but a hazard for any tool that resyncs audio to timestamps)."""
    deltas = [b - a for a, b in zip(pts, pts[1:])]
    bad = [(i + 1, d) for i, d in enumerate(deltas) if abs(d - frame) > tol]
    return {"packets": len(pts), "irregular": len(bad), "largest_jump": max((d for _, d in bad), default=0),
            "first_at_packet": bad[0][0] if bad else None}


def audio_pts(path: Path) -> list[int]:
    r = _run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "packet=pts", "-of", "csv=p=0", str(path)])
    out = []
    for line in r.stdout.splitlines():
        try:
            out.append(int(line.strip().split(",")[0]))
        except ValueError:
            continue
    return out


def decode_eof(path: Path) -> dict:
    """Decode every frame of the first video and audio stream to the end; count video frames; collect errors."""
    r = _run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:v:0", "-map", "0:a:0?", "-f", "null", "-"])
    c = _run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
              "stream=nb_read_frames", "-of", "csv=p=0", str(path)])
    try:
        frames = int(c.stdout.strip().split(",")[0])
    except ValueError:
        frames = None
    errors = [ln for ln in r.stderr.splitlines() if ln.strip()]
    return {"returncode": r.returncode, "errors": errors[:10], "video_frames": frames}


# ------------------------------------------------------------------ the gate
def export_spec(campaign: dict) -> dict:
    """What the exporter must produce for this campaign (size, fps, duration window)."""
    ex = campaign.get("export", {})
    return {"width": ex.get("width", 1080), "height": ex.get("height", 1920), "fps": ex.get("fps", 30),
            "duration_s": campaign.get("duration_s", [0, 1e9])}


def _p(check: str, problem: str) -> dict:
    return {"check": check, "problem": problem}


def check(path: Path, expected_s: float, spec: dict) -> dict:
    """Gate one exported file. ``expected_s`` is the edit plan's cut length; ``spec`` has width, height, fps and
    duration_s. Returns {'ok', 'problems', 'measured'}."""
    path = Path(path)
    probs: list[dict] = []
    try:
        info = probe_all(path)
        boxes = mp4_durations(path)
    except (ValueError, OSError, struct.error) as e:
        return {"ok": False, "problems": [_p("unreadable", str(e)[:300])], "measured": {}}
    streams = info.get("streams", [])
    video = [s for s in streams if s.get("codec_type") == "video"]
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    other = [s for s in streams if s.get("codec_type") not in ("video", "audio")]
    if len(video) != 1 or len(audio) != 1 or other:
        kinds = ", ".join(f"{s.get('codec_type')}:{s.get('codec_name')}" for s in streams)
        probs.append(_p("stream_inventory", f"expected exactly 1 video + 1 audio stream, found [{kinds}]"))
    if video:
        v = video[0]
        if v.get("codec_name") != "h264":
            probs.append(_p("video_format", f"video codec {v.get('codec_name')}, expected h264"))
        if (v.get("width"), v.get("height")) != (spec["width"], spec["height"]):
            probs.append(_p("video_format", f"{v.get('width')}x{v.get('height')}, expected {spec['width']}x{spec['height']}"))
        num, _, den = str(v.get("avg_frame_rate", "0/1")).partition("/")
        fps = float(num) / float(den or 1) if float(den or 1) else 0.0
        if abs(fps - spec["fps"]) > 0.01:
            probs.append(_p("video_format", f"{fps:.3f} fps, expected {spec['fps']}"))
    if audio and audio[0].get("codec_name") != "aac":
        probs.append(_p("audio_format", f"audio codec {audio[0].get('codec_name')}, expected aac"))
    chapters = info.get("chapters", [])
    if chapters:
        probs.append(_p("chapters", f"{len(chapters)} chapter(s) present (e.g. '{chapters[0].get('tags', {}).get('title', '')}')"))

    v_end = stream_end(path, "v:0") if video else None
    a_end = stream_end(path, "a:0") if audio else None
    media_end = max(x for x in (v_end, a_end, 0.0) if x is not None)
    declared = {"movie": boxes["movie_s"], "format": float(info.get("format", {}).get("duration") or 0)}
    for tr in boxes["tracks"]:
        declared[f"track{tr['id']}_{tr['handler']}_tkhd"] = tr["tkhd_s"]
        if tr["mdhd_s"] is not None:
            declared[f"track{tr['id']}_{tr['handler']}_mdhd"] = tr["mdhd_s"]
    off = {k: x for k, x in declared.items() if abs(x - media_end) > TOL_CONTAINER}
    if off:
        probs.append(_p("container_duration", "declared durations differ from the media end "
                        f"{media_end:.2f} s: " + ", ".join(f"{k}={x:.2f}" for k, x in off.items())))
    for name, end in (("video", v_end), ("audio", a_end)):
        if end is not None and abs(end - expected_s) > TOL_PLAN:
            probs.append(_p("plan_length", f"{name} ends at {end:.3f} s, edit plan says {expected_s:.3f} s "
                            f"(tolerance {TOL_PLAN} s)"))
    if v_end is not None and a_end is not None and abs(a_end - v_end) > TOL_AV:
        probs.append(_p("av_end", f"audio ends {a_end - v_end:+.3f} s from video (tolerance {TOL_AV} s)"))
    lo, hi = spec["duration_s"]
    every = {**declared, "video_end": v_end or 0.0, "audio_end": a_end or 0.0}
    outside = {k: x for k, x in every.items() if not (lo <= x <= hi)}
    if outside:
        probs.append(_p("campaign_duration", f"outside the campaign's {lo}-{hi} s: "
                        + ", ".join(f"{k}={x:.2f}" for k, x in outside.items())))

    dec = decode_eof(path)
    if dec["returncode"] != 0 or dec["errors"]:
        probs.append(_p("decode", "decode through EOF reported: " + " | ".join(dec["errors"][:3] or ["non-zero exit"])))
    if v_end is not None and dec["video_frames"] is not None and abs(dec["video_frames"] - round(v_end * spec["fps"])) > 1:
        probs.append(_p("decode", f"decoded {dec['video_frames']} frames, expected {round(v_end * spec['fps'])}"))

    measured = {"streams": [f"{s.get('codec_type')}:{s.get('codec_name')}" for s in streams], "chapters": len(chapters),
                "video_end_s": v_end, "audio_end_s": a_end, "declared_s": declared,
                "video_frames": dec["video_frames"], "expected_s": expected_s}
    jit = pts_irregularities(audio_pts(path)) if audio else None
    measured["audio_pts"] = jit
    warnings = []
    if jit and jit["irregular"]:
        warnings.append(_p("audio_pts", f"{jit['irregular']} audio packet timestamps are irregular (largest jump "
                           f"{jit['largest_jump']} samples, first at packet {jit['first_at_packet']}); audio decodes cleanly "
                           "but a tool that resyncs to timestamps could drop audio"))
    return {"ok": not probs, "problems": probs, "warnings": warnings, "measured": measured}
