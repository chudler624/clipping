"""Archiving hides library items from browsing and recommendations. Nothing is deleted: file, hash, rights record, clearances and versions stay."""
import json, math, struct, wave
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend import assets as A, models as M, story_edit as SE
from backend.main import create_app
from backend.security import COOKIE
from conftest import seed_data

H = {"x-clipops": "1"}


def wav(path, freq=440):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / 8000))) for i in range(1600)))
    return path


def good(**o):
    d = dict(creator="This project", license_name="Original", license_evidence="made here", origin="original", creation_method="synthesised", commercial_use="yes", sync_permission="yes",
             modification_permission="yes", attribution_required="no", has_lyrics="no", owner_confirmed=True, use_scope="publication")
    d.update(o)
    return d


@pytest.fixture
def two(session, settings, tmp_path):
    seed_data(session, settings)
    a, _ = A.register_asset(session, settings, type="music", title="Old hum", path=str(wav(tmp_path / "a.wav", 220)), **good())
    b, _ = A.register_asset(session, settings, type="music", title="New groove", path=str(wav(tmp_path / "b.wav", 330)), **good())
    session.commit()
    return a, b


def titles(rows): return [r["title"] for r in rows]


def test_archived_items_leave_default_browsing_but_stay_findable_and_intact(session, settings, two):
    a, b = two
    sha, path = a.sha256, a.file_path
    A.set_archived(session, a.id, True, "Owner rejected the low humming bed"); session.commit()
    assert titles(A.search(session, settings)) == ["New groove"]
    assert titles(A.search(session, settings, archived="only")) == ["Old hum"] and sorted(titles(A.search(session, settings, archived="include"))) == ["New groove", "Old hum"]
    row = A.search(session, settings, archived="only")[0]
    assert row["archived"] and "humming" in row["archive_reason"] and row["sha256"] == sha and Path(path).is_file()           # nothing deleted, hash unchanged
    assert A.sha256_file(Path(path)) == sha and session.get(M.Asset, a.id).license_name == "Original"


def test_archived_items_are_not_recommended_to_the_planner_and_cannot_be_chosen_for_new_edits(session, settings, two):
    a, b = two
    A.set_archived(session, a.id, True, "x"); session.commit()
    assert [m["title"] for m in SE.library_for_planner(session, settings, "cmp_1")["music"]] == ["New groove"]
    with pytest.raises(A.AssetError) as e:
        A.require_renderable(session, settings, a.id, "cmp_1")
    assert e.value.code == "asset_archived"
    assert A.require_renderable(session, settings, a.id, "cmp_1", allow_archived=True).id == a.id          # an old version's record can still be re-read


def test_restore_brings_it_back_and_both_directions_are_audited(session, settings, two):
    a, _ = two
    A.set_archived(session, a.id, True, "r"); A.set_archived(session, a.id, False); session.commit()
    assert "Old hum" in titles(A.search(session, settings))
    acts = [e.action for e in session.query(M.AuditEvent).filter(M.AuditEvent.subject_id == a.id)]
    assert "asset.archived" in acts and "asset.restored" in acts


def test_api_archive_flag_counts_and_filters(settings, tmp_path):
    app = create_app(settings)
    with app.state.factory() as s:
        seed_data(s, settings)
        a, _ = A.register_asset(s, settings, type="sfx", title="Old hit", path=str(wav(tmp_path / "s.wav")), **good())
        s.commit(); aid = a.id
    c = TestClient(app, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, app.state.token)
    assert c.get("/api/assets").json()["count"] == 1
    r = c.post(f"/api/assets/{aid}/archive", headers=H, json={"archived": True, "reason": "replaced"}).json()
    assert r["archived"] is True and r["archive_reason"] == "replaced"
    d = c.get("/api/assets").json()
    assert d["count"] == 0 and d["archived_count"] == 1
    assert c.get("/api/assets?archived=only").json()["count"] == 1 and c.get("/api/assets?archived=include").json()["count"] == 1
    assert c.post(f"/api/assets/{aid}/archive", json={"archived": False}).status_code in (400, 403)               # needs the app's header
    assert c.post(f"/api/assets/{aid}/archive", headers=H, json={"archived": False}).json()["archived"] is False
    assert c.post("/api/assets/nope/archive", headers=H, json={}).status_code == 404


def test_v2_rights_record_matches_the_files_it_describes():
    root = Path(__file__).resolve().parents[2]
    rec = json.loads((root / "config" / "audio" / "rights" / "audio_beds_v2.json").read_text(encoding="utf-8"))
    assert rec["commercial_use"] is True and rec["has_lyrics"] is False and rec["source_url"] == "none: synthesised" and "NOT LISTENED TO" in rec["listening_note"]
    music = [f for f in rec["files"].values() if f["type"] == "music"]
    assert len(music) >= 4 and all(f["duration_s"] >= 30 for f in music)
    import hashlib
    for name, f in rec["files"].items():
        p = root / f["file"]
        if p.is_file():                                            # the audio files are git-ignored; when present they must match the record
            assert hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"], name
