from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

from fastapi import Request, Response

from app.config import get_settings

SESSION_COOKIE = "ax_session"
STATE_COOKIE = "ax_oauth_state"
SESSION_TTL_SEC = 60 * 60 * 24 * 7
STATE_TTL_SEC = 60 * 10

_cached_hmac_key: bytes | None = None


def reset_session_key_cache() -> None:
    global _cached_hmac_key
    _cached_hmac_key = None


def _session_key_path() -> Path:
    return get_settings().database_path.expanduser().resolve().parent / ".secrets" / "session.key"


def _hmac_key() -> bytes:
    global _cached_hmac_key
    if _cached_hmac_key is not None:
        return _cached_hmac_key

    env_key = (os.environ.get("SESSION_SECRET") or os.environ.get("AUTH_SESSION_SECRET") or "").strip()
    if env_key:
        _cached_hmac_key = hashlib.sha256(env_key.encode("utf-8")).digest()
        return _cached_hmac_key

    path = _session_key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        raw = path.read_bytes().strip()
    else:
        raw = os.urandom(32)
        path.write_bytes(raw)
        try:
            path.chmod(0o600)
        except OSError:
            pass
    _cached_hmac_key = hashlib.sha256(raw).digest()
    return _cached_hmac_key


def sign_value(payload: str) -> str:
    digest = hmac.new(_hmac_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{digest}"


def verify_value(token: str, *, max_age: int) -> str | None:
    if not token or "." not in token:
        return None
    payload, _, digest = token.rpartition(".")
    expected = hmac.new(_hmac_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(digest, expected):
        return None
    try:
        body, exp_s = payload.rsplit("|", 1)
        exp = int(exp_s)
    except ValueError:
        return None
    now = int(time.time())
    if exp < now or exp - now > max_age + 60:
        return None
    return body


def cookie_should_be_secure(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http")
    return proto.split(",")[0].strip().lower() == "https"


def _store_session(user_id: str) -> str:
    from app.persistence.db import get_conn

    token = secrets.token_urlsafe(32)
    now = int(time.time())
    expires_at = now + SESSION_TTL_SEC
    conn = get_conn()
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
        (token, user_id, expires_at),
    )
    conn.commit()
    return token


def _lookup_session(token: str) -> str | None:
    from app.persistence.db import get_conn

    now = int(time.time())
    conn = get_conn()
    row = conn.execute(
        "SELECT user_id, expires_at FROM sessions WHERE token = ?",
        (token,),
    ).fetchone()
    if row is None:
        return verify_value(token, max_age=SESSION_TTL_SEC)
    if int(row["expires_at"]) < now:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        return None
    return str(row["user_id"])


def _delete_session(token: str | None) -> None:
    if not token:
        return
    from app.persistence.db import get_conn

    conn = get_conn()
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    conn.commit()


def issue_session(user_id: str) -> str:
    return _store_session(user_id)


def read_session_user_id(request: Request) -> str | None:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        return None
    return _lookup_session(raw)


def set_session_cookie(response: Response, user_id: str, *, secure: bool = False) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        issue_session(user_id),
        httponly=True,
        samesite="lax",
        max_age=SESSION_TTL_SEC,
        path="/",
        secure=secure,
    )


def clear_session_cookie(response: Response, request: Request | None = None) -> None:
    if request is not None:
        _delete_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/", samesite="lax")


def issue_oauth_state(provider: str, public_url: str) -> str:
    exp = int(time.time()) + STATE_TTL_SEC
    return sign_value(f"{provider}|{public_url}|{exp}")


def read_oauth_state(token: str) -> tuple[str, str] | None:
    body = verify_value(token, max_age=STATE_TTL_SEC)
    if not body or "|" not in body:
        return None
    provider, public_url = body.split("|", 1)
    if not provider or not public_url:
        return None
    return provider, public_url


def set_state_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        STATE_COOKIE,
        token,
        httponly=True,
        samesite="lax",
        max_age=STATE_TTL_SEC,
        path="/",
    )


def clear_state_cookie(response: Response) -> None:
    response.delete_cookie(STATE_COOKIE, path="/", samesite="lax")
