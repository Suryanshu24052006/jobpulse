"""Writes alert messages and delivers them to Slack, Discord or any webhook."""

import logging
import time

import httpx

from . import metrics, outbound
from .models import Incident

log = logging.getLogger("alerts")


def alert_text(incident: Incident, event: str) -> str:
    name = incident.monitor.name
    if event == "resolved" and incident.resolved_at:
        minutes = round((incident.resolved_at - incident.started_at).total_seconds() / 60)
        return f"✅ {name} is back up after {minutes} min."
    return f"🔴 {name} is down. {incident.cause}."


def webhook_body(url: str, text: str) -> dict:
    """Slack and Discord expect different fields. Anything else gets both."""
    host = httpx.URL(url).host
    if host == "hooks.slack.com":
        return {"text": text}
    discord = {"content": text, "allowed_mentions": {"parse": []}}  # no @everyone
    if host in ("discord.com", "discordapp.com"):
        return discord
    return {"text": text, **discord}


def send_webhook(url: str, text: str, tries: int = 3) -> bool:
    for attempt in range(tries):
        if attempt:
            time.sleep(2**attempt)
        try:
            status = outbound.send("POST", url, json=webhook_body(url, text))
            if status < 300:
                metrics.alerts.labels(result="sent").inc()
                return True
            log.warning("alert attempt %s got HTTP %s", attempt + 1, status)
        except outbound.BlockedTarget:
            break
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as error:
            log.warning("alert attempt %s failed: %s", attempt + 1, type(error).__name__)
    metrics.alerts.labels(result="failed").inc()
    return False
