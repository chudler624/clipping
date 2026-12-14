from clipcore import headline_place as H

W, HH = 1080, 1920
FACE = (280, 254, 526, 690)      # a close-up whose eyes sit where the default headline is (the "Burned" frame)


def test_unchanged_when_default_is_clear():
    v = [{"name": "default", "box": (345, 281, 390, 200)}]
    r = H.choose(v, [(300, 700, 400, 500)], [], W, HH, 281)
    assert r["status"] == "unchanged" and r["shift_px"] == 0


def test_moves_headline_off_the_eyes_and_keeps_it_clear():
    blockers = [(0, 0, W, 221), (0, 1440, W, 480), (205, 1222, 670, 206), (78, 230, 358, 56), (265, 1060, 548, 130)]
    v = [{"name": "default", "box": (345, 281, 390, 200)}]
    r = H.choose(v, [FACE], blockers, W, HH, 281)
    assert r["status"] == "needs_review"                     # 2-line 200 px box has no clear band on this close-up
    v.append({"name": "one_line", "box": (200, 281, 680, 76), "layout": {"font_size": 42}})
    r = H.choose(v, [FACE], blockers, W, HH, 281)
    assert r["status"] == "ok" and r["variant"] == "one_line"
    x, y, bw, bh = 200, r["top"], 680, 76
    for b in blockers:
        assert not H._hit((x, y, bw, bh), b)
    from clipcore import visual_qa as V
    assert not H._hit((x, y, bw, bh), V.face_core(FACE))


def test_prefers_larger_layout_and_smallest_move():
    v = [{"name": "a", "box": (300, 400, 400, 120)}, {"name": "b", "box": (300, 400, 400, 60)}]
    r = H.choose(v, [(300, 380, 400, 400)], [], W, HH, 400)
    assert r["variant"] == "a" and r["status"] == "ok"
    assert r["top"] > 380 + 400 * 0.9 - 14 or r["top"] + 120 < 380 + 0.2 * 400 + 14


def test_caption_band_two_lines_above_bottom():
    band = H.caption_band([(352, 1123, 373, 69)], 80)
    assert band[1] <= 1123 and band[1] + band[3] == 1192
