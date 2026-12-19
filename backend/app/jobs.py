"""Everything Redis does for us: the job queue, live updates and rate limits."""

import json

import redis
import redis.asyncio

from .config import settings

QUEUE = "jobpulse:jobs"

# The read timeout has to be longer than the wait in `next_job`. If they match, an
# idle worker can hang up just as a job arrives, and that job is lost.
client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=30)


def push_check(monitor_id: int) -> None:
    client.lpush(QUEUE, json.dumps({"type": "check", "monitor_id": monitor_id}))


def push_alert(incident_id: int, event: str) -> None:
    client.lpush(QUEUE, json.dumps({"type": "alert", "incident_id": incident_id, "event": event}))


def next_job(wait_seconds: int = 5) -> dict | None:
    """Wait for a job. Oldest first, and each job goes to exactly one worker."""
    item = client.brpop([QUEUE], timeout=wait_seconds)
    return json.loads(item[1]) if item else None


def queue_length() -> int:
    return client.llen(QUEUE)


def listener() -> redis.asyncio.Redis:
    """A separate connection for one open dashboard."""
    return redis.asyncio.Redis.from_url(settings.redis_url, decode_responses=True)


def channel(user_id: int) -> str:
    return f"jobpulse:events:{user_id}"


def publish_change(user_id: int, monitor_id: int) -> None:
    """Tell any open dashboards that this monitor changed."""
    client.publish(channel(user_id), json.dumps({"monitor_id": monitor_id}))


def allow(key: str, limit: int, window_seconds: int) -> bool:
    """Fixed-window rate limit. False once `key` passes `limit` in the window."""
    key = f"jobpulse:rate:{key}"
    with client.pipeline() as pipe:
        pipe.set(key, 0, ex=window_seconds, nx=True)
        pipe.incr(key)
        return pipe.execute()[1] <= limit
