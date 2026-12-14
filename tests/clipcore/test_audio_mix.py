import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clipcore import audio_mix as A

PRESET = {"music": {"level_db_under_dialogue": -22, "fade_in_s": 1.0, "fade_out_s": 1.5},
          "ducking": {"threshold": 0.02, "ratio": 8, "attack_ms": 15, "release_ms": 450},
          "effects": {"allowed": ["headline_in", "figure_hit", "payoff_soft"], "max_count": 3}}
GOOD = {"license": "CC0 1.0", "source_url": "https://x", "creator": "c", "acquired": "2026-12-13", "commercial_use": True,
        "synchronization_allowed": True, "attribution_required": False, "has_lyrics": False, "sha256": "abc"}


def test_rights_gate_requires_every_field():
    assert A.check_rights(Path("none.mp3"), GOOD) == []
    for k in ("license", "source_url", "creator", "acquired", "sha256"):
        assert any(k in p for p in A.check_rights(Path("none.mp3"), {**GOOD, k: ""}))
    assert A.check_rights(Path("none.mp3"), {**GOOD, "attribution_required": None})
    assert A.check_rights(Path("none.mp3"), {**GOOD, "commercial_use": None})
    assert A.check_rights(Path("none.mp3"), None)


def test_sfx_events_are_sparing_and_spaced():
    cues = [{"start": 5.0, "text": "we burned more than $10 million"}, {"start": 5.9, "text": "and nothing else"}]
    ev = A.pick_sfx_events(PRESET, 3.5, cues, 5.5, 30.0)
    assert [e["kind"] for e in ev] == ["headline_in", "figure_hit"]      # payoff 0.5 s after the figure is dropped
    assert all(b["t"] - a["t"] >= 2.0 for a, b in zip(ev, ev[1:]))
    assert A.pick_sfx_events({**PRESET, "effects": {"allowed": [], "max_count": 0}}, 3.5, cues, 5.5, 30.0) == []
    assert A.pick_sfx_events(PRESET, 3.5, cues, 29.0, 30.0)[-1]["t"] != 29.0   # nothing in the last 1.5 s


def test_graph_keeps_dialogue_unfiltered_and_fades_music():
    g = A.build_graph(30.0, PRESET, 12.0, [{"t": 0.12, "db": -20}], 0.5)
    assert "[0:a]aformat" in g and "sidechaincompress" in g and "afade=t=out:st=28.500" in g
    assert "adelay=120|120" in g and "asetpts=N/SR/TB" in g and "alimiter" in g and "amix=inputs=3" in g
    assert "atrim=start=12.000:duration=30.000" in g


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg required")
def test_mix_copies_video_matches_loudness_and_keeps_timestamps(tmp_path):
    v, mu = tmp_path / "v.mp4", tmp_path / "m.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x284:d=6:r=30", "-f", "lavfi", "-i",
                    "sine=f=300:d=6", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(v)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=4", str(mu)], check=True)
    rec = {**GOOD, "sha256": A.sha256(mu)}
    target = A.loudness(v)["I"]
    res = A.mix(v, mu, tmp_path / "o.mp4", PRESET, 0.0, [], rec, 6.0, target_lufs=target)
    assert A.video_md5(v) == A.video_md5(tmp_path / "o.mp4")
    assert abs(res["loudness"]["I"] - target) <= A.LUFS_TOL
    assert A.audio_packet_check(tmp_path / "o.mp4")["ok"]
    streams = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(tmp_path / "o.mp4")],
                                        capture_output=True, text=True).stdout)["streams"]
    assert sorted(s["codec_type"] for s in streams) == ["audio", "video"]


def test_mix_refuses_without_rights(tmp_path):
    with pytest.raises(A.RightsBlocked):
        A.mix(tmp_path / "v.mp4", tmp_path / "m.wav", tmp_path / "o.mp4", PRESET, 0.0, [], None, 6.0)


def test_music_gain_puts_track_below_dialogue():
    p = {"music": {"level_db_under_dialogue": -22}}
    assert A.music_gain(p, {"integrated_lufs": -10.2}, -14.3) == pytest.approx(-26.1)
    assert A.music_gain(p, {"integrated_lufs": -26.6}, -14.0) == pytest.approx(-9.4)
