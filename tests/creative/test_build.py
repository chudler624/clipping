"""Deterministic parts of the creative executor: anchors, EDL, time mapping, crop expressions, plan validation."""
import json

import pytest

from creative import build as B


def W(text, t0=0.0, step=0.4):
    out = []
    for i, w in enumerate(text.split()):
        out.append({"w": w, "n": B.norm(w), "s": round(t0 + i * step, 3), "e": round(t0 + i * step + step * 0.8, 3)})
    return out


def test_find_phrase_and_nth_occurrence():
    w = W("we sell and sell and sell because people buy")
    assert B.find(w, "sell") == (1, 1)
    assert B.find(w, "sell#3") == (5, 5)
    assert B.find(w, "because people") == (6, 7)


def test_find_refuses_words_not_spoken():
    with pytest.raises(ValueError):
        B.find(W("we sell houses"), "billion dollars")


def test_edl_removes_long_gaps_and_keeps_declared_pause():
    w = W("one two three", 10.0)
    w += W("four five", 13.0)             # 1.7 s gap after "three" -> cut
    w += W("six seven", 16.0)             # gap after "five" kept up to 0.7 s because declared
    plan = {"source": {"start": 9.9, "end": 20}, "edl": {"max_gap": 0.3, "pad": 0.08, "keep_pauses": [{"after": "five", "max": 0.7}]}}
    edl = B.build_edl(w, plan)
    assert len(edl) == 3
    # removed time: output is shorter than the source span
    assert edl[-1]["out_out"] < (edl[-1]["src_out"] - edl[0]["src_in"]) - 2.0
    # frame-exact and contiguous output timeline
    for a, b in zip(edl, edl[1:]):
        assert abs(a["out_out"] - b["out_in"]) < 1e-9
        assert round(a["out_out"] * B.FPS, 6).is_integer()


def test_cold_open_is_first_and_mapping_respects_segment():
    w = W("we sold one house then we sold everything sight unseen", 0.0)
    plan = {"source": {"start": 0, "end": 10}, "edl": {"max_gap": 0.5, "pad": 0.05, "cold_open": {"from": "sold everything", "to": "unseen"}}}
    edl = B.build_edl(w, plan)
    assert edl[0]["tag"] == "cold_open" and edl[0]["out_in"] == 0
    i, _ = B.find(w, "sold everything")
    t_cold = B.to_out(edl, w[i]["s"], "cold_open")
    t_main = B.to_out(edl, w[i]["s"], "main")
    assert t_cold < 0.2 and t_main > edl[0]["out_out"]


def test_crop_expression_is_piecewise_linear():
    e = B.crop_expr([(0.0, 100), (1.0, 200)])
    assert e.startswith("if(lt(t,1.000),100.0+(100.0)*(t-0.000)/1.000,200)")
    assert B.crop_expr([(0.0, 42)]) == "42"


def test_crop_box_stays_inside_source_and_keeps_aspect():
    cw, ch, cx, cy = B.crop_box(0.98, 0.05, 1.3, "full")
    assert 0 <= cx <= 3840 - cw and 0 <= cy <= 2160 - ch
    assert abs(cw / ch - 9 / 16) < 0.01
    cw2, ch2, _, _ = B.crop_box(0.5, 0.5, 1.6, "stacked")
    assert abs(cw2 / ch2 - 9 / 8) < 0.01


def _plan(decisions):
    return {"source": {"start": 0, "end": 30}, "limits": {"max_fullscreen_share": 0.3}, "decisions": decisions}


def test_validate_rejects_ungrounded_anchor_and_unknown_technique():
    w = W("we did a property tour in LA and twenty million people watched it")
    edl = B.build_edl(w, {"source": {"start": 0, "end": 30}, "edl": {}})
    v = B.validate(_plan([
        {"id": "X1", "technique": "photo_card", "from": "Miami", "to": "watched it", "purpose": "p", "confidence": 0.5},
        {"id": "X2", "technique": "laser_show", "from": "property", "to": "tour", "purpose": "p", "confidence": 0.5},
    ]), w, edl)
    assert not v["ok"]
    assert any("X1" in e and "not spoken" in e for e in v["errors"])
    assert any("X2" in e and "unknown technique" in e for e in v["errors"])


def test_validate_rejects_two_cards_at_once_and_missing_asset_without_fallback(tmp_path):
    w = W("we did a property tour in LA and twenty million people watched it")
    edl = B.build_edl(w, {"source": {"start": 0, "end": 30}, "edl": {}})
    v = B.validate(_plan([
        {"id": "S1", "technique": "stat_counter", "from": "twenty million", "to": "watched it", "purpose": "p", "confidence": 0.8, "params": {"value": 20000000}},
        {"id": "P1", "technique": "photo_card", "from": "people", "to": "it", "purpose": "p", "confidence": 0.5,
         "params": {"photo": str(tmp_path / "nope.jpg")}},
    ]), w, edl)
    assert any("overlap in the card lane" in e for e in v["errors"])
    assert any("P1" in e and "no fallback" in e for e in v["errors"])


def test_validate_uses_declared_fallback_and_logs_it(tmp_path):
    w = W("we did a property tour in LA and twenty million people watched it")
    edl = B.build_edl(w, {"source": {"start": 0, "end": 30}, "edl": {}})
    v = B.validate(_plan([
        {"id": "P1", "technique": "photo_card", "from": "property", "to": "LA", "purpose": "p", "confidence": 0.5,
         "params": {"photo": str(tmp_path / "nope.jpg")}, "fallback": {"technique": "skip", "why": "caption only"}},
    ]), w, edl)
    assert v["ok"]
    assert v["fallbacks"] and v["fallbacks"][0]["decision"] == "P1"


def test_validate_refuses_share_alike_licence(tmp_path):
    img = tmp_path / "x.jpg"
    img.write_bytes(b"jpg")
    (tmp_path / "x.jpg.rights.json").write_text(json.dumps({"licence": "CC BY-SA 4.0"}))
    w = W("we did a property tour in LA and twenty million people watched it")
    edl = B.build_edl(w, {"source": {"start": 0, "end": 30}, "edl": {}})
    v = B.validate(_plan([{"id": "P1", "technique": "photo_card", "from": "property", "to": "LA", "purpose": "p", "confidence": 0.5,
                           "params": {"photo": str(img)}}]), w, edl)
    assert any("not allowed" in e for e in v["errors"])


def test_fullscreen_share_limit():
    w = W("we did a property tour in LA and twenty million people watched it")
    edl = B.build_edl(w, {"source": {"start": 0, "end": 30}, "edl": {}})
    v = B.validate(_plan([{"id": "F1", "technique": "fullscreen_photo", "from": "we", "to": "it", "purpose": "p", "confidence": 0.5,
                           "params": {}}]), w, edl)
    assert any("full-screen cutaways cover" in e for e in v["errors"])
