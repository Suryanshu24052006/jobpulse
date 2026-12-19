import asyncio

import pytest
from fastapi.testclient import TestClient

from app import jobs
from app.main import app
from app.routes.events import stream

SITE = {"name": "Site", "kind": "http", "url": "https://example.com", "interval_seconds": 60}


def test_login_flow(alice):
    assert alice.get("/api/me").json()["email"] == "alice@example.com"
    alice.post("/api/auth/logout")
    assert alice.get("/api/me").status_code == 401

    good = {"email": "Alice@Example.com", "password": "correct horse"}
    assert alice.post("/api/auth/login", json={**good, "password": "wrong one"}).status_code == 401
    reply = alice.post("/api/auth/login", json=good)
    assert reply.status_code == 200
    assert "HttpOnly" in reply.headers["set-cookie"]
    assert "password" not in reply.text


def test_duplicate_email_is_rejected(alice):
    body = {"email": "ALICE@example.com", "password": "another pass"}
    assert alice.post("/api/auth/register", json=body).status_code == 409


def test_login_is_rate_limited():
    body = {"email": "nobody@example.com", "password": "guess guess"}
    client = TestClient(app)
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


def test_tampered_cookie_is_rejected():
    client = TestClient(app, cookies={"jobpulse_session": "not.a.token"})
    assert client.get("/api/monitors").status_code == 401


def test_users_cannot_touch_each_others_monitors(add, bob):
    url = f"/api/monitors/{add()['id']}"
    assert bob.get("/api/monitors").json() == []
    assert bob.get(url).status_code == 404
    assert bob.patch(url, json={"name": "mine"}).status_code == 404
    assert bob.delete(url).status_code == 404


def test_create_edit_and_delete(add, alice):
    monitor = add(**SITE)
    url = f"/api/monitors/{monitor['id']}"
    assert monitor["status"] == "pending"
    assert alice.patch(url, json={"name": "Renamed"}).json()["name"] == "Renamed"
    assert alice.patch(url, json={"paused": True}).json()["status"] == "paused"
    assert alice.patch(url, json={"paused": False}).json()["status"] == "pending"
    assert alice.get(url).json()["url"] == SITE["url"]
    assert alice.delete(url).status_code == 204
    assert alice.get(url).status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"url": None},
        {"url": "ftp://example.com"},
        {"url": "javascript:alert(1)"},
        {"interval_seconds": 1},
        {"name": "   "},
    ],
)
def test_bad_monitors_are_rejected(alice, change):
    assert alice.post("/api/monitors", json={**SITE, **change}).status_code == 422


def test_required_fields_cannot_be_cleared(add, alice):
    url = f"/api/monitors/{add(**SITE)['id']}"
    assert alice.patch(url, json={"url": None}).status_code == 422
    assert alice.patch(url, json={"name": None}).status_code == 422


def test_status_page_shows_only_public_monitors_and_no_secrets(add, alice):
    secret = add(name="Public job", is_public=True)["ping_token"]
    add(name="Private job")
    slug = alice.get("/api/me").json()["status_slug"]
    reply = TestClient(app).get(f"/api/status/{slug}")
    assert [m["name"] for m in reply.json()] == ["Public job"]
    assert secret not in reply.text
    assert TestClient(app).get("/api/status/nope").status_code == 404


def test_metrics_never_contain_ping_tokens(add, alice):
    token = add()["ping_token"]
    alice.get(f"/api/ping/{token}")
    assert alice.get("/api/health").json() == {"status": "ok"}
    metrics = alice.get("/metrics").text
    assert 'route="/api/ping/{token}"' in metrics
    assert token not in metrics


def test_live_events_need_a_login():
    assert TestClient(app).get("/api/events").status_code == 401


def test_live_events_reach_only_their_owner():
    async def first_update() -> str:
        updates = stream(user_id=1)
        assert await anext(updates) == ": connected\n\n"
        jobs.publish_change(user_id=2, monitor_id=20)
        jobs.publish_change(user_id=1, monitor_id=10)
        async for text in updates:
            if text.startswith("data:"):
                return text
        return ""

    assert asyncio.run(asyncio.wait_for(first_update(), 5)) == 'data: {"monitor_id": 10}\n\n'
