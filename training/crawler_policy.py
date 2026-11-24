"""Shared fail-closed URL and DNS policy for Titan's public-web crawlers.

This module performs policy preflight only. Network transports must additionally
pin/revalidate the resolved address at connection time to prevent DNS rebinding.
"""
from __future__ import annotations

import ipaddress
import os
import re
import socket
from dataclasses import dataclass
from typing import Mapping
from urllib.parse import urljoin, urlsplit


_PRIVATE_SUFFIXES = (
    ".localhost", ".local", ".internal", ".lan", ".home", ".test", ".invalid",
)


@dataclass(frozen=True)
class URLDecision:
    allowed: bool
    reason: str
    normalized_url: str = ""
    addresses: tuple[str, ...] = ()


@dataclass(frozen=True)
class CrawlerConfig:
    """Validated per-run budgets; invalid environment values fail closed."""
    page_target: int = 10_000
    fetch_timeout: int = 20
    per_host_delay: float = 1.0
    max_page_bytes: int = 4_000_000
    allowed_domains: tuple[str, ...] = ()
    denied_domains: tuple[str, ...] = ()
    max_total_bytes: int = 100_000_000
    max_run_seconds: int = 3_000
    max_hosts_per_run: int = 50
    recrawl_interval_seconds: int = 86_400
    max_queue_size: int = 20_000

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "CrawlerConfig":
        values = os.environ if env is None else env
        try:
            page_target = int(values.get("TITAN_PAGE_TARGET", "10000"))
            fetch_timeout = int(values.get("TITAN_FETCH_TIMEOUT", "20"))
            per_host_delay = float(values.get("TITAN_PER_HOST_DELAY", "1"))
            max_page_bytes = int(values.get("TITAN_MAX_PAGE_BYTES", "4000000"))
            max_total_bytes = int(values.get("TITAN_MAX_TOTAL_BYTES", "100000000"))
            max_run_seconds = int(values.get("TITAN_MAX_RUN_SECONDS", "3000"))
            max_hosts_per_run = int(values.get("TITAN_MAX_HOSTS_PER_RUN", "50"))
            recrawl_interval_seconds = int(values.get("TITAN_RECRAWL_INTERVAL_SECONDS", "86400"))
            max_queue_size = int(values.get("TITAN_MAX_QUEUE_SIZE", "20000"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Crawler budget settings must be valid numbers.") from exc
        if not 1 <= page_target <= 10_000:
            raise ValueError("TITAN_PAGE_TARGET must be between 1 and 10000.")
        if not 1 <= fetch_timeout <= 30:
            raise ValueError("TITAN_FETCH_TIMEOUT must be between 1 and 30.")
        if not 1.0 <= per_host_delay <= 60.0:
            raise ValueError("TITAN_PER_HOST_DELAY must be between 1 and 60.")
        if not 100_000 <= max_page_bytes <= 4_000_000:
            raise ValueError("TITAN_MAX_PAGE_BYTES must be between 100000 and 4000000.")
        if not 1_000_000 <= max_total_bytes <= 1_000_000_000:
            raise ValueError("TITAN_MAX_TOTAL_BYTES must be between 1000000 and 1000000000.")
        if not 60 <= max_run_seconds <= 3300:
            raise ValueError("TITAN_MAX_RUN_SECONDS must be between 60 and 3300.")
        if not 1 <= max_hosts_per_run <= 500:
            raise ValueError("TITAN_MAX_HOSTS_PER_RUN must be between 1 and 500.")
        if not 3600 <= recrawl_interval_seconds <= 2_592_000:
            raise ValueError("TITAN_RECRAWL_INTERVAL_SECONDS must be between 3600 and 2592000.")
        if not 100 <= max_queue_size <= 50_000:
            raise ValueError("TITAN_MAX_QUEUE_SIZE must be between 100 and 50000.")

        def domains(key: str) -> tuple[str, ...]:
            raw = values.get(key, "")
            result = []
            for item in raw.split(","):
                host = item.strip().lower().rstrip(".")
                if not host:
                    continue
                labels = host.split(".")
                if (len(host) > 253 or any(
                    not label or len(label) > 63
                    or re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label) is None
                    for label in labels
                )):
                    raise ValueError(f"{key} must contain valid DNS hostnames only.")
                result.append(host)
            return tuple(dict.fromkeys(result))

        return cls(
            page_target, fetch_timeout, per_host_delay, max_page_bytes,
            domains("TITAN_ALLOWED_DOMAINS"), domains("TITAN_DENIED_DOMAINS"),
            max_total_bytes, max_run_seconds, max_hosts_per_run,
            recrawl_interval_seconds, max_queue_size,
        )

    def host_allowed(self, host: str) -> bool:
        candidate = host.lower().rstrip(".")
        matches = lambda domain: candidate == domain or candidate.endswith("." + domain)
        if any(matches(domain) for domain in self.denied_domains):
            return False
        return not self.allowed_domains or any(matches(domain) for domain in self.allowed_domains)


def resolve_public_url(value: str, resolver=socket.getaddrinfo) -> URLDecision:
    """Validate a public HTTP(S) URL and reject any non-global DNS answer."""
    if not isinstance(value, str) or not value or len(value) > 2048:
        return URLDecision(False, "invalid_or_oversized_url")
    if any(ch.isspace() or ord(ch) == 92 or ord(ch) < 0x20 or 0x7f <= ord(ch) <= 0x9f for ch in value):
        return URLDecision(False, "malformed_url")
    try:
        parsed = urlsplit(value)
        scheme = parsed.scheme.lower()
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError:
        return URLDecision(False, "malformed_url")
    if scheme not in {"http", "https"}:
        return URLDecision(False, "unsupported_scheme")
    if not host or parsed.username is not None or parsed.password is not None:
        return URLDecision(False, "missing_host_or_credentials")
    expected_port = 443 if scheme == "https" else 80
    if port is not None and port != expected_port:
        return URLDecision(False, "port_not_allowed")
    if host == "localhost" or host.endswith(_PRIVATE_SUFFIXES):
        return URLDecision(False, "local_hostname")
    if any(ch.isspace() for ch in host) or "%" in host:
        return URLDecision(False, "malformed_hostname")

    try:
        literal = ipaddress.ip_address(host)
        addresses = (str(literal),)
    except ValueError:
        if "." not in host or host.startswith("."):
            return URLDecision(False, "invalid_hostname")
        try:
            answers = resolver(host, port or (443 if scheme == "https" else 80),
                               type=socket.SOCK_STREAM)
            addresses = tuple(sorted({
                ipaddress.ip_address(answer[4][0].split("%", 1)[0]).compressed
                for answer in answers
            }))
        except (OSError, ValueError, IndexError, TypeError):
            return URLDecision(False, "dns_resolution_failed")
        if not addresses:
            return URLDecision(False, "dns_no_answers")

    if any(not ipaddress.ip_address(address).is_global for address in addresses):
        return URLDecision(False, "non_public_dns_answer", addresses=addresses)

    default_port = 443 if scheme == "https" else 80
    authority = f"[{host}]" if ":" in host else host
    if port is not None and port != default_port:
        authority += f":{port}"
    normalized = parsed._replace(scheme=scheme, netloc=authority).geturl()
    return URLDecision(True, "public", normalized, addresses)


def validate_redirect(source_url: str, location: str, resolver=socket.getaddrinfo) -> URLDecision:
    """Resolve and fully revalidate a redirect target; never auto-follow it."""
    if not location or len(location) > 2048:
        return URLDecision(False, "invalid_redirect_location")
    try:
        source = urlsplit(source_url)
        target = urljoin(source_url, location)
        parsed_target = urlsplit(target)
    except ValueError:
        return URLDecision(False, "malformed_redirect")
    if source.scheme.lower() == "https" and parsed_target.scheme.lower() == "http":
        return URLDecision(False, "https_downgrade")
    return resolve_public_url(target, resolver=resolver)
