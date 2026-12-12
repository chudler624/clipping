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
    key = json.loads(R.key_path(out).read_text())
    assert len(key["clips"]) == 2 and (out / "index.html").exists()


def write_selection(root, ep, arm, model, n_picks, k=5, mock=False, ok=True):
    d = root / ep / arm
    d.mkdir(parents=True, exist_ok=True)
    (d / f"selection_{arm}.json").write_text(json.dumps({
        "arm": arm, "ok": ok, "picks": [{"id": i} for i in range(n_picks)],
        "settings": {"model": model, "mock_premium": mock, "k": k, "shortfall": k - n_picks}}))


def test_arm_report_flags_shortages_and_mock_arms(tmp_path):
    write_selection(tmp_path, "e1", "A", "random", 5)
    write_selection(tmp_path, "e1", "D", "gpt-oss:20b", 4)
    write_selection(tmp_path, "e1", "E", "mock-premium", 5, mock=True)
    rep = ER.arm_report(tmp_path, ["e1"], ["A", "D", "E", "F"], k=5)
    by = {(r["episode"], r["arm"]): r for r in rep}
    assert by[("e1", "D")]["picks"] == 4 and by[("e1", "D")]["shortfall"] == 1
    assert by[("e1", "E")]["mock"] is True and by[("e1", "E")]["model"] == "mock-premium"
    assert by[("e1", "A")]["shortfall"] == 0
    assert by[("e1", "F")]["status"] == "no selection file"


def test_build_writes_arm_meta_into_the_key_not_the_rater_folder(tmp_path):
    root = make_root(tmp_path / "root", {("e1", "A"): [(10.0, 50.0)], ("e1", "E"): [(100.0, 140.0)]})
    write_selection(root, "e1", "A", "random", 1, k=1)
    write_selection(root, "e1", "E", "mock-premium", 1, k=1, mock=True)
    out = tmp_path / "session"
    ER.main(["build", "--root", str(root), "--episodes", "e1", "--arms", "A,E", "--out", str(out), "--k", "1"])
    key = json.loads(R.key_path(out).read_text())
    assert key["arm_meta"]["E"]["mock"] is True and key["arm_meta"]["A"]["mock"] is False
    assert not list(out.glob("*.json"))


def test_score_report_marks_comparisons_with_a_mock_arm_as_invalid():
    key = {"clips": {}, "order": [], "arm_meta": {"E": {"mock": True, "model": "mock-premium"}, "A": {"mock": False, "model": "random"}}}
    md = ER.score_report(key, [], [("E", "A"), ("D", "A")])
    assert "MOCK ARM" in md and "not a Sonnet result" in md
    line = next(x for x in md.splitlines() if x.startswith("- **E vs A**"))
    assert "INVALID" in line
    assert "INVALID" not in next(x for x in md.splitlines() if x.startswith("- **D vs A**"))
