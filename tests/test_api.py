"""Owner: Ram Prasad M (2025aa05720) - HTTP API contract."""

import pytest
from fastapi.testclient import TestClient

from advisor import api


@pytest.fixture(scope="module")
def client(advisor):
    api.get_advisor.cache_clear()
    api.app.dependency_overrides = {}
    api.get_advisor = lambda: advisor          # reuse the session advisor (same temp memory DB)
    return TestClient(api.app)


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["products"] == 31 and body["chunks"] == 155


def test_chat_and_memory_roundtrip(client):
    r = client.post("/chat", json={"session_id": "api-1", "message": "zero balance savings account"}).json()
    assert r["intent"] == "search" and r["products"] and r["validation"]["ok"]
    mem = client.get("/memory/api-1").json()
    assert mem["profile"]["max_min_balance_inr"] == 0 and mem["shortlist"] == r["products"]
    assert client.delete("/memory/api-1").status_code == 200
    assert client.delete("/memory/api-1").status_code == 404


def test_request_validation(client):
    assert client.post("/chat", json={"session_id": "bad id!", "message": "hi"}).status_code == 422
    assert client.post("/chat", json={"session_id": "ok"}).status_code == 422
