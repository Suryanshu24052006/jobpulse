from datetime import timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Cookie, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from . import jobs
from .config import settings
from .db import get_db, utcnow
from .models import User

COOKIE = "jobpulse_session"
# OWASP's recommended settings. The library's default uses 64 MB per login, which is
# a lot for a small server when several people log in at once.
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
# Checked when the email is unknown, so both cases take the same time and
# nobody can find out which emails have accounts by timing the login.
DUMMY_HASH = hasher.hash("not a real password")


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        hasher.verify(password_hash or DUMMY_HASH, password)
    except VerificationError:
        return False
    return password_hash is not None


def start_session(response: Response, user: User) -> None:
    lifetime = timedelta(days=settings.session_days)
    claims = {"sub": str(user.id), "exp": utcnow() + lifetime}
    # httponly keeps the cookie away from JavaScript; samesite stops other
    # websites from using it to make changes.
    response.set_cookie(
        COOKIE,
        jwt.encode(claims, settings.jwt_secret, algorithm="HS256"),
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )


DB = Annotated[Session, Depends(get_db)]


def current_user(db: DB, jobpulse_session: Annotated[str | None, Cookie()] = None) -> User:
    try:
        claims = jwt.decode(jobpulse_session or "", settings.jwt_secret, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Please log in") from None
    user = db.get(User, int(claims["sub"]))
    if user is None:
        raise HTTPException(401, "Please log in")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def limit_by_ip(name: str, limit: int, window_seconds: int = 60):
    def check(request: Request) -> None:
        ip = request.headers.get(settings.client_ip_header) if settings.client_ip_header else None
        ip = ip or (request.client.host if request.client else "unknown")
        if not jobs.allow(f"{name}:{ip}", limit, window_seconds):
            raise HTTPException(429, "Too many requests, please try again later")

    return Depends(check)
