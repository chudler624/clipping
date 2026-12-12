from clipcore import source as SRC


def test_healthy_source_needs_no_normalization():
    assert not SRC.needs_normalization({"fps": 29.97, "seek_target_s": 100.0, "seek_landed_s": 100.0})
    assert not SRC.needs_normalization({"fps": 59.94, "seek_target_s": 100.0, "seek_landed_s": 100.4})


def test_absurd_reported_fps_needs_normalization():
    assert SRC.needs_normalization({"fps": 1000.0, "seek_target_s": 100.0, "seek_landed_s": 100.0})


def test_seek_landing_far_from_target_needs_normalization():
    assert SRC.needs_normalization({"fps": 29.97, "seek_target_s": 100.0, "seek_landed_s": 258.8})


def test_failed_seek_needs_normalization():
    assert SRC.needs_normalization({"fps": 29.97, "seek_target_s": 100.0, "seek_landed_s": None})


def test_normalize_command_is_constant_frame_rate_h264_mp4():
    cmd = SRC.normalize_command("in.webm", "out.mp4")
    s = " ".join(cmd)
    assert cmd[0] == "ffmpeg" and "fps=30000/1001" in s and "libx264" in s and cmd[-1] == "out.mp4"
    assert "-pix_fmt" in cmd and "yuv420p" in s
