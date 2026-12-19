"""All settings come from environment variables, with defaults that suit local development."""

import re
import secrets

from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"validate_default": True}

    database_url: str = "sqlite:///./jobpulse.db"
    redis_url: str = "redis://localhost:6379/0"

    # Signs login cookies. Left empty, a random key is made at startup, which
    # works but logs everyone out whenever the API restarts.
    jwt_secret: str = ""
    session_days: int = 7
    cookie_secure: bool = False

    # Monitors fetch URLs that users type in. Keep this off unless you trust
    # every user, or they could probe your private network.
    allow_private_targets: bool = False

    # Shows a "Try the demo" button that makes a throwaway account.
    demo_mode: bool = False

    # Only for the one-container setup in deploy/.
    static_dir: str = ""
    client_ip_header: str = ""

    request_timeout_seconds: float = 10
    max_monitors_per_user: int = 50
    max_monitors_per_demo: int = 10
    check_retention_days: int = 30
    metrics_port: int = 9100  # scheduler and worker only

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, value: str) -> str:
        # Hosting services hand out postgres:// links, but SQLAlchemy wants the driver's name.
        return re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", value)

    @field_validator("jwt_secret")
    @classmethod
    def strong_secret(cls, value: str) -> str:
        if not value:
            return secrets.token_urlsafe(48)
        if len(value) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return value


settings = Settings()
