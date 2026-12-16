"""HTTP API: security boundary, reads, writes, media range, error shapes. Isolated temp database and temp media."""
import json
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import models, services as S
from backend.security import COOKIE
from conftest import seed_data, good_checks

H = {"x-clipops": "1"}


@pytest.fixture
def app(settings):
    a = create_app(settings)
    with a.state.factory() as s:
        seed_data(s, settings)
        S.record_checks(s, "ver_v1", good_checks(), sha256=s.get(models.ClipVersion, "ver_v1").sha256)
        s.commit()
    return a


@pytest.fixture
def client(app):
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    c.cookies.set(COOKIE, app.state.token)
    return c


def test_unauthenticated_requests_are_refused(app):
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/clips").status_code == 401
    assert c.get("/media/versions/ver_v1").status_code == 401


def test_auth_link_sets_an_httponly_strict_cookie(app):
    c = TestClient(app, base_url="http://127.0.0.1:8765", follow_redirects=False)
    assert c.get("/auth/wrong").status_code == 403
    r = c.get(f"/auth/{app.state.token}")
    assert r.status_code == 303
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=strict" in sc


def test_wrong_host_is_refused_even_with_a_valid_cookie(app):
    c = TestClient(app, base_url="http://evil.example:8765")
    c.cookies.set(COOKIE, app.state.token)
    assert c.get("/api/clips").status_code == 403


def test_writes_need_the_csrf_header_and_a_local_origin(client):
    body = {"version_id": "ver_v1", "t_start": 1.0, "body": "x"}
    assert client.post("/api/clips/clp_1/comments", json=body).status_code == 403
    assert client.post("/api/clips/clp_1/comments", json=body, headers={**H, "Origin": "http://evil.example"}).status_code == 403
    assert client.post("/api/clips/clp_1/comments", json=body, headers={**H, "Origin": "http://127.0.0.1:8765"}).status_code == 201


def test_security_headers_present(client):
    r = client.get("/api/clips")
    assert r.headers["x-content-type-options"] == "nosniff" and "frame-ancestors 'none'" in r.headers["content-security-policy"] and r.headers["cache-control"] == "no-store"


def test_clip_list_and_detail(client):
    cl = client.get("/api/clips").json()["clips"]
    assert [c["code"] for c in cl] == ["P05"] and cl[0]["state"] == "needs_review" and cl[0]["version_count"] == 1
    d = client.get("/api/clips/clp_1").json()
    assert d["versions"][0]["media_url"] == "/media/versions/ver_v1" and d["versions"][0]["approval"]["published"] is False
    assert d["checks"]["ver_v1"] and d["transcript"][0]["text"].startswith("My brother-in-law")
    assert client.get("/api/clips/nope").status_code == 404


def test_comment_then_revision_flow_over_http(client):
    assert client.post("/api/clips/clp_1/comments", json={"version_id": "ver_v1", "t_start": 4.2, "body": "start here"}, headers=H).status_code == 201
    assert client.post("/api/clips/clp_1/comments", json={"version_id": "ver_v1", "t_start": 900, "body": "x"}, headers=H).status_code == 409
    r = client.post("/api/clips/clp_1/revisions", json={"base_version_id": "ver_v1", "instruction": "Change the headline to \"Use your twenties\""}, headers=H)
    assert r.status_code == 201 and r.json()["status"] == "awaiting_confirmation"
    rev = r.json()
    assert rev["interpretation"]["proposed_spec"]["headline"] == "Use your twenties" and rev["job"] is None
    j = client.post(f"/api/revisions/{rev['id']}/confirm", headers=H)
    assert j.status_code == 202 and j.json()["status"] == "queued"
    again = client.post(f"/api/revisions/{rev['id']}/confirm", headers=H)
    assert again.json()["id"] == j.json()["id"]
    d = client.get("/api/clips/clp_1").json()
    assert d["clip"]["state"] == "revising" and d["revisions"][0]["job"]["status"] == "queued"


def test_unsupported_request_returns_the_reason_and_cannot_be_confirmed(client):
    r = client.post("/api/clips/clp_1/revisions", json={"base_version_id": "ver_v1", "instruction": "add upbeat music"}, headers=H).json()
    assert r["status"] == "unsupported" and r["interpretation"]["unsupported"][0]["topic"] == "music"
    c = client.post(f"/api/revisions/{r['id']}/confirm", headers=H)
    assert c.status_code == 409 and c.json()["error"]["code"] == "not_confirmable"


def test_approval_endpoint_enforces_checks_and_acknowledgements(client):
    r = client.post("/api/versions/ver_v1/decision", json={"decision": "approve", "is_test": True}, headers=H)
    assert r.status_code == 201 and r.json()["state"]["state"] == "approved" and r.json()["state"]["published"] is False
    assert client.post("/api/versions/nope/decision", json={"decision": "approve"}, headers=H).status_code == 409
    assert client.post("/api/versions/ver_v1/decision", json={"decision": "publish"}, headers=H).status_code == 409


def test_media_supports_range_requests(client):
    full = client.get("/media/versions/ver_v1")
    assert full.status_code == 200 and full.headers["content-type"] == "video/mp4" and full.headers["accept-ranges"] == "bytes"
    part = client.get("/media/versions/ver_v1", headers={"Range": "bytes=0-3"})
    assert part.status_code == 206 and part.content == full.content[:4] and part.headers["content-range"].startswith("bytes 0-3/")


def test_media_outside_the_allowed_roots_is_not_served(client, app, tmp_path):
    outside = tmp_path / "secret.mp4"; outside.write_bytes(b"secret")
    with app.state.factory() as s:
        v = s.get(models.ClipVersion, "ver_v1")
        s.execute(models.ClipVersion.__table__.update().where(models.ClipVersion.id == "ver_v1").values(mp4_path=str(outside)))
        s.commit()
    assert client.get("/media/versions/ver_v1").status_code == 404
    assert client.get("/media/versions/..%2f..%2fetc").status_code in {404, 400}


def test_today_summary_uses_real_state(client):
    t = client.get("/api/today").json()
    assert t["total_clips"] == 1 and t["counts"] == {"needs_review": 1} and t["owner_approved"] == 0 and t["active_jobs"] == []


def test_migrations_create_the_full_schema(settings):
    create_app(settings)
    import sqlite3
    con = sqlite3.connect(settings.db_path)
    names = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    assert {"clip", "clip_version", "approval", "job", "job_event", "revision_request", "check_result", "comment", "audit_event", "alembic_version"} <= names
    assert con.execute("pragma journal_mode").fetchone()[0] == "wal"


def test_private_download_hands_over_exactly_this_version_checked_against_its_hash(client, app):
    from pathlib import Path
    import hashlib
    r = client.get("/media/versions/ver_v1/download")
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4" and r.headers["cache-control"] == "no-store"
    assert "PRIVATE-NOT-FOR-POSTING" in r.headers["content-disposition"] and r.headers["content-disposition"].startswith("attachment") and "ver_v1" in r.headers["content-disposition"]
    assert hashlib.sha256(r.content).hexdigest() == r.headers["x-content-sha256"]
    with app.state.factory() as s:
        v = s.get(models.ClipVersion, "ver_v1")
        assert hashlib.sha256(r.content).hexdigest() == v.sha256
        assert s.query(models.AuditEvent).filter_by(action="version.private_download", subject_id="ver_v1").count() == 1
        Path(v.mp4_path).write_bytes(b"tampered")
    bad = client.get("/media/versions/ver_v1/download")
    assert bad.status_code == 409 and bad.json()["error"]["code"] == "file_changed"                 # a changed file is never handed over
    assert client.get("/media/versions/nope/download").status_code == 404


def test_private_download_requires_a_signed_in_session(app):
    from fastapi.testclient import TestClient
    assert TestClient(app, base_url="http://127.0.0.1:8765").get("/media/versions/ver_v1/download").status_code == 401
