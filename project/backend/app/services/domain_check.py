"""Per-bot domain licensing with exact hosts and *.example.com wildcards. An empty list blocks the bot."""

import json
from urllib.parse import urlparse


def _extract_hostname(origin: str) -> str:
    if not origin:
        return ""
    # Without a scheme urlparse puts everything in .path and hostname is None
    if "://" not in origin:
        origin = "http://" + origin
    parsed = urlparse(origin)
    return (parsed.hostname or "").lower()


def _matches_pattern(hostname: str, pattern: str) -> bool:
    pattern = pattern.lower().strip()
    if not pattern:
        return False

    if pattern.startswith("*."):
        # *.example.com also matches the bare example.com
        suffix = pattern[1:]  # ".example.com"
        return hostname == pattern[2:] or hostname.endswith(suffix)
    else:
        return hostname == pattern


def is_origin_allowed(allowed_domains_json: str | None, origin: str) -> bool:
    """Fails closed on an empty or malformed list. Callers skip the check when licensing was never set up (NULL)."""
    if not allowed_domains_json:
        return False

    try:
        domains = json.loads(allowed_domains_json)
    except (json.JSONDecodeError, TypeError):
        return False

    if not domains or not isinstance(domains, list):
        return False

    hostname = _extract_hostname(origin)
    if not hostname:
        return False

    return any(_matches_pattern(hostname, pattern) for pattern in domains)


def get_request_origin(request) -> str:
    """Falls back to Referer because browsers omit Origin on some same-origin requests."""
    origin = request.headers.get("origin", "")
    if not origin:
        origin = request.headers.get("referer", "")
    return origin
