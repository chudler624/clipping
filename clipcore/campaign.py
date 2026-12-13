"""Thin campaign-production layer on top of finished Clipsmith renders (no Clipsmith patch).

Watermark overlay with FFmpeg, deterministic checks (duration, watermark present in every sampled frame, not in a
corner, required tags, disclosure) and publication metadata. Production renders only: the uniform benchmark render
never goes through here. Standard library only; ffmpeg/ffprobe must be on PATH.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

CORNER_W, CORNER_H = 0.20, 0.12          # a box touching these corner regions counts as "in a corner"
PROBE_W = 160                             # width the watermark region is scaled to for presence detection


def load_spec(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ------------------------------------------------------------------ geometry
def watermark_path(spec: dict, platform: str, root: Path) -> Path:
    wm = spec["watermark"]
    return Path(root) / wm.get("by_platform", {}).get(platform, wm["default"])


def watermark_box(spec: dict, wm_w: int, wm_h: int, out_w: int, out_h: int) -> tuple[int, int, int, int]:
    """(x, y, w, h) in output pixels: wide, horizontally centred (so never in a corner), below the speaker's face and
    the captions, above the platform's bottom UI band."""
    w = round(spec["watermark"]["width_frac"] * out_w) // 2 * 2
    h = round(w * wm_h / wm_w) // 2 * 2
    x = (out_w - w) // 2
    y = round(spec["watermark"]["y_center_frac"] * out_h - h / 2)
    return x, y, w, h


def overlap(a: tuple, b: tuple) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def in_corner(x: int, y: int, w: int, h: int, out_w: int, out_h: int) -> bool:
    cw, ch = CORNER_W * out_w, CORNER_H * out_h
    corners = [(0, 0, cw, ch), (out_w - cw, 0, cw, ch), (0, out_h - ch, cw, ch), (out_w - cw, out_h - ch, cw, ch)]
    return any(overlap((x, y, w, h), c) for c in corners)


# ------------------------------------------------------------------ probing
def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    return {"w": v["width"], "h": v["height"], "duration": float(j["format"].get("duration") or 0),
            "has_audio": any(s["codec_type"] == "audio" for s in j["streams"])}


# ------------------------------------------------------------------ overlay
def apply_watermark(src: Path, dst: Path, wm_png: Path, spec: dict, crf: int = 16,
                    fades: tuple[float, float] = (0.03, 0.05)) -> tuple[int, int, int, int]:
    """Overlay the watermark for the whole clip (the still is repeated to the end of the video). One extra encode.

    Exports exactly one video and one audio stream (explicit maps + ``deliverable.CLEAN_OUTPUT_ARGS``: no chapters,
    data tracks or inherited metadata) and puts short fades on the first/last audio samples so the cut edges don't
    click (``fades`` = (in, out) seconds; (0, 0) keeps the audio untouched apart from the re-encode)."""
    from clipcore.deliverable import CLEAN_OUTPUT_ARGS, stream_end
    v, wm = probe(src), probe(wm_png)
    x, y, w, h = watermark_box(spec, wm["w"], wm["h"], v["w"], v["h"])
    fg = f"[1:v]scale={w}:{h}:flags=lanczos,format=rgba[wm];[0:v][wm]overlay={x}:{y}:eof_action=repeat:format=auto,format=yuv420p[v]"
    amap = []
    if v["has_audio"]:
        a_end = stream_end(src, "a:0") or v["duration"]
        fin, fout = fades
        chain = []
        if fin > 0:
            chain.append(f"afade=t=in:st=0:d={fin}")
        if fout > 0:
            chain.append(f"afade=t=out:st={max(0.0, a_end - fout):.3f}:d={fout}")
        fg += f";[0:a:0]{','.join(chain) or 'anull'}[a]"
        amap = ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-i", str(wm_png), "-filter_complex", fg, "-map", "[v]",
           *amap, "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), *CLEAN_OUTPUT_ARGS,
           "-movflags", "+faststart", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"watermark overlay failed: {r.stderr[-400:]}")
    return x, y, w, h


def _raw(cmd: list[str]) -> bytes:
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-300:].decode(errors='replace')}")
    return r.stdout


def _is_lime(r: int, g: int, b: int) -> bool:
    return r > 140 and g > 190 and b < 140


def watermark_presence(video: Path, wm_png: Path, box: tuple, step_s: float = 0.5) -> dict:
    """Is the watermark's lime banner visible in the box at every sampled time (including the first and last frame)?
    Compares the frame with where the banner's lime pixels are in the watermark file; a caption, hook or graphic over
    the banner lowers the match. Deterministic; says nothing about legibility of anything else."""
    x, y, w, h = box
    ph = max(2, round(PROBE_W * h / w))
    wm = _raw(["ffmpeg", "-v", "error", "-i", str(wm_png), "-vf", f"scale={PROBE_W}:{ph}:flags=area,format=rgba",
               "-frames:v", "1", "-f", "rawvideo", "-"])
    mask = [i for i in range(PROBE_W * ph) if wm[i * 4 + 3] > 200 and _is_lime(wm[i * 4], wm[i * 4 + 1], wm[i * 4 + 2])]
    if not mask:
        raise RuntimeError("watermark file has no lime banner pixels to look for")
    crop = f"crop={w}:{h}:{x}:{y},scale={PROBE_W}:{ph}:flags=area,format=rgb24"
    dur = probe(video)["duration"]
    frames_raw = _raw(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps=1/{step_s},{crop}", "-f", "rawvideo", "-"])
    last_raw = _raw(["ffmpeg", "-v", "error", "-sseof", "-0.15", "-i", str(video), "-vf", crop, "-update", "1",
                     "-frames:v", "1", "-f", "rawvideo", "-"])
    size = PROBE_W * ph * 3
    frames = [(round(i * step_s, 2), frames_raw[i * size:(i + 1) * size]) for i in range(len(frames_raw) // size)]
    if len(last_raw) >= size:
        frames.append((round(dur, 2), last_raw[-size:]))
    need = float(0.8)
    ratios, missing = [], []
    for t, f in frames:
        hit = sum(1 for i in mask if _is_lime(f[i * 3], f[i * 3 + 1], f[i * 3 + 2]))
        ratio = hit / len(mask)
        ratios.append(ratio)
        if ratio < need:
            missing.append(t)
    return {"frames": len(frames), "present_frames": len(frames) - len(missing), "missing_at_s": missing,
            "min_ratio": round(min(ratios), 3) if ratios else None, "box": list(box)}


# ------------------------------------------------------------------ rules and metadata
def check_duration(spec: dict, seconds: float) -> list[str]:
    lo, hi = spec["duration_s"]
    return [] if lo <= seconds <= hi else [f"duration {seconds:.1f}s outside the campaign's {lo}-{hi}s"]


def build_caption(spec: dict, platform: str, text: str) -> str:
    tags = " ".join(spec["tags"][platform])
    return f"{spec['disclosure']['caption_prefix']} · {text.strip()}\n\n{tags}"


def check_caption(spec: dict, platform: str, caption: str) -> list[str]:
    probs = []
    if not caption.lstrip().startswith(spec["disclosure"]["caption_prefix"]):
        probs.append(f"caption does not start with {spec['disclosure']['caption_prefix']}")
    for tag in spec["tags"][platform]:
        if tag.lower() not in caption.lower():
            probs.append(f"missing required tag {tag}")
    return probs


def build_youtube(spec: dict, title: str, text: str) -> tuple[str, str]:
    title = title.strip()
    if len(title) > 100:
        title = title[:97].rstrip() + "..."
    tags = " ".join(spec["tags"]["youtube"])
    desc = (f"{spec['disclosure']['caption_prefix']} · paid promotion\n\n{text.strip()}\n\n{tags}\n\n"
            f"Full episode (reference): {spec['reference_links']['episode_page']}")
    return title, desc
