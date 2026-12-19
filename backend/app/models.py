"""Four tables: a user owns monitors, and a monitor has checks and incidents."""

import secrets
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, UTCDateTime, utcnow


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    alert_webhook: Mapped[str | None] = mapped_column(String(500))
    status_slug: Mapped[str] = mapped_column(
        String(32), unique=True, default=lambda: secrets.token_hex(6)
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    @property
    def is_demo(self) -> bool:
        return self.email.startswith("demo-") and self.email.endswith("@example.com")


class Monitor(Base):
    __tablename__ = "monitors"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(10))  # "http" or "heartbeat"
    url: Mapped[str | None] = mapped_column(String(500))  # http monitors only
    ping_token: Mapped[str] = mapped_column(
        String(43), unique=True, default=lambda: secrets.token_urlsafe(24)
    )
    interval_seconds: Mapped[int]
    grace_seconds: Mapped[int] = mapped_column(default=60)
    is_public: Mapped[bool] = mapped_column(default=False)

    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending|up|down|paused
    failure_count: Mapped[int] = mapped_column(default=0)
    last_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # When the scheduler should next look at this monitor. Empty means "not yet".
    next_check_at: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship()


class Check(Base):
    __tablename__ = "checks"
    __table_args__ = (Index("ix_checks_monitor_created", "monitor_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(ForeignKey("monitors.id", ondelete="CASCADE"))
    ok: Mapped[bool]
    latency_ms: Mapped[int | None]
    detail: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    cause: Mapped[str] = mapped_column(String(200))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    monitor: Mapped[Monitor] = relationship()
