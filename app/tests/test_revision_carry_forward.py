"""Revisions keep every decision they were not asked to change (owner 2026-12-17: 'Music should be preserved when a clip is revised
unless explicitly requested otherwise'). Regression for the defect where interpret.py rebuilt the spec from a fixed field list and
silently dropped story (music, SFX, edits), watermark and disclosure (live evidence: P05 v7 had a music bed, approved v12 did not)."""
from backend import interpret as I
from test_interpret import SENTS, PREFS

STORY = {"zooms": [{"start": 4.0, "end": 6.0, "zoom": 1.15, "ramp": 0.4}],
         "graphics": [{"kind": "card", "start": 1.0, "end": 3.0, "heading": "Brokerage"}],
         "audio": {"music": {"asset_id": "ast_music", "sha256": "ab" * 32, "start_s": 0.0, "level_db_under_dialogue": 18, "fade_in_s": 0.6, "fade_out_s": 1.2},
                   "sfx": [{"asset_id": "ast_whoosh", "sha256": "cd" * 32, "t": 1.0, "db": -14}, {"asset_id": "ast_hit", "sha256": "ef" * 32, "t": 20.0, "db": -12}]}}
WM = {"required": True, "treatment": "burn", "rule": "required"}
DISC = {"text": "#ad · paid promotion", "seconds": 3}
BASE = {"start_k": 0, "end_k": 7, "payoff_k": 5, "headline": "Regret what you did, not what you missed", "emphasis": ["regret"],
        "story": STORY, "watermark": WM, "disclosure": DISC}
CTX = dict(sents=SENTS, aliases={}, prefs=PREFS, clip_start_k=0)


def interp(text, base=BASE):
    return I.interpret_rules(text, base_spec=base, **CTX)


def test_headline_change_keeps_music_sfx_edits_watermark_and_disclosure_exactly():
    r = interp('Change the headline to "Regret what you didn\'t try"')
    s = r["proposed_spec"]
    assert s["headline"] == "Regret what you didn't try"
    assert s["story"] == STORY
    assert s["watermark"] == WM and s["disclosure"] == DISC


def test_caption_style_change_keeps_story():
    r = interp("Make the captions bigger")
    assert r["status"] == "ready"
    assert r["proposed_spec"]["story"] == STORY


def test_start_trim_shifts_timed_edits_keeps_music_and_reports_what_was_dropped():
    r = interp("Cut the first two seconds.")
    s = r["proposed_spec"]
    st = s["story"]
    assert st["audio"]["music"]["asset_id"] == "ast_music"                     # music survives a timing change
    assert st["zooms"][0]["start"] == 2.0 and st["zooms"][0]["end"] == 4.0     # 4-6 s moves 2 s earlier
    assert "graphics" not in st                                                # the 1-3 s card now starts before the clip: removed ...
    assert [x["t"] for x in st["audio"]["sfx"]] == [18.0]                      # ... like the whoosh at 1 s
    dropped = [c for c in r["changes"] if c["field"] == "story timing"]
    assert dropped and "removed" in dropped[0]["to"]                           # ... and the owner is told, never silently


def test_preserved_list_names_music_only_when_it_is_really_kept():
    r = interp('Change the headline to "Regret what you didn\'t try"')
    assert any("music" in p for p in r["preserved"])
    plain = {k: v for k, v in BASE.items() if k not in ("story",)}
    r2 = interp('Change the headline to "Regret what you didn\'t try"', base=plain)
    assert "story" not in r2["proposed_spec"]
    assert not any("music" in p for p in r2["preserved"])
