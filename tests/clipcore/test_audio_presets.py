"""Audio presets (V3.2): well-formed, music always well under dialogue, every referenced asset has a complete rights record on disk."""
import json
from pathlib import Path

from clipcore import audio_mix as A

ROOT = Path(__file__).resolve().parents[2]
PRESETS = json.loads((ROOT / "config/audio/presets.json").read_text(encoding="utf-8"))


def test_presets_cover_the_four_treatments_and_the_control_has_no_music():
    assert set(PRESETS["presets"]) == {"clean_podcast", "business_documentary", "cinematic_tension", "emotional_storytelling"}
    assert PRESETS["presets"]["clean_podcast"]["music"] is None
    for name, p in PRESETS["presets"].items():
        if p["music"] is None:
            continue
        assert p["music"]["level_db_under_dialogue"] <= -15, name
        g = A.build_graph(30.0, p, p["music_start_s"], [{"t": 0.12, "db": -3}])
        assert "sidechaincompress" in g and "afade=t=in" in g and "afade=t=out" in g, name
        assert p["effects"]["max_count"] <= 2, name        # effects stay sparing


def test_each_asset_has_a_complete_rights_record_matching_the_file():
    for name, p in PRESETS["presets"].items():
        if p["music"] is None:
            continue
        rec = json.loads((ROOT / "config/audio/rights" / f"{p['asset']}.json").read_text(encoding="utf-8"))
        f = ROOT / rec["file"]
        if f.exists():           # the audio files are git-ignored; the record is tracked
            assert A.check_rights(f, rec) == [], name
        assert rec["license"].startswith("CC0") and rec["campaign_compatibility"]["label"].startswith("Experimental audio")
        assert rec["integrated_lufs"] is not None


def test_status_says_experimental_and_not_cleared():
    assert PRESETS["status"].startswith("EXPERIMENTAL") and "not cleared" in PRESETS["common"]["label"]
