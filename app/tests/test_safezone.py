"""Where a figure chip may sit: chosen from MEASURED face boxes, never from a fixed spot (found on a real render: the fixed middle position covered a speaker's mouth)."""
import pytest
from backend import safezone as SZ

FACE = {"x": 0.28, "y": 0.36, "w": 0.45, "h": 0.25}          # the face box measured on a real P03 frame (1080x1920 canvas, normalised): the head fills the frame


def samples(*boxes):
    return [{"t": i, "faces": [b] if b else []} for i, b in enumerate(boxes)]


def test_a_chip_rectangle_grows_with_its_text_and_stays_on_one_line():
    short = SZ.chip_rect("20M", "", 0.5, 0.5)
    long = SZ.chip_rect("20M", "watched the property tour", 0.5, 0.5)
    assert long["w"] > short["w"] > 0.15 and short["h"] == pytest.approx(long["h"]) and 0.05 < short["h"] < 0.14


def test_the_legacy_middle_spot_is_refused_when_it_would_cover_the_mouth():
    low_face = {"x": 0.28, "y": 0.40, "w": 0.45, "h": 0.25}   # the head sits lower in this framing: its mouth is where the old default put the chip
    z = SZ.choose_zone(samples(low_face, low_face, low_face), "20M", "watched the property tour")
    assert z is None or (z["position_x"], z["position_y"]) != (0.5, 0.575)
    assert SZ.intersects(SZ.chip_rect("20M", "watched the property tour", 0.5, 0.575), SZ.expand(low_face))


def test_a_side_zone_with_the_figure_alone_is_chosen_when_the_middle_is_not_free():
    z = SZ.choose_zone(samples(FACE, FACE, FACE), "20M", "watched the property tour")
    assert z is not None
    assert z["clear_of_face"] is True and z["frames_checked"] == 3
    assert z["scale"] == 0.6, "on P03 only a compact chip fits beside the head"
    r = SZ.chip_rect("20M", z["label_kept"] and "watched the property tour" or "", z["position_x"], z["position_y"], z["scale"])
    assert not any(SZ.intersects(r, SZ.expand(f)) for s in samples(FACE) for f in s["faces"])
    assert 0.03 <= r["x"] and r["x"] + r["w"] <= 0.97 and 0.24 <= r["y"] and r["y"] + r["h"] <= 0.60      # inside the frame, between the headline band and the captions


def test_no_zone_is_returned_when_the_face_cannot_be_located():
    assert SZ.choose_zone(samples(None, None, None), "20M", "x") is None
    assert SZ.choose_zone(samples(FACE, None, None), "20M", "x") is None           # a face found in fewer than 60% of the frames is not a measurement


def test_a_face_that_moves_is_checked_in_every_frame():
    leaning = {"x": 0.35, "y": 0.36, "w": 0.45, "h": 0.25}
    z = SZ.choose_zone(samples(FACE, leaning, FACE), "20M", "")
    assert z is not None
    r = SZ.chip_rect("20M", "", z["position_x"], z["position_y"], z["scale"])
    for f in (FACE, leaning):
        assert not SZ.intersects(r, SZ.expand(f))


def test_the_check_used_after_a_render_flags_a_chip_on_a_face():
    face = SZ.expand(FACE)
    assert SZ.overlaps_face({"x": 0.35, "y": 0.50, "w": 0.30, "h": 0.09}, [FACE]) is True
    assert SZ.overlaps_face({"x": 0.80, "y": 0.40, "w": 0.15, "h": 0.065}, [FACE]) is False
    assert face["w"] > FACE["w"]


def test_tiny_detections_are_not_speakers():
    spurious = {"x": 0.65, "y": 0.27, "w": 0.146, "h": 0.082}          # a real false positive from P03 (a lamp)
    assert SZ.overlaps_face({"x": 0.62, "y": 0.26, "w": 0.15, "h": 0.065}, [spurious]) is False
