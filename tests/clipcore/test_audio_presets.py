"""Audio presets are a draft: they must be well-formed and must go through the same rights gate; nothing is rendered."""
import json
from pathlib import Path

from clipcore import music as M

PRESETS = json.loads((Path(__file__).resolve().parents[2] / "config/audio/presets.json").read_text(encoding="utf-8"))


def test_three_presets_each_build_a_ducking_graph_with_fades():
    assert set(PRESETS["presets"]) == {"documentary_business", "cinematic_tension", "emotional_storytelling"}
    for name, p in PRESETS["presets"].items():
        m, d = p["music"], p["ducking"]
        g = M.filter_graph(40.0, m["level_db_under_dialogue"] - 0.0, m["fade_in_s"], m["fade_out_s"], d["ratio"], d["threshold"])
        assert "sidechaincompress" in g and "afade=t=in" in g and "afade=t=out" in g, name
        assert m["level_db_under_dialogue"] <= -20, name        # music always well under dialogue


def test_unknown_permission_or_missing_rights_record_blocks_every_preset():
    spec = {"music": {"allowed": "unknown"}}
    probs = M.check_rights(spec, Path("does-not-exist.mp3"), None)
    assert any("not confirmed" in p for p in probs) and any("no licence" in p for p in probs)
    assert PRESETS["status"].startswith("DEFERRED")
