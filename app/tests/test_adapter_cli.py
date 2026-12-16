"""Adapter CLI as a real subprocess against the real Serhant artifacts. `media` tests are fast (no GPU); `engine` tests render."""
import hashlib, json, subprocess, sys
from pathlib import Path
import pytest

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
PY = ROOT / ".venv" / "Scripts" / "python.exe"
P05_MP4 = ROOT / "runs" / "v35" / "REVIEW" / "clips" / "P05.mp4"
P05_SHA = "32472337a9123a816b03652e6ba366b5f6bf3e221be755e678c2bae76131bd2a"
pytestmark = pytest.mark.media


def run(cmd, req_path, storage):
    p = subprocess.run([str(PY), "-m", "engine_adapter", cmd, "--request", str(req_path), "--storage-root", str(storage)], cwd=APP, capture_output=True, text=True, timeout=900)
    lines = [json.loads(x) for x in p.stdout.splitlines() if x.strip()]
    assert lines, p.stderr[-500:]
    return p.returncode, lines


def request(tmp, name="t1", **spec):
    s = {"start_k": 715, "end_k": 725, "payoff_k": 720, "headline": "Regret what you did, not what you missed", "emphasis": ["regret"]}
    s.update(spec)
    r = {"contract": "engine-adapter/1", "command": "render-version", "request_id": name, "profile": "serhant-v35", "preset": "serhant-v4",
         "out_dir": str(tmp / "versions" / name), "spec": s}
    (tmp / "versions").mkdir(exist_ok=True)
    f = tmp / f"{name}.json"
    f.write_text(json.dumps(r))
    return f


def test_invalid_request_is_rejected_with_exit_2_and_nothing_is_written(tmp_path):
    f = request(tmp_path)
    bad = json.loads(f.read_text()); bad["spec"]["shell"] = "calc.exe"
    f.write_text(json.dumps(bad))
    code, lines = run("render-version", f, tmp_path)
    assert code == 2 and lines[-1]["status"] == "rejected" and lines[-1]["error"]["code"] == "unknown_field"
    assert not (tmp_path / "versions" / "t1").exists()


def test_out_dir_outside_storage_is_rejected(tmp_path):
    f = request(tmp_path)
    bad = json.loads(f.read_text()); bad["out_dir"] = str(ROOT / "runs" / "v35" / "prod" / "render" / "P05")
    f.write_text(json.dumps(bad))
    code, lines = run("render-version", f, tmp_path)
    assert code == 2 and lines[-1]["error"]["code"] in {"out_dir_outside_storage", "out_dir_protected"}


def test_existing_production_folder_is_never_a_target(tmp_path):
    f = request(tmp_path)
    bad = json.loads(f.read_text()); bad["out_dir"] = str(ROOT / "runs" / "v35" / "prod" / "render" / "P05")
    f.write_text(json.dumps(bad))
    code, lines = run("render-version", f, ROOT / "runs")      # even with a storage root that contains it
    assert code == 2 and lines[-1]["error"]["code"] == "out_dir_protected"


def test_ungrounded_headline_fails_before_any_render(tmp_path):
    f = request(tmp_path, headline="Serhant raised $5 billion in 2019")
    code, lines = run("render-version", f, tmp_path)
    assert code == 1 and lines[-1]["status"] == "failed" and lines[-1]["error"]["code"] == "headline_not_grounded"
    d = tmp_path / "versions" / "t1"
    assert (d / "FAILED.json").exists() and not (d / "clip.mp4").exists() and not (d / "result.json").exists()


def test_range_outside_transcript_fails_cleanly(tmp_path):
    f = request(tmp_path, start_k=715, end_k=9999)
    code, lines = run("render-version", f, tmp_path)
    assert code == 1 and lines[-1]["error"]["code"] == "range_invalid"
    assert not (tmp_path / "versions" / "t1" / "clip.mp4").exists()


def test_sentences_command_returns_the_episode_transcript(tmp_path):
    out = tmp_path / "s.json"
    p = subprocess.run([str(PY), "-m", "engine_adapter", "sentences", "--storage-root", str(tmp_path), "--out", str(out)], cwd=APP, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0
    d = json.loads(out.read_text())
    s = d["sentences"]
    assert "Serhant" in d["aliases"] and d["campaign_key"] == "serhant-insidedeal"
    assert len(s) == 749 and s[715]["text"].startswith("My brother-in-law") and s[720]["text"].startswith("I'd rather regret")


@pytest.mark.engine
def test_adapter_reproduces_the_production_p05_render_byte_for_byte_and_leaves_originals_alone(tmp_path):
    before = hashlib.sha256(P05_MP4.read_bytes()).hexdigest()
    assert before == P05_SHA
    f = request(tmp_path, "ident")
    code, lines = run("render-version", f, tmp_path)
    assert code == 0 and lines[-1]["status"] == "rendered"
    assert lines[-1]["sha256"] == P05_SHA                      # same inputs -> the same bytes as the production file
    assert hashlib.sha256(P05_MP4.read_bytes()).hexdigest() == before
    assert (tmp_path / "versions" / "ident" / "clip.mp4").exists()
    # a second attempt at the same folder is refused, not overwritten
    code, lines = run("render-version", f, tmp_path)
    assert code == 2 and lines[-1]["error"]["code"] == "out_dir_exists"


def _words(text, t0):
    """Whole-word transcript segment with word timestamps (what faster-whisper writes)."""
    out, t = [], t0
    for w in text.split():
        out.append({"start": round(t, 2), "end": round(t + 0.3, 2), "word": w, "p": 1.0})
        t += 0.35
    return out


def _dynamic_profile(tmp_path, run="run_aaaaaaaaaa", watermark=None, with_files=False):
    """A production profile as production.write_profile writes it for a NON-Serhant campaign: no watermark image list in the spec."""
    d = tmp_path / "productions" / run
    prepared = d / "engine" / "ep" / "prepared"
    prepared.mkdir(parents=True)
    segs, t = [], 0.5
    for text in ["The reason investors avoid this market is fear.", "They think the giant would destroy them.", "That is the whole story."]:
        w = _words(text, t)
        segs.append({"start": w[0]["start"], "end": w[-1]["end"], "text": text, "words": w})
        t = w[-1]["end"] + 1.0
    (prepared / "transcript.json").write_text(json.dumps({"model": "t", "backend": "t", "language": "en", "offset": 0, "duration": t, "segments": segs}))
    wm = {"required": "no watermark is added to this version", "rule": "unknown", "treatment": "none"}
    spec = {"campaign_id": "test-campaign", "title": "Test", "caption_required": [], "platforms": ["Instagram"], "watermark": wm, "engagement": {}, "pay": {}}
    (d / "campaign-spec.json").write_text(json.dumps(spec))
    (tmp_path / "src.mp4").write_bytes(b"not a real video")
    (d / "preset.yaml").write_text("min_seconds: 5\n")
    prof = {"campaign_key": "test-campaign", "episode_id": "ep", "prepared": str(prepared), "campaign_spec": str(d / "campaign-spec.json"), "source_video": str(tmp_path / "src.mp4"),
            "presets": {"serhant-v4": str(d / "preset.yaml")}, "wm_y_center": 0.72, "watermark": watermark if watermark is not None else {"treatment": "none"},
            "disclosure": {"overlay_text": None}, "out_root": str(d / "engine"), "plan_bounds": [5.0, 60.0], "glossary": {}, "brief": "b", "notes": "n"}
    (d / "profile.json").write_text(json.dumps(prof))
    return run


def test_sentences_command_works_for_a_non_serhant_production_profile(tmp_path):
    """Regression (Doctorow run_baaa46f67e): `sentences` crashed with KeyError 'files' for every campaign whose spec has no watermark image list."""
    run = _dynamic_profile(tmp_path)
    out = tmp_path / "work" / "s.json"
    out.parent.mkdir()
    p = subprocess.run([str(PY), "-m", "engine_adapter", "sentences", "--profile", run, "--storage-root", str(tmp_path), "--out", str(out)], cwd=APP, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout[-400:] + p.stderr[-600:]
    d = json.loads(out.read_text())
    assert len(d["sentences"]) == 3 and d["sentences"][1]["text"].startswith("They think")
