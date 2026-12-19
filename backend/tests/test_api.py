import asyncio
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event

from app import jobs
from app.config import Settings, settings
from app.db import engine, utcnow
from app.frontend import serve_frontend
from app.main import app
from app.routes.events import stream
from app.scheduler import tick
from app.seed import delete_old_visitors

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


def test_demo_is_off_unless_enabled():
    client = TestClient(app)
    assert client.get("/api/auth/options").json() == {"demo": False}
    assert client.post("/api/auth/demo").status_code == 404


def test_each_demo_visitor_gets_a_private_account_that_expires(monkeypatch, alice, db):
    monkeypatch.setattr(settings, "demo_mode", True)
    first, second = TestClient(app), TestClient(app)
    emails = {c.post("/api/auth/demo").json()["email"] for c in (first, second)}
    assert len(emails) == 2
    assert {m["status"] for m in first.get("/api/monitors").json()} == {"up", "down"}

    # The samples stay as they are, and a visitor can only add a few more.
    tick(db, now=utcnow() + timedelta(hours=20))
    assert jobs.queue_length() == 0
    codes = [first.post("/api/monitors", json=SITE).status_code for _ in range(6)]
    assert codes == [201] * 5 + [400]

    delete_old_visitors(db, utcnow())
    assert first.get("/api/me").status_code == 200
    delete_old_visitors(db, utcnow() + timedelta(days=2))
    assert first.get("/api/me").status_code == 401
    assert alice.get("/api/me").status_code == 200  # real accounts stay


def test_huge_id_is_rejected(alice):
    assert alice.get("/api/monitors/99999999999999").status_code == 422


def test_one_container_setup_serves_pages_safely(tmp_path):
    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "index.html").write_text("the app")
    (tmp_path / "secret.txt").write_text("secret")
    site = FastAPI()
    serve_frontend(site, str(tmp_path / "site"))
    client = TestClient(site)
    assert client.get("/monitors/3").text == "the app"
    assert "Content-Security-Policy" in client.get("/").headers
    assert "secret" not in client.get("/%2e%2e/secret.txt").text
    assert client.get("/api/nope").status_code == 404


def test_hosted_database_links_get_the_right_driver():
    for link in ("postgres://u:p@h/d", "postgresql://u:p@h/d"):
        assert Settings(database_url=link).database_url == "postgresql+psycopg://u:p@h/d"


def test_one_person_cannot_use_up_the_demo(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "client_ip_header", "x-real-visitor")

    def try_demo(ip: str) -> int:
        return TestClient(app).post("/api/auth/demo", headers={"x-real-visitor": ip}).status_code

    assert [try_demo("1.1.1.1") for _ in range(6)] == [201] * 5 + [429]
    assert try_demo("2.2.2.2") == 201


def test_dashboard_stays_quick_with_many_monitors(add, alice):
    tokens = [add(name=f"Job {number}")["ping_token"] for number in range(12)]
    for path in (f"{tokens[0]}/fail", tokens[0], tokens[1]):
        alice.get(f"/api/ping/{path}")

    queries = []
    event.listen(engine, "before_cursor_execute", lambda *args: queries.append(args[2]))
    first, second, third, *_ = alice.get("/api/monitors").json()
    assert len(queries) <= 5  # not one or two for every monitor
    assert [check["ok"] for check in first["recent"]] == [False, True]  # oldest first
    assert len(second["recent"]) == 1 and third["recent"] == []
    assert first["uptime_24h"] < 100 and second["uptime_24h"] == 100
