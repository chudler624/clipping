import hashlib, json, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))      # project root (clipcore)
from backend.settings import Settings
from backend import db, models


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "data", auto_discovery=False, chip_safezone=False, adapter_cmd=None, interpreter_model="", headline_model="fake:1b")


@pytest.fixture
def factory(settings):
    eng = db.make_engine(settings)
    models.Base.metadata.create_all(eng)
    return db.make_session_factory(eng)


@pytest.fixture
def session(factory):
    s = factory()
    yield s
    s.close()


TEXTS = [
    "My brother-in-law is a surgical oncologist at Sloan Kettering.", "And his residency program, same thing.",
    "You're in surgery, you're in trauma, you're in pediatrics.", "To see where you fit the most, everyone should do that for three years.",
    "Go into brokerage, go into development, see what you like.", "I'd rather regret the things I did than the things I never tried.",
    "That is my best advice to anyone.", "What's going to matter is what you didn't do.", "Next speaker begins here."]
TIMES = [(0.0, 6.0), (6.2, 8.6), (8.8, 12.3), (12.5, 17.2), (17.5, 22.0), (23.0, 25.4), (25.6, 27.0), (28.0, 33.0), (33.1, 36.0)]


def make_mp4(path: Path, payload: bytes = b"fakevideo") -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


@pytest.fixture
def seeded(session, settings):
    return seed_data(session, settings)


def seed_data(session, settings):
    """A campaign, a source with a short transcript and one clip with an imported version 1."""
    from backend import services as S
    camp = models.Campaign(id="cmp_1", key="test", name="Test campaign")
    src = models.Source(id="src_1", campaign_id="cmp_1", profile="serhant-v35", path="x.mp4", duration_s=36.0)
    session.add(camp); session.flush(); session.add(src); session.flush()
    for k, (t, (a, b)) in enumerate(zip(TEXTS, TIMES)):
        session.add(models.TranscriptLine(source_id="src_1", k=k, start=a, end=b, speaker="S1", text=t))
    session.flush()
    clip = models.Clip(id="clp_1", campaign_id="cmp_1", source_id="src_1", code="P05")
    session.add(clip)
    session.commit()
    spec = {"start_k": 0, "end_k": 7, "payoff_k": 5, "headline": "Regret what you did, not what you missed", "emphasis": ["regret"]}
    mp4 = settings.versions_dir / "ver_v1" / "clip.mp4"
    sha = make_mp4(mp4)
    v1 = S.register_version(session, clip_id="clp_1", version_id="ver_v1", kind="import", parent_version_id=None, spec=spec, preset="serhant-v4", profile="serhant-v35",
                            mp4_path=str(mp4), engine_dir=None, sha256=sha, nbytes=9, duration_s=33.0, source_start=0.0, source_end=33.35, meta={"imported_from": "test"})
    session.commit()
    return {"clip": clip, "v1": v1, "spec": spec}


def good_checks(**over):
    base = [("media.format", "mandatory", "pass"), ("file.gate", "mandatory", "pass"), ("watermark.present", "mandatory", "pass"),
            ("audio.loudness", "advisory", "pass"), ("duration.owner_preference", "advisory", "pass"), ("disclosure.overlay", "advisory", "unchecked")]
    out = []
    for cid, sev, st in base:
        out.append({"id": cid, "title": cid, "severity": sev, "status": over.get(cid, st), "detail": "", "evidence": {}})
    return out


def plumbing_catalog_file(tmp_path):
    """A copy of the shipped technique catalog with the owner's retirements lifted. The retired techniques (figure chip, blurred wide view) still have working render code that old versions rely on;
    tests of that plumbing use this copy, while tests of the shipped catalog use the real file and expect the retirement."""
    cat = json.loads((Path(__file__).resolve().parents[1] / "story" / "technique_catalog.json").read_text(encoding="utf-8"))
    for t in cat["techniques"]:
        t.pop("owner_retired", None)
    p = tmp_path / "plumbing_catalog.json"
    p.write_text(json.dumps(cat), encoding="utf-8")
    return p


@pytest.fixture
def plumbing_catalog(tmp_path, monkeypatch):
    from backend import story_catalog as SC
    monkeypatch.setattr(SC, "CATALOG_PATH", plumbing_catalog_file(tmp_path))
    return SC.load()
