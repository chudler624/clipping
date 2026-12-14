"""Structured owner feedback: stored and counted, never changes behaviour."""
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend import models
from backend.security import COOKIE
from conftest import seed_data

H = {"x-clipops": "1"}


@pytest.fixture
def client(settings):
    a = create_app(settings)
    with a.state.factory() as s: seed_data(s, settings)
    c = TestClient(a, base_url="http://127.0.0.1:8765"); c.cookies.set(COOKIE, a.state.token)
    return c


def test_feedback_is_stored_and_summarised(client):
    r = client.post("/api/feedback", headers=H, json={"scope": "clip", "category": "headlines", "text": "Options are still too tame", "clip_id": "clp_1"}); assert r.status_code == 201, r.text
    client.post("/api/feedback", headers=H, json={"scope": "general", "category": "production", "text": "Show me when the GPU is busy"})
    client.post("/api/feedback", headers=H, json={"scope": "general", "category": "production", "text": "Another production note"})
    s = client.get("/api/feedback").json()
    assert s["counts"]["production"] == 2 and s["counts"]["headlines"] == 1 and s["items"][0]["text"] == "Another production note"
    assert s["note"].startswith("Feedback is recorded")


def test_feedback_validation(client):
    assert client.post("/api/feedback", headers=H, json={"scope": "general", "category": "other", "text": "  "}).status_code == 400
    assert client.post("/api/feedback", headers=H, json={"scope": "bogus", "category": "other", "text": "x"}).status_code == 400
    assert client.post("/api/feedback", headers=H, json={"scope": "clip", "category": "other", "text": "x", "clip_id": "nope"}).status_code == 404
    assert client.post("/api/feedback", headers=H, json={"scope": "general", "category": "other", "text": "x" * 3000}).status_code == 422
