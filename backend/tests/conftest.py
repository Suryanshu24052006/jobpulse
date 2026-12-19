import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-hs256"

import fakeredis
import pytest
from fastapi.testclient import TestClient

from app import jobs
from app.db import Base, SessionLocal, engine
from app.main import app


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    server = fakeredis.FakeServer()
    monkeypatch.setattr(jobs, "client", fakeredis.FakeRedis(server=server, decode_responses=True))
    monkeypatch.setattr(
        jobs, "listener", lambda: fakeredis.FakeAsyncRedis(server=server, decode_responses=True)
    )


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def sign_up(email: str) -> TestClient:
    client = TestClient(app)
    reply = client.post("/api/auth/register", json={"email": email, "password": "correct horse"})
    assert reply.status_code == 201, reply.text
    return client


@pytest.fixture
def alice():
    return sign_up("alice@example.com")


@pytest.fixture
def bob():
    return sign_up("bob@example.com")


@pytest.fixture
def add(alice):
    """Creates a monitor for Alice; a cron job unless told otherwise."""

    def create(**fields):
        body = {"name": "Backup", "kind": "heartbeat", "interval_seconds": 3600, **fields}
        reply = alice.post("/api/monitors", json=body)
        assert reply.status_code == 201, reply.text
        return reply.json()

    return create
