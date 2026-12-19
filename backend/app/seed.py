"""Fill a demo account with a day of made-up history: python -m app.seed"""

import random
import secrets
from datetime import timedelta

from sqlalchemy import select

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


def main() -> None:
    now = utcnow()
    password = secrets.token_urlsafe(9)
    with SessionLocal() as db:
        if old := db.scalar(select(User).where(User.email == EMAIL)):
            db.delete(old)
            db.commit()
        user = User(email=EMAIL, password_hash=hasher.hash(password))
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
                next_check_at=now + step + timedelta(minutes=10),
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
    print(f"Demo account ready.\n  email:    {EMAIL}\n  password: {password}")


if __name__ == "__main__":
    main()
