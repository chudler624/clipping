"""Source-video sanity check. OpenCV (used by Clipsmith for face tracking) mis-reads some WebM files: it reports
fps 1000 and seeks to the wrong time, so face tracking silently samples the wrong moments or none. Such sources are
re-encoded once to constant-frame-rate H.264 MP4 before processing."""
from __future__ import annotations

MAX_PLAUSIBLE_FPS = 120.0
MAX_SEEK_ERROR_S = 1.0


def needs_normalization(info: dict) -> bool:
    """``info`` = {fps, seek_target_s, seek_landed_s} measured with OpenCV in Clipsmith's own environment."""
    landed = info.get("seek_landed_s")
    if landed is None or abs(landed - info["seek_target_s"]) > MAX_SEEK_ERROR_S:
        return True
    return not (0 < info["fps"] <= MAX_PLAUSIBLE_FPS)


def normalize_command(src: str, dst: str) -> list[str]:
    return ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", "fps=30000/1001", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(dst)]
