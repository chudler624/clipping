import json
import random
from pathlib import Path

import pytest

from clipcore import rating as R
from clipcore.rating import PairItem, SessionClip


def make_clips(tmp_path, episodes=("ep1", "ep2"), arms=("A", "D"), per_arm=3):
    clips = []
    for ep in episodes:
        for arm in arms:
            for i in range(per_arm):
                f = tmp_path / "src" / f"Sample clip {ep} {arm} {i} é.mp4"     # spaces and non-ASCII on purpose
                f.parent.mkdir(exist_ok=True)
                f.write_bytes(b"video")
                clips.append(SessionClip(moment=f"{ep}-{arm}-{i}", episode=ep, arms=[arm], path=f))
    return clips


def test_page_hides_arms_episodes_and_original_filenames(tmp_path):
    clips = make_clips(tmp_path)
    out = tmp_path / "session"
    index = R.build_session(clips, out, seed=1)
    html = index.read_text(encoding="utf-8")
    assert "<video" in html and "Export results" in html
    assert "Sample clip" not in html and "ep1" not in html and "é" not in html
    assert "gptoss" not in html and ">A<" not in html
    key = json.loads(R.key_path(out).read_text())
    assert len(key["clips"]) >= len(clips) and all(v["arms"] for v in key["clips"].values())
    assert sorted(p.name for p in out.glob("c*.mp4"))[0].startswith("c")


def test_session_is_shuffled_deterministically_and_repeats_are_ten_percent(tmp_path):
    clips = make_clips(tmp_path, per_arm=5)               # 20 clips -> 2 repeats
    a = json.loads(R.key_path(R.build_session(clips, tmp_path / "s1", seed=7).parent).read_text())
    b = json.loads(R.key_path(R.build_session(clips, tmp_path / "s2", seed=7).parent).read_text())
    assert list(a["clips"]) == list(b["clips"]) and a["order"] == b["order"]
    assert sum(1 for v in a["clips"].values() if v.get("repeat_of")) == 2
    assert len(a["order"]) == 22


def rate(rater, scores):
    return {"rater": rater, "ratings": [{"clip": c, "overall": s} for c, s in scores.items()]}


KEY = {"clips": {
    "c1": {"moment": "m1", "episode": "e1", "arms": ["A"]}, "c2": {"moment": "m2", "episode": "e1", "arms": ["D"]},
    "c3": {"moment": "m3", "episode": "e1", "arms": ["A", "D"]},                       # a moment picked by two arms
    "c4": {"moment": "m1", "episode": "e1", "arms": ["A"], "repeat_of": "c1"}}}


def test_shared_moment_is_rated_once_and_credited_to_each_arm():
    scores = R.clip_scores([rate("r1", {"c1": 4, "c2": 6, "c3": 5, "c4": 4})], KEY)
    assert set(scores) == {"c1", "c2", "c3"}                  # repeats are not separate observations
    by = R.episode_arm_scores(scores, KEY)
    assert by["e1"]["A"] == [4.0, 5.0] and by["e1"]["D"] == [6.0, 5.0]


def test_scores_average_over_raters_so_the_clip_is_the_unit():
    s = R.clip_scores([rate("r1", {"c1": 4, "c2": 6, "c3": 5}), rate("r2", {"c1": 6, "c2": 6, "c3": 3})], KEY)
    assert s["c1"] == 5.0 and s["c3"] == 4.0


def test_incomplete_raters_are_reported():
    assert R.incomplete_raters([rate("r1", {"c1": 4}), rate("r2", {"c1": 4, "c2": 5, "c3": 6})], KEY) == {
        "r1": ["c2", "c3"]}


def test_win_share_excludes_ties():
    assert R.win_counts([5, 5, 3], [3, 5]) == (2, 1, 3)       # wins, losses, ties over all x-y pairs
    assert R.win_share(3, 1) == 0.75 and R.win_share(0, 0) is None


def test_wilson_known_value():
    lo, hi = R.wilson(20, 30)
    assert lo == pytest.approx(0.488, abs=0.001) and hi == pytest.approx(0.808, abs=0.001)


def by_episode(n_ep, x_mean, y_mean, per_arm=5, sd=0.6, seed=0):
    rng = random.Random(seed)
    return {f"e{i}": {"X": [round(rng.gauss(x_mean, sd), 2) for _ in range(per_arm)],
                      "Y": [round(rng.gauss(y_mean, sd), 2) for _ in range(per_arm)]} for i in range(n_ep)}


def test_cluster_bootstrap_is_deterministic_for_a_seed():
    b = by_episode(6, 5.5, 4.0)
    assert R.cluster_bootstrap_ci(b, "X", "Y", n_boot=300, seed=3) == R.cluster_bootstrap_ci(b, "X", "Y", n_boot=300, seed=3)


def test_cluster_ci_is_wider_than_naive_pair_ci_when_episodes_differ():
    b = {"e1": {"X": [6, 6, 5, 6, 6], "Y": [5, 4, 5, 5, 4]}, "e2": {"X": [3, 2, 3, 3, 2], "Y": [4, 4, 5, 4, 5]},
         "e3": {"X": [6, 5, 6, 6, 6], "Y": [3, 4, 3, 4, 3]}}
    res = R.compare(b, "X", "Y", n_boot=500, seed=1)
    naive = R.wilson(res.wins, res.wins + res.losses)
    assert (res.ci_high - res.ci_low) > (naive[1] - naive[0])


def test_status_is_pilot_with_too_few_episodes_even_when_effect_is_large():
    res = R.compare(by_episode(3, 6.0, 3.0), "X", "Y", n_boot=500, seed=1)
    assert res.win_share > 0.9 and res.status == "pilot" and res.n_episodes == 3


def test_status_pass_with_enough_episodes_and_a_clear_effect():
    res = R.compare(by_episode(6, 6.0, 3.5), "X", "Y", n_boot=500, seed=1)
    assert res.status == "pass" and res.ci_low > 0.5 and res.decided >= 30


def test_status_inconclusive_when_ci_straddles_half_with_enough_episodes():
    res = R.compare(by_episode(6, 4.6, 4.5, sd=1.0), "X", "Y", n_boot=500, seed=1)
    assert res.status == "inconclusive"


def test_status_fail_when_ci_entirely_below_half():
    res = R.compare(by_episode(6, 3.0, 6.0), "X", "Y", n_boot=500, seed=1)
    assert res.status == "fail"


def test_spearman_known_values_with_ties():
    assert R.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert R.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert R.spearman([1, 2, 2, 4], [1, 2, 2, 4]) == pytest.approx(1.0)
    assert R.spearman([1, 1, 1], [1, 2, 3]) is None


def test_rater_consistency_uses_repeats_within_one_point():
    res = [rate("r1", {"c1": 4, "c4": 5}), rate("r2", {"c1": 2, "c4": 6})]
    assert R.rater_consistency(res, KEY) == 0.5               # r1 within 1, r2 not


def test_pair_preferences_average_raters_and_bootstrap_over_pairs():
    results = [{"rater": "r1", "choices": [{"pair": "p1", "choice": "left"}, {"pair": "p2", "choice": "right"},
                                           {"pair": "p3", "choice": "tie"}]},
               {"rater": "r2", "choices": [{"pair": "p1", "choice": "left"}, {"pair": "p2", "choice": "left"},
                                           {"pair": "p3", "choice": "tie"}]}]
    pairkey = {"pairs": {"p1": {"left": "ours", "right": "opus"}, "p2": {"left": "opus", "right": "ours"},
                         "p3": {"left": "ours", "right": "opus"}}}
    prefs = R.pair_preferences(results, pairkey, "ours")
    assert prefs == {"p1": 1.0, "p2": 0.5, "p3": 0.5}            # share of raters preferring 'ours'; tie = 0.5
    lo, hi = R.bootstrap_mean_ci(list(prefs.values()), n_boot=200, seed=1)
    assert 0 <= lo <= hi <= 1


def test_pair_session_hides_which_side_is_which(tmp_path):
    a, b = tmp_path / "ours.mp4", tmp_path / "opus.mp4"
    a.write_bytes(b"1"); b.write_bytes(b"2")
    items = [PairItem("p1", "ours", "opus", a, b), PairItem("p2", "ours", "opus", a, b)]
    out = tmp_path / "pairs"
    html = R.build_pair_session(items, out, seed=2).read_text(encoding="utf-8")
    key = json.loads(R.key_path(out).read_text())
    assert "ours" not in html and "opus" not in html and set(key["pairs"]) == {"p1", "p2"}
    assert all(set(v) == {"left", "right"} for v in key["pairs"].values())


# ---- review fix #1: sessions/raters must not share browser storage -----------------------------------------------
def test_each_session_has_its_own_storage_id_and_the_page_scopes_storage_by_session_and_rater(tmp_path):
    (tmp_path / "x").mkdir(); (tmp_path / "y").mkdir()
    a = R.build_session(make_clips(tmp_path / "x"), tmp_path / "s1", seed=1)
    b = R.build_session(make_clips(tmp_path / "y", per_arm=2), tmp_path / "s2", seed=2)
    ka, kb = json.loads(R.key_path(a.parent).read_text()), json.loads(R.key_path(b.parent).read_text())
    assert ka["session_id"] != kb["session_id"] and len(ka["session_id"]) >= 8
    html = a.read_text(encoding="utf-8")
    assert ka["session_id"] in html and "'ratings:'+SID+':'+" in html.replace('"', "'")
    assert 'id="start"' in html and "ORDER.includes" in html          # rater must start explicitly; export filtered


def test_pair_session_is_scoped_the_same_way(tmp_path):
    a, b = tmp_path / "ours.mp4", tmp_path / "opus.mp4"
    a.write_bytes(b"1"); b.write_bytes(b"2")
    idx = R.build_pair_session([PairItem("p001", "ours", "opus", a, b)], tmp_path / "p", seed=2)
    html = idx.read_text(encoding="utf-8")
    key = json.loads(R.key_path(idx.parent).read_text())
    assert key["session_id"] in html and 'id="start"' in html and "choices:" in html.replace('"', "'")


def test_scoring_rejects_exports_from_a_different_session():
    key = dict(KEY, session_id="abc12345")
    with pytest.raises(ValueError, match="session"):
        R.clip_scores([{"rater": "r1", "session": "zzz99999", "ratings": []}], key)


def test_scoring_rejects_duplicate_or_anonymous_rater_names():
    key = dict(KEY, session_id="abc12345")
    ok = {"session": "abc12345", "ratings": []}
    with pytest.raises(ValueError, match="rater"):
        R.clip_scores([dict(ok, rater="anonymous")], key)
    with pytest.raises(ValueError, match="rater"):
        R.clip_scores([dict(ok, rater="sam"), dict(ok, rater="Sam")], key)


def test_answer_key_is_never_inside_the_folder_given_to_raters(tmp_path):
    clips = []
    for i, arms in enumerate((["A"], ["D", "E"])):
        f = tmp_path / f"src{i}.mp4"
        f.write_bytes(b"v")
        clips.append(R.SessionClip(f"m{i}", "e1", arms, f, start=float(i)))
    idx = R.build_session(clips, tmp_path / "s", seed=3)
    folder = idx.parent
    assert not (folder / "key.json").exists()
    assert R.key_path(folder).exists() and R.key_path(folder).parent == folder.parent
    assert not list(folder.glob("*.json"))  # the only files raters can open are the page and neutral clip names
    html = idx.read_text(encoding="utf-8")
    assert "key.json" not in html and ".key" not in html and "m0" not in html and "e1" not in html


def test_pair_session_key_is_also_outside_the_rater_folder(tmp_path):
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    a.write_bytes(b"1")
    b.write_bytes(b"2")
    idx = R.build_pair_session([R.PairItem("p1", "D", "A", a, b)], tmp_path / "ps", seed=1)
    assert not (idx.parent / "key.json").exists() and R.key_path(idx.parent).exists()
