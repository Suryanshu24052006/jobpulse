"""Takes jobs off the queue: checks websites and sends alerts.

Run as many copies as you like; Redis gives each job to just one of them.
"""

import logging
import signal
import threading
import time

from prometheus_client import start_http_server
from sqlalchemy.orm import Session

from . import alerts, jobs, metrics, outbound
from .config import settings
from .db import SessionLocal
from .models import Incident, Monitor
from .monitoring import lock_monitor, record_result

log = logging.getLogger("worker")


def check_website(db: Session, monitor_id: int) -> None:
    monitor = db.get(Monitor, monitor_id)
    if monitor is None or monitor.status == "paused" or not monitor.url:
        return
    url = monitor.url
    db.rollback()  # let go of the database while we wait on the network

    ok, detail, latency = outbound.check_url(url)
    metrics.checks.labels(result="ok" if ok else "failed").inc()

    # The monitor may have been paused, edited or deleted in the meantime.
    monitor = lock_monitor(db, monitor_id)
    if monitor and monitor.status != "paused" and monitor.url == url:
        record_result(db, monitor, ok, detail, latency)


def send_alert(db: Session, incident_id: int, event: str) -> None:
    incident = db.get(Incident, incident_id)
    if incident is None or not incident.monitor.user.alert_webhook:
        return
    url, text = incident.monitor.user.alert_webhook, alerts.alert_text(incident, event)
    db.rollback()
    alerts.send_webhook(url, text)


def handle(db: Session, job: dict) -> None:
    if job["type"] == "check":
        check_website(db, job["monitor_id"])
    elif job["type"] == "alert":
        send_alert(db, job["incident_id"], job["event"])


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its logs include secret webhook URLs
    start_http_server(settings.metrics_port)
    # Docker sends SIGTERM to stop us. Finish the current round first.
    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    log.info("started")
    while not stopping.is_set():
        try:
            if job := jobs.next_job():
                with SessionLocal() as db:
                    handle(db, job)
        except Exception:
            log.exception("job failed")
            time.sleep(1)


if __name__ == "__main__":
    main()
