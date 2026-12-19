"""Once a second, find monitors that are due and act on them.

Websites are handed to the workers, since a slow site could take ten seconds.
Overdue cron jobs are marked down right here, since that is only a database write.
"""

import logging
import signal
import threading
import time
from datetime import datetime, timedelta

from prometheus_client import start_http_server
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import jobs, metrics
from .config import settings
from .db import SessionLocal, utcnow
from .models import Check, Monitor
from .monitoring import record_result
from .seed import delete_old_visitors

log = logging.getLogger("scheduler")


def due(kind: str, now: datetime, limit: int):
    # SKIP LOCKED lets a second scheduler run without doing the same work twice.
    return (
        select(Monitor)
        .where(Monitor.kind == kind, Monitor.next_check_at <= now, Monitor.status != "paused")
        .order_by(Monitor.next_check_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )


def tick(db: Session, now: datetime | None = None) -> None:
    now = now or utcnow()

    websites = db.scalars(due("http", now, limit=200)).all()
    for monitor in websites:
        monitor.next_check_at = now + timedelta(seconds=monitor.interval_seconds)
    db.commit()
    for monitor in websites:
        jobs.push_check(monitor.id)

    # One at a time, because record_result commits and so releases the lock.
    while monitor := db.scalar(due("heartbeat", now, limit=1)):
        monitor.next_check_at = None  # nothing more to do until it pings again
        record_result(db, monitor, ok=False, detail="No ping arrived in time", now=now)


def delete_old_checks(db: Session) -> None:
    cutoff = utcnow() - timedelta(days=settings.check_retention_days)
    db.execute(delete(Check).where(Check.created_at < cutoff))
    db.commit()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    start_http_server(settings.metrics_port)
    # Docker sends SIGTERM to stop us. Finish the current round first.
    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    log.info("started")
    last_cleanup = float("-inf")
    while not stopping.is_set():
        try:
            with SessionLocal() as db:
                tick(db)
                if time.monotonic() - last_cleanup > 3600:
                    delete_old_checks(db)
                    delete_old_visitors(db, utcnow())
                    last_cleanup = time.monotonic()
            metrics.queue_length.set(jobs.queue_length())
        except Exception:
            log.exception("tick failed, trying again")
        time.sleep(1)


if __name__ == "__main__":
    main()
