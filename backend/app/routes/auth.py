from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import jobs
from ..alerts import send_webhook
from ..config import settings
from ..models import User
from ..schemas import Credentials, ProfileUpdate, UserOut
from ..security import (
    COOKIE,
    DB,
    CurrentUser,
    hasher,
    limit_by_ip,
    start_session,
    verify_password,
)
from ..seed import create_visitor

router = APIRouter(prefix="/api", tags=["account"])


@router.post(
    "/auth/register",
    status_code=201,
    response_model=UserOut,
    dependencies=[limit_by_ip("register", 10, 3600)],
)
def register(body: Credentials, response: Response, db: DB):
    user = User(email=body.email.lower(), password_hash=hasher.hash(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "That email already has an account") from None
    start_session(response, user)
    return user


@router.post("/auth/login", response_model=UserOut, dependencies=[limit_by_ip("login", 10)])
def login(body: Credentials, response: Response, db: DB):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not verify_password(user.password_hash if user else None, body.password):
        raise HTTPException(401, "Wrong email or password")
    start_session(response, user)
    return user


@router.get("/auth/options")
def login_options():
    """Tells the login page whether to offer the demo."""
    return {"demo": settings.demo_mode}


@router.post(
    "/auth/demo",
    status_code=201,
    response_model=UserOut,
    dependencies=[limit_by_ip("demo", 5, 3600)],
)
def start_demo(response: Response, db: DB):
    if not settings.demo_mode:
        raise HTTPException(404, "The demo is turned off")
    if not jobs.allow("demo-total", limit=200, window_seconds=86400):
        raise HTTPException(429, "The demo is busy today. You can still create an account.")
    user = create_visitor(db)
    start_session(response, user)
    return user


@router.post("/auth/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileUpdate, user: CurrentUser, db: DB):
    user.alert_webhook = body.alert_webhook
    db.commit()
    return user


@router.post("/me/test-alert", status_code=204, dependencies=[limit_by_ip("test-alert", 5)])
def test_alert(user: CurrentUser):
    if not user.alert_webhook:
        raise HTTPException(400, "Save a webhook URL first")
    if not send_webhook(user.alert_webhook, "Test alert from JobPulse.", tries=1):
        raise HTTPException(502, "The webhook didn't accept the message. Check the URL.")
