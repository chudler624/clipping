"""End to end (fake adapter, fake model): 'make a better headline' -> three options -> the owner chooses -> a real new version -> independent approval."""
import json, sys
from pathlib import Path
import pytest
from backend import models, services as S
from backend.worker import Worker

FAKE = [sys.executable, str(Path(__file__).parent / "fake_adapter.py")]


def opt(text, approach, ev):
    return {"text": text, "approach": approach, "evidence_lines": list(ev), "why": "because", "claims": []}


ANSWER = {"payoff_line": 5, "payoff": "regret comes from what you never tried", "options": [
    opt("You'll regret what you never tried", "story", (5,)), opt("Spend three years in each specialty", "specific_result", (3,)),
    opt("The advice that beats any degree", "practical", (3, 5)), opt("Why surgeons rotate before choosing", "contrarian", (1, 2))]}


@pytest.fixture
def worker(settings, factory):
    settings.adapter_cmd = FAKE
    return Worker(settings, factory, ask=lambda system, user, **k: ANSWER)


def test_make_a_better_headline_offers_three_options_then_renders_the_chosen_one(session, seeded, settings, worker):
    r = S.create_revision(session, settings, clip_id="clp_1", base_version_id="ver_v1", instruction="make a better headline")
    session.commit()
    assert r.status == "generating_headlines" and session.get(models.Job, r.job_id).kind == "headlines"
    assert worker.tick() is True; session.expire_all()
    r = session.get(models.RevisionRequest, r.id)
    assert r.status == "needs_choice"
    sets = S.headline_sets(session, "clp_1")
    assert len(sets) == 1 and sets[0]["status"] == "ok" and len(sets[0]["options"]) == 4
    assert all(o["state"] == "proposed" for o in sets[0]["options"])
    chosen = sets[0]["options"][0]
    r = S.choose_headline(session, settings, r.id, option_id=chosen["id"]); session.commit()
    assert r.status == "awaiting_confirmation" and json.loads(r.interpretation_json)["proposed_spec"]["headline"] == chosen["text"]
    assert S.headline_sets(session, "clp_1")[0]["options"][0]["state"] == "selected"                # chosen is not yet rendered
    assert S.current_version(session, "clp_1").id == "ver_v1"                                          # nothing was rendered by choosing
    S.confirm_revision(session, settings, r.id); session.commit()
    assert worker.tick() is True; session.expire_all()
    v2 = S.current_version(session, "clp_1")
    assert v2.number == 2 and v2.headline == chosen["text"] and S.approval_state(session, v2.id)["state"] == "undecided"
    st = {o["id"]: o["state"] for o in S.headline_sets(session, "clp_1")[0]["options"]}
    assert st[chosen["id"]] == "rendered" and list(st.values()).count("proposed") == 3


def test_a_typed_headline_that_the_clip_does_not_support_is_blocked(session, seeded, settings, worker):
    r = S.create_revision(session, settings, clip_id="clp_1", base_version_id="ver_v1", instruction="improve the headline"); session.commit()
    worker.tick(); session.expire_all()
    r = S.choose_headline(session, settings, r.id, text="Serhant raised $5 billion in 2019"); session.commit()
    assert json.loads(r.interpretation_json)["blockers"]
    with pytest.raises(S.RevisionError) as e:
        S.confirm_revision(session, settings, r.id)
    assert e.value.code == "blocked"


def test_headline_studio_selection_makes_an_ordinary_revision(session, seeded, settings, worker):
    job = S.enqueue_headline_job(session, clip_id="clp_1", direction="shorter"); session.commit()
    worker.tick(); session.expire_all()
    opt0 = S.headline_sets(session, "clp_1")[0]["options"][1]
    r = S.create_revision_from_headline(session, settings, clip_id="clp_1", base_version_id="ver_v1", option_id=opt0["id"]); session.commit()
    assert r.status == "awaiting_confirmation" and r.interpreter == "headline-studio"
    r2 = S.create_revision_from_headline(session, settings, clip_id="clp_1", base_version_id="ver_v1", text="My own words here"); session.commit()
    assert json.loads(r2.interpretation_json)["proposed_spec"]["headline"] == "My own words here"


def test_regenerating_avoids_earlier_options(session, seeded, settings, factory):
    seen = []
    settings.adapter_cmd = FAKE
    w = Worker(settings, factory, ask=lambda system, user, **k: (seen.append(user), ANSWER)[1])
    S.enqueue_headline_job(session, clip_id="clp_1"); session.commit(); w.tick()
    S.enqueue_headline_job(session, clip_id="clp_1", direction="more curious"); session.commit(); w.tick()
    assert "You'll regret what you never tried" in seen[-1].split("avoid repeating:")[1].split("\n")[0]
    assert len(S.headline_sets(session, "clp_1")) == 2


def test_model_unavailable_gives_a_clear_set_and_never_invents(session, seeded, settings, factory):
    settings.adapter_cmd = FAKE
    def down(*a, **k): raise TimeoutError("down")
    w = Worker(settings, factory, ask=down)
    r = S.create_revision(session, settings, clip_id="clp_1", base_version_id="ver_v1", instruction="make a better headline"); session.commit()
    w.tick(); session.expire_all()
    hs = S.headline_sets(session, "clp_1")[0]
    assert hs["status"] == "model_unavailable" and hs["options"] == [] and "Ollama" in hs["message"]
    assert session.get(models.RevisionRequest, r.id).status == "needs_choice"                           # the owner can still type a headline


def test_fine_trim_request_reaches_the_renderer_with_the_exact_amount(session, seeded, settings, worker):
    r = S.create_revision(session, settings, clip_id="clp_1", base_version_id="ver_v1", instruction="trim .25 seconds at the end"); session.commit()
    assert r.status == "awaiting_confirmation"
    job = S.confirm_revision(session, settings, r.id); session.commit()
    payload = json.loads(job.input_json)
    assert payload["spec"]["trim_end_s"] == pytest.approx(8 / 30, abs=1e-4) and payload["spec"]["end_k"] == 7 and payload["spec"]["headline"] == seeded["spec"]["headline"]
    worker.tick(); session.expire_all()
    v2 = S.current_version(session, "clp_1")
    assert v2.number == 2 and v2.spec["trim_end_s"] == pytest.approx(8 / 30, abs=1e-4) and v2.spec_hash != seeded["v1"].spec_hash
    assert S.approval_state(session, v2.id)["state"] == "undecided"


def test_partial_requests_can_proceed_with_the_supported_part(session, seeded, settings, worker):
    r = S.create_revision(session, settings, clip_id="clp_1", base_version_id="ver_v1", instruction="trim .25 seconds at the end and add suspenseful music"); session.commit()
    assert r.status == "awaiting_confirmation"
    interp = json.loads(r.interpretation_json)
    assert interp["partial"] and [o["op"] for o in interp["operations"]] == ["trim_end"] and any(i["kind"] == "unsupported" for i in interp["issues"])
    S.confirm_revision(session, settings, r.id)


def test_falls_back_to_the_second_local_model_only_when_the_first_is_unreachable(session, seeded, settings, factory):
    from backend import ollama as O
    settings.adapter_cmd = FAKE
    settings.headline_model, settings.headline_fallback_model = "primary:1b", "fallback:1b"
    used = []

    def ask(system, user, **k):
        used.append(k["model"])
        if k["model"] == "primary:1b":
            raise O.ModelUnavailable("not installed")
        return ANSWER
    w = Worker(settings, factory, ask=ask)
    S.enqueue_headline_job(session, clip_id="clp_1"); session.commit(); w.tick(); session.expire_all()
    hs = S.headline_sets(session, "clp_1")[0]
    assert hs["status"] == "ok" and hs["model"] == "fallback:1b" and used[0] == "primary:1b" and "fallback:1b" in used
