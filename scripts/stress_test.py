"""Puts a running Docker Compose stack under load and prints the numbers.

Used by .github/workflows/stress.yml. It needs CLIENT_IP_HEADER=x-test-ip, so each
request can pretend to be a different visitor and the rate limits stay out of the way.

    python scripts/stress_test.py <address the containers can use to reach this machine>
"""

import http.client
import http.server
import json
import os
import random
import subprocess
import sys
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor

HOST_FOR_CONTAINERS = sys.argv[1]
PINGS, PING_THREADS = 5000, 20
DASHBOARD_LOADS, DASHBOARD_THREADS = 500, 10
WEBSITES, WEBSITE_DELAY = 200, 0.2
local = threading.local()


def report_crash(kind, error, trace) -> None:
    sys.__excepthook__(kind, error, trace)
    line = traceback.extract_tb(trace)[-1]
    output = getattr(error, "stderr", None) or b""
    detail = f"{kind.__name__}: {error} at {line.name}:{line.lineno} {output.decode()[-500:]}"
    print("::error title=Stress test crashed::" + detail.replace("\n", "%0A"))


sys.excepthook = report_crash


def call(method: str, path: str, body: dict | None = None, cookie: str = ""):
    """Returns (status, JSON, cookie, milliseconds). Each thread keeps one connection open."""
    if not hasattr(local, "connection"):
        local.connection = http.client.HTTPConnection("localhost", 8080, timeout=60)
    headers = {"Content-Type": "application/json", "Cookie": cookie, "X-Test-IP": str(uuid.uuid4())}
    for attempt in (1, 2):
        started = time.perf_counter()
        try:
            local.connection.request(method, "/api" + path, json.dumps(body) if body else None, headers)
            reply = local.connection.getresponse()
            break
        except (http.client.RemoteDisconnected, ConnectionError):
            local.connection.close()  # Nginx hangs up on quiet connections, so dial again
            if attempt == 2:
                raise
    data = reply.read()
    took = (time.perf_counter() - started) * 1000
    cookie = (reply.getheader("Set-Cookie") or "").split(";")[0]
    return reply.status, json.loads(data) if reply.status < 300 and data else None, cookie, took


def sign_up() -> str:
    login = {"email": f"stress-{uuid.uuid4().hex}@example.com", "password": uuid.uuid4().hex}
    return call("POST", "/auth/register", login)[2]


def add(cookie: str, **fields) -> dict:
    return call("POST", "/monitors", {"name": "Load", "interval_seconds": 86400, **fields}, cookie)[1]


def load(count: int, threads: int, request) -> dict:
    """Sends `count` requests from `threads` threads and sums up how it went."""
    started = time.perf_counter()
    with ThreadPoolExecutor(threads) as pool:
        replies = list(pool.map(lambda _: request(), range(count)))
    seconds = time.perf_counter() - started
    times = sorted(reply[3] for reply in replies)
    return {
        "per_second": round(count / seconds),
        "p50": round(times[count // 2]),
        "p95": round(times[int(count * 0.95)]),
        "errors": sum(reply[0] >= 300 for reply in replies),
    }


class SlowWebsite(http.server.BaseHTTPRequestHandler):
    """Takes a moment to answer, and notes when each visit arrived."""

    visits: list[float] = []

    def do_GET(self):
        self.visits.append(time.perf_counter())
        time.sleep(WEBSITE_DELAY)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_):
        pass


def set_workers(count: int) -> None:
    command = ["docker", "compose", "up", "-d", "--no-recreate", "--scale", f"worker={count}", "worker"]
    subprocess.run(command, check=True, capture_output=True)


def website_checks_per_second(workers: int, sites: list[tuple[str, int]]) -> float:
    """Starts the workers on a full queue, and times how fast they empty it."""
    SlowWebsite.visits.clear()
    time.sleep(4)  # let the scheduler queue everything while no worker is running
    set_workers(workers)
    deadline = time.monotonic() + 120
    while len(SlowWebsite.visits) < len(sites) and time.monotonic() < deadline:
        time.sleep(0.2)
    time.sleep(2)  # let the last visits finish
    set_workers(0)
    visits = sorted(SlowWebsite.visits)
    assert len(visits) == len(sites), f"{len(visits)} of {len(sites)} websites were checked"
    return round((len(visits) - 1) / (visits[-1] - visits[0]), 1)


owner = sign_up()
jobs = [add(owner, kind="heartbeat") for _ in range(50)]

pings = load(PINGS, PING_THREADS, lambda: call("GET", f"/ping/{random.choice(jobs)['ping_token']}"))
dashboard = load(DASHBOARD_LOADS, DASHBOARD_THREADS, lambda: call("GET", "/monitors", cookie=owner))

race_owner = sign_up()
race = add(race_owner, kind="heartbeat")
failures = load(100, 50, lambda: call("GET", f"/ping/{race['ping_token']}/fail"))
incidents = len(call("GET", f"/monitors/{race['id']}", cookie=race_owner)[1]["incidents"])

website = http.server.ThreadingHTTPServer(("0.0.0.0", 9999), SlowWebsite)
website.request_queue_size = 128
threading.Thread(target=website.serve_forever, daemon=True).start()
set_workers(0)
sites = []
for _ in range(WEBSITES // 50):
    cookie = sign_up()
    url = f"http://{HOST_FOR_CONTAINERS}:9999/"
    sites += [(cookie, add(cookie, kind="http", url=url)["id"]) for _ in range(50)]
one = website_checks_per_second(1, sites)
for cookie, site in sites:  # changing the timing makes a check due again right away
    call("PATCH", f"/monitors/{site}", {"interval_seconds": 86000}, cookie)
four = website_checks_per_second(4, sites)

table = f"""| Test | Result |
|---|---|
| {PINGS:,} job pings, {PING_THREADS} at a time | {pings["per_second"]} per second, half within {pings["p50"]} ms, 95% within {pings["p95"]} ms, {pings["errors"]} errors |
| {DASHBOARD_LOADS} loads of a 50-monitor dashboard, {DASHBOARD_THREADS} at a time | {dashboard["per_second"]} per second, half within {dashboard["p50"]} ms, 95% within {dashboard["p95"]} ms, {dashboard["errors"]} errors |
| 100 failure reports for one job, 50 at a time | {incidents} incident opened, {failures["errors"]} errors |
| {WEBSITES} websites that take {WEBSITE_DELAY:g} s to answer, 1 worker | {one} checks per second |
| The same with 4 workers | {four} checks per second ({four / one:.1f}x) |

Everything shared one machine with {os.cpu_count()} CPU cores, including the load generator."""
print(table)
if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(summary, "a", encoding="utf-8") as file:
        file.write(table + "\n")
    print("::notice title=Stress test::" + table.replace("%", "%25").replace("\n", "%0A"))

assert incidents == 1, f"{incidents} incidents were opened for one failure"
assert pings["errors"] == dashboard["errors"] == failures["errors"] == 0, "some requests failed"
