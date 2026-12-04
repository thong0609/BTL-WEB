"""Origin checks for the endpoints that rely on the refresh cookie (DEC-17).

A browser sends the cookie even when a request is started by another site. These
endpoints therefore accept a request only if its ``Origin`` header (or, when there is no
``Origin``, its ``Referer``) names one of the configured trusted origins. A request that
carries neither header is refused as well: browsers always send one of them on a
cross-site POST, so only scripts and tools are affected.
"""

import re
from collections.abc import Collection
from urllib.parse import urlsplit

from fastapi import Request

from commerce_backend_common.errors import ServiceError

_DEFAULT_PORTS = {"http": 80, "https": 443}
_HOSTNAME = re.compile(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?")


def _origin_of(value: str, *, allow_path: bool) -> str | None:
    """Canonical ``scheme://host[:port]`` of ``value``, or None if it is not a plain origin.

    The scheme and host are lowercased and a default port is dropped, so what a browser
    sends and what an operator writes compare equal. ``allow_path`` accepts a full URL
    (a Referer); otherwise anything after the authority is rejected, as in an Origin.
    """
    if not value or any(ord(char) <= 32 or ord(char) == 127 for char in value):
        return None
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme
    host = parts.hostname
    # A password can only come with a username (possibly empty), so this refuses both.
    if scheme not in _DEFAULT_PORTS or not host or parts.username is not None:
        return None
    if not allow_path and (parts.path or parts.query):
        return None
    if not allow_path and parts.fragment:
        return None
    if ":" in host:
        # Only a bracketed IPv6 literal gets here, and urlsplit has already validated it.
        host = f"[{host}]"
    elif not _HOSTNAME.fullmatch(host):
        return None
    suffix = "" if port is None or port == _DEFAULT_PORTS[scheme] else f":{port}"
    return f"{scheme}://{host}{suffix}"


def parse_origin(value: str) -> str | None:
    """Canonical form of an ``Origin`` header or a configured origin (no path allowed)."""
    return _origin_of(value, allow_path=False)


def origin_of_url(value: str) -> str | None:
    """Canonical origin of the URL in a ``Referer`` header."""
    return _origin_of(value, allow_path=True)


def parse_trusted_origins(value: str | Collection[str]) -> tuple[str, ...]:
    """Parse the configured list: a comma-separated string or a sequence of origins."""
    items = value.split(",") if isinstance(value, str) else list(value)
    origins: list[str] = []
    for item in items:
        text = item.strip()
        if not text:
            continue
        origin = parse_origin(text)
        if origin is None:
            raise ValueError("Trusted origins must look like scheme://host[:port]")
        if origin not in origins:
            origins.append(origin)
    return tuple(origins)


def require_trusted_origin(request: Request, trusted: Collection[str]) -> None:
    """Raise 403 FORBIDDEN unless the request came from a trusted origin."""
    claimed: str | None = None
    origin_headers = request.headers.getlist("origin")
    if origin_headers:
        # An Origin that is present but unusable (including "null") is never replaced by
        # a Referer: that would let a script pick the weaker header.
        if len(origin_headers) == 1:
            claimed = parse_origin(origin_headers[0])
    else:
        referers = request.headers.getlist("referer")
        if len(referers) == 1:
            claimed = origin_of_url(referers[0])
    if claimed is None or claimed not in trusted:
        raise ServiceError(403, "FORBIDDEN", "Request origin is not allowed")
