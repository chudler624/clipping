import shutil
import subprocess
from pathlib import Path

import pytest

from backend import story_verify as V
from engine_adapter.profiles import CLIPSMITH_ROOT

FORK_PY = CLIPSMITH_ROOT / ".venv" / "Scripts" / "python.exe"


def edit(i, tid, a, b):
    return {"edit_id": i, "technique_id": tid, "start_s": a, "end_s": b}


def fake(rows):
    """probe returning per-time records: rows(t) -> dict of overrides."""
    def probe(parent, child, times):
        return [{"t": t, "mean_diff": 0.5, "changed": 0.0, "bbox": None, "changed_in_face": 0.0, "faces": [], **rows(t)} for t in times]
    return probe


def test_a_chip_that_shows_and_stays_off_the_face_is_verified():
    ed = [edit("e1", "stat_chip", 2.8, 5.4)]
    p = fake(lambda t: {"changed": 0.01, "faces": [{"x": .3, "y": .36, "w": .4, "h": .25}]} if 2.8 < t < 5.4 else {})
    r = V.verify_edits(Path("a"), Path("b"), ed, 20.0, probe=p)
    assert r["all_verified"] is True and r["edits"][0]["verified"] is True and r["edits"][0]["face_frames"] >= 2


def test_a_chip_that_covers_the_face_fails_and_says_so():
    ed = [edit("e1", "stat_chip", 2.8, 5.4)]
    p = fake(lambda t: {"changed": 0.02, "changed_in_face": 0.4, "faces": [{"x": .3, "y": .36, "w": .4, "h": .25}]} if 2.8 < t < 5.4 else {})
    r = V.verify_edits(Path("a"), Path("b"), ed, 20.0, probe=p)
    assert r["edits"][0]["verified"] is False and "covers the speaker's face" in r["edits"][0]["reason"] and r["all_verified"] is False


def test_an_overlay_that_never_appears_fails():
    r = V.verify_edits(Path("a"), Path("b"), [edit("e1", "stat_chip", 2.8, 5.4)], 20.0, probe=fake(lambda t: {}))
    assert r["edits"][0]["verified"] is False and "not visible" in r["edits"][0]["reason"]


def test_a_change_just_outside_the_window_fails_the_edit():
    ed = [edit("e1", "emphasis_push_in", 5.0, 7.0)]
    p = fake(lambda t: {"changed": 0.2, "mean_diff": 9.0} if t > 7.2 else ({"changed": 0.2} if 5 < t < 7 else {}))
    r = V.verify_edits(Path("a"), Path("b"), ed, 20.0, probe=p)
    assert r["edits"][0]["verified"] is False and "outside the edit window" in r["edits"][0]["reason"]


def test_a_wide_view_must_change_most_of_the_picture():
    ed = [edit("e1", "wide_view", 6.0, 8.0)]
    assert V.verify_edits(Path("a"), Path("b"), ed, 20.0, probe=fake(lambda t: {"changed": 0.6} if 6 < t < 8 else {}))["edits"][0]["verified"] is True
    assert V.verify_edits(Path("a"), Path("b"), ed, 20.0, probe=fake(lambda t: {"changed": 0.05} if 6 < t < 8 else {}))["edits"][0]["verified"] is False


def test_a_missing_frame_comparer_leaves_edits_unchecked_not_passed():
    def boom(*a, **k):
        raise RuntimeError("no OpenCV")
    r = V.verify_edits(Path("a"), Path("b"), [edit("e1", "stat_chip", 2, 4)], 20.0, probe=boom)
    assert r["edits"][0]["verified"] is None and r["all_verified"] is None and "not checked" in r["edits"][0]["reason"]


def test_neighbouring_edit_windows_are_not_used_as_the_unchanged_reference():
    eds = [edit("e1", "emphasis_push_in", 5.0, 7.0), edit("e2", "stat_chip", 7.2, 9.0)]
    seen = []
    def probe(parent, child, times):
        seen.extend(times)
        return [{"t": t, "mean_diff": 0.5, "changed": 0.2, "bbox": None, "changed_in_face": 0.0, "faces": []} for t in times]
    V.verify_edits(Path("a"), Path("b"), eds, 20.0, probe=probe)
    assert 7.4 not in seen and 6.6 not in seen                                # those moments sit inside the other edit's window


def test_annotate_fills_verified_without_touching_stored_edits():
    stored = [{"edit_id": "e1", "technique_id": "stat_chip", "verified": None}]
    v = {"edits": [{"edit_id": "e1", "verified": True, "reason": "ok"}]}
    out = V.annotate(stored, v)
    assert out[0]["verified"] is True and stored[0]["verified"] is None


@pytest.mark.skipif(not FORK_PY.is_file() or not shutil.which("ffmpeg"), reason="needs the renderer fork's Python and ffmpeg")
def test_the_real_frame_comparer_sees_a_box_drawn_in_the_child_and_nothing_elsewhere(tmp_path):
    parent, child = tmp_path / "p.mp4", tmp_path / "c.mp4"
    base = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x303840:s=216x384:r=30:d=4"]
    subprocess.run([*base, "-pix_fmt", "yuv420p", str(parent)], check=True)
    subprocess.run([*base, "-vf", "drawbox=x=20:y=150:w=40:h=20:color=white:t=fill:enable='between(t,1,3)'", "-pix_fmt", "yuv420p", str(child)], check=True)
    rows = V.run_probe(parent, child, [0.5, 2.0, 3.5])
    assert rows[0]["changed"] < 0.001 and rows[2]["changed"] < 0.001
    assert 0.005 < rows[1]["changed"] < 0.05 and rows[1]["bbox"]["x"] < 0.2 and rows[1]["changed_in_face"] == 0.0
    r = V.verify_edits(parent, child, [edit("e1", "stat_chip", 1.0, 3.0)], 4.0)
    assert r["edits"][0]["verified"] is True, r
