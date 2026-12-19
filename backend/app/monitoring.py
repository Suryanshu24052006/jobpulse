"""The heart of JobPulse: what a check result means.

Both websites and cron jobs end up in `record_result`. It decides when a
monitor changes state, and opens or closes the incident that goes with it.
"""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs
from .db import utcnow
from .models import Check, Incident, Monitor

# One failed request is often just a network blip, so a website must fail twice
# in a row. A cron job already has a grace period, so one miss is enough.
FAILURES_BEFORE_DOWN = {"http": 2, "heartbeat": 1}


def lock_monitor(db: Session, monitor_id: int) -> Monitor | None:
    """Load a monitor and hold its row, so two processes can't update it at once."""
    return db.scalar(
        select(Monitor)
        .where(Monitor.id == monitor_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def close_incident(db: Session, monitor: Monitor, now: datetime) -> Incident | None:
    incident = db.scalar(
        select(Incident)
        .where(Incident.monitor_id == monitor.id, Incident.resolved_at.is_(None))
        .order_by(Incident.id.desc())
        .limit(1)
    )
    if incident:
        incident.resolved_at = now
    return incident


def record_result(
    db: Session,
    monitor: Monitor,
    ok: bool,
    detail: str,
    latency_ms: int | None = None,
    now: datetime | None = None,
) -> None:
    """Save a result, update the monitor, commit, then announce what changed.

    The caller must already hold the monitor's row lock.
    """
    now = now or utcnow()
    detail = detail[:200]
    db.add(
        Check(monitor_id=monitor.id, ok=ok, detail=detail, latency_ms=latency_ms, created_at=now)
    )
    monitor.last_checked_at = now
    incident, event = None, ""

    if ok:
        if monitor.status == "down":
            incident, event = close_incident(db, monitor, now), "resolved"
        monitor.status = "up"
        monitor.failure_count = 0
    else:
        monitor.failure_count += 1
        enough = monitor.failure_count >= FAILURES_BEFORE_DOWN[monitor.kind]
        if enough and monitor.status != "down":
            monitor.status = "down"
            incident = Incident(monitor_id=monitor.id, cause=detail, started_at=now)
            event = "opened"
            db.add(incident)

    # Commit first, so a worker never hears about an incident it can't read yet.
    db.commit()
    if incident:
        jobs.push_alert(incident.id, event)
    jobs.publish_change(monitor.user_id, monitor.id)


def uptime_percent(
    monitor: Monitor, incidents: list[Incident], now: datetime, window: timedelta
) -> float | None:
    """Share of the window not covered by incidents. None before the first result."""
    if monitor.last_checked_at is None:
        return None
    start = max(monitor.created_at, now - window)
    total = (now - start).total_seconds()
    if total <= 0:
        return None
    down = sum(
        max(0.0, ((i.resolved_at or now) - max(i.started_at, start)).total_seconds())
        for i in incidents
    )
    return round(max(0.0, 100 * (1 - down / total)), 2)
