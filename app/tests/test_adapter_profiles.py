"""A freshly registered source has no transcript yet: the profile loader must let the prepare stage start (it used to refuse every new source before its first stage)."""
import json
import pytest
from engine_adapter import profiles as PF


def test_prepare_can_start_without_a_transcript_but_later_stages_cannot(tmp_path, monkeypatch):
    rid = "run_0123456789"
    d = tmp_path / "productions" / rid
    d.mkdir(parents=True)
    src = tmp_path / "s.mp4"; src.write_bytes(b"x")
    spec = tmp_path / "c.json"; spec.write_text("{}")
    preset = tmp_path / "p.yaml"; preset.write_text("x")
    (d / "profile.json").write_text(json.dumps({"prepared": str(d / "engine" / "ep" / "prepared"), "campaign_spec": str(spec), "source_video": str(src), "presets": {"serhant-v4": str(preset)}}))
    monkeypatch.setattr(PF, "STORAGE_ROOT", tmp_path)
    prof = PF.get_profile(rid)                                    # no KeyError
    assert prof["dynamic"] is True
    with pytest.raises(KeyError):
        PF.require_prepared(prof, rid)
    (d / "engine" / "ep" / "prepared").mkdir(parents=True)
    (d / "engine" / "ep" / "prepared" / "transcript.json").write_text("{}")
    PF.require_prepared(prof, rid)
    (src).unlink()
    with pytest.raises(KeyError):                                 # a missing source file is still a real input problem
        PF.get_profile(rid)
