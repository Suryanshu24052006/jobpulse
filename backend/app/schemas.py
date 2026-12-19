"""The shape of every request and response."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

_http_url = TypeAdapter(HttpUrl)


def _must_be_http(value: str) -> str:
    _http_url.validate_python(value)
    return value


WebUrl = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500), AfterValidator(_must_be_http)
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Interval = Annotated[int, Field(ge=30, le=31 * 86400)]
Grace = Annotated[int, Field(ge=30, le=7 * 86400)]


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class ProfileUpdate(BaseModel):
    alert_webhook: WebUrl | None


class MonitorCreate(BaseModel):
    name: Name
    kind: Literal["http", "heartbeat"]
    url: WebUrl | None = None
    interval_seconds: Interval
    grace_seconds: Grace = 60
    is_public: bool = False

    @model_validator(mode="after")
    def url_matches_kind(self):
        if self.kind == "http" and not self.url:
            raise ValueError("A website monitor needs a URL")
        if self.kind == "heartbeat":
            self.url = None
        return self


class MonitorUpdate(BaseModel):
    """Send only the fields you want to change. None of them may be null."""

    name: Name = ""
    url: WebUrl = ""
    interval_seconds: Interval = 0
    grace_seconds: Grace = 0
    is_public: bool = False
    paused: bool = False


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserOut(Out):
    email: str
    alert_webhook: str | None
    status_slug: str


class CheckOut(Out):
    ok: bool
    latency_ms: int | None
    detail: str
    created_at: datetime


class IncidentOut(Out):
    id: int
    cause: str
    started_at: datetime
    resolved_at: datetime | None


class MonitorOut(Out):
    id: int
    name: str
    kind: str
    url: str | None
    ping_token: str
    interval_seconds: int
    grace_seconds: int
    is_public: bool
    status: str
    last_checked_at: datetime | None
    next_check_at: datetime | None
    uptime_24h: float | None = None
    recent: list[CheckOut] = []


class MonitorDetail(MonitorOut):
    incidents: list[IncidentOut] = []


class PublicMonitor(Out):
    """What strangers can see. Never add the URL or the ping token here."""

    name: str
    status: str
    last_checked_at: datetime | None
    uptime_7d: float | None = None
