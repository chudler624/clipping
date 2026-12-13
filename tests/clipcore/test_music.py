"""Background-music capability: refuses without verified rights AND campaign permission; ducks under dialogue."""
import hashlib
import re
import subprocess

import pytest

from clipcore import music as M

SPEC_UNKNOWN = {"music": {"allowed": "unknown", "policy": "dialogue only"}}
SPEC_ALLOWED = {"music": {"allowed": True}}


def ff(*args):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True, check=True)


@pytest.fixture()
def media(tmp_path):
    dlg = tmp_path / "dlg.mp4"   # 3 s: 3 kHz "speech" for 1.5 s then silence
    ff("-f", "lavfi", "-i", "color=c=black:s=320x568:r=30:d=3", "-f", "lavfi", "-i",
       "aevalsrc='if(lt(t,1.5),0.5*sin(2*PI*3000*t),0)':s=48000:d=3", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(dlg))
    mus = tmp_path / "bed.wav"   # 220 Hz stand-in for a music bed (synthetic, ours)
    ff("-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=6", str(mus))
    rights = {"license": "own synthetic test tone", "commercial_use": True, "cross_platform": True, "has_lyrics": False,
              "attribution_required": False, "source": "generated locally by the test",
              "sha256": hashlib.sha256(mus.read_bytes()).hexdigest()}
    return dlg, mus, rights


def band_db(path, ss, t, hz):
    r = subprocess.run(["ffmpeg", "-v", "info", "-ss", str(ss), "-t", str(t), "-i", str(path), "-af",
                        f"bandpass=f={hz}:width_type=h:w=40,volumedetect", "-f", "null", "-"], capture_output=True, text=True)
    return float(re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr).group(1))


def test_blocked_when_campaign_permission_unknown(media, tmp_path):
    dlg, mus, rights = media
    with pytest.raises(M.MusicBlocked) as e:
        M.mix(dlg, mus, tmp_path / "o.mp4", SPEC_UNKNOWN, rights)
    assert "campaign" in str(e.value).lower()
    assert not (tmp_path / "o.mp4").exists()


@pytest.mark.parametrize("patch", [{"license": ""}, {"commercial_use": False}, {"cross_platform": False}, {"has_lyrics": True},
                                   {"attribution_required": True}, {"source": ""}, {"sha256": "0" * 64}])
def test_blocked_without_verified_rights(media, tmp_path, patch):
    dlg, mus, rights = media
    with pytest.raises(M.MusicBlocked):
        M.mix(dlg, mus, tmp_path / "o.mp4", SPEC_ALLOWED, {**rights, **patch})


def test_mix_keeps_one_video_one_audio_stream_and_ducks_music_under_dialogue(media, tmp_path):
    dlg, mus, rights = media
    out = tmp_path / "o.mp4"
    M.mix(dlg, mus, out, SPEC_ALLOWED, rights, music_db=-14.0, fade_in=0.3, fade_out=0.3)
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)],
                             capture_output=True, text=True).stdout.split()
    assert sorted(streams) == ["audio", "video"]
    under_dialogue = band_db(out, 0.6, 0.7, 220)
    in_gap = band_db(out, 1.9, 0.7, 220)
    assert in_gap - under_dialogue >= 6.0, (under_dialogue, in_gap)   # the bed comes back up when nobody talks


def test_music_is_never_louder_than_dialogue(media, tmp_path):
    dlg, mus, rights = media
    out = tmp_path / "o.mp4"
    M.mix(dlg, mus, out, SPEC_ALLOWED, rights, music_db=-18.0)
    assert band_db(out, 0.6, 0.7, 3000) - band_db(out, 1.9, 0.7, 220) >= 6.0
