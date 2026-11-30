from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings

_PREFIX = "enc:v1:"


def _key_path() -> Path:
    settings = get_settings()
    return settings.database_path.expanduser().resolve().parent / ".secrets" / "repository_token.key"


def _fernet() -> Fernet:
    """Local Fernet key persisted next to the DB (chmod 600). Override via REPO_TOKEN_KEY."""
    env_key = (os.environ.get("REPO_TOKEN_KEY") or "").strip()
    if env_key:
        digest = hashlib.sha256(env_key.encode("utf-8")).digest()
        return Fernet(base64.urlsafe_b64encode(digest))

    path = _key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        raw = path.read_bytes().strip()
    else:
        raw = Fernet.generate_key()
        path.write_bytes(raw)
        try:
            path.chmod(0o600)
        except OSError:
            pass
    return Fernet(raw)


def encrypt_secret(value: str) -> str:
    token = value.strip()
    if not token:
        raise ValueError("secret must not be empty")
    return _PREFIX + _fernet().encrypt(token.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str | None) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if raw.startswith(_PREFIX):
        try:
            return _fernet().decrypt(raw.removeprefix(_PREFIX).encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError):
            return None
    # Legacy plaintext from earlier builds — still usable until next save.
    return raw


def has_secret(value: str | None) -> bool:
    return bool(decrypt_secret(value))
