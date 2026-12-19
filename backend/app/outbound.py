"""Safe outgoing HTTP.

Users choose the URLs we fetch, so a naive client could be pointed at internal
services (an attack called SSRF). We look up the hostname once, refuse private
addresses, then connect to that exact address. Looking it up a second time would
let an attacker switch the DNS answer in between. Redirects are not followed,
since they could lead somewhere private too.
"""

import ipaddress
import socket
import time

import httpx

from .config import settings


class BlockedTarget(Exception):
    pass


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_global and not ip.is_multicast


def resolve(host: str, port: int) -> str:
    found = {info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    if not settings.allow_private_targets and not all(is_public(ip) for ip in found):
        raise BlockedTarget("Private or local addresses are not allowed")
    return sorted(found, key=lambda ip: (":" in ip, ip))[0]  # prefer IPv4


def send(method: str, url: str, json: dict | None = None) -> int:
    """Make one request and return its status code. The body is never downloaded."""
    target = httpx.URL(url)
    if target.scheme not in ("http", "https") or not target.host:
        raise BlockedTarget("Only http and https URLs are allowed")
    port = target.port or (443 if target.scheme == "https" else 80)
    pinned = target.copy_with(host=resolve(target.host, port))
    with (
        httpx.Client(timeout=settings.request_timeout_seconds, trust_env=False) as http,
        http.stream(
            method,
            pinned,
            json=json,
            headers={"Host": target.netloc.decode("ascii"), "User-Agent": "JobPulse/1.0"},
            # Check the TLS certificate against the real hostname, not the IP.
            extensions={"sni_hostname": target.raw_host.decode("ascii")},
        ) as response,
    ):
        return response.status_code


def check_url(url: str) -> tuple[bool, str, int | None]:
    """Returns (ok, short explanation, latency in ms)."""
    started = time.perf_counter()
    try:
        status = send("GET", url)
    except BlockedTarget as error:
        return False, str(error), None
    except httpx.TimeoutException:
        return False, f"No response within {settings.request_timeout_seconds:g}s", None
    except socket.gaierror:
        return False, "Could not find that hostname", None
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as error:
        return False, f"Connection failed: {type(error).__name__}", None
    latency = round((time.perf_counter() - started) * 1000)
    return status < 400, f"HTTP {status}", latency
