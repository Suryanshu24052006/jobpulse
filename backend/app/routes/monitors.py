from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import jobs
from ..config import settings
from ..db import utcnow
from ..models import Check, Incident, Monitor, User
from ..monitoring import close_incident, lock_monitor, uptime_percent
from ..schemas import (
    CheckOut,
    IncidentOut,
    MonitorCreate,
    MonitorDetail,
    MonitorOut,
    MonitorUpdate,
)
from ..security import DB, CurrentUser

router = APIRouter(prefix="/api/monitors", tags=["monitors"])
# Postgres can't look up a number bigger than its id column holds.
MonitorId = Annotated[int, Path(ge=1, le=2**31 - 1)]


def incidents_since(db: Session, monitor: Monitor, since: datetime) -> list[Incident]:
    return list(
        db.scalars(
            select(Incident).where(
                Incident.monitor_id == monitor.id,
                or_(Incident.resolved_at.is_(None), Incident.resolved_at > since),
            )
        )
    )


def recent_checks(db: Session, monitor: Monitor, limit: int) -> list[CheckOut]:
    """The latest checks, oldest first so charts read left to right."""
    rows = db.scalars(
        select(Check)
        .where(Check.monitor_id == monitor.id)
        .order_by(Check.created_at.desc())
        .limit(limit)
    ).all()
    return [CheckOut.model_validate(row) for row in reversed(rows)]


def describe[T: MonitorOut](
    db: Session, monitor: Monitor, schema: type[T] = MonitorOut, checks: int = 30
) -> T:
    now, day = utcnow(), timedelta(days=1)
    out = schema.model_validate(monitor)
    out.recent = recent_checks(db, monitor, checks)
    out.uptime_24h = uptime_percent(monitor, incidents_since(db, monitor, now - day), now, day)
    return out


def get_own(db: Session, user: User, monitor_id: int, lock: bool = False) -> Monitor:
    monitor = lock_monitor(db, monitor_id) if lock else db.get(Monitor, monitor_id)
    # The same answer for "missing" and "not yours", so ids reveal nothing.
    if monitor is None or monitor.user_id != user.id:
        raise HTTPException(404, "Monitor not found")
    return monitor


@router.get("", response_model=list[MonitorOut])
def list_monitors(user: CurrentUser, db: DB):
    query = select(Monitor).where(Monitor.user_id == user.id).order_by(Monitor.id)
    return [describe(db, monitor) for monitor in db.scalars(query).all()]


@router.post("", status_code=201, response_model=MonitorOut)
def create_monitor(body: MonitorCreate, user: CurrentUser, db: DB):
    count = db.scalar(select(func.count(Monitor.id)).where(Monitor.user_id == user.id))
    limit = settings.max_monitors_per_demo if user.is_demo else settings.max_monitors_per_user
    if count >= limit:
        raise HTTPException(400, f"You can have up to {limit} monitors")
    monitor = Monitor(user_id=user.id, **body.model_dump())
    # Check websites right away. A cron job's clock starts at its first ping.
    monitor.next_check_at = utcnow() if monitor.kind == "http" else None
    db.add(monitor)
    db.commit()
    return describe(db, monitor)


@router.get("/{monitor_id}", response_model=MonitorDetail)
def get_monitor(monitor_id: MonitorId, user: CurrentUser, db: DB):
    monitor = get_own(db, user, monitor_id)
    out = describe(db, monitor, MonitorDetail, checks=100)
    latest = (
        select(Incident)
        .where(Incident.monitor_id == monitor.id)
        .order_by(Incident.id.desc())
        .limit(20)
    )
    out.incidents = [IncidentOut.model_validate(row) for row in db.scalars(latest)]
    return out


@router.patch("/{monitor_id}", response_model=MonitorOut)
def update_monitor(monitor_id: MonitorId, body: MonitorUpdate, user: CurrentUser, db: DB):
    monitor = get_own(db, user, monitor_id, lock=True)
    changes = body.model_dump(exclude_unset=True)
    paused = changes.pop("paused", None)
    if monitor.kind == "heartbeat":
        changes.pop("url", None)
    for field, value in changes.items():
        setattr(monitor, field, value)

    now = utcnow()
    if paused and monitor.status != "paused":
        close_incident(db, monitor, now)
        monitor.status, monitor.next_check_at = "paused", None
    elif paused is False and monitor.status == "paused":
        monitor.status, monitor.failure_count = "pending", 0

    timing_changed = bool({"url", "interval_seconds", "grace_seconds"} & changes.keys())
    if monitor.status != "paused" and (timing_changed or paused is False):
        if monitor.kind == "http":
            monitor.next_check_at = now
        elif monitor.next_check_at and monitor.last_checked_at:
            monitor.next_check_at = monitor.last_checked_at + timedelta(
                seconds=monitor.interval_seconds + monitor.grace_seconds
            )
    db.commit()
    jobs.publish_change(user.id, monitor.id)
    return describe(db, monitor)


@router.delete("/{monitor_id}", status_code=204)
def delete_monitor(monitor_id: MonitorId, user: CurrentUser, db: DB):
    db.delete(get_own(db, user, monitor_id))
    db.commit()
    jobs.publish_change(user.id, monitor_id)
