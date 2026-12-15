"""API: packages -> publications -> money, through HTTP, including refusals."""
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import models, requirements as R, services as S
from backend.security import COOKIE
from conftest import seed_data, good_checks

H = {"x-clipops": "1"}
POST = "https://www.instagram.com/reel/ABC/"


@pytest.fixture
def client(settings):
    a = create_app(settings)
    with a.state.factory() as s:
        seed_data(s, settings)
        s.get(models.Campaign, "cmp_1").key = "serhant-insidedeal"; s.commit(); R.seed_reference(s, "cmp_1")
        S.record_checks(s, "ver_v1", good_checks(), sha256=s.get(models.ClipVersion, "ver_v1").sha256); s.commit()
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    return c


def test_full_manual_flow_over_http(client):
    assert client.post("/api/versions/ver_v1/packages", headers=H, json={"platform": "Instagram", "handle": "@me"}).status_code == 409           # not approved yet
    assert client.post("/api/versions/ver_v1/decision", headers=H, json={"decision": "approve", "is_test": True}).status_code == 201
    r = client.post("/api/versions/ver_v1/packages", headers=H, json={"platform": "Instagram", "handle": "@me"}); assert r.status_code == 201, r.text
    pkg = r.json()
    assert pkg["approval_is_test"] is True and pkg["readiness"]["ready"] is True and len(pkg["readiness"]["to_confirm"]) == 6
    assert client.post("/api/versions/ver_v1/packages", headers=H, json={"platform": "Instagram", "handle": "@me"}).json()["error"]["code"] == "duplicate"
    assert client.post("/api/versions/ver_v1/packages", headers=H, json={"platform": "TikTok", "handle": "@me"}).json()["error"]["code"] == "no_export"
    pub = client.get("/api/publish").json()["publications"][0]
    assert pub["state"] == "ready" and pub["countdown"]["state"] == "not_started"
    assert client.post(f"/api/publications/{pub['id']}/posted", headers=H, json={"post_url": POST}).json()["error"]["code"] == "manual_checks_pending"
    for c in ("manual.source_authorized", "manual.account_eligible", "manual.watermark_correct", "manual.caption_reviewed", "manual.disclosure_native", "manual.disclosure_spoken"):
        assert client.post(f"/api/packages/{pkg['id']}/checks/{c}/confirm", headers=H, json={}).status_code == 200
    assert client.post(f"/api/packages/{pkg['id']}/checks/file.hash_matches/confirm", headers=H, json={}).status_code == 409                       # measured checks cannot be hand-confirmed
    assert client.get(f"/media/packages/{pkg['id']}").status_code == 200
    posted = client.post(f"/api/publications/{pub['id']}/posted", headers=H, json={"post_url": POST}).json()
    assert posted["state"] == "posted" and posted["countdown"]["state"] == "confirmation_needed"
    assert client.post(f"/api/publications/{pub['id']}/submitted", headers=H, json={}).json()["state"] == "submitted"
    assert client.post(f"/api/publications/{pub['id']}/outcome", headers=H, json={"outcome": "accepted"}).json()["state"] == "accepted"
    assert client.post(f"/api/publications/{pub['id']}/metrics", headers=H, json={"public_views": 4000, "eligible_views": 2500, "estimated_cents": 300}).json()["eligible_views"] == 2500
    assert client.post(f"/api/publications/{pub['id']}/paid", headers=H, json={"settled_cents": 300}).json()["state"] == "paid"
    assert client.get("/api/library").json()["items"][0]["status"] == "paid"
    m = client.get("/api/money").json()
    assert m["realized_revenue_cents"] == 0 and m["publication_count"] == 0                                    # a test approval never counts toward real money
    assert "publication_id" in client.get("/api/export/publications.csv").text.splitlines()[0]


def test_writes_need_the_csrf_header_and_bad_input_is_a_clear_error(client):
    assert client.post("/api/costs", json={"kind": "tools", "cents": 5}).status_code in (400, 403)
    assert client.post("/api/costs", headers=H, json={"kind": "tools", "cents": -5}).status_code in (400, 422)
    assert client.post("/api/work", headers=H, json={"activity": "review", "minutes": 0}).status_code == 400
    assert client.post("/api/work", headers=H, json={"activity": "review", "minutes": 12.5}).status_code == 201


def test_requirements_can_be_read_and_owner_edits_are_versioned(client):
    s = client.get("/api/campaigns/cmp_1/requirements").json()
    assert s["version"] == 1 and "Submission window after posting (min)" in s["missing"]
    r = client.put("/api/campaigns/cmp_1/requirements/submission_window_minutes", headers=H, json={"value": 30, "state": "owner_confirmed", "source": "re-read the brief"}).json()
    assert r["version"] == 2 and next(x for x in r["rows"] if x["field"] == "submission_window_minutes")["state"] == "owner_confirmed"
    assert client.put("/api/campaigns/cmp_1/requirements/not_a_field", headers=H, json={"value": 1, "state": "owner_confirmed"}).status_code == 400
    assert client.put("/api/campaigns/cmp_1/requirements/min_views", headers=H, json={"value": 1, "state": "extracted"}).status_code == 400


def test_intake_endpoints_use_the_injected_fetcher_and_never_the_network(client):
    from test_intake import URL, PAGE, Fake
    client.app.state.fetcher = Fake({URL: PAGE})
    r = client.post("/api/campaigns/import", headers=H, json={"url": URL}); assert r.status_code == 201, r.text
    cid = r.json()["campaign_id"]
    assert client.post("/api/campaigns/import", headers=H, json={"url": URL}).json()["existing"] is True
    assert client.post("/api/campaigns/import", headers=H, json={"url": "https://evil.example/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c"}).status_code == 400
    assert client.post(f"/api/campaigns/{cid}/refresh", headers=H).status_code == 200
    assert client.post(f"/api/campaigns/{cid}/brief", headers=H, json={"text": "Maximum payout $400 per clip."}).json()["version"] >= 1
    assert client.post("/api/campaigns", headers=H, json={"name": "By hand", "brief": "Minimum 2,000 views."}).status_code == 201
    assert client.post("/api/campaigns", headers=H, json={"name": "Bad", "url": "javascript:x"}).status_code == 400
