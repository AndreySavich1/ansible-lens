from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.persistence.integration import get_integration, set_integration
from app.security.secrets import decrypt_secret, encrypt_secret, has_secret

SSH_KEY = "managed_ssh"
_USER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9._-]{0,31}$")
_BEGIN = re.compile(r"^-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", re.MULTILINE)
_END = re.compile(r"^-----END [A-Z0-9 ]*PRIVATE KEY-----", re.MULTILINE)


class SshConfigError(ValueError):
    pass


def ssh_dir() -> Path:
    return get_settings().database_path.expanduser().resolve().parent / "ssh"


def private_key_path() -> Path:
    return Path(os.environ.get("LENS_SSH_RUNTIME_KEY") or "/tmp/lens_ssh_key")


def mounted_key_path() -> Path | None:
    seen: set[Path] = set()
    for raw in (
        os.environ.get("LENS_SSH_KEY_FILE"),
        "/run/lens_host_key",
        "/data/ssh/host_key",
        str(ssh_dir() / "host_key"),
        str(ssh_dir() / "id_ed25519"),
    ):
        if not raw:
            continue
        path = Path(raw)
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        return path
    return None


def get_ssh_settings() -> dict[str, Any]:
    return dict(get_integration(SSH_KEY) or {})


def ssh_has_key() -> bool:
    cfg = get_ssh_settings()
    if has_secret(cfg.get("private_key") if isinstance(cfg.get("private_key"), str) else None):
        return True
    return mounted_key_path() is not None


def get_ssh_private_key() -> str | None:
    cfg = get_ssh_settings()
    raw = cfg.get("private_key")
    return decrypt_secret(raw if isinstance(raw, str) else None)


def get_ssh_remote_user() -> str | None:
    user = str(get_ssh_settings().get("remote_user") or "").strip()
    if user:
        return user
    env_user = (os.environ.get("ANSIBLE_REMOTE_USER") or "").strip()
    return env_user or None


def public_ssh_status() -> dict[str, Any]:
    stored = bool(get_ssh_private_key())
    mounted = mounted_key_path()
    configured = stored or mounted is not None
    source = "stored" if stored else ("mounted" if mounted is not None else None)
    runtime = materialize_private_key() if configured else None
    return {
        "configured": configured,
        "remote_user": get_ssh_remote_user(),
        "key_path": str(runtime) if runtime else None,
        "source": source,
    }


def save_ssh_settings(
    *,
    private_key: str | None = None,
    remote_user: str | None = None,
    keep_existing_key: bool = True,
) -> dict[str, Any]:
    existing = get_ssh_settings()
    incoming = (private_key or "").strip() or None
    stored: str | None = None
    if incoming:
        _validate_private_key(incoming)
        stored = encrypt_secret(incoming)
    elif keep_existing_key:
        prev = existing.get("private_key")
        if isinstance(prev, str) and prev.strip():
            plain = decrypt_secret(prev)
            stored = encrypt_secret(plain) if plain else None

    if remote_user is None:
        user = str(existing.get("remote_user") or "").strip() or None
    else:
        user = remote_user.strip() or None
        if user:
            _validate_remote_user(user)

    if not stored and mounted_key_path() is None:
        raise SshConfigError("SSH private key is required")

    payload: dict[str, Any] = {
        "private_key": stored or existing.get("private_key"),
        "remote_user": user,
    }
    set_integration(SSH_KEY, payload)
    materialize_private_key()
    return public_ssh_status()


def clear_ssh_settings() -> dict[str, Any]:
    set_integration(SSH_KEY, {})
    path = private_key_path()
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass
    return public_ssh_status()


def materialize_private_key() -> Path | None:
    """Copy the key to a 0600 file. Bind-mounts from macOS are often 0644 inside Docker."""
    key = get_ssh_private_key()
    source = None if key else mounted_key_path()
    if not key and source is None:
        return None
    path = private_key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if key:
        text = key if key.endswith("\n") else key + "\n"
        path.write_text(text, encoding="utf-8")
    elif source != path:
        path.write_bytes(source.read_bytes())
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


def ssh_extra_argv() -> list[str]:
    """Extra vars that keep an inventory ~/.ssh path from overriding the Lens key."""
    path = materialize_private_key()
    if path is None:
        return []
    return ["-e", f"ansible_ssh_private_key_file={path}"]


def apply_ssh_env(env: dict[str, str]) -> dict[str, str]:
    path = materialize_private_key()
    if path is not None:
        env["ANSIBLE_PRIVATE_KEY_FILE"] = str(path)
    user = get_ssh_remote_user()
    if user:
        env["ANSIBLE_REMOTE_USER"] = user
    extra = "-o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
    existing = (env.get("ANSIBLE_SSH_ARGS") or "").strip()
    env["ANSIBLE_SSH_ARGS"] = f"{existing} {extra}".strip() if existing else extra
    ssh_bin = shutil.which("ssh")
    if ssh_bin:
        env.setdefault("ANSIBLE_SSH_EXECUTABLE", ssh_bin)
    return env


def ssh_client_path() -> str | None:
    return shutil.which("ssh") or os.environ.get("ANSIBLE_SSH_EXECUTABLE") or None


def _validate_remote_user(value: str) -> str:
    if not _USER_RE.match(value):
        raise SshConfigError("invalid SSH user")
    return value


def _validate_private_key(value: str) -> str:
    stripped = value.strip()
    if stripped.startswith("ssh-") or stripped.startswith("ecdsa-"):
        raise SshConfigError("paste the private key, not the .pub file")
    if not _BEGIN.search(stripped) or not _END.search(stripped):
        raise SshConfigError("not an OpenSSH/PEM private key")
    return stripped
