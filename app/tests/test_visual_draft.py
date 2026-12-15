"""Manual-range visual drafts on a real generated video: one caption, nothing else drawn, source audio kept, honest labels. Needs ffmpeg."""
import shutil, subprocess
import pytest
from backend import visual_draft as VD, models as M
from conftest import seed_data

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg not available")


@pytest.fixture
def video(tmp_path):
    p = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=8", "-f", "lavfi", "-i", "sine=frequency=330:duration=8",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-shortest", str(p)], check=True)
    return p


def test_render_and_verify_prove_only_the_hook_was_added(video, tmp_path):
    out = tmp_path / "out"
    r = VD.render(video, out, 0.0, 8.0, "Watch this phone slice an apple", 2.4)
    v = VD.verify(video, out, r, 0.0, 8.0, 2.4, disclosure_chosen=False)
    by = {c["id"]: c for c in v["checks"]}
    assert by["media.format"]["status"] == "pass" and by["file.gate"]["status"] == "pass" and by["duration.matches"]["status"] == "pass"
    assert by["watermark.present"]["status"] == "not_applicable" and by["watermark.present"]["evidence"]["psnr_min_after_hook_db"] >= VD.MIN_PSNR_DB
    assert by["text.hook_window"]["status"] == "pass"
    assert by["source.range"]["status"] == "warn" and by["disclosure.overlay"]["status"] == "warn"           # manual range and unresolved disclosure stay visible
    assert "overlay" not in r["filtergraph"] and "movie" not in r["filtergraph"] and r["filtergraph"].startswith("subtitles=")
    assert v["summary"]["approvable"] is True


def test_a_sub_range_is_cut_and_a_watermark_added_would_be_caught(video, tmp_path):
    out = tmp_path / "out2"
    r = VD.render(video, out, 2.0, 7.0, "Hook text here", 2.0)
    assert abs(VD.probe(out / "clip.mp4")["duration_s"] - 5.0) < 0.2
    # tamper: draw a box on the finished file and the 'nothing else added' proof must fail
    bad = tmp_path / "bad"; bad.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out / "clip.mp4"), "-vf", "drawbox=x=200:y=900:w=700:h=160:color=red@1:t=fill", "-c:v", "libx264", "-c:a", "copy", str(bad / "clip.mp4")], check=True)
    ps = VD.psnr_per_frame(bad / "clip.mp4", video, 2.0, 5.0, bad)
    assert min(ps[int(2.0 * 30) + 3:]) < VD.MIN_PSNR_DB


def test_inputs_are_validated(session, settings, tmp_path, video):
    seed_data(session, settings)
    s = session.get(M.Source, "src_1"); s.path = str(video); s.duration_s = 8.0
    with pytest.raises(VD.DraftError) as e: VD.clean_inputs(s, 0, 5, "A fine hook", 2.0)
    assert e.value.code == "not_authorized"
    s.authorized = True
    for bad in ((0, 99, "A fine hook", 2.0), (5, 5, "A fine hook", 2.0), (0, 5, "x", 2.0), (0, 5, "A fine hook", 9.0)):
        with pytest.raises(VD.DraftError): VD.clean_inputs(s, *bad)
    assert VD.clean_inputs(s, 0, 8, "A fine hook", 2.0)["end_s"] == 8.0
    assert "\\N" in VD.wrap_hook("Watch this phone slice an apple right now ok") and "{\\b1}" not in VD.ass_text("a{\\b1}b hook", 2)
