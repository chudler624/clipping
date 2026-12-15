"""Content operations through HTTP: platform options, owner checks (failed / not applicable), caption edit, additional publication, the full detailed lifecycle, minutes,
estimate, withdraw, the publish summary, Today and the CSV. Isolated test database."""
import csv, io
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import models, requirements as R, services as S
from backend.security import COOKIE
from conftest import seed_data, good_checks

H = {"x-clipops": "1"}
POST = "https://www.instagram.com/reel/ABC/"
ALL_MANUAL = ("manual.source_authorized", "manual.account_eligible", "manual.watermark_correct", "manual.caption_reviewed", "manual.disclosure_native", "manual.disclosure_spoken")


def ago(**kw): return (datetime.now(timezone.utc) - timedelta(**kw)).isoformat()


@pytest.fixture
def client(settings):
    a = create_app(settings)
    with a.state.factory() as s:
        seed_data(s, settings)
        c = s.get(models.Campaign, "cmp_1"); c.key = "serhant-insidedeal"; c.url = "https://contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c"; s.commit(); R.seed_reference(s, "cmp_1")
        R.add_version(s, "cmp_1", {"submission_window_minutes": {"value": 30, "state": "owner_confirmed", "source": "Content Rewards policy, owner confirmed"}}, actor="owner")
        S.record_checks(s, "ver_v1", good_checks(), sha256=s.get(models.ClipVersion, "ver_v1").sha256); s.commit()
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    c.post("/api/versions/ver_v1/decision", headers=H, json={"decision": "approve", "is_test": True})
    return c


def package(client, handle="@me", **kw):
    r = client.post("/api/versions/ver_v1/packages", headers=H, json={"platform": "Instagram", "handle": handle, **kw}); assert r.status_code == 201, r.text
    return r.json()


def pub_of(client, package_id):
    return next(p for p in client.get("/api/publish").json()["publications"] if p["package_id"] == package_id)


def confirm_all(client, pkg):
    for c in ALL_MANUAL:
        assert client.post(f"/api/packages/{pkg['id']}/checks/{c}/confirm", headers=H, json={}).status_code == 200


def test_platform_options_are_exposed_honestly(client):
    ps = {p["platform"]: p for p in client.get("/api/versions/ver_v1/platforms").json()["platforms"]}
    assert ps["Instagram"]["available"] and not ps["TikTok"]["available"] and "no TikTok export" in ps["TikTok"]["reason"]
    row = client.get("/api/publish").json()["approved"][0]
    assert [p["platform"] for p in row["platforms"] if p["available"]] == ["Instagram"] and row["campaign_name"]


def test_package_view_carries_instructions_history_campaign_and_measured_results(client):
    pkg = package(client)
    assert "does not post" in pkg["instructions"] and "within 30 minutes of posting" in pkg["instructions"] and pkg["campaign"]["url"].startswith("https://contentrewards.com/")
    ids = {c["id"] for c in pkg["checks"]}
    assert {"verify.media.format", "verify.file.gate", "verify.av_sync", "verify.duration.actual", "campaign.draft_preapproval"} <= ids
    assert pkg["copy_number"] == 1 and pkg["caption_history"] == []


def test_a_failed_owner_check_blocks_over_http_and_not_applicable_unblocks(client):
    pkg = package(client); pub = pub_of(client, pkg["id"]); confirm_all(client, pkg)
    r = client.post(f"/api/packages/{pkg['id']}/checks/manual.account_eligible/set", headers=H, json={"status": "failed", "note": "needs 10k followers"}); assert r.status_code == 200
    assert r.json()["readiness"]["ready"] is False
    assert client.post(f"/api/publications/{pub['id']}/posted", headers=H, json={"post_url": POST}).json()["error"]["code"] == "not_ready"
    assert client.post(f"/api/packages/{pkg['id']}/checks/manual.account_eligible/set", headers=H, json={"status": "failed", "note": ""}).status_code == 409           # a reason is needed
    client.post(f"/api/packages/{pkg['id']}/checks/manual.account_eligible/set", headers=H, json={"status": "not_applicable", "note": "no account rule in this brief"})
    assert client.post(f"/api/publications/{pub['id']}/posted", headers=H, json={"post_url": POST}).status_code == 200


def test_caption_edit_and_additional_publication_over_http(client):
    pkg = package(client)
    r = client.put(f"/api/packages/{pkg['id']}/caption", headers=H, json={"caption": "#ad changed #TheInsideDeal #SamSchneider The Inside Deal", "reason": "tighter"}); assert r.status_code == 200
    assert r.json()["caption_history"][0]["reason"] == "tighter"
    assert client.post("/api/versions/ver_v1/packages", headers=H, json={"platform": "Instagram", "handle": "@me"}).json()["error"]["code"] == "duplicate"
    assert client.post("/api/versions/ver_v1/packages", headers=H, json={"platform": "Instagram", "handle": "@me", "additional": True, "additional_reason": "x"}).json()["error"]["code"] == "reason_required"
    r2 = client.post("/api/versions/ver_v1/packages", headers=H, json={"platform": "Instagram", "handle": "@me", "additional": True, "additional_reason": "second run on purpose, my decision"})
    assert r2.status_code == 201 and r2.json()["copy_number"] == 2


def test_the_detailed_lifecycle_over_http_with_every_record_kept(client):
    pkg = package(client); pub = pub_of(client, pkg["id"]); confirm_all(client, pkg); pid = pub["id"]
    posted = client.post(f"/api/publications/{pid}/posted", headers=H, json={"post_url": POST, "posted_at": ago(minutes=40), "final_caption": "#ad final words #TheInsideDeal #SamSchneider", "note": "from my phone"}).json()
    assert posted["state"] == "posted" and posted["final_caption"].startswith("#ad final words") and posted["notes"] == "from my phone" and posted["countdown"]["state"] == "overdue"
    assert posted["countdown"]["window_source"].startswith("Content Rewards policy")
    sub = client.post(f"/api/publications/{pid}/submitted", headers=H, json={"submitted_at": ago(minutes=2), "reference": "CR-9", "submitted_url": POST, "evidence": "screenshot saved"}).json()
    assert sub["submission_ref"] == "CR-9" and sub["submission_status"] == "late" and sub["countdown"]["state"] == "late"
    rej = client.post(f"/api/publications/{pid}/outcome", headers=H, json={"outcome": "rejected", "reason": "Watermark too small", "feedback": "make it bigger", "resubmission": "unknown"}).json()
    assert rej["state"] == "rejected" and rej["resubmission"] == "unknown" and rej["needs_attention"].startswith("Rejected")
    client.post(f"/api/publications/{pid}/submitted", headers=H, json={})
    acc = client.post(f"/api/publications/{pid}/outcome", headers=H, json={"outcome": "accepted", "eligible_views": 1, "approved_cents": 250, "marketplace_ref": "D-1"})
    assert acc.status_code == 200 and acc.json()["state"] == "accepted" and acc.json()["marketplace_ref"] == "D-1" and acc.json()["rejection_reason"] is None
    d = client.post(f"/api/publications/{pid}/metrics", headers=H, json={"public_views": 5000, "eligible_views": 3000}).json()
    assert d["eligible_views"] == 3000
    paid = client.post(f"/api/publications/{pid}/paid", headers=H, json={"settled_cents": 225, "settled_at": ago(minutes=1), "currency": "usd", "payment_ref": "P-1", "gross_cents": 250, "fee_cents": 25})
    final = paid.json()
    assert final["state"] == "paid" and final["currency"] == "USD" and final["payment_ref"] == "P-1" and final["gross_cents"] == 250
    kinds = [e["kind"] for e in final["events"]]
    assert kinds.count("rejected") == 1 and kinds.count("submitted") == 2 and "accepted" in kinds


def test_minutes_estimate_and_withdraw_over_http(client):
    pkg = package(client); pub = pub_of(client, pkg["id"]); confirm_all(client, pkg); pid = pub["id"]
    assert client.post(f"/api/publications/{pid}/minutes", headers=H, json={"minutes": 18}).json()["hands_on_minutes"] == 18
    assert client.post(f"/api/publications/{pid}/minutes", headers=H, json={"minutes": -3}).status_code == 400
    client.post(f"/api/publications/{pid}/posted", headers=H, json={"post_url": POST})
    e = client.get(f"/api/publications/{pid}/estimate").json()
    assert e["cents"] is None and e["unknown"]                                                               # no eligible views yet: no estimate
    assert client.post(f"/api/publications/{pid}/estimate", headers=H).json()["error"]["code"] == "no_estimate"
    client.post(f"/api/publications/{pid}/metrics", headers=H, json={"public_views": 20000, "eligible_views": 10000})
    assert client.get(f"/api/publications/{pid}/estimate").json()["cents"] == 1250
    assert client.post(f"/api/publications/{pid}/estimate", headers=H).json()["estimated_cents"] == 1250
    assert client.post(f"/api/publications/{pid}/withdraw", headers=H, json={"reason": ""}).status_code in (400, 422)
    assert client.post(f"/api/publications/{pid}/withdraw", headers=H, json={"reason": "taken down by me"}).json()["state"] == "withdrawn"


def test_publish_summary_today_and_csv(client):
    pkg = package(client); pub = pub_of(client, pkg["id"]); confirm_all(client, pkg)
    client.post(f"/api/publications/{pub['id']}/posted", headers=H, json={"post_url": POST, "posted_at": ago(minutes=24)})
    s = client.get("/api/publish").json()["summary"]
    assert s["posted"] == 1 and s["due_soon"] == 1 and s["attention"][0]["reason"] == "Submission due soon"
    t = client.get("/api/today").json()["publish"]
    assert t["due_soon"] == 1 and t["overdue"] == 0 and isinstance(t["campaigns_to_confirm"], list)
    rows = list(csv.DictReader(io.StringIO(client.get("/api/export/publications.csv").text)))
    assert rows[0]["submission_status"] == "awaiting" and rows[0]["test_record"] == "True" and rows[0]["campaign_id"] == "cmp_1" and len(rows[0]["file_sha256"]) == 64
