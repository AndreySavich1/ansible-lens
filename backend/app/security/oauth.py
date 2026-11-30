from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode, urljoin, urlparse

import httpx

from app.security.oauth_config import resolved_provider


class OAuthError(RuntimeError):
    pass


@dataclass(slots=True)
class OAuthIdentity:
    provider: str
    subject: str
    username: str
    display_name: str
    email: str | None = None
    access_token: str | None = None
    refresh_token: str | None = None
    expires_in: int | None = None


def redirect_uri(public_url: str, provider: str) -> str:
    return f"{public_url.rstrip('/')}/api/auth/callback/{provider}"


def authorize_url(*, provider: str, public_url: str, state: str) -> str:
    cfg = resolved_provider(provider)
    if not cfg or not cfg["enabled"]:
        raise OAuthError(f"provider is not configured: {provider}")
    callback = redirect_uri(public_url, provider)
    if provider == "gitlab":
        base = (cfg["base_url"] or "https://gitlab.com").rstrip("/")
        query = urlencode(
            {
                "client_id": cfg["client_id"],
                "redirect_uri": callback,
                "response_type": "code",
                "scope": "api",
                "state": state,
            }
        )
        return f"{base}/oauth/authorize?{query}"
    if provider == "github":
        query = urlencode(
            {
                "client_id": cfg["client_id"],
                "redirect_uri": callback,
                "scope": "read:user user:email",
                "state": state,
            }
        )
        return f"https://github.com/login/oauth/authorize?{query}"
    if provider == "google":
        query = urlencode(
            {
                "client_id": cfg["client_id"],
                "redirect_uri": callback,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "access_type": "online",
            }
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{query}"
    if provider == "oidc":
        discovery = _oidc_discovery(str(cfg["issuer"]))
        query = urlencode(
            {
                "client_id": cfg["client_id"],
                "redirect_uri": callback,
                "response_type": "code",
                "scope": "openid profile email",
                "state": state,
            }
        )
        return f"{discovery['authorization_endpoint']}?{query}"
    raise OAuthError(f"unsupported provider: {provider}")


def exchange_identity(*, provider: str, public_url: str, code: str) -> OAuthIdentity:
    cfg = resolved_provider(provider)
    if not cfg or not cfg["enabled"]:
        raise OAuthError(f"provider is not configured: {provider}")
    callback = redirect_uri(public_url, provider)
    if provider == "gitlab":
        return _gitlab_identity(cfg, callback, code)
    if provider == "github":
        return _github_identity(cfg, callback, code)
    if provider == "google":
        return _google_identity(cfg, callback, code)
    if provider == "oidc":
        return _oidc_identity(cfg, callback, code)
    raise OAuthError(f"unsupported provider: {provider}")


def refresh_gitlab_token(refresh_token: str) -> dict[str, Any]:
    cfg = resolved_provider("gitlab")
    if not cfg or not cfg["enabled"]:
        raise OAuthError("GitLab sign-in is not configured")
    base = (cfg["base_url"] or "https://gitlab.com").rstrip("/")
    return _post_token(
        f"{base}/oauth/token",
        {
            "client_id": str(cfg["client_id"]),
            "client_secret": str(cfg["client_secret"]),
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
    )


def _post_token(url: str, data: dict[str, str], *, json_accept: bool = False) -> dict[str, Any]:
    headers = {"Accept": "application/json"} if json_accept else {}
    with httpx.Client(timeout=20.0) as client:
        response = client.post(url, data=data, headers=headers)
        if response.status_code >= 400:
            raise OAuthError(f"token exchange failed ({response.status_code})")
        payload = response.json()
    if not isinstance(payload, dict) or not payload.get("access_token"):
        raise OAuthError("token exchange returned no access_token")
    return payload


def _get_json(url: str, headers: dict[str, str]) -> dict[str, Any]:
    with httpx.Client(timeout=20.0) as client:
        response = client.get(url, headers=headers)
        if response.status_code >= 400:
            raise OAuthError(f"userinfo failed ({response.status_code})")
        payload = response.json()
    if not isinstance(payload, dict):
        raise OAuthError("userinfo returned invalid JSON")
    return payload


def _gitlab_identity(cfg: dict[str, Any], callback: str, code: str) -> OAuthIdentity:
    base = (cfg["base_url"] or "https://gitlab.com").rstrip("/")
    token = _post_token(
        f"{base}/oauth/token",
        {
            "client_id": str(cfg["client_id"]),
            "client_secret": str(cfg["client_secret"]),
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": callback,
        },
    )
    profile = _get_json(
        f"{base}/api/v4/user",
        {"Authorization": f"Bearer {token['access_token']}", "Accept": "application/json"},
    )
    subject = str(profile.get("id") or "")
    username = str(profile.get("username") or "")
    name = str(profile.get("name") or username)
    if not subject:
        raise OAuthError("GitLab profile has no id")
    expires_raw = token.get("expires_in")
    return OAuthIdentity(
        provider="gitlab",
        subject=subject,
        username=username or f"gl-{subject}",
        display_name=name,
        email=str(profile["email"]) if profile.get("email") else None,
        access_token=str(token["access_token"]),
        refresh_token=str(token["refresh_token"]) if token.get("refresh_token") else None,
        expires_in=int(expires_raw) if expires_raw else None,
    )


def _github_identity(cfg: dict[str, Any], callback: str, code: str) -> OAuthIdentity:
    token = _post_token(
        "https://github.com/login/oauth/access_token",
        {
            "client_id": str(cfg["client_id"]),
            "client_secret": str(cfg["client_secret"]),
            "code": code,
            "redirect_uri": callback,
        },
        json_accept=True,
    )
    headers = {
        "Authorization": f"Bearer {token['access_token']}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "ansible-lens",
    }
    profile = _get_json("https://api.github.com/user", headers)
    subject = str(profile.get("id") or "")
    username = str(profile.get("login") or "")
    name = str(profile.get("name") or username)
    email = str(profile["email"]) if profile.get("email") else None
    if not email:
        with httpx.Client(timeout=20.0) as client:
            response = client.get("https://api.github.com/user/emails", headers=headers)
            if response.status_code < 400:
                rows = response.json()
                if isinstance(rows, list):
                    primary = next((row for row in rows if isinstance(row, dict) and row.get("primary")), None)
                    if primary and primary.get("email"):
                        email = str(primary["email"])
    if not subject:
        raise OAuthError("GitHub profile has no id")
    return OAuthIdentity(
        provider="github",
        subject=subject,
        username=username or f"gh-{subject}",
        display_name=name,
        email=email,
    )


def _google_identity(cfg: dict[str, Any], callback: str, code: str) -> OAuthIdentity:
    token = _post_token(
        "https://oauth2.googleapis.com/token",
        {
            "client_id": str(cfg["client_id"]),
            "client_secret": str(cfg["client_secret"]),
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": callback,
        },
    )
    profile = _get_json(
        "https://openidconnect.googleapis.com/v1/userinfo",
        {"Authorization": f"Bearer {token['access_token']}"},
    )
    subject = str(profile.get("sub") or "")
    email = str(profile["email"]) if profile.get("email") else None
    username = (email.split("@", 1)[0] if email else "") or f"g-{subject[:12]}"
    name = str(profile.get("name") or username)
    if not subject:
        raise OAuthError("Google profile has no sub")
    return OAuthIdentity(
        provider="google",
        subject=subject,
        username=username,
        display_name=name,
        email=email,
    )


def _oidc_discovery(issuer: str) -> dict[str, Any]:
    issuer = issuer.rstrip("/")
    if not issuer:
        raise OAuthError("OIDC issuer is required")
    url = urljoin(issuer + "/", ".well-known/openid-configuration")
    payload = _get_json(url, {"Accept": "application/json"})
    if not payload.get("authorization_endpoint") or not payload.get("token_endpoint"):
        raise OAuthError("OIDC discovery is missing endpoints")
    return payload


def _oidc_identity(cfg: dict[str, Any], callback: str, code: str) -> OAuthIdentity:
    discovery = _oidc_discovery(str(cfg["issuer"]))
    token = _post_token(
        str(discovery["token_endpoint"]),
        {
            "client_id": str(cfg["client_id"]),
            "client_secret": str(cfg["client_secret"]),
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": callback,
        },
    )
    userinfo_url = str(discovery.get("userinfo_endpoint") or "")
    if not userinfo_url:
        raise OAuthError("OIDC discovery is missing userinfo_endpoint")
    profile = _get_json(userinfo_url, {"Authorization": f"Bearer {token['access_token']}"})
    subject = str(profile.get("sub") or "")
    email = str(profile["email"]) if profile.get("email") else None
    username = str(profile.get("preferred_username") or "") or (
        email.split("@", 1)[0] if email else ""
    )
    name = str(profile.get("name") or username)
    if not subject:
        raise OAuthError("OIDC profile has no sub")
    host = urlparse(str(cfg["issuer"])).netloc.split(":")[0].replace(".", "-")[:8]
    return OAuthIdentity(
        provider="oidc",
        subject=subject,
        username=username or f"oidc-{host}-{subject[:8]}",
        display_name=name,
        email=email,
    )
