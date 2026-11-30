from __future__ import annotations

import hashlib
import hmac
import os
from functools import lru_cache

_SCHEME = "pbkdf2_sha256"
_ITERATIONS = 120_000
_MIN_LENGTH = 8
DEFAULT_ADMIN_PASSWORD = "LensAdmin4242"


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", raw, salt, _ITERATIONS)
    return f"{_SCHEME}${_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not password:
        return False
    parts = stored.split("$")
    if len(parts) != 4 or parts[0] != _SCHEME:
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(digest, expected)


@lru_cache(maxsize=64)
def is_default_password(stored: str | None) -> bool:
    return verify_password(DEFAULT_ADMIN_PASSWORD, stored)


def validate_new_password(password: str, *, current: str | None = None) -> str:
    cleaned = (password or "").strip()
    if len(cleaned) < _MIN_LENGTH:
        raise ValueError(f"password must be at least {_MIN_LENGTH} characters")
    if current is not None and cleaned == current:
        raise ValueError("new password must be different from the current password")
    return cleaned
