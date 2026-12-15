"""Asset library, rights evaluation (licence vs campaign), trend references and the audio handoff. Everything local; no media is fetched."""
import json, math, struct, wave
import pytest
from fastapi.testclient import TestClient
from backend import assets as A, models as M, packages as PK, services as S
from backend.main import create_app
from backend.security import COOKIE
from conftest import seed_data, good_checks

H = {"x-clipops": "1"}


def wav(path, seconds=0.2, freq=440):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / 8000))) for i in range(int(8000 * seconds))))
    return path


def good(**o):
    d = dict(creator="Someone", license_name="CC0 1.0", license_evidence="page text copied 2026-12-14", commercial_use="yes", sync_permission="yes", modification_permission="yes",
             attribution_required="no", owner_confirmed=True, use_scope="publication")
    d.update(o)
    return d


@pytest.fixture
def lib(session, settings, tmp_path):
    seed_data(session, settings)
    return tmp_path


def test_unknown_rights_default_and_block_rendering(session, settings, lib):
    a, created = A.register_asset(session, settings, type="music", title="Mystery", path=str(wav(lib / "m.wav")))
    assert created and a.sync_permission == a.commercial_use == a.modification_permission == "unknown"
    ev = A.evaluate(a, {"status": "unknown"}, settings)
    assert ev["state"] == "blocked" and not ev["render_allowed"]
    with pytest.raises(A.AssetError) as e:
        A.require_renderable(session, settings, a.id, "cmp_1", purpose="preview")
    assert e.value.code == "asset_blocked"


def test_licence_ok_but_campaign_unknown_is_local_preview_only(session, settings, lib):
    a, _ = A.register_asset(session, settings, type="music", title="CC0 bed", path=str(wav(lib / "b.wav")), **good())
    ev = A.evaluate(a, A.current_clearance(session, a.id, "cmp_1"), settings)
    assert ev["state"] == "local_preview_only" and ev["render_allowed"] and not ev["publication_ok"]
    assert any("campaign" in p for p in ev["publication_problems"])
    A.require_renderable(session, settings, a.id, "cmp_1", purpose="preview")           # allowed
    with pytest.raises(A.AssetError) as e:
        A.require_renderable(session, settings, a.id, "cmp_1", purpose="publication")
    assert e.value.code == "asset_not_cleared"


def test_clearance_needs_evidence_is_per_campaign_and_append_only(session, settings, lib):
    a, _ = A.register_asset(session, settings, type="music", title="Bed", path=str(wav(lib / "b.wav")), **good())
    with pytest.raises(A.AssetError) as e:
        A.set_clearance(session, a.id, "cmp_1", "cleared", "")
    assert e.value.code == "evidence_required"
    A.set_clearance(session, a.id, "cmp_1", "cleared", "brief section 4 permits royalty-free music")
    session.commit()
    assert A.evaluate(a, A.current_clearance(session, a.id, "cmp_1"), settings)["state"] == "publication_ok"
    session.add(M.Campaign(id="cmp_2", key="other", name="Other")); session.commit()
    assert A.evaluate(a, A.current_clearance(session, a.id, "cmp_2"), settings)["state"] == "local_preview_only"   # another campaign is unaffected
    A.set_clearance(session, a.id, "cmp_1", "prohibited", "campaign updated: no music"); session.commit()
    assert A.evaluate(a, A.current_clearance(session, a.id, "cmp_1"), settings)["state"] == "local_preview_only"   # latest decision wins; history kept
    assert session.query(M.AssetClearance).filter_by(asset_id=a.id, campaign_id="cmp_1").count() == 2
    row = session.query(M.AssetClearance).first()
    row.evidence = "edited"
    with pytest.raises(Exception):
        session.commit()
    session.rollback()


def test_licence_problems_block_even_with_campaign_clearance(session, settings, lib):
    a, _ = A.register_asset(session, settings, type="sfx", title="Hit", path=str(wav(lib / "h.wav")), **good(sync_permission="no"))
    A.set_clearance(session, a.id, "cmp_1", "cleared", "x"); session.commit()
    ev = A.evaluate(a, A.current_clearance(session, a.id, "cmp_1"), settings)
    assert ev["state"] == "blocked" and any("synchronisation" in p for p in ev["license_problems"])


def test_attribution_expiry_and_unconfirmed_record_hold_back_publication_not_preview(session, settings, lib):
    a, _ = A.register_asset(session, settings, type="music", title="Attr", path=str(wav(lib / "a.wav")), **good(attribution_required="yes", owner_confirmed=False))
    A.set_clearance(session, a.id, "cmp_1", "cleared", "ok"); session.commit()
    ev = A.evaluate(a, A.current_clearance(session, a.id, "cmp_1"), settings)
    assert ev["render_allowed"] and not ev["publication_ok"]
    assert any("attribution" in p for p in ev["publication_problems"]) and any("confirmed" in p for p in ev["publication_problems"])
    a.expires_at = "2020-01-01"
    assert not A.evaluate(a, {"status": "cleared"}, settings)["render_allowed"]


def test_hash_change_or_missing_file_blocks(session, settings, lib):
    p = wav(lib / "c.wav")
    a, _ = A.register_asset(session, settings, type="music", title="Changed", path=str(p), **good())
    assert A.verify_asset(session, settings, a.id)["hash_ok"]
    p.write_bytes(p.read_bytes() + b"\0")
    assert not A.verify_asset(session, settings, a.id)["hash_ok"]
    ev = A.evaluate(a, {"status": "cleared"}, settings)
    assert ev["state"] == "blocked" and any("hash" in x for x in ev["license_problems"])
    p.unlink()
    assert any("missing" in x for x in A.evaluate(a, {"status": "cleared"}, settings)["license_problems"])


def test_duplicate_file_registered_once(session, settings, lib):
    p = wav(lib / "d.wav")
    a, c1 = A.register_asset(session, settings, type="music", title="One", path=str(p))
    b, c2 = A.register_asset(session, settings, type="music", title="Two", path=str(p))
    assert c1 and not c2 and a.id == b.id


def test_platform_links_and_wrong_formats_are_refused(session, settings, lib):
    for bad in ("https://www.instagram.com/reels/audio/123/", "http://x.example/a.mp3"):
        with pytest.raises(A.AssetError) as e:
            A.register_asset(session, settings, type="music", title="Trend", path=bad)
        assert e.value.code == "not_a_file"
    with pytest.raises(A.AssetError) as e:
        A.register_asset(session, settings, type="music", title="x", path=str(wav(lib / "e.wav")), source_url="https://www.instagram.com/reel/abc/")
    assert e.value.code == "platform_source"
    (lib / "t.txt").write_text("hi")
    with pytest.raises(A.AssetError) as e:
        A.register_asset(session, settings, type="music", title="x", path=str(lib / "t.txt"))
    assert e.value.code == "bad_format"
    with pytest.raises(A.AssetError):
        A.register_asset(session, settings, type="music", title="x", path=str(lib / "nope.wav"))


def test_search_filters(session, settings, lib):
    A.register_asset(session, settings, type="music", title="Calm pad", path=str(wav(lib / "1.wav", freq=300)), mood="calm", purposes=["interview bed"], **good())
    A.register_asset(session, settings, type="sfx", title="Shutter", path=str(wav(lib / "2.wav", freq=500)), mood="neutral", purposes=["photo reveal"])
    assert [r["title"] for r in A.search(session, settings, type="sfx")] == ["Shutter"]
    assert [r["title"] for r in A.search(session, settings, q="calm bed")] == ["Calm pad"]
    assert [r["title"] for r in A.search(session, settings, purpose="photo")] == ["Shutter"]
    assert [r["title"] for r in A.search(session, settings, rights="blocked")] == ["Shutter"]
    assert [r["title"] for r in A.search(session, settings, rights="local_preview_only", campaign_id="cmp_1")] == ["Calm pad"]


@pytest.mark.skipif(not ((A.PROJECT_ROOT / "assets/audio/original/interview_bed_pad.mp3").is_file() and (A.PROJECT_ROOT / "assets/audio/original/v2/pocket_funk.mp3").is_file()), reason="audio files are git-ignored; regenerate with scripts/make_story_assets.py and scripts/make_audio_beds_v2.py")
def test_seed_existing_records_is_idempotent_and_keeps_unknowns(session, settings, lib):
    r1 = A.seed_existing(session, settings); session.commit()
    r2 = A.seed_existing(session, settings)
    assert r1["added"] == 27 and r2["added"] == 0 and r2["skipped"] == 27 and not r1["problems"], r1
    cc0 = session.query(M.Asset).filter(M.Asset.title.like("%Boredom%")).one()
    assert cc0.origin == "third_party" and cc0.license_name.startswith("CC0") and cc0.use_scope == "experiment" and cc0.owner_confirmed is False
    assert A.evaluate(cc0, {"status": "unknown"}, settings)["state"] == "local_preview_only"
    orig = session.query(M.Asset).filter(M.Asset.origin == "original").first()
    assert orig.creation_method and orig.source_url is None


# ------------------------------------------------------------------------------------------------------------------------------- trends
def test_trend_reference_is_never_an_asset_and_verified_needs_evidence(session, settings, lib):
    t = A.create_trend(session, title="Some sound", artist="Someone", url="https://www.instagram.com/reels/audio/1/", mood="upbeat", date_spotted="2026-12-13", evidence_kind="owner_observed")
    d = A.trend_dict(t)
    assert d["renderable"] is False and d["evidence_label"].startswith("Owner-observed")
    with pytest.raises(A.AssetError) as e:
        A.create_trend(session, title="x", evidence_kind="verified_current")
    assert e.value.code == "evidence_required"
    with pytest.raises(A.AssetError):
        A.create_trend(session, title="x", url="javascript:alert(1)")
    assert session.query(M.Asset).count() == 0
    session.commit()
    assert [x["title"] for x in A.search_trends(session, q="some upbeat")] == ["Some sound"]
    A.update_trend(session, t.id, {"evidence_kind": "verified_current", "evidence_note": "Reels audio page, 2026-12-14, owner screenshot"})
    assert A.search_trends(session, evidence_kind="verified_current")[0]["id"] == t.id


# --------------------------------------------------------------------------------------------------------------------- audio handoff
def baked(session, settings, asset, sha=None, vid="ver_baked", story=None):
    """Versions are immutable, so a version that used music is a new version carrying the record in its meta."""
    from conftest import make_mp4
    mp4 = settings.versions_dir / vid / "clip.mp4"
    h = make_mp4(mp4, payload=vid.encode())
    v = S.register_version(session, clip_id="clp_1", version_id=vid, kind="story_edit", parent_version_id="ver_v1", spec={"start_k": 0, "end_k": 7, "payoff_k": 5, "headline": "h " + vid}, preset="serhant-v4",
                           profile="serhant-v35", mp4_path=str(mp4), engine_dir=None, sha256=h, nbytes=9, duration_s=30.0, source_start=0.0, source_end=30.0,
                           meta={"story_edit": story or {"music_used": [{"asset_id": asset.id, "title": asset.title, "sha256": sha or asset.sha256}]}})
    session.commit()
    return v


def test_dialogue_only_handoff(session, settings, lib):
    v = session.get(M.ClipVersion, "ver_v1")
    h = A.audio_handoff(session, v, "cmp_1", settings)
    assert h["mode"] == "dialogue_only" and not h["blockers"] and not h["needs_confirmation"]


def test_baked_asset_without_campaign_clearance_blocks_handoff(session, settings, lib):
    a, _ = A.register_asset(session, settings, type="music", title="Bed", path=str(wav(lib / "b.wav")), **good())
    v = baked(session, settings, a)
    h = A.audio_handoff(session, v, "cmp_1", settings)
    assert h["baked"][0]["state"] == "needs_rights_confirmation" and h["blockers"]
    A.set_clearance(session, a.id, "cmp_1", "cleared", "campaign rule 3"); session.commit()
    h = A.audio_handoff(session, v, "cmp_1", settings)
    assert h["baked"][0]["state"] == "baked_in" and not h["blockers"] and h["needs_confirmation"]
    v2 = baked(session, settings, a, sha="0" * 64, vid="ver_baked2")                 # the library entry is not what was rendered
    assert A.audio_handoff(session, v2, "cmp_1", settings)["baked"][0]["state"] == "not_cleared"


def test_footage_cutaway_and_sfx_also_block_posting_until_cleared(session, settings, lib):
    """Regression: the gate once read only music_used, so a pictures-only version with a footage cutaway, or one with a sound effect, passed it."""
    foot, _ = A.register_asset(session, settings, type="music", title="Shot", path=str(wav(lib / "shot.wav")), **good())
    sfx, _ = A.register_asset(session, settings, type="music", title="Whoosh", path=str(wav(lib / "w.wav")), **good())
    log = [{"asset_id": foot.id, "kind": "cutaway", "title": foot.title, "sha256": foot.sha256, "rights_state": "local_preview_only"}]
    v = baked(session, settings, foot, vid="ver_cut", story={"music_used": [], "sfx_used": [], "rights_log": log})
    h = A.audio_handoff(session, v, "cmp_1", settings)
    assert [b["asset_id"] for b in h["baked"]] == [foot.id] and h["blockers"] and h["mode"] == "baked_in"
    v2 = baked(session, settings, foot, vid="ver_sfx", story={"music_used": [], "sfx_used": [{"asset_id": sfx.id, "title": sfx.title, "sha256": sfx.sha256, "t": 1.0}], "rights_log": []})
    h2 = A.audio_handoff(session, v2, "cmp_1", settings)
    assert [b["asset_id"] for b in h2["baked"]] == [sfx.id] and h2["blockers"]
    v3 = baked(session, settings, foot, vid="ver_all", story={"music_used": [{"asset_id": foot.id, "title": "Shot", "sha256": foot.sha256}], "sfx_used": [{"asset_id": foot.id, "title": "Shot", "sha256": foot.sha256}], "rights_log": log})
    assert len(A.audio_handoff(session, v3, "cmp_1", settings)["baked"]) == 1                      # one asset used three ways is listed once
    A.set_clearance(session, foot.id, "cmp_1", "cleared", "campaign rule 3"); session.commit()
    assert not A.audio_handoff(session, v, "cmp_1", settings)["blockers"]


def test_audio_reference_is_instructions_only(session, settings, lib):
    t = A.create_trend(session, title="Sound X", artist="Y", evidence_kind="owner_observed", date_spotted="2026-12-10")
    session.commit()
    A.attach_audio_reference(session, "ver_v1", t.id, "suggested_manual", "for the opening"); session.commit()
    h = A.audio_handoff(session, session.get(M.ClipVersion, "ver_v1"), "cmp_1", settings)
    assert h["mode"] == "suggested_manual" and "Not in this file" in h["instructions"] and "Owner-observed" in h["instructions"] and h["needs_confirmation"] and not h["blockers"]
    with pytest.raises(A.AssetError):
        A.attach_audio_reference(session, "ver_v1", t.id, "baked_in")


@pytest.fixture
def app(settings):
    a = create_app(settings)
    with a.state.factory() as s:
        seed_data(s, settings)
        s.commit()
    return a


@pytest.fixture
def client(app):
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    c.cookies.set(COOKIE, app.state.token)
    return c


def test_api_asset_trend_flow(app, client, settings):
    p = wav(settings.data_dir / "assets" / "x.wav")
    r = client.post("/api/assets", headers=H, json=dict(type="music", title="Bed", path=str(p), **{k: v for k, v in good().items() if k in ("creator", "license_name", "license_evidence", "commercial_use", "sync_permission", "modification_permission", "attribution_required")}))
    assert r.status_code == 201 and r.json()["created"]
    aid = r.json()["asset"]["id"]
    assert client.get(f"/media/assets/{aid}").status_code == 200
    assert client.get("/api/assets", params={"rights": "local_preview_only", "campaign_id": "cmp_1"}).json()["count"] == 1
    assert client.get(f"/api/assets/{aid}/rights-check", params={"campaign_id": "cmp_1", "purpose": "publication"}).status_code == 409
    assert client.get(f"/api/assets/{aid}/rights-check", params={"campaign_id": "cmp_1"}).status_code == 200
    assert client.post(f"/api/assets/{aid}/clearance", headers=H, json={"campaign_id": "cmp_1", "status": "cleared", "evidence": ""}).status_code == 400
    r = client.post(f"/api/assets/{aid}/clearance", headers=H, json={"campaign_id": "cmp_1", "status": "cleared", "evidence": "brief"})
    assert r.status_code == 200 and r.json()["rights"]["state"] == "local_preview_only"      # owner has not confirmed the record / use_scope
    r = client.patch(f"/api/assets/{aid}", headers=H, json={"owner_confirmed": True, "use_scope": "publication"})
    assert r.json()["rights"]["state"] in ("local_preview_only",)
    assert client.get(f"/api/assets/{aid}", params={"campaign_id": "cmp_1"}).json()["rights"]["state"] == "publication_ok"
    assert client.post("/api/assets", headers=H, json=dict(type="music", title="T", path="https://instagram.com/reel/x")).status_code == 400
    t = client.post("/api/trends", headers=H, json={"title": "Sound", "evidence_kind": "owner_observed", "mood": "upbeat"})
    assert t.status_code == 201 and t.json()["renderable"] is False
    tid = t.json()["id"]
    assert client.get("/api/trends", params={"q": "sound"}).json()["trends"][0]["id"] == tid
    r = client.post("/api/versions/ver_v1/audio-references", headers=H, json={"trend_id": tid, "treatment": "suggested_manual"})
    assert r.status_code == 201 and r.json()["mode"] == "suggested_manual"
    assert client.get("/media/assets/nope").status_code == 404


def test_media_route_does_not_serve_outside_allowed_roots(app, client, settings, tmp_path):
    p = wav(tmp_path / "outside" / "o.wav")
    with app.state.factory() as s:
        a, _ = A.register_asset(s, settings, type="music", title="Out", path=str(p)); s.commit(); aid = a.id
    assert client.get(f"/media/assets/{aid}").status_code == 404


# --------------------------------------------------------------------------------------------------------------- package integration
@pytest.fixture
def ready_pkg(session, settings, lib):
    from backend import requirements as R
    camp = session.get(M.Campaign, "cmp_1"); camp.key = "serhant-insidedeal"; session.commit()
    R.seed_reference(session, "cmp_1"); session.commit()
    S.record_checks(session, "ver_v1", good_checks(), sha256=session.get(M.ClipVersion, "ver_v1").sha256)
    S.decide(session, settings, "ver_v1", "approve"); session.commit()
    return lib


def test_package_with_dialogue_only_has_no_audio_step(session, settings, ready_pkg):
    p = PK.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    d = PK.package_dict(session, p)
    assert d["audio"]["mode"] == "dialogue_only" and "manual.audio_choice" not in [c["id"] for c in d["checks"]]
    assert next(c for c in d["checks"] if c["id"] == "audio.assets_cleared")["status"] == "passed"


def test_package_with_suggested_sound_requires_a_manual_audio_confirmation_and_adds_nothing(session, settings, ready_pkg):
    t = A.create_trend(session, title="Sound X", evidence_kind="owner_observed"); session.commit()
    A.attach_audio_reference(session, "ver_v1", t.id, "suggested_manual"); session.commit()
    p = PK.create_package(session, settings, version_id="ver_v1", platform="Instagram", handle="@mypage"); session.commit()
    d = PK.package_dict(session, p)
    assert d["audio"]["mode"] == "suggested_manual" and "Not in this file" in d["audio"]["instructions"]
    assert "manual.audio_choice" in d["readiness"]["to_confirm"] and d["file_sha256"] == session.get(M.ClipVersion, "ver_v1").sha256
    PK.confirm_manual(session, p.id, "manual.audio_choice", "I will skip the sound"); session.commit()
    assert "manual.audio_choice" not in PK.package_dict(session, p)["readiness"]["to_confirm"]


def test_package_blocks_when_a_baked_in_asset_is_not_cleared_for_the_campaign(session, settings, ready_pkg):
    a, _ = A.register_asset(session, settings, type="music", title="Bed", path=str(wav(ready_pkg / "b.wav")), **good()); session.commit()
    v = baked(session, settings, a)
    S.record_checks(session, v.id, good_checks(), sha256=v.sha256)
    S.decide(session, settings, v.id, "approve"); session.commit()
    pk = PK.create_package(session, settings, version_id=v.id, platform="Instagram", handle="@mypage"); session.commit()
    r = PK.package_dict(session, pk)["readiness"]
    assert not r["ready"] and any("audio.assets_cleared" in b for b in r["blockers"])
    A.set_clearance(session, a.id, "cmp_1", "cleared", "campaign allows royalty-free music"); session.commit()
    PK.revalidate(session, pk.id); session.commit()
    assert PK.package_dict(session, pk)["readiness"]["ready"] is True
    a.owner_confirmed = False; session.commit()                                     # rights re-evaluated on every handoff, not frozen at approval
    PK.reverify(session, pk.id); session.commit()
    assert PK.package_dict(session, pk)["readiness"]["ready"] is False


def test_seed_broll_registers_tracked_shots_as_preview_only_footage_with_provenance_and_is_idempotent(session, settings, tmp_path):
    import json as _j
    f = tmp_path / "x.mp4"
    import subprocess
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=2", "-an", str(f)], check=True)
    import hashlib
    h = hashlib.sha256(f.read_bytes()).hexdigest()
    d = tmp_path / "rights"; d.mkdir()
    rec = {"id": "r", "creator": "The Inside Deal", "created": "2026-12-15", "source": {"file": "campaigns/x.mp4", "sha256": "ab" * 32, "evidence": "ev.json"}, "license": "Campaign-provided episode footage", "provenance": "verbatim excerpt",
           "commercial_use": "unknown", "synchronization_allowed": "yes", "modification_allowed": "yes", "attribution_required": "yes", "attribution_text": "credit", "has_lyrics": "no", "restrictions": "not a reaction",
           "files": {"s1": {"file": str(f), "title": "Host smiling", "sha256": h, "source_start_s": 1.0, "source_end_s": 3.0, "tags": ["smile"], "subject": "Host", "focus_x": 0.5, "scene": "close shot"}}}
    (d / "r.json").write_text(_j.dumps(rec), encoding="utf-8")
    r1 = A.seed_broll(session, settings, d); session.commit()
    r2 = A.seed_broll(session, settings, d)
    assert r1["added"] == 1 and not r1["problems"] and r2 == {"added": 0, "skipped": 1, "problems": []}
    a = session.query(M.Asset).filter_by(type="broll").one()
    ev = A.evaluate(a, A.current_clearance(session, a.id, None))
    assert ev["state"] == "local_preview_only" and not ev["publication_ok"] and any("attribution" in p for p in ev["publication_problems"]) and "focus_x:0.5" in a.purposes_json and a.origin == "campaign_footage"
    rec["files"]["s1"]["sha256"] = "00" * 32
    (d / "r.json").write_text(_j.dumps(rec), encoding="utf-8")
    assert "hash does not match" in A.seed_broll(session, settings, d)["problems"][0]


def test_import_meta_track_creates_playable_scoped_asset(client, settings, tmp_path):
    from urllib.parse import quote

    fields = dict(filename="track.wav", title="Test instrumental", creator="Test artist",
                  track_id="2542121732836270", opted_in=True, instrumental=True)
    headers = {**H, "X-ClipOps-Track": quote(json.dumps(fields)),
               "Content-Type": "application/octet-stream"}
    audio = wav(tmp_path / "track.wav").read_bytes()
    url = "/api/assets/import-meta-track"
    r = client.post(url, headers=headers, content=audio)
    assert r.status_code == 201, r.text
    asset = r.json()["asset"]
    assert asset["origin"] == A.META_SOUND_ORIGIN and asset["platform_scope"] == "Instagram, Facebook"
    assert asset["has_lyrics"] == "no" and asset["duration_s"] == 0.2
    assert not asset["rights"]["publication_ok"]
    playback = client.get(asset["media_url"], headers={"Range": "bytes=0-43"})
    assert playback.status_code == 206 and playback.content == audio[:44]
    assert client.post(url, headers=headers, content=audio).json()["created"] is False
    assert len(list((settings.data_dir / "assets").iterdir())) == 1
    assert client.post(url, headers=headers, content=b"not audio").status_code == 400
    without_terms = {**headers, "X-ClipOps-Track": quote(json.dumps({**fields, "opted_in": False}))}
    assert client.post(url, headers=without_terms, content=audio).status_code == 400
    assert len(list((settings.data_dir / "assets").iterdir())) == 1
    assert client.post(url, headers={"X-ClipOps-Track": headers["X-ClipOps-Track"]}, content=audio).status_code == 403


def test_meta_destination_is_enforced_for_renderer_and_handoff(session, settings, lib, monkeypatch):
    from backend import story_edit as SE
    asset, _ = A.register_asset(session, settings, type="music", title="Licensed test only",
                               path=str(wav(lib / "import.wav")), origin=A.META_SOUND_ORIGIN,
                               allow_platform_source=True, has_lyrics="no", **good())
    A.set_clearance(session, asset.id, "cmp_1", "cleared", "test brief permits licensed platform music")
    v = M.ClipVersion(id="ver_test_import", spec_json="{}")
    story = {"audio": {"music": {"asset_id": asset.id, "sha256": asset.sha256}}}
    v.meta_json = json.dumps({"story_edit": {"music_used": [story["audio"]["music"]]}})
    assert SE.resolve_story_for_render(session, settings, story, "cmp_1", platform="Instagram")[0]["audio"]["music"]
    for destination in (None, "TikTok", "YouTube"):
        with pytest.raises(A.AssetError, match="Meta Sound Collection"):
            SE.resolve_story_for_render(session, settings, story, "cmp_1", platform=destination)
        monkeypatch.setattr(PK, "export_platform", lambda version: destination)
        assert any("Meta Sound Collection" in b for b in A.audio_handoff(session, v, "cmp_1")["blockers"])
    monkeypatch.setattr(PK, "export_platform", lambda version: "Instagram")
    assert not A.audio_handoff(session, v, "cmp_1")["blockers"]


def test_meta_download_watch_imports_new_marked_files_only(client, settings, tmp_path, monkeypatch):
    from backend import meta_downloads as MD
    d = tmp_path / "Downloads"
    d.mkdir()
    monkeypatch.setenv("CLIPOPS_DOWNLOADS_DIR", str(d))
    now = [100.0]
    monkeypatch.setattr(MD, "monotonic", lambda: now[0])
    def mark(f, origin):
        with open(str(f) + ":Zone.Identifier", "w", encoding="utf-8") as stream:
            stream.write("[ZoneTransfer]\nZoneId=3\nHostUrl=" + origin + "\n")
    official = "https://lookaside.facebook.com/sound/download/?audio_resource_id=2542121732836270"
    old = wav(d / "old.wav", freq=100)
    mark(old, official)
    start = client.post("/api/assets/meta-download-watch/start?kind=sfx", headers=H).json()
    good_file = wav(d / "Click.wav", freq=200)
    mark(good_file, official + chr(0))
    mark(wav(d / "Spoof.wav", freq=300), "https://lookaside.facebook.com.bad.test/sound/download/?audio_resource_id=123456")
    wav(d / "Unknown.wav", freq=400)
    def poll(token=start["token"]):
        return client.post("/api/assets/meta-download-watch/poll", params={"token":token}, headers=H).json()
    assert poll("something-else")["active"] is False
    assert poll()["added"] == []
    now[0] += 4
    result = poll()
    assert [a["title"] for a in result["added"]] == ["Click"], result
    asset_id = result["added"][0]["id"]
    assets = client.get("/api/assets").json()["assets"]
    assert [a["id"] for a in assets] == [asset_id]
    assert assets[0]["type"] == "sfx"
    now[0] += 4
    assert poll()["added"] == []
    assert client.delete("/api/assets/" + asset_id, headers=H).json()["removed"]
    assert client.get("/api/assets?archived=include").json()["assets"] == []
    assert client.get("/api/assets/" + asset_id).status_code == 200
    assert client.get(assets[0]["media_url"]).status_code == 200
    assert good_file.exists()
    now[0] += MD.WINDOW_SECONDS
    assert not poll()["active"]


def test_meta_import_audio_mp4_but_reject_video_mp4(client, settings, tmp_path):
    import shutil
    import subprocess
    from pathlib import Path
    from urllib.parse import quote

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg needed to build audio MP4 fixture")
    audio = tmp_path / "track.mp4"
    video = tmp_path / "video.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.2", "-c:a", "aac", str(audio)], check=True)
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:d=0.2", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.2", "-shortest", str(video)], check=True)
    fields = dict(filename="track.mp4", title="Meta MP4 audio", creator="Test artist",
                  track_id="3026368990830201", opted_in=True, instrumental=True)
    headers = {**H, "X-ClipOps-Track": quote(json.dumps(fields)), "Content-Type": "application/octet-stream"}
    url = "/api/assets/import-meta-track"
    response = client.post(url, headers=headers, content=audio.read_bytes())
    assert response.status_code == 201, response.text
    asset = response.json()["asset"]
    assert asset["format"] == "m4a" and Path(asset["file_path"]).suffix == ".m4a"
    assert client.get(asset["media_url"]).content == audio.read_bytes()
    assert client.post(url, headers=headers, content=video.read_bytes()).status_code == 400
