from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import yaml

from app.config import get_settings
from app.persistence.integration import get_integration, set_integration
from app.security.redaction import SECRET_PLACEHOLDER, is_vault_value
from app.security.secrets import decrypt_secret, encrypt_secret, has_secret

VAULT_KEY = "ansible_vault"
_VAULT_LINE_RE = re.compile(r"^\s*\$ANSIBLE_VAULT;", re.MULTILINE)
# The last ciphertext line is often shorter than 16 hex chars. Cutting it off
# makes ansible-vault reject the blob, so the UI keeps showing [ SECRET ].
_INLINE_BLOB_RE = re.compile(r"\$ANSIBLE_VAULT;[^\n]*(?:\n[ \t]*[0-9A-Fa-f]+)*")


class VaultConfigError(ValueError):
    pass


def runtime_password_path() -> Path:
    return Path(os.environ.get("LENS_VAULT_RUNTIME_PASSWORD_FILE", "/tmp/lens_vault_pass"))


def mounted_password_path() -> Path | None:
    seen: set[Path] = set()
    for raw in (
        os.environ.get("LENS_VAULT_PASSWORD_FILE"),
        os.environ.get("ANSIBLE_VAULT_PASSWORD_FILE"),
        "/run/lens_vault_pass",
    ):
        if not raw:
            continue
        path = Path(raw)
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        return path
    return None


def get_vault_settings() -> dict[str, Any]:
    return dict(get_integration(VAULT_KEY) or {})


def get_vault_password() -> str | None:
    cfg = get_vault_settings()
    raw = cfg.get("password")
    if isinstance(raw, str) and has_secret(raw):
        plain = decrypt_secret(raw)
        if plain:
            return plain

    env_password = (os.environ.get("LENS_VAULT_PASSWORD") or "").strip()
    if env_password:
        return env_password

    settings = get_settings()
    configured = (getattr(settings, "lens_vault_password", None) or "").strip()
    if configured:
        return configured

    mounted = mounted_password_path()
    if mounted is not None:
        try:
            text = mounted.read_text(encoding="utf-8").strip()
            return text or None
        except OSError:
            return None
    return None


def vault_has_password() -> bool:
    return get_vault_password() is not None


def public_vault_status() -> dict[str, Any]:
    cfg = get_vault_settings()
    stored = has_secret(cfg.get("password") if isinstance(cfg.get("password"), str) else None)
    mounted = mounted_password_path() is not None
    env_set = bool((os.environ.get("LENS_VAULT_PASSWORD") or "").strip())
    configured = vault_has_password()
    if stored:
        source = "stored"
    elif mounted:
        source = "mounted"
    elif env_set:
        source = "env"
    else:
        source = None
    runtime = materialize_vault_password_file() if configured else None
    return {
        "configured": configured,
        "source": source,
        "password_file": str(runtime) if runtime else None,
        "can_decrypt": configured,
    }


def save_vault_settings(*, password: str | None = None, keep_existing: bool = True) -> dict[str, Any]:
    existing = get_vault_settings()
    incoming = (password or "").strip() or None
    stored: str | None = None
    if incoming:
        stored = encrypt_secret(incoming)
    elif keep_existing:
        prev = existing.get("password")
        if isinstance(prev, str) and prev.strip():
            plain = decrypt_secret(prev)
            stored = encrypt_secret(plain) if plain else None

    if not stored and mounted_password_path() is None and not (os.environ.get("LENS_VAULT_PASSWORD") or "").strip():
        raise VaultConfigError("Ansible Vault password is required")

    payload: dict[str, Any] = {"password": stored or existing.get("password")}
    set_integration(VAULT_KEY, payload)
    materialize_vault_password_file()
    return public_vault_status()


def clear_vault_settings() -> dict[str, Any]:
    set_integration(VAULT_KEY, {})
    path = runtime_password_path()
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass
    return public_vault_status()


def materialize_vault_password_file() -> Path | None:
    password = get_vault_password()
    if not password:
        return None
    path = runtime_password_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(password if password.endswith("\n") else password + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


def apply_vault_env(env: dict[str, str]) -> dict[str, str]:
    path = materialize_vault_password_file()
    if path is not None:
        env["ANSIBLE_VAULT_PASSWORD_FILE"] = str(path)
    return env


def view_vault_file(path: Path) -> str | None:
    if not path.is_file() or not vault_has_password():
        return None
    pw_file = materialize_vault_password_file()
    if pw_file is None:
        return None
    try:
        completed = subprocess.run(
            ["ansible-vault", "view", str(path), "--vault-password-file", str(pw_file)],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout


def encrypt_string(plaintext: str, *, name: str | None = None) -> str:
    if not plaintext:
        raise VaultConfigError("plaintext must not be empty")
    if not vault_has_password():
        raise VaultConfigError("Ansible Vault password is not configured")
    pw_file = materialize_vault_password_file()
    if pw_file is None:
        raise VaultConfigError("Ansible Vault password is not configured")

    argv = [
        "ansible-vault",
        "encrypt_string",
        "--vault-password-file",
        str(pw_file),
        "--stdin-name",
        name or "secret",
    ]
    try:
        completed = subprocess.run(
            argv,
            input=plaintext,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise VaultConfigError("ansible-vault is not available") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "encrypt failed").strip()
        raise VaultConfigError(detail)
    return completed.stdout.strip()


def _normalize_vault_body(text: str) -> str:
    """Turn a YAML ``!vault |`` scalar into a body ``ansible-vault`` can read."""
    body = text.strip()
    if body.startswith("!vault"):
        body = body[6:].lstrip()
        if body.startswith("|") or body.startswith(">"):
            body = body[1:].lstrip("\n")
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if not lines or "$ANSIBLE_VAULT" not in lines[0]:
        return ""
    return "\n".join(lines) + "\n"


def decrypt_vault_ciphertext(text: str) -> str | None:
    """Decrypt a whole-file or inline ``$ANSIBLE_VAULT`` payload."""
    if not vault_has_password():
        return None
    body = _normalize_vault_body(text)
    if not body:
        return None
    revealed = _decrypt_with_vaultlib(body)
    if revealed is not None:
        return revealed
    return _decrypt_with_cli(body)


def _decrypt_with_vaultlib(body: str) -> str | None:
    try:
        from ansible.parsing.vault import VaultLib, VaultSecret

        password = get_vault_password() or ""
        vault = VaultLib([(b"default", VaultSecret(password.encode("utf-8")))])
        decrypted = vault.decrypt(body.encode("utf-8"))
        return decrypted.decode("utf-8")
    except Exception:
        return None


def _decrypt_with_cli(body: str) -> str | None:
    pw_file = materialize_vault_password_file()
    if pw_file is None:
        return None
    import tempfile

    handle = tempfile.NamedTemporaryFile("w", suffix=".vault", delete=False, encoding="utf-8")
    try:
        handle.write(body if body.endswith("\n") else body + "\n")
        handle.close()
        completed = subprocess.run(
            ["ansible-vault", "view", handle.name, "--vault-password-file", str(pw_file)],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    finally:
        Path(handle.name).unlink(missing_ok=True)
    if completed.returncode != 0:
        return None
    return completed.stdout


def decrypt_inline_blobs(text: str) -> tuple[str, bool]:
    """Replace inline vault blobs with plaintext. Unchanged when every blob fails."""
    changed = False

    def _replace(match: re.Match[str]) -> str:
        nonlocal changed
        plain = decrypt_vault_ciphertext(match.group(0))
        if plain is None:
            return match.group(0)
        changed = True
        return plain.rstrip("\n")

    return _INLINE_BLOB_RE.sub(_replace, text), changed


def decrypt_inline_vault_blob(value: Any) -> str | None:
    text = _vault_blob_text(value)
    if not text:
        return None
    return decrypt_vault_ciphertext(text)


def reveal_secret_value(
    *,
    variable: str,
    value: Any,
    source_file: str | None,
    repo_root: Path | None,
) -> Any:
    if not vault_has_password():
        return SECRET_PLACEHOLDER

    revealed = decrypt_inline_vault_blob(value)
    if revealed is not None:
        return revealed

    from_vault_file = bool(source_file and "vault" in Path(source_file).name.lower())
    if from_vault_file and not is_vault_value(value):
        return value
    if not is_vault_value(value) and _is_encrypted_file(repo_root, source_file):
        return value

    if repo_root and source_file and is_vault_value(value):
        from_file = _reveal_key_from_file(repo_root / source_file, variable)
        if from_file is not None:
            return from_file

    if repo_root and source_file and from_vault_file:
        path = repo_root / source_file
        content: str | None = None
        if path.is_file():
            try:
                raw = path.read_text(encoding="utf-8")
            except OSError:
                raw = ""
            if raw.lstrip().startswith("$ANSIBLE_VAULT"):
                content = decrypt_vault_ciphertext(raw)
            if content is None:
                content = view_vault_file(path)
        if content:
            try:
                data = yaml.safe_load(content) or {}
            except yaml.YAMLError:
                data = {}
            if isinstance(data, dict) and variable in data:
                return data[variable]
        if not is_vault_value(value):
            return value

    return SECRET_PLACEHOLDER


def _is_encrypted_file(repo_root: Path | None, source_file: str | None) -> bool:
    if not repo_root or not source_file:
        return False
    try:
        with (repo_root / source_file).open(encoding="utf-8") as handle:
            head = handle.read(64)
    except OSError:
        return False
    return head.lstrip().startswith("$ANSIBLE_VAULT")


def _reveal_key_from_file(path: Path, variable: str) -> Any:
    """Decrypt a vaulted key from the file on disk when the indexed blob will not open."""
    if not path.is_file():
        return None
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    content: str | None = None
    if raw.lstrip().startswith("$ANSIBLE_VAULT"):
        content = decrypt_vault_ciphertext(raw) or view_vault_file(path)
    elif "$ANSIBLE_VAULT" in raw or "!vault" in raw:
        replaced, changed = decrypt_inline_blobs(raw)
        if changed:
            content = replaced
    if not content:
        return None
    try:
        data = yaml.safe_load(content) or {}
    except yaml.YAMLError:
        return None
    if isinstance(data, dict) and variable in data and not is_vault_value(data[variable]):
        return data[variable]
    return None


def maybe_decrypt_file_content(path: Path, raw: str) -> tuple[str, bool]:
    """Return (content, was_decrypted)."""
    if not vault_has_password():
        return raw, False
    stripped = raw.lstrip()
    if stripped.startswith("$ANSIBLE_VAULT"):
        decrypted = decrypt_vault_ciphertext(raw) or view_vault_file(path)
        if decrypted is None:
            return raw, False
        return decrypted, True
    if _VAULT_LINE_RE.search(raw) or "!vault" in raw:
        replaced, changed = decrypt_inline_blobs(raw)
        if changed:
            return replaced, True
    if "vault" in path.name.lower():
        decrypted = view_vault_file(path)
        if decrypted:
            return decrypted, True
    return raw, False


def _vault_blob_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text.startswith("!vault"):
        text = text[6:].strip()
    if "$ANSIBLE_VAULT" not in text:
        return None
    return text
