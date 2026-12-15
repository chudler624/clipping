"""Promising Campaigns through HTTP: cache-only reads, background refresh that never blocks, rate limit, dismissal, import, 404s. Fetcher injected (no network)."""
import json
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import models
from backend.security import COOKIE
from test_discovery import LIST_HTML, Net, page, DETAIL_TXT, TJR, URLS

H = {"x-clipops": "1"}


@pytest.fixture
def env(settings):
    a = create_app(settings)
    a.state.discovery_sync = True                       # run the refresh inline so the test can read the result
    net = Net(); a.state.fetcher = net
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    return a, c, net


def test_reading_promising_never_touches_the_network_unless_auto_refresh_is_on(env):
    a, c, net = env
    r = c.get("/api/promising"); assert r.status_code == 200 and net.calls == [] and r.json()["opportunities"] == []
    assert next(m for m in r.json()["marketplaces"] if m["marketplace"] == "content_rewards")["status"] == "unchecked"


def test_a_manual_refresh_fills_the_list_and_a_second_one_is_declined_politely(env):
    a, c, net = env
    r = c.post("/api/promising/refresh", headers=H); assert r.status_code == 202 and r.json()["started"] is True
    p = c.get("/api/promising").json()
    assert p["total"] >= 12 and len(p["opportunities"]) == 12 and p["opportunities"][0]["availability"] == "confirmed_open"
    n = len(net.calls)
    r2 = c.post("/api/promising/refresh", headers=H); assert r2.json()["started"] is False and "minutes" in r2.json()["reason"] and len(net.calls) == n


def test_refresh_needs_the_app_header(env):
    a, c, net = env
    assert c.post("/api/promising/refresh").status_code in (400, 403) and net.calls == []


def test_auto_refresh_starts_only_when_enabled_and_stale(settings):
    from dataclasses import replace
    s2 = replace(settings, auto_discovery=True)
    a = create_app(s2); a.state.discovery_sync = True; net = Net(); a.state.fetcher = net
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    first = c.get("/api/promising").json(); assert first["auto_refresh_started"] is True and net.calls
    n = len(net.calls)
    second = c.get("/api/promising").json(); assert second["auto_refresh_started"] is False and len(net.calls) == n          # fresh data: nothing is asked again


def test_dismiss_restore_inspect_import_over_http(env):
    a, c, net = env
    c.post("/api/promising/refresh", headers=H)
    top = c.get("/api/promising").json()["opportunities"][0]
    d = c.post(f"/api/promising/{top['id']}/dismiss", headers=H, json={"reason": "no thanks"}); assert d.status_code == 200 and d.json()["dismissed_at"]
    p = c.get("/api/promising?include_dismissed=true").json()
    assert top["id"] not in [o["id"] for o in p["opportunities"]] and [o["id"] for o in p["dismissed"]] == [top["id"]]
    assert c.post(f"/api/promising/{top['id']}/restore", headers=H).json()["dismissed_at"] is None
    i = c.get(f"/api/promising/{top['id']}").json(); assert i["rank"]["components"] and i["marketplace_research"]["method"] and i["provenance"]["list"]["url"].endswith("/c/discover")
    imp = c.post(f"/api/promising/{top['id']}/import", headers=H); assert imp.status_code == 201 and imp.json()["campaign_id"]
    with a.state.factory() as s:
        assert s.get(models.Opportunity, top["id"]).imported_campaign_id == imp.json()["campaign_id"]


def test_unknown_ids_are_404(env):
    a, c, net = env
    for method, path in (("get", "/api/promising/opp_nope"), ("post", "/api/promising/opp_nope/dismiss"), ("post", "/api/promising/opp_nope/restore"), ("post", "/api/promising/opp_nope/import")):
        r = getattr(c, method)(path, headers=H, **({"json": {}} if path.endswith("dismiss") else {})); assert r.status_code == 404, path


def test_a_failing_marketplace_is_reported_not_raised(env):
    a, c, net = env
    a.state.fetcher = Net(fail_list="boom")
    assert c.post("/api/promising/refresh", headers=H).status_code == 202
    m = next(m for m in c.get("/api/promising").json()["marketplaces"] if m["marketplace"] == "content_rewards")
    assert m["status"] == "failed" and "boom" in m["error"]


def test_health_names_the_build_it_is_serving(env):
    a, c, net = env
    h = c.get("/api/health").json()
    assert h["ok"] is True and h["build"]["db_revision"] == "0012" and "commit" in h["build"] and isinstance(h["build"]["frontend_assets"], list)
