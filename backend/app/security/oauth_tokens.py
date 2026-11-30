from __future__ import annotations

import json
import time
from typing import Any

from app.persistence.db import get_conn
from app.security.secrets import decrypt_secret, encrypt_secret


class GitLabTokenError(RuntimeError):
    pass


def save_oauth_token(
    user_id: str,
    *,
    access_token: str,
    refresh_token: str | None,
    expires_in: int | None,
    email: str | None,
) -> None:
    access = access_token.strip()
    if not access:
        return
    payload = {
        "access_token": access,
        "refresh_token": (refresh_token or "").strip() or None,
        "expires_at": int(time.time()) + int(expires_in or 7200),
        "email": (email or "").strip() or None,
    }
    cipher = encrypt_secret(json.dumps(payload))
    conn = get_conn()
    conn.execute("UPDATE users SET oauth_token = ? WHERE id = ?", (cipher, user_id))
    conn.commit()


def has_gitlab_token(user_id: str) -> bool:
    stored = _load(user_id)
    return bool(stored and stored.get("access_token"))


def gitlab_credentials(user_id: str) -> dict[str, str] | None:
    """Access token and profile email for a GitLab-signed-in user.

    Refreshes the token when it is close to expiry. Returns None when this
    user has no stored GitLab token.
    """
    conn = get_conn()
    row = conn.execute(
        "SELECT auth_provider FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if row is None or row["auth_provider"] != "gitlab":
        return None
    stored = _load(user_id)
    if not stored or not stored.get("access_token"):
        return None
    access = str(stored["access_token"])
    refresh = str(stored.get("refresh_token") or "")
    expires_at = int(stored.get("expires_at") or 0)
    email = str(stored.get("email") or "")
    if refresh and expires_at and expires_at <= time.time() + 60:
        refreshed = _refresh(refresh)
        access = refreshed["access_token"]
        refresh = refreshed.get("refresh_token") or refresh
        email = email or str(refreshed.get("email") or "")
        save_oauth_token(
            user_id,
            access_token=access,
            refresh_token=refresh,
            expires_in=int(refreshed["expires_in"]) if refreshed.get("expires_in") else 7200,
            email=email or None,
        )
    return {"access_token": access, "email": email}


def _refresh(refresh_token: str) -> dict[str, Any]:
    from app.security.oauth import OAuthError, refresh_gitlab_token

    try:
        payload = refresh_gitlab_token(refresh_token)
    except OAuthError as exc:
        raise GitLabTokenError("GitLab session expired; sign in with GitLab again") from exc
    if not payload.get("access_token"):
        raise GitLabTokenError("GitLab session expired; sign in with GitLab again")
    return payload


def _load(user_id: str) -> dict[str, Any] | None:
    conn = get_conn()
    row = conn.execute("SELECT oauth_token FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        return None
    raw = row["oauth_token"] if "oauth_token" in row.keys() else None
    plain = decrypt_secret(raw)
    if not plain:
        return None
    try:
        data = json.loads(plain)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None
