"""Campaign workspace: activity summary (clips, approvals, packages, publications, money, observations), the documented standard submission window, and the refresh API. Isolated DB, no network."""
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import activity as A, models, requirements as R, services as S
from backend.security import COOKIE
from conftest import seed_data, good_checks
from test_listing import Fake, as_html, TITLE, TEXT, URL

H = {"x-clipops": "1"}


@pytest.fixture
def client(settings):
    a = create_app(settings)
    a.state.fetcher = Fake(as_html(TITLE, TEXT))
    with a.state.factory() as s:
        seed_data(s, settings)
        c = s.get(models.Campaign, "cmp_1"); c.key = "contentrewards-0c325871"; c.marketplace = "Content Rewards"; c.url = URL; c.name = "Serhant test"; s.commit()
        S.record_checks(s, "ver_v1", good_checks(), sha256=s.get(models.ClipVersion, "ver_v1").sha256); s.commit()
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    c.app = a
    return c


def test_activity_before_anything_happened_is_honest(client):
    x = client.get("/api/campaigns/cmp_1/activity").json()
    assert x["clips"] == 1 and x["versions"] == 1 and x["approved"] == {"real": 0, "test": 0} and x["packages"] == {} and x["publications"] == {}
    assert x["observations"]["count"] == 0 and x["listing"] is None and x["money"]["received_cents"] == 0 and x["money"]["test_received_cents"] == 0
    assert x["requirements"]["version"] is None and x["flagged_packages"] == 0


def test_refresh_through_the_api_records_the_page_and_reports_changes(client):
    r1 = client.post("/api/campaigns/cmp_1/refresh", headers=H).json()
    assert r1["ok"] and r1["changes"] == []                                       # first read: nothing to compare with
    client.app.state.fetcher.page = as_html(TITLE, TEXT.replace("$924.96 of $5,000.00", "$300.00 of $5,000.00"))
    r2 = client.post("/api/campaigns/cmp_1/refresh", headers=H).json()
    assert r2["ok"] and any(c["field"] == "budget.left_cents" and c["new"] == 30000 for c in r2["changes"])
    x = client.get("/api/campaigns/cmp_1/activity").json()
    assert x["observations"]["count"] == 2 and x["listing"]["status"] == "Accepting clips" and x["listing"]["stale"] is False
    assert x["requirements"]["version"] >= 1 and any("window" in u.lower() for u in x["requirements"]["unknown"])      # the page never states the submission window
    assert len(client.app.state.fetcher.calls) == 2                                # one request per click, never more


def test_a_failed_refresh_is_visible_in_the_activity(client):
    client.post("/api/campaigns/cmp_1/refresh", headers=H)
    client.app.state.fetcher.page = (503, {"content-type": "text/html"}, b"x")
    r = client.post("/api/campaigns/cmp_1/refresh", headers=H).json()
    assert r["ok"] is False and r["error_code"] == "http_status"
    x = client.get("/api/campaigns/cmp_1/activity").json()
    assert x["listing"]["last_attempt"]["ok"] is False and x["observations"]["failed"] == 1


def test_the_standard_window_is_saved_as_owner_confirmed_with_an_explicit_source(client):
    r = client.post("/api/campaigns/cmp_1/standard-window", headers=H)
    assert r.status_code == 200, r.text
    with client.app.state.factory() as s:
        row = {x["field"]: x for x in R.summary(s, "cmp_1")["rows"]}["submission_window_minutes"]
    assert row["value"] == 30 and row["state"] == "owner_confirmed" and "content-rewards-policy.md" in row["source"] and "owner" in row["source"].lower()


def test_the_standard_window_is_only_offered_for_content_rewards_campaigns(client):
    with client.app.state.factory() as s:
        c = s.get(models.Campaign, "cmp_1"); c.marketplace = "Reach"; c.url = None; s.commit()
    r = client.post("/api/campaigns/cmp_1/standard-window", headers=H)
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_content_rewards"


def test_activity_counts_approvals_packages_publications_and_money(client, settings):
    assert client.post("/api/versions/ver_v1/decision", headers=H, json={"decision": "approve", "is_test": True}).status_code == 201
    r = client.post("/api/versions/ver_v1/packages", headers=H, json={"platform": "Instagram", "handle": "@t"}); assert r.status_code == 201, r.text
    x = client.get("/api/campaigns/cmp_1/activity").json()
    assert x["approved"] == {"real": 0, "test": 1} and x["packages"] == {"ready": 1} and x["publications"] == {"ready": 1} and x["money"]["received_cents"] == 0
