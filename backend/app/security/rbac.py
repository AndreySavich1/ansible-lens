from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from fastapi import Header, HTTPException, Request

from app.persistence.db import get_conn
from app.security.passwords import is_default_password

Permission = str

# Capabilities
VIEW = "view"
PREVIEW = "preview"
RUN = "run"  # apply
MODIFY_DEPS = "modify_dependencies"
DEPLOY_STAGING = "deploy_staging"
DEPLOY_PRODUCTION = "deploy_production"
REVEAL_SECRETS = "reveal_secrets"

ROLE_PERMS: dict[str, set[str]] = {
    "viewer": {VIEW},
    "operator": {VIEW, PREVIEW, RUN, MODIFY_DEPS, DEPLOY_STAGING, REVEAL_SECRETS},
    "admin": {VIEW, PREVIEW, RUN, MODIFY_DEPS, DEPLOY_STAGING, DEPLOY_PRODUCTION, REVEAL_SECRETS},
}

VALID_ROLES = set(ROLE_PERMS.keys())

PERMISSION_DESCRIPTIONS: dict[str, str] = {
    VIEW: "Browse inventory, variables, roles, runs and activity",
    PREVIEW: "Run ansible-playbook --check --diff previews",
    RUN: "Apply changes outside production",
    MODIFY_DEPS: "Edit inventory/vars/requirements and sync repository/roles",
    DEPLOY_STAGING: "Apply to staging environment",
    DEPLOY_PRODUCTION: "Apply to production environment",
    REVEAL_SECRETS: "See decrypted Ansible Vault values",
}

ROLE_DESCRIPTIONS: dict[str, str] = {
    "viewer": "Read-only access",
    "operator": "Preview, apply (non-prod), edit deps",
    "admin": "Full access including production apply and user management",
}

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{2,32}$")


@dataclass(slots=True)
class User:
    id: str
    username: str
    display_name: str
    global_role: str
    project_roles: dict[str, str]
    auth_provider: str = "local"
    auth_subject: str | None = None
    password_hash: str | None = None
    must_change_password: bool = False

    def role_for(self, project: str | None = None) -> str:
        if self.global_role == "admin":
            return "admin"
        if project and project in self.project_roles:
            return self.project_roles[project]
        return self.global_role

    def can(self, permission: Permission, project: str | None = None) -> bool:
        role = self.role_for(project)
        return permission in ROLE_PERMS.get(role, set())


def get_user(user_id: str) -> User | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id = ? OR username = ?", (user_id, user_id)).fetchone()
    if row is None:
        return None
    return _row_to_user(row)


def list_users() -> list[User]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM users ORDER BY username").fetchall()
    return [_row_to_user(row) for row in rows]


def create_user(
    *,
    username: str,
    display_name: str,
    global_role: str,
    project_roles: dict[str, str] | None = None,
    password: str | None = None,
    must_change_password: bool = True,
) -> User:
    username = username.strip()
    display_name = (display_name or "").strip() or username
    global_role = _validate_role(global_role)
    project_roles = _validate_project_roles(project_roles or {})
    if not _USERNAME_RE.match(username):
        raise ValueError("username must be 2-32 chars: letters, digits, . _ -")
    if get_user(username) is not None:
        raise ValueError(f"user already exists: {username}")

    user_id = username.lower()
    password_hash = None
    if password:
        from app.security.passwords import hash_password, validate_new_password

        password_hash = hash_password(validate_new_password(password))
    conn = get_conn()
    conn.execute(
        "INSERT INTO users (id, username, display_name, global_role, project_roles_json, auth_provider, "
        "password_hash, must_change_password) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            user_id,
            username,
            display_name,
            global_role,
            json.dumps(project_roles),
            "local",
            password_hash,
            1 if password_hash and must_change_password else 0,
        ),
    )
    conn.commit()
    created = get_user(user_id)
    if created is None:
        raise RuntimeError("failed to create user")
    return created


def update_user(
    user_id: str,
    *,
    display_name: str | None = None,
    global_role: str | None = None,
    project_roles: dict[str, str] | None = None,
    password: str | None = None,
    must_change_password: bool | None = None,
) -> User:
    existing = get_user(user_id)
    if existing is None:
        raise KeyError(user_id)

    next_display = display_name.strip() if display_name is not None else existing.display_name
    next_role = _validate_role(global_role) if global_role is not None else existing.global_role
    next_projects = (
        _validate_project_roles(project_roles) if project_roles is not None else existing.project_roles
    )
    if not next_display:
        raise ValueError("display_name is required")

    conn = get_conn()
    conn.execute(
        "UPDATE users SET display_name = ?, global_role = ?, project_roles_json = ? WHERE id = ?",
        (next_display, next_role, json.dumps(next_projects), existing.id),
    )
    conn.commit()
    if password:
        return set_user_password(
            existing.id,
            password,
            must_change=True if must_change_password is None else must_change_password,
        )
    updated = get_user(existing.id)
    if updated is None:
        raise RuntimeError("failed to update user")
    return updated


def delete_user(user_id: str) -> None:
    existing = get_user(user_id)
    if existing is None:
        raise KeyError(user_id)
    if existing.global_role == "admin":
        admins = [u for u in list_users() if u.global_role == "admin"]
        if len(admins) <= 1:
            raise ValueError("cannot delete the last admin")
    conn = get_conn()
    conn.execute("DELETE FROM users WHERE id = ?", (existing.id,))
    conn.commit()


def set_user_password(user_id: str, password: str, *, must_change: bool = False) -> User:
    from app.security.passwords import hash_password, validate_new_password

    existing = get_user(user_id)
    if existing is None:
        raise KeyError(user_id)
    hashed = hash_password(validate_new_password(password))
    conn = get_conn()
    conn.execute(
        "UPDATE users SET password_hash = ?, must_change_password = ? WHERE id = ?",
        (hashed, 1 if must_change else 0, existing.id),
    )
    conn.commit()
    updated = get_user(existing.id)
    if updated is None:
        raise RuntimeError("failed to update password")
    return updated


def change_own_password(user: User, *, current_password: str, new_password: str) -> User:
    from app.security.passwords import hash_password, validate_new_password, verify_password

    if not verify_password(current_password, user.password_hash):
        raise ValueError("current password is incorrect")
    hashed = hash_password(validate_new_password(new_password, current=current_password))
    conn = get_conn()
    conn.execute(
        "UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
        (hashed, user.id),
    )
    conn.commit()
    updated = get_user(user.id)
    if updated is None:
        raise RuntimeError("failed to update password")
    return updated


def skip_password_change(user: User) -> User:
    if not user.must_change_password:
        return user
    if is_default_password(user.password_hash):
        raise ValueError("the default password must be changed")
    conn = get_conn()
    conn.execute("UPDATE users SET must_change_password = 0 WHERE id = ?", (user.id,))
    conn.commit()
    updated = get_user(user.id)
    if updated is None:
        raise RuntimeError("failed to clear password change flag")
    return updated


def authenticate_local(username: str, password: str) -> User:
    from app.security.passwords import DEFAULT_ADMIN_PASSWORD, verify_password

    user = get_user((username or "").strip())
    if user is None or not verify_password(password, user.password_hash):
        raise ValueError("invalid username or password")
    if password == DEFAULT_ADMIN_PASSWORD and not user.must_change_password:
        conn = get_conn()
        conn.execute("UPDATE users SET must_change_password = 1 WHERE id = ?", (user.id,))
        conn.commit()
        user = get_user(user.id) or user
    return user


def register_local_user(*, username: str, password: str, display_name: str = "") -> User:
    from app.security.oauth_config import default_role, registration_allowed

    if not registration_allowed():
        raise PermissionError("registration is disabled")
    return create_user(
        username=username,
        display_name=display_name,
        global_role=default_role(),
        password=password,
        must_change_password=False,
    )


def require_user(
    request: Request,
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> User:
    from app.security.oauth_config import auth_is_required
    from app.security.session import read_session_user_id

    session_id = read_session_user_id(request)
    session_user = get_user(session_id) if session_id else None
    header_id = (x_user_id or "").strip() or None
    header_user = get_user(header_id) if header_id else None

    required = auth_is_required()
    user: User | None = None
    if session_user:
        if (
            not required
            and header_user
            and header_user.id != session_user.id
            and session_user.global_role == "admin"
        ):
            user = header_user
        else:
            user = session_user
    elif required:
        raise HTTPException(status_code=401, detail="sign in required")
    elif header_user:
        user = header_user
    else:
        user = get_user("admin")
    if user is None:
        raise HTTPException(status_code=401, detail="unknown user")
    return user


def _persist_oauth_token(user_id: str, identity: Any) -> None:
    access = getattr(identity, "access_token", None)
    if not access:
        return
    from app.security.oauth_tokens import save_oauth_token

    expires = getattr(identity, "expires_in", None)
    refresh = getattr(identity, "refresh_token", None)
    save_oauth_token(
        user_id,
        access_token=str(access),
        refresh_token=str(refresh) if refresh else None,
        expires_in=int(expires) if expires else None,
        email=getattr(identity, "email", None),
    )


def _user_has_gitlab_token(user_id: str) -> bool:
    from app.security.oauth_tokens import has_gitlab_token

    return has_gitlab_token(user_id)


def upsert_oauth_user(identity: Any) -> User:
    from app.security.oauth_config import default_role

    provider = str(identity.provider)
    subject = str(identity.subject)
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM users WHERE auth_provider = ? AND auth_subject = ?",
        (provider, subject),
    ).fetchone()
    if row is not None:
        user = _row_to_user(row)
        display = (getattr(identity, "display_name", None) or user.display_name).strip()
        if display and display != user.display_name:
            conn.execute("UPDATE users SET display_name = ? WHERE id = ?", (display, user.id))
            conn.commit()
        _persist_oauth_token(user.id, identity)
        updated = get_user(user.id)
        return updated or user

    username = _allocate_username(_safe_username(getattr(identity, "username", ""), f"{provider}-{subject}"))
    user_id = _safe_user_id(provider, subject)
    role = _validate_role(default_role())
    display_name = (getattr(identity, "display_name", None) or username).strip() or username
    conn.execute(
        "INSERT INTO users (id, username, display_name, global_role, project_roles_json, auth_provider, auth_subject) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, username, display_name, role, "{}", provider, subject),
    )
    conn.commit()
    _persist_oauth_token(user_id, identity)
    created = get_user(user_id)
    if created is None:
        raise RuntimeError("failed to provision oauth user")
    return created


def ensure_permission(user: User, permission: Permission, project: str | None = None) -> None:
    if not user.can(permission, project):
        raise HTTPException(
            status_code=403,
            detail=f"permission denied: {permission} (role={user.role_for(project)})",
        )


def ensure_admin(user: User) -> None:
    if user.global_role != "admin":
        raise HTTPException(status_code=403, detail="admin role required")


def user_to_dict(user: User, *, project: str | None = None) -> dict[str, Any]:
    effective = user.role_for(project)
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "global_role": user.global_role,
        "project_roles": user.project_roles,
        "effective_role": effective,
        "permissions": sorted(ROLE_PERMS.get(effective, set())),
        "auth_provider": user.auth_provider,
        "gitlab_linked": user.auth_provider == "gitlab" and _user_has_gitlab_token(user.id),
        "must_change_password": user.must_change_password,
        "has_password": bool(user.password_hash),
        "uses_default_password": is_default_password(user.password_hash),
    }


def rbac_matrix() -> dict[str, Any]:
    return {
        "roles": [{"role": role, "permissions": sorted(perms)} for role, perms in ROLE_PERMS.items()],
        "permissions": sorted({p for perms in ROLE_PERMS.values() for p in perms}),
        "descriptions": {
            **PERMISSION_DESCRIPTIONS,
            **{f"role.{k}": v for k, v in ROLE_DESCRIPTIONS.items()},
        },
    }


def _row_to_user(row: Any) -> User:
    keys = set(row.keys())
    global_role = row["global_role"] if "global_role" in keys else None
    auth_provider = row["auth_provider"] if "auth_provider" in keys else None
    return User(
        id=row["id"],
        username=row["username"],
        display_name=row["display_name"] or row["username"],
        global_role=global_role or "viewer",
        project_roles=json.loads(row["project_roles_json"] or "{}"),
        auth_provider=auth_provider or "local",
        auth_subject=row["auth_subject"] if "auth_subject" in keys else None,
        password_hash=row["password_hash"] if "password_hash" in keys else None,
        must_change_password=bool(row["must_change_password"]) if "must_change_password" in keys else False,
    )


def _validate_role(role: str) -> str:
    role = (role or "").strip().lower()
    if role not in VALID_ROLES:
        raise ValueError(f"invalid role: {role}. expected one of {sorted(VALID_ROLES)}")
    return role


def _validate_project_roles(project_roles: dict[str, str]) -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for project, role in (project_roles or {}).items():
        key = str(project).strip()
        if not key:
            continue
        cleaned[key] = _validate_role(role)
    return cleaned


def _safe_username(raw: str, fallback: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "-", (raw or "").strip())[:32].strip("-._")
    if _USERNAME_RE.match(cleaned):
        return cleaned.lower()
    fb = re.sub(r"[^a-zA-Z0-9._-]", "-", fallback)[:32].strip("-._").lower()
    if _USERNAME_RE.match(fb):
        return fb
    return "user"


def _allocate_username(base: str) -> str:
    candidate = base
    index = 2
    while get_user(candidate) is not None:
        suffix = f"-{index}"
        candidate = (base[: 32 - len(suffix)] + suffix).lower()
        index += 1
        if index > 50:
            raise ValueError("could not allocate username")
    return candidate


def _safe_user_id(provider: str, subject: str) -> str:
    prefixes = {"gitlab": "gl", "github": "gh", "google": "go", "oidc": "oidc"}
    prefix = prefixes.get(provider, provider[:4])
    body = re.sub(r"[^a-zA-Z0-9._-]", "-", f"{prefix}-{subject}")[:48].strip("-._").lower()
    if get_user(body) is None:
        return body or f"{prefix}-user"
    return _allocate_username(body or f"{prefix}-user")
