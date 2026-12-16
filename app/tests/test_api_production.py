"""Production endpoints over HTTP: register, authorise, readiness gating, start, status, cancel."""
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import models, requirements as R
from backend.security import COOKIE
from conftest import make_mp4

H = {"x-clipops": "1"}
FAKE = [sys.executable, str(Path(__file__).parent / "fake_adapter.py")]


@pytest.fixture
def env(settings, tmp_path):
    settings.adapter_cmd = FAKE
    a = create_app(settings)
    a.state.prober = lambda p: {"duration_s": 90.0, "width": 1920, "height": 1080}
    a.state.installed_models = lambda: ["gpt-oss:20b", "qwen3.5:9b"]
    with a.state.factory() as s:
        s.add(models.Campaign(id="cmp_n", key="acme", name="Acme")); s.commit()
    f = tmp_path / "ep.mp4"; make_mp4(f, b"bytes"); wm = tmp_path / "wm.png"; wm.write_bytes(b"png")
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    return c, a, f, wm


def test_start_is_refused_until_ready_and_the_reasons_are_listed(env):
    c, a, f, wm = env
    r = c.get("/api/campaigns/cmp_n/production-readiness").json()
    assert r["can_start"] is False and any("No source footage" in m for m in r["missing"])
    src = c.post("/api/campaigns/cmp_n/sources", headers=H, json={"path": str(f)}); assert src.status_code == 201 and src.json()["authorized"] is False
    sid = src.json()["id"]
    bad = c.post("/api/campaigns/cmp_n/productions", headers=H, json={"source_id": sid}); assert bad.status_code == 409 and bad.json()["error"]["code"] == "not_ready"
    assert c.post(f"/api/sources/{sid}/authorize", headers=H, json={"note": "ok"}).status_code == 400
    assert c.post(f"/api/sources/{sid}/authorize", headers=H, json={"note": "Owner supplied this file for the campaign"}).json()["authorized"] is True
    rd = c.get("/api/campaigns/cmp_n/production-readiness").json()
    # unresolved disclosure wording and an unknown watermark rule are publication warnings, never render blockers: a clean draft can be made, and nothing is guessed
    assert rd["can_start"] is True and not any("paid-promotion" in m or "watermark" in m.lower() for m in rd["missing"])
    assert {w["id"] for w in rd["warnings"]} == {"watermark.rules", "disclosure.wording"}
    assert {w["label"] for w in rd["warnings"]} == {"Check watermark rules", "Disclosure confirmation needed"}
    assert c.put("/api/campaigns/cmp_n/disclosure", headers=H, json={"wording": "ad", "overlay_seconds": 5}).status_code == 200
    assert {w["id"] for w in c.get("/api/campaigns/cmp_n/production-readiness").json()["warnings"]} == {"watermark.rules"}
    run = c.post("/api/campaigns/cmp_n/productions", headers=H, json={"source_id": sid, "target_count": 2, "label": "integration test"}); assert run.status_code == 201, run.text
    rid = run.json()["id"]
    assert c.post("/api/campaigns/cmp_n/productions", headers=H, json={"source_id": sid}).status_code == 409                # duplicate prevention
    assert c.get(f"/api/productions/{rid}").json()["status"] in {"queued", "running"}
    assert [x["id"] for x in c.get("/api/productions?campaign_id=cmp_n").json()["runs"]] == [rid]
    assert c.post(f"/api/productions/{rid}/cancel", headers=H).json()["status"] == "cancelled"
    assert c.post(f"/api/productions/{rid}/cancel", headers=H).status_code == 400


def test_bad_inputs_and_missing_header(env):
    c, a, f, wm = env
    assert c.post("/api/campaigns/cmp_n/sources", json={"path": str(f)}).status_code in (400, 403)                           # writes need the header
    assert c.post("/api/campaigns/cmp_n/sources", headers=H, json={"path": "relative.mp4"}).status_code == 400
    assert c.post("/api/campaigns/nope/sources", headers=H, json={"path": str(f)}).status_code == 404
    assert c.get("/api/productions/run_0123456789").status_code == 404
    assert c.post("/api/campaigns/cmp_n/productions", headers=H, json={"source_id": "src_x", "target_count": 99}).status_code in (400, 404)


def test_a_clip_whose_first_render_is_still_running_does_not_break_review_library_or_today(env):
    """Found by the real-engine integration run: a production clip exists (with a queued/running render job) before it has any version."""
    c, a, f, wm = env
    with a.state.factory() as s:
        s.add(models.Source(id="src_w", campaign_id="cmp_n", profile="x", path="C:/none.mp4", duration_s=1.0)); s.flush()
        s.add(models.Clip(id="clp_wait", campaign_id="cmp_n", source_id="src_w", code="G01", role="main")); s.commit()
    for url in ("/api/clips", "/api/library", "/api/today", "/api/publish"):
        r = c.get(url); assert r.status_code == 200, (url, r.text[:200])
    assert "G01" not in [x["code"] for x in c.get("/api/clips").json()["clips"]]
    assert "G01" not in [x["code"] for x in c.get("/api/library").json()["items"]]
    assert c.get("/api/today").json()["total_clips"] == 0


def test_resume_endpoint_refuses_a_running_production_and_names_the_reason(env):
    c, a, f, wm = env
    sid = c.post("/api/campaigns/cmp_n/sources", headers=H, json={"path": str(f)}).json()["id"]
    c.post(f"/api/sources/{sid}/authorize", headers=H, json={"note": "Owner supplied this file for the campaign"})
    rid = c.post("/api/campaigns/cmp_n/productions", headers=H, json={"source_id": sid, "target_count": 1}).json()["id"]
    r = c.post(f"/api/productions/{rid}/resume", headers=H)
    assert r.status_code == 400 and r.json()["error"]["code"] == "not_resumable" and "still" in r.json()["error"]["message"]
    assert c.post("/api/productions/run_0000000000/resume", headers=H).status_code in (400, 404)
