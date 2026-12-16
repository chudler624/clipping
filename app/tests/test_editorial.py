"""Claude editorial stage: the answer is checked against the real transcript before anything renders; the hand-off is safe against stale, duplicate, concurrent and invalid submissions."""
import copy, json, sys
from pathlib import Path
import pytest
from backend import editorial as EL, models, production as PR, services as S
from backend.worker import Worker
from conftest import make_mp4

FAKE = [sys.executable, str(Path(__file__).parent / "fake_adapter.py")]
WORDS = ["market", "capital", "venture", "investors", "competitor", "regulators", "antitrust", "platform", "monopoly", "interoperability"]


def lines(n=60):
    """A 60-sentence episode; each sentence has its own vocabulary so headlines can be told apart."""
    out = []
    for k in range(n):
        w = WORDS[k % len(WORDS)]
        out.append({"k": k, "start": k * 5.0, "end": k * 5.0 + 4.6, "speaker": "S1" if k % 7 else "S2", "text": f"The {w} story number {k} is the part nobody explains clearly to investors.", "gap_after_s": 0.4})
    return out


def make_pack(**over):
    pack = {"contract": EL.CONTRACT_IN, "run_id": "run_aaaaaaaaaa", "prompt_version": EL.PROMPT_VERSION,
            "constraints": {"max_clips": 3, "hard_duration_s": [20.0, 60.0], "hard_duration_basis": "production setting chosen by the owner", "preferred_duration_s": [30, 45], "headline": {"options": 5}},
            "transcript": lines(), "local_candidates": [{"id": 7, "start_s": 100.0, "end_s": 140.0, "start_k": 20, "end_k": 27, "heuristic_score": 2.0, "signals": []}],
            "already_produced": [], "music_library": [{"asset_id": "ast_ok", "title": "Calm bed", "mood": "calm", "duration_s": 90}],
            "technique_catalog": {"version": "1.5.1", "techniques": [{"id": "emphasis_push_in", "status": "render_proven", "name": "Push-in", "retired_by_owner": False},
                                                                      {"id": "wide_view", "status": "render_proven", "name": "Wide view", "retired_by_owner": True},
                                                                      {"id": "photo_cutaway", "status": "cataloged", "name": "Photo cutaway", "retired_by_owner": False}]}}
    pack.update(over)
    return pack


def headlines(a, b, k):
    w = WORDS[k % len(WORDS)]
    return [{"text": t, "approach": ap, "evidence_k": [a], "why": "w"} for t, ap in
            [(f"Why nobody explains {w}", "curiosity"), (f"Investors rarely hear this {w} part", "stakes"), (f"The {w} story is missing", "direct_statement"),
             ("Nobody explains it to investors", "contrarian"), (f"A {w} story investors get wrong", "surprising_fact")]]


def clip(rank, a, b, **over):
    c = {"rank": rank, "local_candidate_id": None, "start_k": a, "end_k": b, "payoff_k": b - 1, "trim_start_s": 0.0, "trim_end_s": 0.0,
         "opening_words": f"The {WORDS[a % 10]} story number {a}", "closing_words": "explains clearly to investors.", "first_3s_assessment": "Opens on a concrete claim that stands alone.",
         "cold_viewer_context": "A viewer needs nothing before it.", "main_beat": "the point", "payoff": "The last line delivers the answer to the opening claim.", "hook_rationale": "specific",
         "boundary_uncertainty": "", "proposed_internal_cuts": [], "headlines": headlines(a, b, a), "favorite_index": 0, "emphasis": ["investors"], "caption_fixes": [],
         "edit_notes": [], "music": {"choice": "none", "why": ""}, "compliance_notes": [], "confidence_note": "high"}
    c.update(over)
    return c


def answer(pack, *clips, **over):
    a = {"contract": EL.CONTRACT_OUT, "run_id": pack["run_id"], "pack_sha256": "x" * 64, "model_declared": "sonnet", "clips": list(clips), "fewer_than_max_reason": "only these were strong"}
    a.update(over)
    return a


# ------------------------------------------------------------------------------------------------------------------------ validation
def test_a_sound_answer_is_accepted_and_every_boundary_comes_from_the_transcript():
    pack = make_pack()
    r = EL.validate(pack, answer(pack, clip(1, 20, 27), clip(2, 40, 47)))
    assert r["ok"], r["errors"]
    c1, c2 = r["selection"]["clips"]
    assert (c1["start_k"], c1["end_k"]) == (20, 27) and c1["plan"]["start"] == pytest.approx(99.9, abs=0.01) and 20 <= c1["plan"]["duration"] <= 60
    assert c1["origin"] == "confirmed_local_candidate" and c1["local_candidate_id"] == 7 and c2["origin"] == "outside_shortlist"
    assert len(c1["headline_options"]) == 5 and sum(o["recommended"] for o in c1["headline_options"]) == 1 and c1["headline"] == c1["headline_options"][0]["text"]
    assert c1["emphasis"] == ["investors"]


def test_origin_is_computed_from_the_ranges_not_claimed_by_the_model():
    pack = make_pack()
    r = EL.validate(pack, answer(pack, clip(1, 19, 27, local_candidate_id=None, opening_words="The antitrust story number 19" if False else f"The {WORDS[19 % 10]} story number 19")))
    assert r["ok"], r["errors"]
    assert r["selection"]["clips"][0]["origin"] == "revised_local_candidate"
    pack2 = make_pack(local_candidates=[])
    r2 = EL.validate(pack2, answer(pack2, clip(1, 20, 27, local_candidate_id=7)))
    assert r2["selection"]["clips"][0]["origin"] == "outside_shortlist" and r2["selection"]["clips"][0]["local_candidate_id"] is None


@pytest.mark.parametrize("over,needle", [
    ({"start_k": 500}, "start_k"), ({"end_k": 9999}, "end_k"), ({"payoff_k": 10}, "start_k <= payoff_k"), ({"start_k": "20"}, "whole sentence numbers"),
    ({"opening_words": "Completely invented dialogue here"}, "opening_words"), ({"closing_words": "that never happened at all"}, "closing_words"),
    ({"trim_start_s": 9}, "trim_start_s"), ({"first_3s_assessment": "ok"}, "first_3s_assessment"),
])
def test_invented_or_unsupported_boundaries_and_missing_judgements_are_rejected_with_the_reason(over, needle):
    pack = make_pack()
    r = EL.validate(pack, answer(pack, clip(1, 20, 27, **over)))
    assert not r["ok"] and r["selection"] is None and any(needle in e for e in r["errors"]), r["errors"]


def test_length_is_checked_against_the_hard_range_and_the_owner_preference_is_only_advisory():
    pack = make_pack()
    short = EL.validate(pack, answer(pack, clip(1, 20, 22)))
    assert not short["ok"] and any("hard length range" in e for e in short["errors"])
    pack2 = make_pack(); pack2["constraints"]["preferred_duration_s"] = [45, 60]
    r = EL.validate(pack2, answer(pack2, clip(1, 20, 27)))
    assert r["ok"] and any("owner's 45-60 s preference" in w for w in r["warnings"])


def test_clips_may_not_share_footage_with_each_other_or_with_existing_clips():
    pack = make_pack()
    r = EL.validate(pack, answer(pack, clip(1, 20, 27), clip(2, 22, 29, opening_words=f"The {WORDS[22 % 10]} story number 22")))
    assert not r["ok"] and any("share" in e and "footage" in e for e in r["errors"])
    pack["already_produced"] = [{"clip": "G01", "start_k": 20, "end_k": 27, "start_s": 100.0, "end_s": 140.0}]
    r = EL.validate(pack, answer(pack, clip(1, 21, 28, opening_words=f"The {WORDS[21 % 10]} story number 21")))
    assert not r["ok"] and any("existing G01" in e for e in r["errors"])


def test_exactly_five_distinct_grounded_headlines_are_required():
    pack = make_pack()
    four = clip(1, 20, 27); four["headlines"] = four["headlines"][:4]
    assert any("exactly 5 headlines" in e for e in EL.validate(pack, answer(pack, four))["errors"])
    rewrites = clip(1, 20, 27); rewrites["headlines"] = [{"text": t, "approach": "curiosity", "evidence_k": [20], "why": "w"} for t in
                                                         ["Investors never hear the capital story", "Investors never hear this capital story", "Investors never hear that capital story", "Investors never hear a capital story", "Investors never hear the capital stories"]]
    r = EL.validate(pack, answer(pack, rewrites))
    assert not r["ok"] and any("only" in e and "of 5 headlines passed" in e for e in r["errors"])
    invented = clip(1, 20, 27); invented["headlines"][0]["text"] = "Founder raised $50M in a week"
    ok = EL.validate(pack, answer(pack, invented))
    assert ok["ok"] and ok["selection"]["clips"][0]["headline_rejected"] and any("$50M" in r["text"] for r in ok["selection"]["clips"][0]["headline_rejected"])     # 4 good ones remain; the ungrounded one is stored as rejected


def test_a_failing_favorite_is_replaced_by_the_best_passing_option_and_the_substitution_is_recorded():
    pack = make_pack()
    c = clip(1, 20, 27); c["headlines"][2]["text"] = "Nobody believes this will ever happen to investors again"; c["favorite_index"] = 2         # 'never'/'again' are absolutes the clip does not say? use an uncited line instead
    c["headlines"][2]["evidence_k"] = [3]
    r = EL.validate(pack, answer(pack, c))
    assert r["ok"], r["errors"]
    sel = r["selection"]["clips"][0]
    assert sel["headline_substitution"] and sel["headline_substitution"]["claude_favorite"].startswith("Nobody believes") and sel["headline"] != sel["headline_substitution"]["claude_favorite"]
    assert any("favorite failed" in w for w in r["warnings"])


def test_word_count_is_advisory_but_the_two_line_headline_box_is_a_hard_limit():
    pack = make_pack()
    long9 = clip(1, 20, 27); long9["headlines"][0]["text"] = "Why the story is told the same way here"       # 9 words but only 39 characters: fits two lines of 22, so it is a warning at most
    r = EL.validate(pack, answer(pack, long9))
    assert r["ok"] and r["selection"]["clips"][0]["headline_options"][0]["text"].startswith("Why the story")
    too_long = clip(1, 20, 27); too_long["headlines"][0]["text"] = "Why nobody explains the capital story clearly to investors"           # 58 characters: the renderer would cut it
    r2 = EL.validate(pack, answer(pack, too_long))
    rej = r2["selection"]["clips"][0]["headline_rejected"]
    assert r2["ok"] and rej and "would not fit the headline box" in rej[0]["problems"][0] and "ellipsis" in rej[0]["problems"][0]
    all_long = clip(1, 20, 27)
    for h in all_long["headlines"]: h["text"] = "Why nobody explains the capital story clearly to investors " + h["text"].split()[-1]
    assert not EL.validate(pack, answer(pack, all_long))["ok"]


def test_malformed_answers_never_crash_validation():
    pack = make_pack()
    for bad in (None, [], "text", {"clips": "x"}, {"contract": EL.CONTRACT_OUT, "run_id": "run_aaaaaaaaaa", "clips": [None, 5, {}]}, {"contract": EL.CONTRACT_OUT, "run_id": "run_aaaaaaaaaa", "clips": [{"rank": 1}]}):
        r = EL.validate(pack, bad)
        assert r["ok"] is False and r["errors"]


def test_zero_clips_is_a_legitimate_answer_only_with_a_reason():
    pack = make_pack()
    assert EL.validate(pack, answer(pack, fewer_than_max_reason="nothing here has a payoff"))["ok"]
    assert not EL.validate(pack, answer(pack, fewer_than_max_reason=""))["ok"]
    assert not EL.validate(pack, answer(pack, *[clip(i + 1, 20 + 12 * i, 27 + 12 * i) for i in range(4)]))["ok"]            # above the ceiling


def test_recommendations_are_classified_honestly_and_never_called_applied_unless_they_are():
    pack = make_pack()
    c = clip(1, 20, 27, music={"choice": "asset:ast_ok", "why": "calm"}, edit_notes=[{"technique_id": "emphasis_push_in", "at_k": 24, "why": "stress"}, {"technique_id": "wide_view", "at_k": 22, "why": "x"},
                                                                                        {"technique_id": "photo_cutaway", "at_k": 23, "why": "y"}, {"technique_id": "made_up", "at_k": 23, "why": "z"}],
         proposed_internal_cuts=[{"remove_k": [24], "why": "tangent"}], compliance_notes=["dated reference"], caption_fixes=[{"from": "investors", "to": "Investors"}])
    r = EL.validate(pack, answer(pack, c))
    assert r["ok"], r["errors"]
    by = {(i["kind"], i.get("technique_id") or i.get("asset_id") or i["what"][:12]): i["status"] for i in r["selection"]["clips"][0]["advisory"]}
    assert by[("technique", "emphasis_push_in")] == "awaiting_owner" and by[("technique", "wide_view")] == "unsupported" and by[("technique", "photo_cutaway")] == "unsupported"
    assert by[("technique", "made_up")] == "unsupported" and by[("music", "ast_ok")] == "awaiting_owner" and by[("internal_cut", "Cut sentence")] == "unsupported"
    assert any(i["kind"] == "emphasis" and i["status"] == "applied" for i in r["selection"]["clips"][0]["advisory"])
    c2 = clip(1, 20, 27, music={"choice": "asset:ast_missing", "why": ""})
    assert [i["status"] for i in EL.validate(pack, answer(pack, c2))["selection"]["clips"][0]["advisory"] if i["kind"] == "music"] == ["blocked"]


# ------------------------------------------------------------------------------------------------------------------------ the production flow
PROBE = lambda p: {"duration_s": 300.0, "width": 1920, "height": 1080}
MODELS = ["gpt-oss:20b", "qwen3.5:9b"]
SHARE = {"confirmed": True, "basis": "CC BY 4.0, private local test"}


@pytest.fixture
def world(session, settings, tmp_path):
    settings.adapter_cmd = FAKE
    session.add(models.Campaign(id="cmp_n", key="acme", name="Acme clipping")); session.commit()
    f = tmp_path / "ep.mp4"; make_mp4(f, b"episode bytes")
    src = PR.register_source(session, "cmp_n", str(f), prober=PROBE); PR.authorize_source(session, src.id, "Owner-supplied episode file for this campaign"); session.commit()
    return {"src": src}


def start_claude(session, settings, world, **cfg):
    return PR.start(session, settings, "cmp_n", world["src"].id, {"editorial": "claude", "share_transcript": SHARE, "target_count": 3, **cfg}, installed_models=None)


def drain(w, session):
    while w.tick(): pass
    session.expire_all()


def real_answer(settings, run_id, start_ks=((5, 12), (22, 29))):
    d = EL.editorial_dir(settings, run_id)
    pack = json.loads((d / "input.json").read_text(encoding="utf-8"))
    sha = EL.sha256_text((d / "input.json").read_text(encoding="utf-8"))
    ls = pack["transcript"]
    clips = []
    for i, (a, b) in enumerate(start_ks):
        t = lambda k: ls[k]["text"]
        clips.append({"rank": i + 1, "local_candidate_id": None, "start_k": a, "end_k": b, "payoff_k": b - 1, "trim_start_s": 0.0, "trim_end_s": 0.0,
                      "opening_words": " ".join(t(a).split()[:4]), "closing_words": " ".join(t(b).split()[-3:]), "first_3s_assessment": "Opens on a statement that stands alone.",
                      "cold_viewer_context": "No earlier context needed for this line.", "main_beat": "m", "payoff": "The closing line delivers the point of the opening.", "hook_rationale": "h", "boundary_uncertainty": "",
                      "headlines": [{"text": x, "approach": ap, "evidence_k": [a], "why": "w"} for x, ap in [("Why sentence " + str(a) + " matters", "curiosity"), ("The new episode starts here", "story"),
                                                                                                       ("What the missing part explains", "contrarian"), ("Explaining capital to venture investors", "direct_statement"),
                                                                                                       ("A platform story investors need first", "stakes")]],
                      "favorite_index": 1, "emphasis": [], "caption_fixes": [], "edit_notes": [], "music": {"choice": "none", "why": ""}, "compliance_notes": [], "confidence_note": "c"})
    return {"contract": EL.CONTRACT_OUT, "run_id": run_id, "pack_sha256": sha, "model_declared": "sonnet", "clips": clips, "fewer_than_max_reason": "two strong moments"}, sha


def test_claude_mode_needs_an_explicit_sharing_confirmation_and_never_builds_a_pack_without_it(session, settings, world):
    for bad in ({"share_transcript": None}, {"share_transcript": {"confirmed": False, "basis": "this is fine really"}}, {"share_transcript": {"confirmed": True, "basis": "ok"}}):
        with pytest.raises(PR.ProductionError) as e:
            PR.start(session, settings, "cmp_n", world["src"].id, {"editorial": "claude", **bad}, installed_models=None)
        assert e.value.code == "share_required"
    assert session.query(models.ProductionRun).count() == 0
    with pytest.raises(EL.EditorialError) as e:                                              # even calling the builder directly refuses
        run = PR.start(session, settings, "cmp_n", world["src"].id, {"editorial": "local"}, installed_models=MODELS); session.commit()
        EL.build_pack(session, settings, run)
    assert e.value.code == "share_required"


def test_claude_mode_runs_prepare_then_transcript_then_waits_for_the_owner_without_choosing_anything(session, settings, factory, world):
    run = start_claude(session, settings, world); session.commit()
    assert run.stage == "prepare" and json.loads(run.config_json)["editorial"] == "claude"
    w = Worker(settings, factory)
    drain(w, session)
    run = session.get(models.ProductionRun, run.id)
    assert run.status == EL.AWAITING and run.stage == "editorial"
    jobs = sorted(j.idempotency_key.split(":")[-1] for j in session.query(models.Job).filter(models.Job.idempotency_key.like(f"produce:{run.id}:%")))
    assert jobs == ["prepare", "transcript"]                                                   # no select, no plan: the local editorial models never ran
    assert session.query(models.Clip).count() == 0 and session.query(models.TranscriptLine).filter_by(source_id=world["src"].id).count() == 40
    pack = json.loads((EL.editorial_dir(settings, run.id) / "input.json").read_text(encoding="utf-8"))
    assert pack["transcript"][3]["text"].startswith("This is sentence number 3") and pack["sharing"]["basis"] == SHARE["basis"] and pack["constraints"]["max_clips"] == 3
    assert "path" not in json.dumps(pack["source"]) and "ep.mp4" not in json.dumps(pack)       # text only: no file path, no media
    view = PR.run_view(session, run)
    assert view["status"] == EL.AWAITING and view["editorial"]["command"] == f'/clip-editorial-run {run.id} --data-dir "{settings.data_dir}"' and view["stages"][2]["status"] == "waiting_for_you"
    with pytest.raises(PR.ProductionError):                                                    # a waiting run is not 'failed': resume refuses with a clear reason
        PR.resume(session, run.id)
    with pytest.raises(PR.ProductionError) as e: start_claude(session, settings, world)
    assert "already running" in e.value.message                                               # the waiting run still counts as the campaign's open production


def test_a_valid_answer_continues_the_production_by_itself_and_lands_clips_with_five_headlines_and_provenance(session, settings, factory, world):
    run = start_claude(session, settings, world); session.commit()
    w = Worker(settings, factory); drain(w, session)
    out, sha = real_answer(settings, run.id)
    f = settings.work_dir / "ans.json"; f.write_text(json.dumps(out))
    r = EL.submit(session, settings, run.id, f, "sonnet", duration_s=410.0, tokens=1234); session.commit()
    assert r["status"] == "accepted" and r["clips"] == 2 and r["run_status"] == "queued"
    drain(w, session)
    run = session.get(models.ProductionRun, run.id)
    assert run.status == "completed"
    clips = session.query(models.Clip).order_by(models.Clip.code).all()
    assert [c.code for c in clips] == ["G01", "G02"]                                           # rank order = clip order
    for i, c in enumerate(clips):
        v = S.current_version(session, c.id)
        assert v.headline == "The new episode starts here" and v.spec["start_k"] == (5, 22)[i]
        assert S.approval_state(session, v.id)["state"] == "undecided"
        sets = S.headline_sets(session, c.id)
        assert len(sets) == 1 and len(sets[0]["options"]) == 5 and sum(1 for o in sets[0]["options"] if o["text"] == v.headline) == 1 and "claude-sonnet-5-5" in sets[0]["model"]
        prov = v.meta["provenance"]
        assert prov["selection"]["by"] == "claude" and prov["selection"]["origin"] == "outside_shortlist" and "claude-sonnet-5-5" in prov["selection"]["model_declared"] and prov["selection"]["reported_tokens"] == 1234
        assert prov["boundaries"]["proposed"]["start_k"] == v.spec["start_k"] and v.meta["editorial_notes"]["first_3s_assessment"]
    assert not session.query(models.Job).filter(models.Job.kind == "headlines").count()      # Claude's five replace the local headline job
    assert all(j.priority == 20 for j in session.query(models.Job).filter_by(kind="assess"))
    assert PR.run_view(session, run)["editorial"]["status"] == "validated"


def test_an_invalid_answer_leaves_the_run_waiting_with_the_errors_and_nothing_else_changes(session, settings, factory, world):
    run = start_claude(session, settings, world); session.commit()
    w = Worker(settings, factory); drain(w, session)
    out, sha = real_answer(settings, run.id)
    out["clips"][0]["opening_words"] = "Invented words nobody said"
    f = settings.work_dir / "bad.json"; f.write_text(json.dumps(out))
    r = EL.submit(session, settings, run.id, f, "sonnet"); session.commit()
    assert r["status"] == "rejected" and any("opening_words" in e for e in r["errors"])
    run = session.get(models.ProductionRun, run.id)
    assert run.status == EL.AWAITING and session.query(models.Clip).count() == 0
    again = EL.submit(session, settings, run.id, f, "sonnet"); session.commit()                  # the same bad file again: the earlier outcome, not a second attempt
    assert again["status"] == "rejected" and again["duplicate"] is True
    assert len(EL.editorial_state(json.loads(session.get(models.ProductionRun, run.id).result_json))["attempts"]) == 1
    out2, _ = real_answer(settings, run.id)
    g = settings.work_dir / "good.json"; g.write_text(json.dumps(out2))
    assert EL.submit(session, settings, run.id, g, "opus")["status"] == "accepted"; session.commit()
    st = EL.editorial_state(json.loads(session.get(models.ProductionRun, run.id).result_json))
    assert [a["valid"] for a in st["attempts"]] == [False, True] and st["attempts"][1]["model_alias"] == "opus" and "claude-opus-5-5" in st["attempts"][1]["model_declared"]


def test_stale_wrong_and_garbled_submissions_are_refused_safely(session, settings, factory, world):
    run = start_claude(session, settings, world); session.commit()
    w = Worker(settings, factory); drain(w, session)
    out, sha = real_answer(settings, run.id)
    out["pack_sha256"] = "0" * 64                                                               # written for an older pack
    f = settings.work_dir / "stale.json"; f.write_text(json.dumps(out))
    r = EL.submit(session, settings, run.id, f, "sonnet"); session.commit()
    assert r["status"] == "rejected" and "older pack" in r["errors"][0]
    g = settings.work_dir / "garbled.json"; g.write_text("{not json")
    assert EL.submit(session, settings, run.id, g, "sonnet")["status"] == "rejected"; session.commit()
    with pytest.raises(EL.EditorialError) as e: EL.submit(session, settings, run.id, g, "gpt")
    assert e.value.code == "bad_model"
    with pytest.raises(EL.EditorialError) as e: EL.submit(session, settings, "run_0000000000", g, "sonnet")
    assert e.value.code == "not_found"
    assert session.get(models.ProductionRun, run.id).status == EL.AWAITING


def test_two_submissions_at_once_cannot_both_win_and_a_repeat_after_acceptance_is_harmless(session, settings, factory, world):
    run = start_claude(session, settings, world); session.commit()
    w = Worker(settings, factory); drain(w, session)
    out, sha = real_answer(settings, run.id)
    f = settings.work_dir / "ans.json"; f.write_text(json.dumps(out))
    assert EL._claim(session, run.id) is True                                                    # one submission is mid-check ...
    session.commit()
    with pytest.raises(EL.EditorialError) as e: EL.submit(session, settings, run.id, f, "sonnet")   # ... a second one is told so and changes nothing
    assert e.value.code == "not_awaiting" and "checked right now" in e.value.message or "validating" in e.value.message
    session.execute(models.ProductionRun.__table__.update().where(models.ProductionRun.id == run.id).values(status=EL.AWAITING)); session.commit(); session.expire_all()
    assert EL.submit(session, settings, run.id, f, "sonnet")["status"] == "accepted"; session.commit()
    again = EL.submit(session, settings, run.id, f, "sonnet")
    assert again["status"] == "already_accepted"
    drain(w, session)
    assert session.query(models.Clip).count() == 2                                               # the repeat created nothing


def test_a_stale_validating_claim_from_a_dead_session_is_released(session, settings, factory, world):
    run = start_claude(session, settings, world); session.commit()
    w = Worker(settings, factory); drain(w, session)
    assert EL._claim(session, run.id); session.commit()
    st = EL.editorial_state(json.loads(session.get(models.ProductionRun, run.id).result_json))
    r = session.get(models.ProductionRun, run.id)
    EL.put_editorial_state(r, validating_since="2020-01-01T00:00:00"); session.commit()
    out, sha = real_answer(settings, run.id)
    f = settings.work_dir / "ans.json"; f.write_text(json.dumps(out))
    assert EL.submit(session, settings, run.id, f, "sonnet")["status"] == "accepted"


def test_the_pack_and_the_reuse_key_ignore_visual_changes_but_follow_editorial_ones(session, settings, factory, world):
    run = start_claude(session, settings, world, brand="serhant-v4"); session.commit()
    w = Worker(settings, factory); drain(w, session)
    pack = json.loads((EL.editorial_dir(settings, run.id) / "input.json").read_text(encoding="utf-8"))
    k1 = EL.reuse_key(pack)
    p2 = copy.deepcopy(pack); p2["render_context"]["brand"] = "business-tech-v1"; p2["run_id"] = "run_bbbbbbbbbb"; p2["music_library"] = []
    assert EL.reuse_key(p2) == k1                                                              # a brand, run id or music-list change never asks Claude again
    p3 = copy.deepcopy(pack); p3["transcript"][3]["text"] += " changed"
    p4 = copy.deepcopy(pack); p4["owner_direction"] = "something else"
    p5 = copy.deepcopy(pack); p5["campaign"]["stated_requirements"]["duration_max_s"] = 45
    assert len({k1, EL.reuse_key(p3), EL.reuse_key(p4), EL.reuse_key(p5)}) == 4                # transcript, direction and a substantive requirement each invalidate


def test_an_accepted_answer_is_offered_again_for_the_same_footage_but_only_applied_on_request_and_revalidated(session, settings, factory, world):
    r1 = start_claude(session, settings, world); session.commit()
    w = Worker(settings, factory); drain(w, session)
    out, _ = real_answer(settings, r1.id)
    f = settings.work_dir / "ans.json"; f.write_text(json.dumps(out))
    assert EL.submit(session, settings, r1.id, f, "sonnet")["status"] == "accepted"; session.commit()
    PR.cancel(session, r1.id); session.commit()                                                # the owner cancelled before any clip was made: the answer is still good
    assert session.query(models.Clip).count() == 0
    r2 = start_claude(session, settings, world, label="again"); session.commit()
    drain(w, session)
    run2 = session.get(models.ProductionRun, r2.id)
    assert run2.status == EL.AWAITING and EL.find_reusable(session, run2)["run_id"] == r1.id
    assert EL.view(run2)["accepted_attempt"] is None and session.query(models.Clip).count() == 0     # offered, never applied silently
    res = EL.reuse(session, settings, r2.id); session.commit()
    assert res["status"] == "accepted" and res["clips"] == 2
    att = EL.editorial_state(json.loads(session.get(models.ProductionRun, r2.id).result_json))["attempts"][0]
    assert att["reused_from"]["run_id"] == r1.id and att["valid"]
    drain(w, session)
    assert session.query(models.Clip).count() == 2
    v = S.current_version(session, session.query(models.Clip).first().id)
    assert v.meta["provenance"]["selection"]["reused_from"]["run_id"] == r1.id                  # the provenance says the answer was reused, not freshly made


def test_once_clips_exist_the_same_footage_asks_claude_again_because_the_moments_are_taken(session, settings, factory, world):
    r1 = start_claude(session, settings, world); session.commit()
    w = Worker(settings, factory); drain(w, session)
    out, _ = real_answer(settings, r1.id)
    f = settings.work_dir / "ans.json"; f.write_text(json.dumps(out))
    EL.submit(session, settings, r1.id, f, "sonnet"); session.commit(); drain(w, session)
    r2 = start_claude(session, settings, world, label="again"); session.commit(); drain(w, session)
    run2 = session.get(models.ProductionRun, r2.id)
    assert run2.status == EL.AWAITING and EL.find_reusable(session, run2) is None
    pack = json.loads((EL.editorial_dir(settings, r2.id) / "input.json").read_text(encoding="utf-8"))
    assert [p["clip"] for p in pack["already_produced"]] == ["G01", "G02"]


def test_switching_to_local_editorial_is_an_explicit_owner_choice_and_relabels_the_run(session, settings, factory, world):
    run = start_claude(session, settings, world); session.commit()
    w = Worker(settings, factory); drain(w, session)
    PR.use_local_editorial(session, run.id); session.commit()
    run = session.get(models.ProductionRun, run.id)
    cfg = json.loads(run.config_json)
    assert cfg["editorial"] == "local" and "share_transcript" not in cfg and run.stage == "select" and run.status == "queued"
    assert json.loads(run.result_json)["history"][-1]["event"] == "switched_to_local_editorial"
    drain(w, session)
    assert session.get(models.ProductionRun, run.id).status == "completed"
    v = S.current_version(session, session.query(models.Clip).first().id)
    assert v.meta["provenance"]["selection"]["by"] == "local"                                  # never labelled Claude
    with pytest.raises(PR.ProductionError): PR.use_local_editorial(session, run.id)           # only while waiting for Claude


def test_the_start_endpoint_passes_the_claude_choice_and_sharing_confirmation_through(tmp_path):
    import sys as _s
    from fastapi.testclient import TestClient
    from backend.main import create_app
    from backend.security import COOKIE
    from backend.settings import Settings
    st = Settings(data_dir=tmp_path / "d"); st.ensure_dirs(); st.adapter_cmd = FAKE
    a = create_app(st)
    a.state.prober = PROBE; a.state.installed_models = lambda: []
    with a.state.factory() as s:
        s.add(models.Campaign(id="cmp_n", key="acme", name="Acme")); s.commit()
    f = tmp_path / "ep.mp4"; make_mp4(f, b"bytes")
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    H = {"x-clipops": "1"}
    sid = c.post("/api/campaigns/cmp_n/sources", headers=H, json={"path": str(f)}).json()["id"]
    c.post(f"/api/sources/{sid}/authorize", headers=H, json={"note": "Owner supplied this file for the campaign"})
    bad = c.post("/api/campaigns/cmp_n/productions", headers=H, json={"source_id": sid, "editorial": "claude"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "share_required"
    ok = c.post("/api/campaigns/cmp_n/productions", headers=H, json={"source_id": sid, "editorial": "claude", "share_transcript": SHARE})
    assert ok.status_code == 201, ok.text
    assert ok.json()["config"]["editorial"] == "claude" and ok.json()["config"]["brand"] == "business-tech-v1" and ok.json()["stages"][2]["id"] == "editorial"


def test_the_pilot_report_keeps_machine_time_apart_and_never_invents_owner_numbers(session, settings, factory, world):
    run = start_claude(session, settings, world); session.commit()
    w = Worker(settings, factory); drain(w, session)
    out, _ = real_answer(settings, run.id)
    f = settings.work_dir / "ans.json"; f.write_text(json.dumps(out))
    EL.submit(session, settings, run.id, f, "sonnet", duration_s=100.0, tokens=5000); session.commit(); drain(w, session)
    text = EL.report(session, run.id)
    assert "editorial **claude**" in text and "FIRST playable draft" in text and "rendered and registered 2" in text and "5000 tokens" in text
    assert "owner hands-on minutes: unknown" in text and "clips approved: 0 of 2" in text and "prepared=" in text
    assert EL.report(session, "run_0000000000").startswith("No production")
