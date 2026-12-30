"""SSRF guards, domain checks, and a small in-memory rate limiter."""

from __future__ import annotations

import ipaddress
import socket
import time
from collections import defaultdict, deque
from urllib.parse import urlparse

BLOCKED_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
}

BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home", ".corp")


class UnsafeURL(ValueError):
    """Raised when a URL is not safe to fetch."""


def hostname_of(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeURL("Only http and https URLs can be imported.")
    if not parsed.hostname:
        raise UnsafeURL("URL is missing a hostname.")
    if parsed.username or parsed.password:
        raise UnsafeURL("URLs with credentials are not allowed.")
    return parsed.hostname.rstrip(".").lower()


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or ip.is_multicast
    )


def resolve_public_ips(hostname: str) -> list[str]:
    host = hostname.rstrip(".").lower()
    if host in BLOCKED_HOSTS or host.endswith(BLOCKED_SUFFIXES):
        raise UnsafeURL("That hostname is not allowed.")
    try:
        ipaddress.ip_address(host)
        candidates = [host]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise UnsafeURL("Could not resolve that hostname.") from exc
        candidates = []
        for info in infos:
            addr = info[4][0]
            if addr not in candidates:
                candidates.append(addr)
    if not candidates:
        raise UnsafeURL("Could not resolve that hostname.")
    public: list[str] = []
    for addr in candidates:
        ip = ipaddress.ip_address(addr)
        if _is_blocked_ip(ip):
            raise UnsafeURL("Private or internal addresses cannot be imported.")
        public.append(addr)
    return public


def assert_safe_url(url: str, *, allowed_host: str | None = None) -> str:
    host = hostname_of(url)
    if allowed_host and host != allowed_host.rstrip(".").lower():
        raise UnsafeURL("Imports are limited to the site you entered.")
    resolve_public_ips(host)
    return host


def origin_host(origin: str | None) -> str | None:
    if not origin:
        return None
    parsed = urlparse(origin)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None
    host = parsed.hostname.rstrip(".").lower()
    if parsed.port and parsed.port not in {80, 443}:
        return f"{host}:{parsed.port}"
    return host


def parse_allowed_domains(raw: str) -> list[str]:
    items: list[str] = []
    for part in raw.replace("\n", ",").split(","):
        value = part.strip().lower()
        if not value:
            continue
        if "://" in value:
            parsed = urlparse(value)
            host = parsed.hostname or ""
            if parsed.port and parsed.port not in {80, 443}:
                value = f"{host}:{parsed.port}"
            else:
                value = host
        value = value.rstrip(".")
        if value and value not in items:
            items.append(value)
    return items


def domain_allowed(request_origin: str | None, referer: str | None, allowed: list[str]) -> bool:
    if not allowed or "*" in allowed:
        return True
    candidates = [origin_host(request_origin), origin_host(referer)]
    for candidate in candidates:
        if not candidate:
            continue
        host_only = candidate.split(":")[0]
        for allowed_item in allowed:
            if candidate == allowed_item or host_only == allowed_item:
                return True
            if allowed_item.startswith("*.") and host_only.endswith(allowed_item[1:]):
                return True
    return False


class RateLimiter:
    def __init__(self, limit: int, window_s: int) -> None:
        self.limit = limit
        self.window_s = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self._hits[key]
        cutoff = now - self.window_s
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        return True
