from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

SECRET_PLACEHOLDER = "[ SECRET ]"

_SECRET_KEY_HINTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "private_key",
    "vault_",
)

_KV_RE = re.compile(
    r"(?P<prefix>\"?)(?P<key>\b(?:[\w-]*password[\w-]*|[\w-]*passwd[\w-]*|[\w-]*secret[\w-]*|[\w-]*token[\w-]*|"
    r"[\w-]*api[_-]?key[\w-]*|[\w-]*private[_-]?key[\w-]*|vault_[\w-]+)\b)(?P<suffix>\"?)\s*"
    r"(?P<sep>[:=])\s*"
    r"(?P<val>\"[^\"]*\"|'[^']*'|[^\s,;}\"']+)",
    re.IGNORECASE,
)
_VAULT_BLOB_RE = re.compile(r"\$ANSIBLE_VAULT;.*?(?=\n\S|\Z)", re.DOTALL)
_EMBEDDED_USERINFO_RE = re.compile(r"(https?://)[^/\s\"']+@", re.IGNORECASE)


def looks_like_secret_key(name: str) -> bool:
    lower = name.lower()
    if lower.startswith("vault_"):
        return True
    return any(hint in lower for hint in _SECRET_KEY_HINTS)


def is_vault_value(value: Any) -> bool:
    if value is None:
        return False
    text = str(value)
    return "$ANSIBLE_VAULT" in text or text.strip().startswith("!vault")


def redact_value(name: str, value: Any, *, force: bool = False) -> Any:
    if force or looks_like_secret_key(name) or is_vault_value(value):
        return SECRET_PLACEHOLDER
    if isinstance(value, dict):
        return {k: redact_value(k, v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(name, item) for item in value]
    return value


def redact_log_text(text: str) -> str:
    """Best-effort redaction for ansible stdout/stderr before persistence."""
    if not text:
        return text
    redacted = _VAULT_BLOB_RE.sub(SECRET_PLACEHOLDER, text)

    def _replace(match: re.Match[str]) -> str:
        return (
            f"{match.group('prefix')}{match.group('key')}{match.group('suffix')}"
            f"{match.group('sep')} {SECRET_PLACEHOLDER}"
        )

    redacted = _KV_RE.sub(_replace, redacted)
    return redact_embedded_credentials(redacted) or ""


def strip_git_url_userinfo(url: str | None) -> str | None:
    """Drop user:token@ from an http(s) git URL. Other URL forms are unchanged."""
    if not url:
        return url
    text = url.strip()
    parts = urlsplit(text)
    if parts.scheme not in {"http", "https"} or "@" not in parts.netloc:
        return text
    host = parts.netloc.rsplit("@", 1)[-1]
    return urlunsplit((parts.scheme, host, parts.path, parts.query, parts.fragment))


def split_git_url_credentials(url: str) -> tuple[str, str | None]:
    """Return (url without userinfo, password/token if present)."""
    text = (url or "").strip()
    parts = urlsplit(text)
    if parts.scheme not in {"http", "https"} or "@" not in parts.netloc:
        return text, None
    userinfo, host = parts.netloc.rsplit("@", 1)
    clean = urlunsplit((parts.scheme, host, parts.path, parts.query, parts.fragment))
    token = None
    if ":" in userinfo:
        token = userinfo.split(":", 1)[1] or None
    elif userinfo:
        token = userinfo
    return clean, token


def redact_embedded_credentials(text: str | None) -> str | None:
    """Strip userinfo from any http(s) URLs embedded in logs or error strings."""
    if not text:
        return text
    return _EMBEDDED_USERINFO_RE.sub(r"\1", text)
