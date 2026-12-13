"""Rendered-text geometry checks: overflow, line count, collisions with faces, the watermark and platform UI zones."""
from clipcore import visual_qa as V

W, H = 1080, 1920
ZONES = V.ui_zones({"ui_zones": {"instagram": [[0, 0, 1, 0.115], [0, 0.78, 1, 1], [0.87, 0.47, 1, 0.89]],
                                 "youtube": [[0, 0, 1, 0.105], [0, 0.75, 1, 1], [0.87, 0.42, 1, 0.89]]}}, W, H)
WM = (205, 1222, 670, 207)


def ev(kind, box, t=1.0, line_h=80):
    return {"t": t, "kind": kind, "box": box, "line_h": line_h, "text": "X"}


def test_text_inside_the_safe_area_passes():
    assert V.check_events([ev("caption", (300, 1050, 480, 80))], {1.0: [(380, 420, 330, 360)]}, WM, ZONES, W, H) == []


def test_overflow_and_three_lines_are_flagged():
    kinds = {p["check"] for p in V.check_events([ev("caption", (10, 900, 1070, 250))], {}, WM, ZONES, W, H)}
    assert {"overflow", "line_count"} <= kinds


def test_collision_with_the_watermark_is_flagged():
    probs = V.check_events([ev("caption", (300, 1200, 480, 80))], {}, WM, ZONES, W, H)
    assert any(p["check"] == "watermark_collision" for p in probs)


def test_collision_with_the_face_core_is_flagged_but_hair_is_not():
    face = (380, 420, 330, 360)                 # eyes-to-mouth core is roughly y 492..744
    assert V.check_events([ev("headline", (200, 330, 680, 110))], {1.0: [face]}, WM, ZONES, W, H) == []
    probs = V.check_events([ev("caption", (300, 600, 480, 80))], {1.0: [face]}, WM, ZONES, W, H)
    assert any(p["check"] == "face_collision" for p in probs)


def test_platform_ui_zones():
    probs = V.check_events([ev("headline", (200, 120, 680, 110))], {}, WM, ZONES, W, H)
    assert any(p["check"] == "ui_zone" for p in probs)
    assert V.watermark_in_ui(WM, ZONES) == []


def test_bbox_of_bright_pixels():
    w, h = 20, 10
    px = bytearray(w * h)
    for y in range(3, 6):
        for x in range(4, 15):
            px[y * w + x] = 200
    assert V.bbox_gray(bytes(px), w, h, thresh=40) == (4, 3, 11, 3)
    assert V.bbox_gray(bytes(w * h), w, h) is None


def test_rendered_text_must_match_what_was_intended():
    assert V.text_problems("We crossed 1B in annualized revenue", "We crossed 1B in / annualized revenue",
                           ["we", "crossed"], ["WE", "CROSSED"]) == []
    probs = V.text_problems("Most social media content will be AI generated", "Most social media / content will be AI…",
                            ["one", "two", "three"], ["ONE", "THREE"])
    kinds = {p["check"] for p in probs}
    assert kinds == {"headline_truncated", "caption_words_missing"}
