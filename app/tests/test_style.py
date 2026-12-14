"""Preset style nudges: bounded steps applied to a COPY of the preset text (the preset file itself is never edited)."""
import re
from pathlib import Path
import pytest
from engine_adapter import style as ST

PRESET = (Path(__file__).resolve().parents[2] / "config" / "clipsmith" / "campaign-serhant-v4.yaml").read_text(encoding="utf-8")


def val(text, section, key):
    sec = re.search(rf"^{section}:.*?(?=^\S)", text + "\nz:", flags=re.S | re.M).group(0)
    return float(re.search(rf"^\s+{key}:\s*([\d.]+)", sec, flags=re.M).group(1))


def test_no_style_returns_the_text_unchanged():
    assert ST.apply_style(PRESET, {}) == (PRESET, {})


def test_caption_and_headline_positions_move_in_fixed_steps():
    out, applied = ST.apply_style(PRESET, {"caption_y": -2, "headline_y": 1})
    assert val(out, "captions", "position_y") == pytest.approx(0.675 - 2 * ST.STEP_Y)
    assert val(out, "headline", "position_y") == pytest.approx(0.150 + ST.STEP_Y)
    assert applied == {"caption_y": {"from": 0.675, "to": pytest.approx(0.645)}, "headline_y": {"from": 0.15, "to": pytest.approx(0.165)}}


def test_sizes_change_in_whole_pixels_and_only_in_their_own_section():
    out, _ = ST.apply_style(PRESET, {"caption_size": 2, "headline_size": -1})
    assert val(out, "captions", "font_size") == 80 + 2 * ST.STEP_CAPTION_SIZE and val(out, "headline", "font_size") == 60 - ST.STEP_HEADLINE_SIZE
    assert val(out, "disclosure", "font_size") == 38                                # the disclosure text is never touched


def test_everything_else_in_the_preset_is_identical():
    out, _ = ST.apply_style(PRESET, {"caption_y": -1})
    a, b = PRESET.splitlines(), out.splitlines()
    assert len(a) == len(b) and [i for i, (x, y) in enumerate(zip(a, b)) if x != y] == [next(i for i, l in enumerate(a) if "position_y: 0.675" in l)]


def test_a_missing_key_is_an_error_not_a_silent_skip():
    with pytest.raises(ST.StyleError):
        ST.apply_style("captions:\n  enabled: true\n", {"caption_y": 1})
