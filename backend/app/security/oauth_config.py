from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.persistence.integration import get_integration, set_integration
from app.security.secrets import decrypt_secret, encrypt_secret, has_secret

OAUTH_KEY = "oauth"
PROVIDER_IDS = ("gitlab", "github", "google", "oidc")
PROVIDER_LABELS = {
    "gitlab": "GitLab",
    "github": "GitHub",
    "google": "Google",
    "oidc": "OpenID Connect",
}


def _blank(value: Any) -> str:
    return str(value or "").strip()


def load_oauth_store() -> dict[str, Any]:
    stored = get_integration(OAUTH_KEY) or {}
    providers = stored.get("providers")
    if not isinstance(providers, dict):
        providers = {}
    return {
        "public_url": _blank(stored.get("public_url")),
        "default_role": _blank(stored.get("default_role")) or "viewer",
        "allow_registration": bool(stored.get("allow_registration", True)),
        "providers": providers,
    }


def save_oauth_store(payload: dict[str, Any]) -> dict[str, Any]:
    current = load_oauth_store()
    public_url = _blank(payload.get("public_url"))
    default_role = _blank(payload.get("default_role")) or current["default_role"]
    allow_registration = bool(payload.get("allow_registration", current.get("allow_registration", True)))
    incoming = payload.get("providers")
    if not isinstance(incoming, dict):
        incoming = {}
    merged: dict[str, Any] = {}
    existing_providers: dict[str, Any] = current["providers"]
    for pid in PROVIDER_IDS:
        prev = existing_providers.get(pid) if isinstance(existing_providers.get(pid), dict) else {}
        nxt = incoming.get(pid) if isinstance(incoming.get(pid), dict) else {}
        secret = _blank(nxt.get("client_secret"))
        stored_secret = prev.get("client_secret") if isinstance(prev, dict) else None
        if secret:
            stored_secret = encrypt_secret(secret)
        merged[pid] = {
            "enabled": bool(nxt.get("enabled", prev.get("enabled") if isinstance(prev, dict) else False)),
            "client_id": _blank(nxt.get("client_id")) or _blank(prev.get("client_id") if isinstance(prev, dict) else ""),
            "client_secret": stored_secret,
            "base_url": _blank(nxt.get("base_url")) or _blank(prev.get("base_url") if isinstance(prev, dict) else ""),
            "issuer": _blank(nxt.get("issuer")) or _blank(prev.get("issuer") if isinstance(prev, dict) else ""),
            "label": _blank(nxt.get("label")) or _blank(prev.get("label") if isinstance(prev, dict) else ""),
        }
    saved = {
        "public_url": public_url,
        "default_role": default_role,
        "allow_registration": allow_registration,
        "providers": merged,
    }
    set_integration(OAUTH_KEY, saved)
    return saved


def _env_provider(pid: str) -> dict[str, str]:
    settings = get_settings()
    if pid == "gitlab":
        return {
            "client_id": _blank(settings.gitlab_oauth_client_id),
            "client_secret": _blank(settings.gitlab_oauth_client_secret),
            "base_url": _blank(settings.gitlab_oauth_base_url) or _blank(settings.gitlab_base_url),
            "issuer": "",
            "label": "",
        }
    if pid == "github":
        return {
            "client_id": _blank(settings.github_oauth_client_id),
            "client_secret": _blank(settings.github_oauth_client_secret),
            "base_url": "",
            "issuer": "",
            "label": "",
        }
    if pid == "google":
        return {
            "client_id": _blank(settings.google_oauth_client_id),
            "client_secret": _blank(settings.google_oauth_client_secret),
            "base_url": "",
            "issuer": "",
            "label": "",
        }
    return {
        "client_id": _blank(settings.oidc_client_id),
        "client_secret": _blank(settings.oidc_client_secret),
        "base_url": "",
        "issuer": _blank(settings.oidc_issuer),
        "label": _blank(settings.oidc_label),
    }


def resolved_provider(pid: str) -> dict[str, Any] | None:
    if pid not in PROVIDER_IDS:
        return None
    store = load_oauth_store()
    stored = store["providers"].get(pid) if isinstance(store["providers"].get(pid), dict) else {}
    env = _env_provider(pid)
    client_id = _blank(stored.get("client_id")) or env["client_id"]
    secret_raw = stored.get("client_secret")
    client_secret = decrypt_secret(secret_raw if isinstance(secret_raw, str) else None) or env["client_secret"]
    enabled = bool(client_id and client_secret)
    if stored.get("enabled") is False:
        enabled = False
    return {
        "id": pid,
        "enabled": enabled,
        "client_id": client_id,
        "client_secret": client_secret,
        "base_url": _blank(stored.get("base_url")) or env["base_url"],
        "issuer": _blank(stored.get("issuer")) or env["issuer"],
        "label": _blank(stored.get("label")) or env["label"] or PROVIDER_LABELS[pid],
        "has_secret": bool(client_secret),
    }


def enabled_providers() -> list[dict[str, Any]]:
    out = []
    for pid in PROVIDER_IDS:
        item = resolved_provider(pid)
        if item and item["enabled"]:
            out.append(item)
    return out


def auth_is_required() -> bool:
    from app.config import get_settings

    if get_settings().auth_required:
        return True
    return bool(enabled_providers())


def registration_allowed() -> bool:
    store = load_oauth_store()
    return bool(store.get("allow_registration", True))


def default_role() -> str:
    store = load_oauth_store()
    role = store.get("default_role") or get_settings().auth_default_role or "viewer"
    return str(role).strip().lower() or "viewer"


def configured_public_url() -> str:
    store = load_oauth_store()
    return _blank(store.get("public_url")) or _blank(get_settings().auth_public_url)


def public_provider_list() -> list[dict[str, str]]:
    return [
        {
            "id": item["id"],
            "label": str(item["label"]),
            "login_path": f"/api/auth/login/{item['id']}",
        }
        for item in enabled_providers()
    ]


def admin_config_view() -> dict[str, Any]:
    store = load_oauth_store()
    providers = {}
    for pid in PROVIDER_IDS:
        item = resolved_provider(pid) or {}
        providers[pid] = {
            "id": pid,
            "label": PROVIDER_LABELS[pid],
            "enabled": bool(item.get("enabled")),
            "client_id": item.get("client_id") or "",
            "has_secret": bool(item.get("has_secret")),
            "base_url": item.get("base_url") or "",
            "issuer": item.get("issuer") or "",
            "display_label": item.get("label") or PROVIDER_LABELS[pid],
        }
    return {
        "public_url": store.get("public_url") or configured_public_url(),
        "default_role": default_role(),
        "required": auth_is_required(),
        "allow_registration": registration_allowed(),
        "providers": providers,
    }
