"""Final-file QA: inspect the exported MP4 the way players do (movie header, every track, stream inventory, EOF decode)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clipcore import campaign as C
from clipcore import deliverable as D

ROOT = Path(__file__).resolve().parents[2]
FF = shutil.which("ffmpeg")
BASELINE = ROOT / "runs" / "explore-hf" / "REVIEW"
pytestmark = pytest.mark.skipif(FF is None, reason="needs ffmpeg")

SMALL = {"width": 320, "height": 240, "fps": 30, "duration_s": [1, 60]}


def _ff(*args, cwd=None):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, cwd=cwd)


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("deliverable")
    (d / "ch.txt").write_text(";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=4000\ntitle=A\n"
                              "[CHAPTER]\nTIMEBASE=1/1000\nSTART=4000\nEND=20000\ntitle=B\n", encoding="utf-8")
    _ff("-f", "lavfi", "-i", "testsrc=s=320x240:r=30:d=20", "-f", "lavfi", "-i", "sine=d=20", "-i", "ch.txt",
        "-map", "0", "-map", "1", "-map_chapters", "2", "-c:v", "libx264", "-c:a", "aac", "src.mp4", cwd=d)
    # The defect: several input-side cuts joined, no output limit -> chapters run to the source's end.
    join = ["-ss", "2", "-t", "1.5", "-i", "src.mp4", "-ss", "5", "-t", "1.5", "-i", "src.mp4", "-filter_complex",
            "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]"]
    _ff(*join, "bad.mp4", cwd=d)
    _ff(*join, *D.CLEAN_OUTPUT_ARGS, "good.mp4", cwd=d)
    _ff("-f", "lavfi", "-i", "testsrc=s=320x240:r=30:d=3", "-f", "lavfi", "-i", "sine=d=3", "-c:v", "libx264",
        "-c:a", "aac", "avok.mp4", cwd=d)
    _ff("-f", "lavfi", "-i", "testsrc=s=320x240:r=30:d=3", "-f", "lavfi", "-i", "sine=d=3.6", "-c:v", "libx264",
        "-c:a", "aac", "avlong.mp4", cwd=d)
    raw = (d / "good.mp4").read_bytes()
    (d / "truncated.mp4").write_bytes(raw[: len(raw) * 2 // 3])
    return d


# ------------------------------------------------------------------ the reader players use
def test_box_reader_sees_the_long_chapter_track_ffprobe_format_hides(media):
    info = D.mp4_durations(media / "bad.mp4")
    assert info["movie_s"] == pytest.approx(18.0, abs=0.05)
    handlers = {t["handler"]: t for t in info["tracks"]}
    assert handlers["vide"]["tkhd_s"] == pytest.approx(3.0, abs=0.05)
    assert handlers["text"]["tkhd_s"] == pytest.approx(18.0, abs=0.05)


def test_clean_output_args_drop_chapters_and_data_tracks(media):
    info = D.mp4_durations(media / "good.mp4")
    assert info["movie_s"] == pytest.approx(3.0, abs=0.05)
    assert sorted(t["handler"] for t in info["tracks"]) == ["soun", "vide"]


# ------------------------------------------------------------------ the gate
def test_gate_fails_extra_stream_chapters_and_long_container(media):
    r = D.check(media / "bad.mp4", expected_s=3.0, spec=SMALL)
    kinds = {p["check"] for p in r["problems"]}
    assert not r["ok"]
    assert {"stream_inventory", "chapters", "container_duration"} <= kinds


def test_gate_passes_a_clean_file(media):
    r = D.check(media / "good.mp4", expected_s=3.0, spec=SMALL)
    assert r["ok"], r["problems"]
    assert r["measured"]["video_frames"] == 90


def test_gate_compares_ends_with_the_edit_plan(media):
    r = D.check(media / "good.mp4", expected_s=5.0, spec=SMALL)
    assert any(p["check"] == "plan_length" for p in r["problems"])


def test_gate_flags_audio_running_past_video(media):
    assert D.check(media / "avok.mp4", expected_s=3.0, spec=SMALL)["ok"]
    r = D.check(media / "avlong.mp4", expected_s=3.0, spec=SMALL)
    assert any(p["check"] == "av_end" for p in r["problems"])


def test_gate_applies_campaign_limits_to_every_declared_duration(media):
    r = D.check(media / "bad.mp4", expected_s=3.0, spec={**SMALL, "duration_s": [1, 10]})
    assert any(p["check"] == "campaign_duration" for p in r["problems"])


def test_gate_decodes_through_eof(media):
    r = D.check(media / "truncated.mp4", expected_s=3.0, spec=SMALL)
    assert not r["ok"]
    assert any(p["check"] in ("decode", "unreadable") for p in r["problems"])


def test_watermark_export_maps_only_the_intended_streams(media, tmp_path):
    wm = tmp_path / "wm.png"
    _ff("-f", "lavfi", "-i", "color=c=0xC6FF00:s=200x60", "-frames:v", "1", str(wm))
    spec = {"watermark": {"width_frac": 0.5, "y_center_frac": 0.7}}
    C.apply_watermark(media / "bad.mp4", tmp_path / "wm_out.mp4", wm, spec)
    info = D.mp4_durations(tmp_path / "wm_out.mp4")
    assert sorted(t["handler"] for t in info["tracks"]) == ["soun", "vide"]
    assert info["movie_s"] == pytest.approx(3.0, abs=0.1)


# ------------------------------------------------------------------ regression: the rejected baseline files
@pytest.mark.skipif(not (BASELINE / "cards.json").exists(), reason="baseline review folder not present")
def test_gate_rejects_the_baseline_files_for_the_right_reasons():
    cards = json.loads((BASELINE / "cards.json").read_text(encoding="utf-8"))
    cards = cards["clips"] if isinstance(cards, dict) else cards
    spec = {"width": 1080, "height": 1920, "fps": 30, "duration_s": [30, 60]}
    seen = {}
    for card in cards:
        f = BASELINE / Path(card["file"]).name
        r = D.check(f, expected_s=float(card["duration_s"]), spec=spec)
        seen[f.name[:2]] = {p["check"] for p in r["problems"]}
    for n in ("01", "03", "04", "05"):
        assert {"stream_inventory", "chapters", "container_duration", "campaign_duration"} <= seen[n], (n, seen[n])
    assert "stream_inventory" in seen["02"] and "container_duration" not in seen["02"]


def test_pts_irregularities_flags_jitter_and_jumps_but_not_a_regular_stream():
    from clipcore import deliverable as D
    regular = [-1024 + 1024 * i for i in range(100)]
    assert D.pts_irregularities(regular)["irregular"] == 0
    jittery = regular[:4] + [4096, 4097, 4098, 4314] + [4314 + 1024 * i for i in range(1, 20)]
    r = D.pts_irregularities(jittery)
    assert r["irregular"] >= 3 and r["largest_jump"] > 1024 and r["first_at_packet"] is not None
