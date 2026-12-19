"""Makes demo accounts with a day of made-up history.

Visitors get one from the "Try the demo" button. For one you can log in to
again, run: python -m app.seed
"""

import random
import secrets
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .db import SessionLocal, utcnow
from .models import Check, Incident, Monitor, User
from .security import hasher

EMAIL = "demo@example.com"
# name, kind, url, minutes between checks, minutes it has been down
MONITORS = [
    ("Portfolio site", "http", "https://example.com", 5, 0),
    ("Python docs", "http", "https://docs.python.org/3/", 5, 0),
    ("Payments API", "http", "https://payments.invalid/health", 5, 42),
    ("Hourly database backup", "heartbeat", None, 60, 0),
    ("Invoice sync", "heartbeat", None, 120, 0),
]


def create_demo_user(db: Session, email: str, password: str) -> User:
    now = utcnow()
    user = User(email=email, password_hash=hasher.hash(password))
    db.add(user)
    db.flush()

    for name, kind, url, minutes, down_minutes in MONITORS:
        step = timedelta(minutes=minutes)
        down_since = now - timedelta(minutes=down_minutes) if down_minutes else None
        monitor = Monitor(
            user_id=user.id,
            name=name,
            kind=kind,
            url=url,
            interval_seconds=minutes * 60,
            grace_seconds=600,
            is_public=True,
            status="down" if down_since else "up",
            created_at=now - timedelta(days=1),
            last_checked_at=now,
            # Leave the samples alone. Nobody pings the jobs, so they would soon look broken.
            next_check_at=now + timedelta(days=2),
        )
        db.add(monitor)
        db.flush()

        base = random.randint(90, 260)
        at = monitor.created_at
        while at <= now:
            ok = down_since is None or at < down_since
            check = Check(monitor_id=monitor.id, ok=ok, created_at=at, detail="Ping received")
            if kind == "http":
                check.detail = "HTTP 200" if ok else "Could not find that hostname"
                check.latency_ms = int(base * random.uniform(0.8, 1.35)) if ok else None
            db.add(check)
            at += step

        if down_since:
            db.add(Incident(monitor_id=monitor.id, cause=check.detail, started_at=down_since))
    db.commit()
    return user


def create_visitor(db: Session) -> User:
    """A private demo account for one visitor. Nobody knows its password."""
    email = f"demo-{secrets.token_hex(8)}@example.com"
    return create_demo_user(db, email, secrets.token_urlsafe(24))


def delete_old_visitors(db: Session, now: datetime) -> None:
    db.execute(
        delete(User).where(
            User.email.like("demo-%@example.com"), User.created_at < now - timedelta(days=1)
        )
    )
    db.commit()


def main() -> None:
    password = secrets.token_urlsafe(9)
    with SessionLocal() as db:
        if old := db.scalar(select(User).where(User.email == EMAIL)):
            db.delete(old)
            db.commit()
        create_demo_user(db, EMAIL, password)
    print(f"Demo account ready.\n  email:    {EMAIL}\n  password: {password}")


if __name__ == "__main__":
    main()
