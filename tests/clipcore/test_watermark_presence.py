"""Generic watermark presence: opaque watermark pixels must reappear in the frame (the Higgsfield check looked for lime pixels only)."""
import subprocess

from clipcore import watermark_presence as WP


def rgba(w, h, fill):
    return bytes(fill) * (w * h)


def test_opaque_mask_ignores_transparent_and_faint_pixels():
    px = bytes([255, 0, 0, 255]) + bytes([0, 255, 0, 100]) + bytes([0, 0, 255, 0]) + bytes([10, 10, 10, 200])
    assert WP.opaque_indices(px, 4) == [0, 3]


def test_semi_transparent_pill_matches_over_any_background_but_not_a_cover():
    wm = bytes([30, 30, 30, 204])                        # dark pill at 80% opacity
    for bg in (0, 128, 255):
        shown = round(0.8 * 30 + 0.2 * bg)
        assert WP.match_ratio(wm, bytes([shown] * 3), [0]) == 1.0
    assert WP.match_ratio(wm, bytes([230, 230, 230]), [0]) == 0.0      # something bright covers it


def test_match_ratio_is_one_when_frame_shows_the_watermark_pixels():
    wm = bytes([255, 255, 255, 255, 0, 0, 0, 255])         # white, black (opaque)
    frame = bytes([250, 252, 255, 5, 3, 0])                # near white, near black
    assert WP.match_ratio(wm, frame, [0, 1]) == 1.0


def test_match_ratio_drops_when_something_covers_the_watermark():
    wm = bytes([255, 255, 255, 255, 0, 0, 0, 255])
    frame = bytes([120, 120, 120, 120, 120, 120])
    assert WP.match_ratio(wm, frame, [0, 1]) == 0.0


def test_presence_on_a_real_video(tmp_path):
    wm = tmp_path / "wm.png"
    vid = tmp_path / "v.mp4"
    out = tmp_path / "o.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x3366cc:s=200x60", "-frames:v", "1", str(wm)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=360x640:d=2:r=30", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(vid)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(vid), "-i", str(wm), "-filter_complex", "[1:v]format=rgba[w];[0:v][w]overlay=80:300:eof_action=repeat,format=yuv420p",
                    "-c:v", "libx264", str(out)], check=True)
    ok = WP.watermark_presence(out, wm, (80, 300, 200, 60))
    assert ok["present_frames"] == ok["frames"] and ok["frames"] >= 3 and ok["ok"]
    missing = WP.watermark_presence(vid, wm, (80, 300, 200, 60))      # video without the watermark
    assert missing["present_frames"] == 0 and not missing["ok"]
