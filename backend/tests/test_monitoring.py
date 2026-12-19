"""State changes, the scheduler, the worker, and safe outgoing requests."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app import alerts, jobs, outbound, worker
from app.db import SessionLocal, engine, utcnow
from app.models import Check, Incident, Monitor
from app.monitoring import lock_monitor, record_result, uptime_percent
from app.scheduler import delete_old_checks, due, tick

SITE = {"name": "Site", "kind": "http", "url": "https://example.com", "interval_seconds": 60}


def drain() -> list[dict]:
    found = []
    while jobs.queue_length():
        found.append(jobs.next_job())
    return found


def test_website_needs_two_failures_then_recovers(add, db):
    monitor_id = add(**SITE)["id"]
    seen = []
    for ok in (True, False, False, False, True):
        monitor = lock_monitor(db, monitor_id)
        record_result(db, monitor, ok, "HTTP 200" if ok else "HTTP 500")
        seen.append(monitor.status)
    assert seen == ["up", "up", "down", "down", "up"]
    assert [job["event"] for job in drain()] == ["opened", "resolved"]
    incident = db.scalars(select(Incident)).one()
    assert incident.cause == "HTTP 500" and incident.resolved_at


def test_scheduler_queues_a_due_website_once(add, db):
    monitor_id = add(**SITE)["id"]
    tick(db)
    tick(db)
    assert drain() == [{"type": "check", "monitor_id": monitor_id}]
    tick(db, now=utcnow() + timedelta(seconds=61))
    assert len(drain()) == 1


def test_silent_job_goes_down_once_and_a_ping_fixes_it(add, alice, db):
    monitor = add(interval_seconds=3600, grace_seconds=300)
    url = f"/api/monitors/{monitor['id']}"
    tick(db, now=utcnow() + timedelta(days=9))
    assert alice.get(url).json()["status"] == "pending"  # no first ping yet, so no alarm

    assert alice.get(f"/api/ping/{monitor['ping_token']}").json() == {"status": "up"}
    tick(db, now=utcnow() + timedelta(seconds=3600 + 290))
    assert alice.get(url).json()["status"] == "up"  # late, but within the grace period
    for _ in range(2):
        tick(db, now=utcnow() + timedelta(seconds=3600 + 310))
    assert alice.get(url).json()["status"] == "down"
    assert [job["event"] for job in drain()] == ["opened"]

    alice.post(f"/api/ping/{monitor['ping_token']}")
    assert alice.get(url).json()["status"] == "up"


@pytest.mark.skipif(engine.dialect.name == "sqlite", reason="SQLite has no row locks")
def test_scheduler_leaves_a_monitor_alone_while_a_ping_holds_it(add, alice, db):
    monitor = add()
    alice.get(f"/api/ping/{monitor['ping_token']}")
    overdue = due("heartbeat", utcnow() + timedelta(days=2), limit=1)
    with SessionLocal() as ping:
        lock_monitor(ping, monitor["id"])
        assert db.scalar(overdue) is None
        ping.rollback()
    assert db.scalar(overdue).id == monitor["id"]


def test_job_can_report_its_own_failure(add, alice):
    ping = f"/api/ping/{add()['ping_token']}"
    assert alice.get(f"{ping}/fail").json() == {"status": "down"}
    assert alice.get(f"{ping}/typo").status_code == 404
    assert alice.get("/api/ping/unknown").status_code == 404


def test_paused_monitor_ignores_pings_and_closes_its_incident(add, alice, db):
    monitor = add()
    ping = f"/api/ping/{monitor['ping_token']}"
    alice.get(f"{ping}/fail")
    alice.patch(f"/api/monitors/{monitor['id']}", json={"paused": True})
    assert db.scalars(select(Incident)).one().resolved_at
    assert alice.get(ping).json() == {"status": "paused"}


def test_worker_saves_the_result(add, alice, db, monkeypatch):
    monitor = add(**SITE)
    monkeypatch.setattr(outbound, "check_url", lambda url: (True, "HTTP 200", 42))
    worker.handle(db, {"type": "check", "monitor_id": monitor["id"]})
    detail = alice.get(f"/api/monitors/{monitor['id']}").json()
    assert detail["status"] == "up"
    assert detail["recent"][0]["latency_ms"] == 42
    worker.handle(db, {"type": "check", "monitor_id": 999})  # deleted meanwhile: no crash


def test_alert_is_retried(add, alice, db, monkeypatch):
    alice.patch("/api/me", json={"alert_webhook": "https://hooks.slack.com/services/x"})
    alice.get(f"/api/ping/{add(name='Backup')['ping_token']}/fail")
    sent, replies = [], [500, 200]

    def fake_send(method, url, json):
        sent.append(json)
        return replies.pop(0)

    monkeypatch.setattr(outbound, "send", fake_send)
    monkeypatch.setattr(alerts.time, "sleep", lambda seconds: None)
    worker.handle(db, drain()[0])
    assert sent == [{"text": "🔴 Backup is down. Job reported a failure."}] * 2


def test_uptime_counts_only_downtime_inside_the_window():
    now = utcnow()
    hour = timedelta(hours=1)
    monitor = Monitor(created_at=now - 30 * hour, last_checked_at=now)
    old = Incident(started_at=now - 30 * hour, resolved_at=now - 18 * hour)  # 6h inside
    ongoing = Incident(started_at=now - 6 * hour, resolved_at=None)  # 6h inside
    assert uptime_percent(monitor, [old, ongoing], now, 24 * hour) == 50.0
    assert uptime_percent(monitor, [], now, 24 * hour) == 100.0
    assert uptime_percent(Monitor(created_at=now), [], now, 24 * hour) is None


def test_old_checks_are_deleted(add, db):
    monitor_id = add()["id"]
    for days in (1, 40):
        at = utcnow() - timedelta(days=days)
        db.add(Check(monitor_id=monitor_id, ok=True, detail="", created_at=at))
    db.commit()
    delete_old_checks(db)
    assert len(db.scalars(select(Check)).all()) == 1


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://localhost:8000/",
        "http://10.0.0.5/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
    ],
)
def test_private_addresses_are_blocked(url):
    assert outbound.check_url(url) == (False, "Private or local addresses are not allowed", None)


def test_hostname_with_one_private_address_is_blocked(monkeypatch):
    answers = [(0, 0, 0, "", (ip, 443)) for ip in ("93.184.216.34", "192.168.1.1")]
    monkeypatch.setattr(outbound.socket, "getaddrinfo", lambda *a, **k: answers)
    with pytest.raises(outbound.BlockedTarget):
        outbound.send("GET", "https://sneaky.example")
