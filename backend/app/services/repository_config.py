from __future__ import annotations

from typing import Any

from app.persistence.integration import get_integration, set_integration
from app.security.redaction import split_git_url_credentials, strip_git_url_userinfo
from app.security.secrets import decrypt_secret, encrypt_secret, has_secret

REPO_KEY = "repository"


def get_repository_settings() -> dict[str, Any] | None:
    cfg = get_integration(REPO_KEY)
    if not cfg:
        return None
    url = str(cfg.get("repo_url") or "")
    clean, url_token = split_git_url_credentials(url)
    if clean == url:
        return cfg
    healed = dict(cfg)
    healed["repo_url"] = clean
    token_raw = healed.get("token")
    if url_token and not has_secret(token_raw if isinstance(token_raw, str) else None):
        healed["token"] = encrypt_secret(url_token)
    set_integration(REPO_KEY, healed)
    return healed


def get_repository_token() -> str | None:
    cfg = get_repository_settings() or {}
    return decrypt_secret(cfg.get("token") if isinstance(cfg.get("token"), str) else None)


def repository_has_token() -> bool:
    cfg = get_repository_settings() or {}
    token = cfg.get("token")
    return has_secret(token if isinstance(token, str) else None)


def save_repository_settings(
    *,
    repo_url: str,
    branch: str,
    path: str,
    name: str,
    token: str | None = None,
    keep_existing_token: bool = True,
) -> dict[str, Any]:
    existing = get_repository_settings() or {}
    clean_url, url_token = split_git_url_credentials(repo_url)
    incoming = (token.strip() if token and token.strip() else None) or url_token
    stored_token: str | None = None
    if incoming:
        stored_token = encrypt_secret(incoming)
    elif keep_existing_token:
        prev = existing.get("token")
        if isinstance(prev, str) and prev.strip():
            # Re-encrypt plaintext leftovers on save.
            plain = decrypt_secret(prev)
            stored_token = encrypt_secret(plain) if plain else None

    payload: dict[str, Any] = {
        "repo_url": strip_git_url_userinfo(clean_url) or clean_url,
        "branch": branch,
        "path": path,
        "name": name,
        "token": stored_token,
    }
    set_integration(REPO_KEY, payload)
    return payload


def clear_repository_token() -> dict[str, Any]:
    cfg = dict(get_repository_settings() or {})
    if not cfg:
        return {}
    cfg["token"] = None
    set_integration(REPO_KEY, cfg)
    return cfg


def set_repository_token(token: str) -> dict[str, Any]:
    cfg = dict(get_repository_settings() or {})
    if not cfg:
        raise ValueError("repository is not configured")
    cleaned = token.strip()
    if not cleaned:
        raise ValueError("token must not be empty")
    cfg["token"] = encrypt_secret(cleaned)
    set_integration(REPO_KEY, cfg)
    return cfg
