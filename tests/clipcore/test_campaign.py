"""Campaign production layer: watermark overlay, deterministic checks, publication metadata."""
import shutil
import subprocess
from pathlib import Path

import pytest

from clipcore import campaign as C

ROOT = Path(__file__).resolve().parents[2]
SPEC = C.load_spec(ROOT / "config" / "campaigns" / "higgsfield-20vc.json")
WM = ROOT / "campaigns" / "higgsfield-20vc" / "watermarks" / "original" / "20vc-podcast-higgsfield-black.png"
FF = shutil.which("ffmpeg")


# ------------------------------------------------------------------ geometry
def test_watermark_box_is_wide_centred_and_clear_of_corners_and_bottom_ui():
    x, y, w, h = C.watermark_box(SPEC, 1993, 615, 1080, 1920)
    assert w >= 0.55 * 1080                                 # "big"
    assert abs((x + w / 2) - 540) <= 1                      # centred, so never in a corner
    assert x > 0 and x + w < 1080
    assert y > 0.60 * 1920 and y + h < 0.82 * 1920          # below faces/captions, above the bottom UI band
    assert C.in_corner(x, y, w, h, 1080, 1920) is False


def test_in_corner_detects_corner_placement():
    assert C.in_corner(0, 0, 200, 60, 1080, 1920) is True
    assert C.in_corner(880, 1800, 200, 60, 1080, 1920) is True


def test_overlap_helper():
    assert C.overlap((0, 0, 10, 10), (5, 5, 10, 10)) is True
    assert C.overlap((0, 0, 10, 10), (20, 20, 5, 5)) is False


def test_platform_specific_watermark_selection():
    spec = {"watermark": {"default": "d.png", "by_platform": {"tiktok": "t.png"}}}
    assert C.watermark_path(spec, "tiktok", Path("/r")) == Path("/r/t.png")
    assert C.watermark_path(spec, "instagram", Path("/r")) == Path("/r/d.png")


# ------------------------------------------------------------------ duration / metadata
def test_duration_check_uses_campaign_limits():
    assert C.check_duration(SPEC, 45.0) == []
    assert C.check_duration(SPEC, 29.9) and C.check_duration(SPEC, 60.6)


def test_instagram_caption_starts_with_ad_and_has_exact_required_tags():
    cap = C.build_caption(SPEC, "instagram", "Alex explains why the team spent $4M a month on AI.")
    assert cap.startswith("#ad")
    assert "@higgsfield.ai" in cap and "@20vchq" in cap and "@HiggsfieldAI" not in cap
    assert C.check_caption(SPEC, "instagram", cap) == []


def test_youtube_metadata_has_tags_disclosure_and_short_title():
    title, desc = C.build_youtube(SPEC, "He spent $4M a month on AI", "Alex Mashrabov on AI spend.")
    assert len(title) <= 100 and "@HiggsfieldAI" in desc and "@20VC" in desc
    assert desc.startswith("#ad") and "paid promotion" in desc.lower()


def test_caption_check_reports_missing_tag_and_missing_ad():
    probs = C.check_caption(SPEC, "instagram", "Alex on AI spend @higgsfield.ai")
    assert any("@20vchq" in p for p in probs) and any("#ad" in p for p in probs)


# ------------------------------------------------------------------ video (real ffmpeg, synthetic clip)
@pytest.mark.skipif(not FF or not WM.exists(), reason="needs ffmpeg and the downloaded watermark")
def test_overlay_adds_watermark_for_whole_clip_and_detector_sees_it(tmp_path):
    src = tmp_path / "in.mp4"
    subprocess.run([FF, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=4",
                    "-f", "lavfi", "-i", "sine=f=440:d=4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    str(src)], check=True)
    dst = tmp_path / "out.mp4"
    box = C.apply_watermark(src, dst, WM, SPEC)
    res = C.watermark_presence(dst, WM, box, step_s=0.5)
    assert res["frames"] >= 8 and res["present_frames"] == res["frames"]
    clean = C.watermark_presence(src, WM, box, step_s=0.5)
    assert clean["present_frames"] == 0                       # control: no false positives without it


@pytest.mark.skipif(not FF or not WM.exists(), reason="needs ffmpeg and the downloaded watermark")
def test_detector_flags_a_covered_watermark(tmp_path):
    src = tmp_path / "in.mp4"
    subprocess.run([FF, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=4", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", str(src)], check=True)
    wm_out = tmp_path / "wm.mp4"
    box = C.apply_watermark(src, wm_out, WM, SPEC)
    x, y, w, h = box
    covered = tmp_path / "cov.mp4"                           # a caption-like box over the watermark from 1 s to 3 s
    subprocess.run([FF, "-v", "error", "-y", "-i", str(wm_out), "-vf",
                    f"drawbox=x={x}:y={y}:w={w}:h={h}:color=white@1:t=fill:enable='between(t,1,3)'",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(covered)], check=True)
    res = C.watermark_presence(covered, WM, box, step_s=0.5)
    assert 0 < res["present_frames"] < res["frames"] and res["missing_at_s"]
