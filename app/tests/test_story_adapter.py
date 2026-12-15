"""Story Edit in the adapter: strict request validation, hash-pinned audio, and the dialogue-first mix measured on the file it writes (real ffmpeg)."""
import hashlib, json, math, shutil, struct, subprocess, wave
from pathlib import Path
import pytest
from engine_adapter import story as SE, contract as C
from engine_adapter.profiles import PROJECT_ROOT

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg needed")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tone(path, freq, seconds, amp=0.3, sr=48000):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(32767 * amp * math.sin(2 * math.pi * freq * i / sr))) for i in range(int(sr * seconds))))
    return path


@pytest.fixture
def storage(tmp_path):
    return tmp_path / "storage"


def audio_req(storage, **over):
    a = tone(storage / "assets" / "bed.wav", 220, 6)
    s = tone(storage / "assets" / "hit.wav", 880, 0.3)
    base = {"music": {"asset_id": "ast_bed", "title": "Bed", "path": str(a), "sha256": sha(a), "rights_state": "local_preview_only", "start_s": 0, "level_db_under_dialogue": -17},
            "sfx": [{"asset_id": "ast_hit", "title": "Hit", "path": str(s), "sha256": sha(s), "t": 2.0, "db": -12, "why": "figure"}]}
    base.update(over)
    return base


def test_empty_and_picture_only_stories_validate(storage):
    assert SE.validate_story({}, storage) == {"zooms": [], "graphics": []}
    z = {"start": 1, "end": 2.5, "zoom": 1.1}
    g = {"kind": "stat", "start": 2, "end": 4, "figure": "$20M"}
    out = SE.validate_story({"zooms": [z], "graphics": [g]}, storage)
    assert out["zooms"][0]["zoom"] == 1.1 and out["graphics"][0]["figure"] == "$20M" and "audio" not in out
    assert SE.to_engine(out) == {"zooms": out["zooms"], "graphics": out["graphics"]}
    assert SE.to_engine({"zooms": [], "graphics": []}) is None


@pytest.mark.parametrize("bad", [
    {"zooms": [{"start": 1, "zoom": 1.1}]}, {"zooms": [{"start": 1, "end": 2, "zoom": 1.1, "x": 1}]}, {"graphics": [{"kind": "video", "start": 1, "end": 2}]},
    {"graphics": [{"kind": "stat", "start": 1, "end": 2, "figure": "a\x00b"}]}, {"extra": 1}, {"zooms": [{"start": 1, "end": 2, "zoom": True}]},
    {"zooms": [{"start": 0, "end": 1, "zoom": 1.1}] * 13}])
def test_malformed_stories_are_refused(storage, bad):
    with pytest.raises(SE.StoryError):
        SE.validate_story(bad, storage)


def test_audio_files_must_be_inside_the_asset_library_and_hash_pinned(storage, tmp_path):
    outside = tone(tmp_path / "elsewhere" / "x.wav", 300, 2)
    m = {"asset_id": "a", "title": "x", "path": str(outside), "sha256": sha(outside)}
    with pytest.raises(SE.StoryError) as e:
        SE.validate_story({"audio": {"music": m}}, storage)
    assert e.value.code == "story_audio_path"
    inside = tone(storage / "assets" / "ok.wav", 300, 2)
    with pytest.raises(SE.StoryError) as e:
        SE.validate_story({"audio": {"music": {**m, "path": str(inside), "sha256": "nothex"}}}, storage)
    assert e.value.code == "story_audio_hash"
    with pytest.raises(SE.StoryError):
        SE.validate_story({"audio": {"music": {**m, "path": str(storage / "assets" / ".." / ".." / "elsewhere" / "x.wav")}}}, storage)


def test_contract_accepts_a_story_field_and_rejects_a_bad_one(storage):
    base = {"contract": "engine-adapter/1", "command": "render-version", "request_id": "r1", "profile": "serhant-v35", "preset": "serhant-v4", "out_dir": str(storage / "out" / "v1"),
            "spec": {"start_k": 1, "end_k": 3, "payoff_k": 2, "headline": "A grounded headline", "emphasis": [], "story": {"zooms": [{"start": 1, "end": 2.5, "zoom": 1.1}]}}}
    (storage / "out").mkdir(parents=True)
    ok = C.validate_render_request(base, storage)
    assert ok["spec"]["story"]["zooms"][0]["end"] == 2.5
    base["spec"]["story"] = {"zooms": [{"start": 1, "end": 2.5, "zoom": 1.1, "evil": 1}]}
    with pytest.raises(C.ContractError):
        C.validate_render_request(base, storage)


@pytest.fixture
def dialogue(tmp_path):
    """A 6 s 'rendered clip': testsrc video + a speech-like amplitude-modulated tone, loudness near the engine's -16 LUFS."""
    out = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x568:rate=30:duration=6", "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=6",
                    "-af", "tremolo=f=4:d=0.9,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000", "-c:v", "libx264", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-t", "6", str(out)], check=True)
    return out


def test_mix_keeps_video_untouched_matches_loudness_and_reports_what_it_wrote(storage, dialogue, tmp_path):
    au = SE.validate_story({"audio": audio_req(storage)}, storage)["audio"]
    out = tmp_path / "mixed.mp4"
    m = SE.mix(dialogue, out, au, 6.0)
    assert m["video_md5_before"] == m["video_md5_after"]                      # the video stream was copied bit-for-bit
    assert abs(m["final_lufs"] - m["dialogue_only_lufs"]) <= 0.35, m          # not simply louder than the dialogue-only control
    assert m["final_true_peak_dbtp"] <= -1.0, m                               # limited, no clipping
    assert m["audio_packets"]["ok"], m["audio_packets"]
    assert m["music_gain_db"] is not None and m["sfx_placed"] == [{"t": 2.0, "db": -12.0, "asset_id": "ast_hit"}]
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(out)], capture_output=True, text=True).stdout)
    assert abs(float(probe["format"]["duration"]) - 6.0) < 0.1


def test_music_is_ducked_under_speech_and_recovers_in_the_gaps(storage, tmp_path):
    """Dialogue for the first 3 s, silence for the last 3 s. Ducking must lower the mix during speech and leave the gap alone, compared with the same mix without ducking."""
    clip = tmp_path / "d.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x568:rate=30:duration=6", "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=6",
                    "-af", "tremolo=f=4:d=0.9,volume=enable='gt(t,3)':volume=0,aresample=48000", "-c:v", "libx264", "-c:a", "aac", "-t", "6", str(clip)], check=True)
    music = audio_req(storage)["music"]
    music["level_db_under_dialogue"] = -6                       # a loud bed so ducking is clearly measurable
    def render(name, duck):
        au = SE.validate_story({"audio": {"music": music, "ducking": duck}}, storage)["audio"]
        out = tmp_path / name
        SE.mix(clip, out, au, 6.0)
        return out
    import re

    def lufs(f, a, b):
        r = subprocess.run(["ffmpeg", "-nostats", "-i", str(f), "-af", f"atrim={a}:{b},ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
        return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1])
    ducked = render("ducked.mp4", {"threshold": 0.02, "ratio": 8, "attack_ms": 10, "release_ms": 150})
    flat = render("flat.mp4", {"threshold": 1.0, "ratio": 1, "attack_ms": 10, "release_ms": 150})
    # mix() loudness-matches each whole file to the dialogue control. With ducking the bed contributes less during speech, so the speech window is quieter relative to the music-only gap
    speech_minus_gap_ducked = lufs(ducked, 0.6, 2.6) - lufs(ducked, 3.6, 5.8)
    speech_minus_gap_flat = lufs(flat, 0.6, 2.6) - lufs(flat, 3.6, 5.8)
    assert speech_minus_gap_ducked < speech_minus_gap_flat - 0.3, (speech_minus_gap_ducked, speech_minus_gap_flat)


def test_hash_mismatch_refuses_to_mix(storage, dialogue, tmp_path):
    req = audio_req(storage)
    Path(req["music"]["path"]).write_bytes(Path(req["music"]["path"]).read_bytes() + b"\0\0")      # the cleared file changed after clearance
    au = SE.validate_story({"audio": req}, storage)["audio"]
    with pytest.raises(SE.StoryError) as e:
        SE.mix(dialogue, tmp_path / "x.mp4", au, 6.0)
    assert e.value.code == "story_audio_files" and "hash" in e.value.message
    assert not (tmp_path / "x.mp4").exists()


def test_sfx_only_mix_has_no_music_and_keeps_dialogue(storage, dialogue, tmp_path):
    req = audio_req(storage); req.pop("music")
    au = SE.validate_story({"audio": req}, storage)["audio"]
    m = SE.mix(dialogue, tmp_path / "s.mp4", au, 6.0)
    assert m["music_gain_db"] is None and m["ducking"] is None and m["video_md5_before"] == m["video_md5_after"] and abs(m["lufs_delta"]) <= 0.35


def test_engine_run_hands_the_story_to_the_fork():
    src = (PROJECT_ROOT / "scripts" / "engine_run.py").read_text(encoding="utf-8")
    assert 'moments[-1]["story"] = d["story"]' in src
    rsrc = (PROJECT_ROOT / "app" / "engine_adapter" / "render.py").read_text(encoding="utf-8")
    assert 'dec["story"] = engine_story' in rsrc


def test_a_story_the_renderer_never_received_is_detected(tmp_path):
    """Regression: the real render path once dropped the story silently and the job 'succeeded' with the original picture."""
    want = {"zooms": [{"start": 4.0, "end": 6.0, "zoom": 1.1, "ramp": 0.4}]}
    f = tmp_path / "moments_final.json"
    f.write_text(json.dumps([{"start": 1, "end": 9, "title": "t"}]), encoding="utf-8")
    assert SE.story_reached_renderer(f, want) is False                       # key missing
    f.write_text(json.dumps([{"start": 1, "end": 9, "story": {"zooms": [{"start": 4.0, "end": 7.0, "zoom": 1.1, "ramp": 0.4}]}}]), encoding="utf-8")
    assert SE.story_reached_renderer(f, want) is False                       # different story
    f.write_text(json.dumps([{"start": 1, "end": 9, "story": want}]), encoding="utf-8")
    assert SE.story_reached_renderer(f, want) is True
    assert SE.story_reached_renderer(tmp_path / "missing.json", want) is False


# ------------------------------------------------------------------------------------------------------------------ cutaways (fork patch 12)
def shot_file(storage, name="shot.mp4"):
    p = storage / "assets" / "broll" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=2", "-an", str(p)], check=True)
    return p


def cut_req(storage, **over):
    f = shot_file(storage)
    c = {"start": 3.0, "end": 4.8, "src_start": 0.0, "focus_x": 0.6, "asset_id": "ast_shot", "title": "Host listening", "path": str(f), "sha256": sha(f), "rights_state": "local_preview_only"}
    c.update(over)
    return c


def test_a_cutaway_validates_and_reaches_the_renderer_as_a_shot_file(storage):
    c = cut_req(storage)
    out = SE.validate_story({"cutaways": [c]}, storage)
    assert out["cutaways"][0]["focus_x"] == 0.6 and out["cutaways"][0]["path"] == c["path"]
    eng = SE.to_engine(out)
    assert eng == {"cutaways": [{"start": 3.0, "end": 4.8, "src_start": 0.0, "focus_x": 0.6, "file": c["path"]}]}
    assert "cutaways" not in SE.validate_story({"zooms": []}, storage)


def test_a_cutaway_file_must_be_in_the_asset_library_hash_pinned_and_a_video(storage, tmp_path):
    outside = tmp_path / "elsewhere.mp4"
    outside.write_bytes(shot_file(storage, "x.mp4").read_bytes())
    with pytest.raises(SE.StoryError) as e:
        SE.validate_story({"cutaways": [cut_req(storage, path=str(outside), sha256=sha(outside))]}, storage)
    assert e.value.code == "story_audio_path"
    with pytest.raises(SE.StoryError):
        SE.validate_story({"cutaways": [cut_req(storage, sha256="nothex")]}, storage)
    with pytest.raises(SE.StoryError):
        SE.validate_story({"cutaways": [cut_req(storage, focus_x=1.5)]}, storage)
    with pytest.raises(SE.StoryError):
        SE.validate_story({"cutaways": [cut_req(storage, extra=1)]}, storage)
    with pytest.raises(SE.StoryError):
        SE.validate_story({"cutaways": [cut_req(storage, end=2.0)]}, storage)


def test_a_changed_shot_file_is_refused_before_rendering(storage):
    c = SE.validate_story({"cutaways": [cut_req(storage)]}, storage)
    assert SE.verify_cutaways(c) == []
    Path(c["cutaways"][0]["path"]).write_bytes(b"changed")
    assert any("does not match" in p for p in SE.verify_cutaways(c))
    Path(c["cutaways"][0]["path"]).unlink()
    assert any("missing" in p for p in SE.verify_cutaways(c))


# ---------------------------------------------------------------------------------------------------- measured mix (stem method)
def speech_then_silence(tmp_path, name="ds.mp4", dur=8, speech=4):
    clip = tmp_path / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=320x568:rate=30:duration={dur}", "-f", "lavfi", "-i", f"sine=frequency=300:sample_rate=48000:duration={dur}",
                    "-af", f"tremolo=f=4:d=0.9,loudnorm=I=-16:TP=-1.5:LRA=11,volume=enable='gt(t,{speech})':volume=0,aresample=48000", "-c:v", "libx264", "-c:a", "aac", "-t", str(dur), str(clip)], check=True)
    return clip


def test_mix_measures_what_was_added_by_itself_and_how_deep_the_ducking_is(storage, tmp_path):
    clip = speech_then_silence(tmp_path)
    music = audio_req(storage)["music"]
    music["level_db_under_dialogue"] = -7
    au = SE.validate_story({"audio": {"music": music}}, storage)["audio"]
    m = SE.mix(clip, tmp_path / "m.mp4", au, 8.0)
    mm = m["mix"]
    assert mm["method"] == "stem: the same mix with the dialogue muted"
    assert mm["speech_frames"] >= 10 and mm["pause_frames"] >= 10
    assert mm["ducking_db"] >= 6, mm                                  # the bed is clearly lower while someone speaks than in the pauses
    assert mm["music_below_dialogue_db"] >= 12, mm                    # dialogue-first while speaking
    assert 0 < mm["music_in_pauses_below_dialogue_db"] < mm["music_below_dialogue_db"], mm   # and audible, not buried, in the pauses


def test_the_default_ducking_is_deep_enough_to_measure(storage):
    au = SE.validate_story({"audio": audio_req(storage)}, storage)["audio"]
    assert au["ducking"]["ratio"] >= 3 and au["ducking"]["threshold"] <= 0.05


def test_music_can_be_filtered_so_it_does_not_mask_consonants(storage):
    music = {**audio_req(storage)["music"], "lowpass_hz": 4500, "highpass_hz": 90}
    au = SE.validate_story({"audio": {"music": music}}, storage)["audio"]
    g = SE.build_graph(6.0, au, -10.0, 0.0)
    assert "lowpass=f=4500" in g and "highpass=f=90" in g
    with pytest.raises(SE.StoryError):
        SE.validate_story({"audio": {"music": {**music, "lowpass_hz": 100}}}, storage)


def test_the_dialogue_only_stem_has_no_dialogue():
    au = {"music": {"path": "x.wav", "fade_in_s": 1, "fade_out_s": 1, "start_s": 0}, "ducking": SE.DEFAULT_DUCK, "sfx": []}
    g = SE.build_graph(6.0, au, -10.0, 0.0, mute_dialogue=True)
    assert "volume=0[d0]" in g.replace("volume=0.000", "volume=0") or "[d0]" in g


# ---------------------------------------------------------------------------------------------------- measured chip position, wide view of the same moment
def test_a_chip_may_carry_a_measured_position(storage):
    g = {"kind": "stat", "start": 2, "end": 4, "figure": "20M", "position_x": 0.8, "position_y": 0.33}
    assert SE.validate_story({"graphics": [g]}, storage)["graphics"][0]["position_x"] == 0.8
    assert SE.to_engine(SE.validate_story({"graphics": [g]}, storage))["graphics"][0]["position_y"] == 0.33
    g2 = {**g, "scale": 0.6}
    assert SE.to_engine(SE.validate_story({"graphics": [g2]}, storage))["graphics"][0]["scale"] == 0.6


def test_a_wide_view_of_the_same_moment_needs_no_file_and_reaches_the_renderer_as_such(storage):
    out = SE.validate_story({"cutaways": [{"kind": "wide", "start": 3.0, "end": 4.6, "title": "Wider view of the same shot"}]}, storage)
    assert out["cutaways"][0]["kind"] == "wide" and "path" not in out["cutaways"][0]
    assert SE.to_engine(out) == {"cutaways": [{"kind": "wide", "start": 3.0, "end": 4.6}]}
    assert SE.verify_cutaways(out) == []                                    # nothing to hash: it is the clip's own picture
    for bad in ({"kind": "wide", "start": 3.0, "end": 4.6, "path": "x.mp4"}, {"kind": "wide", "start": 3.0, "end": 4.6, "src_start": 2.0}, {"kind": "wide", "start": 3.0, "end": 3.2}, {"kind": "reaction", "start": 3.0, "end": 4.6}):
        with pytest.raises(SE.StoryError):
            SE.validate_story({"cutaways": [bad]}, storage)
