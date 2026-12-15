"""Genuine no-watermark rendering at the export step, on a real (generated) video: the video stream is copied bit for bit, nothing is composited, audio and vertical format survive.
The mark path still runs the engine's normal overlay and the presence measurement. Needs ffmpeg/ffprobe on PATH."""
import json, shutil, subprocess
from types import SimpleNamespace
import pytest
from clipcore import campaign as C
from engine_adapter import render as RN, contract as CT, style as ST

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg not available")


def make_video(path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=2", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)], check=True)


@pytest.fixture
def sr(tmp_path, monkeypatch):
    spec = tmp_path / "campaign.json"; spec.write_text(json.dumps({"campaign_id": "x", "caption_required": ["#a"], "watermark": {"required": "x"}}))
    for n in ("watermark_path", "apply_watermark", "watermark_presence"):
        monkeypatch.setattr(C, n, getattr(C, n))
    return SimpleNamespace(C=C, SPEC_PATH=spec, PLAN_BOUNDS=(15, 90), ASR_VARIANTS={}, RUNTIME_SPEC=tmp_path / "rt.json", jdump=lambda p, d: p.write_text(json.dumps(d)))


def test_none_treatment_copies_the_video_stream_and_composites_nothing(sr, tmp_path):
    src, dst = tmp_path / "engine.mp4", tmp_path / "final.mp4"
    make_video(src)
    st = RN._apply_treatment(sr, None, {"treatment": "none"}, {})
    spec = sr.runtime_spec()
    assert "files" not in spec["watermark"] and spec["watermark"]["treatment"] == "none"
    assert C.watermark_path(spec, "instagram", tmp_path) is None
    box = C.apply_watermark(src, dst, None, spec)
    pres = C.watermark_presence(dst, None, box)
    assert pres["applicable"] is False and pres["ok"] is None and pres["video_md5_final"] == pres["video_md5_engine_render"] and pres["video_md5_final"]
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(dst)], capture_output=True, text=True).stdout)["streams"]
    assert {s["codec_type"] for s in pr} == {"video", "audio"} and [(s["width"], s["height"]) for s in pr if s["codec_type"] == "video"] == [(1080, 1920)]
    assert subprocess.run(["ffmpeg", "-v", "error", "-i", str(dst), "-f", "null", "-"], capture_output=True).returncode == 0     # decodes cleanly


def test_a_real_overlay_changes_the_video_so_the_hash_proof_would_catch_it(sr, tmp_path):
    src, dst, png = tmp_path / "engine.mp4", tmp_path / "marked.mp4", tmp_path / "wm.png"
    make_video(src)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=400x80,format=rgba", "-frames:v", "1", str(png)], check=True)
    spec = {"watermark": {"width_frac": 0.62, "y_center_frac": 0.7}}
    C.apply_watermark(src, dst, png, spec)
    assert RN.video_md5(src) != RN.video_md5(dst)


def test_mark_treatment_derives_the_runtime_spec_from_the_versions_own_block(sr, tmp_path):
    png = tmp_path / "wm.png"; png.write_bytes(b"png")
    RN._apply_treatment(sr, None, {"treatment": "mark", "platform": "TikTok", "file": str(png), "asset_sha256": "a" * 64}, {})
    spec = sr.runtime_spec()
    assert spec["watermark"]["default"] == str(png) and spec["watermark"]["by_platform"] == {"tiktok": str(png)} and "treatment" not in spec["watermark"]


def test_contract_validates_the_blocks(tmp_path):
    png = tmp_path / "wm.png"; png.write_bytes(b"\x89PNG")
    assert CT._watermark_block({"treatment": "none"}) == {"treatment": "none"}
    with pytest.raises(CT.ContractError): CT._watermark_block({"treatment": "none", "file": str(png)})        # a no-watermark render takes no asset at all
    with pytest.raises(CT.ContractError): CT._watermark_block({"treatment": "mark", "platform": "Instagram", "file": "relative.png"})
    with pytest.raises(CT.ContractError): CT._watermark_block({"treatment": "mark", "platform": "Instagram", "file": str(png), "asset_sha256": "0" * 64})
    assert CT._watermark_block({"treatment": "mark", "platform": "Instagram", "file": str(png)})["asset_sha256"]
    assert CT._disclosure_block({"overlay_text": None}) == {"overlay_text": None}
    with pytest.raises(CT.ContractError): CT._disclosure_block({"overlay_text": "x" * 60})


def test_disclosure_can_be_switched_off_or_set_without_inventing_wording():
    src = 'disclosure:\n  enabled: true\n  text: "#ad · paid promotion"\n  seconds: 3.0\nheadline:\n  font_size: 60\n'
    off = ST.apply_disclosure(src, None)
    assert "enabled: false" in off and "#ad" in off and "font_size: 60" in off           # only the switch changed
    on = ST.apply_disclosure(off, "Advertisement", 6)
    assert "enabled: true" in on and 'text: "Advertisement"' in on and "seconds: 6" in on
    with pytest.raises(ST.StyleError): ST.apply_disclosure("headline:\n  font_size: 60\n", None)
