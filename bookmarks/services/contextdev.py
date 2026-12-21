"""On-demand metadata for the new bookmark form. Never used by background jobs."""

import ipaddress
import json
import re
import socket
from time import monotonic
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from bookmarks.services import http_client

MAX_BYTES = 2_000_000


def available(user):
    return user.is_superuser and _valid_key(settings.LD_CONTEXT_DEV_API_KEY)


def _valid_key(key):
    return bool(re.fullmatch(r"[!-~]+", key))


def public_url(url: str) -> bool:
    # Never apply the local network allowlist when disclosing a URL to a third party.
    try:
        URLValidator(schemes=["https"])(url)
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (
            not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host)
            or host.endswith(
                (".local", ".internal", ".localhost", ".lan", ".home.arpa")
            )
            or parsed.netloc.lower() != host
            or any(c in url for c in ("?", "#", "\\"))
        ):
            return False
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        return bool(addresses) and all(
            http_client.is_public_address(ipaddress.ip_address(addr[4][0]))
            for addr in addresses
        )
    except ValidationError, OSError, ValueError:
        return False


def _text(value, limit):
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())
    if not value.isprintable() or settings.LD_CONTEXT_DEV_API_KEY in value:
        return ""
    return value[:limit]


def load_metadata(url):
    key = settings.LD_CONTEXT_DEV_API_KEY
    if not _valid_key(key):
        return None
    start = monotonic()
    try:
        with http_client.request(
            "POST",
            "https://api.context.dev/v1/web/scrape",
            headers={"Authorization": f"Bearer {key}", "Accept-Encoding": "identity"},
            json={"url": url, "maxAgeMs": 0},
            stream=True,
            timeout=(3, 12),
            allow_redirects=False,
        ) as response:
            if (
                response.status_code != 200
                or response.headers.get("Content-Encoding", "identity") != "identity"
            ):
                return None
            body = bytearray()
            for chunk in response.iter_content(chunk_size=16384):
                if len(body) + len(chunk) > MAX_BYTES or monotonic() - start > 15:
                    return None
                body.extend(chunk)
        payload = json.loads(body)
    except http_client.RequestException, ValueError, RecursionError:
        return None

    if (
        not isinstance(payload, dict)
        or payload.get("success", True) is not True
        or payload.get("error")
    ):
        return None
    metadata = payload.get("metadata")
    if not isinstance(metadata, dict) or key != settings.LD_CONTEXT_DEV_API_KEY:
        return None
    title = _text(metadata.get("title"), 512)
    description = _text(metadata.get("description"), 4096)
    if not title and not description:
        return None
    return {"title": title, "description": description}
