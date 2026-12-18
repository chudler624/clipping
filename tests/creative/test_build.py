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


def _img(tmp_path, name, licence="CC0", title="", seed=0, **meta):
    import cv2
    import numpy as np
    rng = np.random.default_rng(seed)
    im = (rng.random((120, 160, 3)) * 255).astype("uint8")
    p = tmp_path / name
    cv2.imwrite(str(p), im)
    import hashlib
    rec = {"licence": licence, "title": title, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), **meta}
    (tmp_path / (name + ".rights.json")).write_text(json.dumps(rec))
    return str(p)


WORDS = "we did a property tour in LA and twenty million people watched it then COVID hits in Times Square"


def _v(tmp_path, decisions, **plan_extra):
    w = W(WORDS)
    edl = B.build_edl(w, {"source": {"start": 0, "end": 30}, "edl": {}})
    plan = {**_plan(decisions), "campaign": {"platform": "Instagram"}, **plan_extra}
    return B.validate(plan, w, edl)


def PH(id_, frm, to, photo, tech="split_panel", **kw):
    return {"id": id_, "technique": tech, "from": frm, "to": to, "purpose": "p", "confidence": 0.7, "asset_level": 3,
            "relevance": "shows it", "params": {"photo": photo, **kw}}


def test_two_lower_frame_elements_at_once_and_missing_asset_without_fallback(tmp_path):
    v = _v(tmp_path, [
        {"id": "S1", "technique": "band", "from": "twenty million", "to": "watched it", "purpose": "p", "confidence": 0.8, "params": {"value": 20000000}},
        PH("P1", "people", "it", str(tmp_path / "nope.jpg")),
    ])
    assert any("overlap in time" in e for e in v["errors"])
    assert any("P1" in e and "no fallback" in e for e in v["errors"])


def test_declared_fallback_is_used_and_logged(tmp_path):
    d = PH("P1", "property", "LA", str(tmp_path / "nope.jpg"))
    d["fallback"] = {"technique": "skip", "why": "stay on speaker"}
    v = _v(tmp_path, [d])
    assert v["ok"], v["errors"]
    assert v["fallbacks"] and v["fallbacks"][0]["decision"] == "P1"


def test_share_alike_licence_refused(tmp_path):
    v = _v(tmp_path, [PH("P1", "property", "LA", _img(tmp_path, "x.jpg", licence="CC BY-SA 4.0"))])
    assert any("not allowed" in e for e in v["errors"])


def test_small_photo_card_needs_a_deliberate_reason(tmp_path):
    v = _v(tmp_path, [PH("P1", "property", "LA", _img(tmp_path, "x.jpg"), tech="photo_card")])
    assert any("restricted by owner preference" in e for e in v["errors"])


def test_label_may_only_name_what_the_image_metadata_confirms(tmp_path):
    generic = _img(tmp_path, "tv.jpg", title="TV set in living room", description="an old television")
    v = _v(tmp_path, [PH("P1", "property", "LA", generic, label="Bravo as a network")])
    assert any("Bravo" in e and "does not confirm" in e for e in v["errors"])
    real = _img(tmp_path, "ts.jpg", title="Times Square Pandemic Lockdown Dec. 31, 2020", seed=3)
    v2 = _v(tmp_path, [PH("P2", "COVID hits", "Square", real, doc={"kicker": "2020", "title": "Times Square"})])
    assert v2["ok"], v2["errors"]


def test_same_or_near_duplicate_image_twice_is_refused(tmp_path):
    a = _img(tmp_path, "a.jpg", seed=1)
    v = _v(tmp_path, [PH("P1", "property", "tour", a), PH("P2", "COVID", "hits", a)])
    assert any("already used" in e or "near-duplicate" in e for e in v["errors"])


def test_photo_decisions_need_relevance_level(tmp_path):
    d = PH("P1", "property", "LA", _img(tmp_path, "x.jpg"))
    d.pop("asset_level")
    v = _v(tmp_path, [d])
    assert any("asset_level" in e for e in v["errors"])


def test_fullscreen_share_limit_and_speaker_absence():
    w = W(WORDS)
    edl = B.build_edl(w, {"source": {"start": 0, "end": 30}, "edl": {}})
    v = B.validate({**_plan([{"id": "F1", "technique": "insert", "from": "we", "to": "it", "purpose": "p", "confidence": 0.5, "params": {}}]),
                    "campaign": {"platform": "Instagram"}}, w, edl)
    assert any("full-screen inserts cover" in e for e in v["errors"])
    assert any("speaker absent" in e for e in v["errors"])


def test_music_gate_platform_scope_and_campaign_rule(tmp_path):
    m = tmp_path / "m.m4a"
    m.write_bytes(b"x")
    (tmp_path / "m.m4a.rights.json").write_text(json.dumps({"platform_scope": ["Instagram", "Facebook"]}))
    plan = lambda platform, rule: {"campaign": {"platform": platform, "music_rule": rule}, "audio": {"music": {"file": str(m)}}}
    assert B.music_gate(plan("YouTube", "allowed"))[0] is False          # Instagram-only track never cleared for YouTube
    assert B.music_gate(plan("Instagram", "prohibited"))[0] is False
    ok, why, warn = B.music_gate(plan("Instagram", "not_stated"))
    assert ok and warn                                                   # allowed as a labelled preview only
    assert B.music_gate(plan("Instagram", "not_stated"), {"music_when_campaign_silent": "never"})[0] is False
    assert B.music_gate(plan("Instagram", "allowed")) == (True, "campaign allows music and the licence covers the platform", None)


def test_anchor_survives_asr_word_splits():
    w = [{"w": x, "n": B.norm(x), "s": i * 0.3, "e": i * 0.3 + 0.2} for i, x in enumerate(["My", "brother", "-in", "-law", "is", "the", "go", "-to", "guy"])]
    assert B.find(w, "My brother-in-law is") == (0, 4)
    assert B.find(w, "the go-to") == (5, 7)
    import pytest
    with pytest.raises(ValueError):
        B.find(w, "rother")            # must start at a word start
