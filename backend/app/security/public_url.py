from __future__ import annotations

from urllib.parse import urlparse

from fastapi import Request

from app.config import get_settings
from app.security.oauth_config import configured_public_url

_UI_FALLBACKS = (
    "http://localhost:4242",
    "http://127.0.0.1:4242",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def normalize_origin(origin: str) -> str:
    return origin.strip().rstrip("/")


def allowed_origins() -> set[str]:
    return {normalize_origin(origin) for origin in get_settings().cors_origins}


def origin_from_forwarded(request: Request) -> str | None:
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if not host:
        return None
    host = host.split(",")[0].strip()
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0].strip()
    return normalize_origin(f"{proto}://{host}")


def resolve_public_url(request: Request, redirect_origin: str | None = None) -> str:
    """Public UI origin used for OAuth callbacks and post-login redirects."""
    configured = configured_public_url()
    if configured:
        return normalize_origin(configured)

    allowed = allowed_origins()

    candidate = normalize_origin(redirect_origin or "")
    if candidate and candidate in allowed:
        return candidate

    forwarded = origin_from_forwarded(request)
    if forwarded and forwarded in allowed:
        return forwarded

    referer = request.headers.get("referer") or ""
    if referer:
        parsed = urlparse(referer)
        origin = normalize_origin(f"{parsed.scheme}://{parsed.netloc}")
        if origin in allowed:
            return origin

    for fallback in _UI_FALLBACKS:
        if fallback in allowed:
            return fallback

    if allowed:
        return sorted(allowed)[0]

    return normalize_origin(str(request.base_url))
