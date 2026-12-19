"""Endpoints that need no login: job pings, status pages and health."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException
from sqlalchemy import select, text

from .. import jobs
from ..db import utcnow
from ..models import Monitor, User
from ..monitoring import lock_monitor, record_result, uptime_percent
from ..schemas import PublicMonitor
from ..security import DB, limit_by_ip
from .monitors import incidents_since

router = APIRouter(prefix="/api", tags=["public"])


def save_ping(db: DB, token: str, ok: bool) -> dict:
    monitor_id = db.scalar(
        select(Monitor.id).where(Monitor.ping_token == token, Monitor.kind == "heartbeat")
    )
    monitor = lock_monitor(db, monitor_id) if monitor_id else None
    if monitor is None:
        raise HTTPException(404, "Unknown ping link")
    if monitor.status == "paused":
        return {"status": "paused"}
    now = utcnow()
    monitor.next_check_at = now + timedelta(
        seconds=monitor.interval_seconds + monitor.grace_seconds
    )
    record_result(db, monitor, ok, "Ping received" if ok else "Job reported a failure", now=now)
    return {"status": monitor.status}


# GET as well as POST, so a plain `curl <link>` works from any script.
@router.api_route("/ping/{token}", methods=["GET", "POST"], dependencies=[limit_by_ip("ping", 120)])
def ping(token: str, db: DB):
    """A job calls this when it finishes."""
    return save_ping(db, token, ok=True)


@router.api_route(
    "/ping/{token}/fail", methods=["GET", "POST"], dependencies=[limit_by_ip("ping", 120)]
)
def ping_failure(token: str, db: DB):
    """A job calls this to say it ran but something went wrong."""
    return save_ping(db, token, ok=False)


@router.get("/status/{slug}", response_model=list[PublicMonitor])
def status_page(slug: str, db: DB):
    user = db.scalar(select(User).where(User.status_slug == slug))
    if user is None:
        raise HTTPException(404, "Status page not found")
    now, week = utcnow(), timedelta(days=7)
    query = (
        select(Monitor)
        .where(Monitor.user_id == user.id, Monitor.is_public.is_(True))
        .order_by(Monitor.name)
    )
    monitors = db.scalars(query).all()
    incidents = incidents_since(db, monitors, now - week)
    page = []
    for monitor in monitors:
        item = PublicMonitor.model_validate(monitor)
        item.uptime_7d = uptime_percent(monitor, incidents[monitor.id], now, week)
        page.append(item)
    return page


@router.get("/health")
def health(db: DB):
    db.execute(text("SELECT 1"))
    jobs.client.ping()
    return {"status": "ok"}
