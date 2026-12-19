"""Uses a running JobPulse like a real person would. Needs only Python.

    python scripts/smoke_test.py http://localhost:8080
"""

import http.cookiejar
import json
import sys
import time
import urllib.request
import uuid

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
browser = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def call(method: str, path: str, body: dict | None = None):
    request = urllib.request.Request(
        f"{BASE}/api{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with browser.open(request, timeout=10) as reply:
        return json.loads(reply.read() or "null")


def wait_for(what: str, ready, seconds: int = 40) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if ready():
            print(f"ok   {what}")
            return
        time.sleep(0.5)
    sys.exit(f"FAIL {what}")


with browser.open(BASE, timeout=10) as page:
    assert b'id="root"' in page.read()
print("ok   the website loads")

email = f"smoke-{uuid.uuid4().hex[:8]}@example.com"
call("POST", "/auth/register", {"email": email, "password": uuid.uuid4().hex})
print("ok   sign up")

job = call(
    "POST", "/monitors", {"name": "Job", "kind": "heartbeat", "interval_seconds": 30, "grace_seconds": 30}
)
call("GET", f"/ping/{job['ping_token']}/fail")
call("GET", f"/ping/{job['ping_token']}")
detail = call("GET", f"/monitors/{job['id']}")
assert detail["status"] == "up" and detail["incidents"][0]["resolved_at"], detail
print("ok   a failed job opens an incident and the next ping closes it")

# The server never ends this response, so read it line by line until news arrives.
with browser.open(f"{BASE}/api/events", timeout=40) as live:
    live.readline()
    call("GET", f"/ping/{job['ping_token']}")
    wait_for("an open dashboard hears about the ping", lambda: live.readline().startswith(b"data:"))

# This name never exists, so the result is the same with or without internet.
site = call(
    "POST",
    "/monitors",
    {"name": "Site", "kind": "http", "url": "https://jobpulse.invalid", "interval_seconds": 30},
)
wait_for(
    "the scheduler queues a website and a worker checks it",
    lambda: call("GET", f"/monitors/{site['id']}")["recent"],
)
wait_for(
    "a website that fails twice is marked down",
    lambda: call("GET", f"/monitors/{site['id']}")["status"] == "down",
    seconds=75,  # the second try comes 30 seconds after the first
)
print("All good.")
