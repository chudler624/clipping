"""API: Library and Campaigns (clickable link) on the same records as Review."""
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import models, services as S
from backend.security import COOKIE
from conftest import seed_data, good_checks

H = {"x-clipops": "1"}


@pytest.fixture
def client(settings):
    a = create_app(settings)
    with a.state.factory() as s:
        seed_data(s, settings)
        S.record_checks(s, "ver_v1", good_checks(), sha256=s.get(models.ClipVersion, "ver_v1").sha256); s.commit()
    c = TestClient(a, base_url="http://127.0.0.1:8765")
    c.cookies.set(COOKIE, a.state.token)
    return c


def test_library_lists_clips_with_status_and_filters(client):
    r = client.get("/api/library").json()
    assert r["items"][0]["status"] == "awaiting_review" and r["counts"]["all"] == 1
    assert client.get("/api/library?status=approved").json()["items"] == []
    assert len(client.get("/api/library?q=regret").json()["items"]) == 1


def test_approving_moves_the_clip_into_the_library_approved_filter_and_survives_restart(client, settings):
    assert client.post("/api/versions/ver_v1/decision", headers=H, json={"decision": "approve", "is_test": True}).status_code in (200, 201)
    assert [i["code"] for i in client.get("/api/library?status=approved").json()["items"]] == ["P05"]
    c2 = TestClient(create_app(settings), base_url="http://127.0.0.1:8765")                       # a new app on the same database = a restart
    c2.cookies.set(COOKIE, client.cookies.get(COOKIE))
    assert [i["code"] for i in c2.get("/api/library?status=approved").json()["items"]] == ["P05"]


def test_campaign_link_can_be_set_validated_and_is_never_invented(client):
    camps = client.get("/api/campaigns").json()["campaigns"]
    assert camps[0]["id"] == "cmp_1" and camps[0]["url"] is None
    assert client.put("/api/campaigns/cmp_1/url", headers=H, json={"url": "javascript:alert(1)"}).status_code == 400
    ok = client.put("/api/campaigns/cmp_1/url", headers=H, json={"url": "https://contentrewards.com/c/campaigns/abc"})
    assert ok.status_code == 200 and ok.json()["url"] == "https://contentrewards.com/c/campaigns/abc"
    assert client.get("/api/clips/clp_1").json()["clip"]["campaign"]["url"] == "https://contentrewards.com/c/campaigns/abc"
    assert client.put("/api/campaigns/nope/url", headers=H, json={"url": "https://x.example"}).status_code == 404
    assert client.put("/api/campaigns/cmp_1/url", json={"url": "https://x.example"}).status_code in (400, 403)          # writes need the header
