from __future__ import annotations

from pathlib import Path

import pytest

from app.persistence.db import init_db, reset_db_connection
from app.services.vault_config import (
    VaultConfigError,
    apply_vault_env,
    clear_vault_settings,
    get_vault_password,
    materialize_vault_password_file,
    public_vault_status,
    save_vault_settings,
    vault_has_password,
)

_SAMPLE_VAULT = "test-vault-password-42"


def _init_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("REPO_TOKEN_KEY", "test-key-for-unit")
    monkeypatch.setenv("LENS_VAULT_RUNTIME_PASSWORD_FILE", str(tmp_path / "runtime_vault_pass"))
    monkeypatch.delenv("LENS_VAULT_PASSWORD_FILE", raising=False)
    monkeypatch.delenv("ANSIBLE_VAULT_PASSWORD_FILE", raising=False)
    monkeypatch.delenv("LENS_VAULT_PASSWORD", raising=False)
    from app.config import get_settings

    get_settings.cache_clear()
    reset_db_connection()
    init_db()


def test_vault_ciphertext_roundtrip(tmp_path, monkeypatch) -> None:
    vault_mod = pytest.importorskip("ansible.parsing.vault")
    _init_db(tmp_path, monkeypatch)
    from app.indexing.variables import load_vars_file
    from app.services.vault_config import decrypt_vault_ciphertext

    secret = vault_mod.VaultSecret(_SAMPLE_VAULT.encode("utf-8"))
    lib = vault_mod.VaultLib([(b"default", secret)])
    blob = lib.encrypt(b"db_password: hunter2\n")
    text = blob.decode("utf-8") if isinstance(blob, bytes) else str(blob)
    save_vault_settings(password=_SAMPLE_VAULT)
    plain = decrypt_vault_ciphertext(text)
    assert plain is not None
    assert "hunter2" in plain

    vault_file = tmp_path / "vault.yml"
    vault_file.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    values, _lines = load_vars_file(vault_file)
    assert values.get("db_password") == "hunter2"


def test_load_vars_file_uses_decrypted_vault(tmp_path, monkeypatch) -> None:
    from app.indexing.variables import load_vars_file

    monkeypatch.setattr(
        "app.services.vault_config.decrypt_vault_ciphertext",
        lambda text: "db_password: hunter2\n" if "$ANSIBLE_VAULT" in text else None,
    )
    vault_file = tmp_path / "group_vault.yml"
    vault_file.write_text("$ANSIBLE_VAULT;1.1;AES256\n64617461\n", encoding="utf-8")
    values, _lines = load_vars_file(vault_file)
    assert values["db_password"] == "hunter2"


def test_inline_vault_body_is_dedented(monkeypatch) -> None:
    seen: dict[str, str] = {}

    def fake(body: str) -> str:
        seen["body"] = body
        return "hunter2"

    monkeypatch.setattr("app.services.vault_config.vault_has_password", lambda: True)
    monkeypatch.setattr("app.services.vault_config._decrypt_with_vaultlib", fake)
    from app.services.vault_config import decrypt_vault_ciphertext

    text = "!vault |\n          $ANSIBLE_VAULT;1.1;AES256\n          6162636465666768\n"
    assert decrypt_vault_ciphertext(text) == "hunter2"
    assert seen["body"].startswith("$ANSIBLE_VAULT;")
    assert "\n " not in seen["body"]


def test_reveal_returns_plaintext_from_vault_file(monkeypatch) -> None:
    from app.security.redaction import SECRET_PLACEHOLDER
    from app.services.vault_config import reveal_secret_value

    monkeypatch.setattr("app.services.vault_config.vault_has_password", lambda: True)
    assert (
        reveal_secret_value(
            variable="db_password",
            value="hunter2",
            source_file="inventories/ERIP/group_vars/all/vault.yml",
            repo_root=None,
        )
        == "hunter2"
    )
    assert (
        reveal_secret_value(
            variable="db_password",
            value="hunter2",
            source_file="inventories/ERIP/group_vars/all.yml",
            repo_root=None,
        )
        == SECRET_PLACEHOLDER
    )


def test_vault_password_persist_and_env(tmp_path, monkeypatch) -> None:
    _init_db(tmp_path, monkeypatch)

    save_vault_settings(password=_SAMPLE_VAULT)
    assert vault_has_password()
    assert get_vault_password() == _SAMPLE_VAULT

    path = materialize_vault_password_file()
    assert path is not None
    assert path.is_file()
    assert oct(path.stat().st_mode)[-3:] == "600"
    assert path.read_text(encoding="utf-8").strip() == _SAMPLE_VAULT

    env = apply_vault_env({})
    assert env["ANSIBLE_VAULT_PASSWORD_FILE"] == str(path)

    clear_vault_settings()
    assert not vault_has_password()
    assert not path.exists()


def test_vault_uses_mounted_password_file(tmp_path, monkeypatch) -> None:
    _init_db(tmp_path, monkeypatch)
    host_pass = tmp_path / "vault_pass"
    host_pass.write_text(_SAMPLE_VAULT + "\n", encoding="utf-8")
    monkeypatch.setenv("LENS_VAULT_PASSWORD_FILE", str(host_pass))

    assert vault_has_password()
    status = public_vault_status()
    assert status["configured"] is True
    assert status["source"] == "mounted"


def test_vault_save_requires_password_when_empty(tmp_path, monkeypatch) -> None:
    _init_db(tmp_path, monkeypatch)
    with pytest.raises(VaultConfigError, match="required"):
        save_vault_settings(password="")


def test_vault_api_roundtrip(client) -> None:
    empty = client.get("/api/vault")
    assert empty.status_code == 200
    assert empty.json()["configured"] is False

    denied = client.put(
        "/api/vault",
        json={"password": _SAMPLE_VAULT},
        headers={"X-User-Id": "viewer"},
    )
    assert denied.status_code == 403

    saved = client.put("/api/vault", json={"password": _SAMPLE_VAULT})
    assert saved.status_code == 200
    body = saved.json()
    assert body["configured"] is True
    assert body["can_decrypt"] is True
    assert "test-vault" not in str(body)

    setup = client.get("/api/repository/setup")
    ids = {c["id"]: c for c in setup.json()["checks"]}
    assert ids["vault"]["status"] == "ok"

    cleared = client.delete("/api/vault")
    assert cleared.status_code == 200
    assert cleared.json()["configured"] is False


def test_vault_encrypt_string_api(client) -> None:
    saved = client.put("/api/vault", json={"password": _SAMPLE_VAULT})
    assert saved.status_code == 200

    encrypted = client.post(
        "/api/vault/encrypt-string",
        json={"plaintext": "hunter2", "name": "vault_demo"},
    )
    assert encrypted.status_code == 200
    text = encrypted.json()["ciphertext"]
    assert "$ANSIBLE_VAULT" in text or "vault_demo" in text


def test_inline_blob_keeps_short_last_line(monkeypatch) -> None:
    seen: list[str] = []

    def fake(text: str) -> str:
        seen.append(text)
        return "hunter2\n"

    monkeypatch.setattr("app.services.vault_config.vault_has_password", lambda: True)
    monkeypatch.setattr("app.services.vault_config.decrypt_vault_ciphertext", fake)
    from app.services.vault_config import decrypt_inline_blobs

    raw = "pw: !vault |\n  $ANSIBLE_VAULT;1.1;AES256\n  6162636465666768\n  ab\n"
    out, changed = decrypt_inline_blobs(raw)
    assert changed
    assert seen and "ab" in seen[0]
    assert "hunter2" in out


