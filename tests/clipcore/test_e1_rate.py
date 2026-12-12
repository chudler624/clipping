import json
from pathlib import Path

from clipcore import e1_rate as ER
from clipcore import rating as R


def make_root(tmp_path, spec):
    """spec: {(episode, arm): [(start, end), ...]} -> writes moments_<arm>.json, ep/clips.json and dummy clip files."""
    for (ep, arm), moments in spec.items():
        d = tmp_path / ep / arm
        (d / "ep" / "clips").mkdir(parents=True)
        (d / f"moments_{arm}.json").write_text(json.dumps([{"start": s, "end": e, "title": "t"} for s, e in moments]))
        clips = []
        for i, (s, e) in enumerate(moments):
            f = d / "ep" / "clips" / f"{i + 1:02d}_x.mp4"
            f.write_bytes(b"v")
            clips.append({"start": s - 0.3, "end": e + 0.5, "file": f"clips/{f.name}"})   # Clipsmith snaps +-0.5 s
        (d / "ep" / "clips.json").write_text(json.dumps({"clips": clips}))
    return tmp_path


def test_shared_moments_are_one_clip_credited_to_every_arm(tmp_path):
    root = make_root(tmp_path, {("e1", "A"): [(10.0, 50.0), (100.0, 140.0)], ("e1", "D"): [(10.0, 50.0), (200.0, 240.0)]})
    clips = ER.collect_clips(root, ["e1"], ["A", "D"])
    by_start = {round(c.start): c for c in clips}
    assert len(clips) == 3 and sorted(by_start[10].arms) == ["A", "D"] and by_start[100].arms == ["A"]
    assert by_start[200].arms == ["D"]


def test_close_but_not_identical_external_moments_are_merged(tmp_path):
    root = make_root(tmp_path, {("e1", "D"): [(10.0, 50.0)], ("e1", "B"): [(11.0, 50.8)]})
    clips = ER.collect_clips(root, ["e1"], ["D", "B"])
    assert len(clips) == 1 and sorted(clips[0].arms) == ["B", "D"]


def test_moment_without_a_rendered_clip_is_reported_not_silently_dropped(tmp_path):
    root = make_root(tmp_path, {("e1", "A"): [(10.0, 50.0), (100.0, 140.0)]})
    (root / "e1" / "A" / "ep" / "clips.json").write_text(json.dumps({"clips": json.loads(
        (root / "e1" / "A" / "ep" / "clips.json").read_text())["clips"][:1]}))
    clips, missing = ER.collect_clips(root, ["e1"], ["A"], report_missing=True)
    assert len(clips) == 1 and missing == [("e1", "A", 100.0)]


def test_score_report_labels_pilot_and_lists_comparisons(tmp_path):
    key = {"clips": {}, "order": []}
    ratings = {"rater": "r1", "ratings": []}
    n = 0
    for ep in ("e1", "e2", "e3"):
        for arm, base in (("D", 5.5), ("A", 3.5)):
            for i in range(5):
                n += 1
                cid = f"c{n:03d}"
                key["clips"][cid] = {"moment": f"{ep}-{arm}-{i}", "episode": ep, "arms": [arm]}
                ratings["ratings"].append({"clip": cid, "overall": round(base + (i % 3) * 0.1)})
    md = ER.score_report(key, [ratings], comparisons=[("D", "A")], n_boot=200, seed=1)
    assert "D vs A" in md and "pilot" in md and "3 episodes" in md and "win share" in md.lower()


def test_cli_build_writes_session_and_key(tmp_path):
    root = make_root(tmp_path / "root", {("e1", "A"): [(10.0, 50.0)], ("e1", "D"): [(100.0, 140.0)]})
    out = tmp_path / "session"
    ER.main(["build", "--root", str(root), "--episodes", "e1", "--arms", "A,D", "--out", str(out), "--seed", "1"])
    key = json.loads((out / "key.json").read_text())
    assert len(key["clips"]) == 2 and (out / "index.html").exists()
