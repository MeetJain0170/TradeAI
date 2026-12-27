"""Strix Security Hardening: SSRF (Server-Side Request Forgery) Outbound URL Firewall.

Blocks outbound HTTP fetches targeting:
- Non-HTTP/HTTPS schemes (`file://`, `gopher://`, `ftp://`, `data:`)
- Loopback (`127.0.0.0/8`, `::1`), RFC-1918 private LANs, link-local / AWS/GCP/Azure metadata (`169.254.169.254`)
- Internal Docker Compose service hostnames (`postgres`, `redis`, `qdrant`, `ollama`, `n8n`, `mlflow`, `prometheus`, `grafana`, `api`)
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

_BLOCKED_INTERNAL_HOSTS = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
        "postgres",
        "redis",
        "qdrant",
        "ollama",
        "n8n",
        "mlflow",
        "prometheus",
        "grafana",
        "api",
        "host.docker.internal",
    }
)


def _is_non_public_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def is_safe_public_http_url(url: str, *, resolve_dns: bool = False) -> bool:
    """Return True iff `url` is a valid public HTTP(S) target safe against SSRF."""
    raw = (url or "").strip()
    if not raw or len(raw) > 2_048:
        return False

    try:
        parsed = urlparse(raw)
    except ValueError:
        return False

    if parsed.scheme.lower() not in {"http", "https"}:
        return False

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host in _BLOCKED_INTERNAL_HOSTS:
        return False
    if host.endswith(".local") or host.endswith(".internal") or host.endswith(".localhost"):
        return False

    # Direct IP literal check (domain names fall through cleanly)
    try:
        ipaddress.ip_address(host)
        if _is_non_public_ip(host):
            return False
    except ValueError:
        pass

    # Optional DNS resolution check to defeat DNS-rebinding / private-A-record SSRF
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
            for _fam, _type, _proto, _canon, sockaddr in infos:
                if _is_non_public_ip(str(sockaddr[0])):
                    return False
        except OSError:
            return False

    return True
