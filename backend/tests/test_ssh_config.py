from __future__ import annotations

from pathlib import Path

import pytest

from app.persistence.db import init_db, reset_db_connection
from app.services.ssh_config import (
    SshConfigError,
    apply_ssh_env,
    clear_ssh_settings,
    get_ssh_private_key,
    get_ssh_remote_user,
    private_key_path,
    save_ssh_settings,
    ssh_has_key,
)

_SAMPLE_KEY = """-----BEGIN OPENSSH PRIVATE KEY-----
b3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAABAAAAMwAAAAtzc2gtZW
-----END OPENSSH PRIVATE KEY-----
"""


def _init_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("REPO_TOKEN_KEY", "test-key-for-unit")
    monkeypatch.setenv("LENS_SSH_RUNTIME_KEY", str(tmp_path / "runtime_key"))
    monkeypatch.delenv("LENS_SSH_KEY_FILE", raising=False)
    monkeypatch.delenv("ANSIBLE_REMOTE_USER", raising=False)
    from app.config import get_settings

    get_settings.cache_clear()
    reset_db_connection()
    init_db()


def test_ssh_key_persist_materialize_and_env(tmp_path, monkeypatch) -> None:
    _init_db(tmp_path, monkeypatch)

    save_ssh_settings(private_key=_SAMPLE_KEY, remote_user="ubuntu")
    assert ssh_has_key()
    assert get_ssh_remote_user() == "ubuntu"
    assert get_ssh_private_key() == _SAMPLE_KEY.strip()

    path = private_key_path()
    assert path.is_file()
    assert oct(path.stat().st_mode)[-3:] == "600"
    assert "BEGIN OPENSSH PRIVATE KEY" in path.read_text(encoding="utf-8")

    env = apply_ssh_env({})
    assert env["ANSIBLE_PRIVATE_KEY_FILE"] == str(path)
    assert env["ANSIBLE_REMOTE_USER"] == "ubuntu"
    assert "IdentitiesOnly=yes" in env["ANSIBLE_SSH_ARGS"]

    save_ssh_settings(private_key=None, remote_user="yc-user", keep_existing_key=True)
    assert get_ssh_remote_user() == "yc-user"
    assert get_ssh_private_key() == _SAMPLE_KEY.strip()

    clear_ssh_settings()
    assert not ssh_has_key()
    assert not path.exists()


def test_ssh_extra_argv_overrides_inventory_path(tmp_path, monkeypatch) -> None:
    _init_db(tmp_path, monkeypatch)
    from app.services.ssh_config import ssh_extra_argv

    save_ssh_settings(private_key=_SAMPLE_KEY, remote_user="ubuntu")
    extra = ssh_extra_argv()
    assert extra[0] == "-e"
    assert extra[1] == f"ansible_ssh_private_key_file={private_key_path()}"


def test_ssh_rejects_public_key(tmp_path, monkeypatch) -> None:
    _init_db(tmp_path, monkeypatch)
    with pytest.raises(SshConfigError, match="private key"):
        save_ssh_settings(private_key="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI user@host")


def test_ssh_uses_mounted_key_file(tmp_path, monkeypatch) -> None:
    _init_db(tmp_path, monkeypatch)
    host_key = tmp_path / "host_key"
    host_key.write_text(_SAMPLE_KEY, encoding="utf-8")
    monkeypatch.setenv("LENS_SSH_KEY_FILE", str(host_key))
    monkeypatch.setenv("ANSIBLE_REMOTE_USER", "ubuntu")

    from app.services.ssh_config import public_ssh_status

    assert ssh_has_key()
    env = apply_ssh_env({})
    assert Path(env["ANSIBLE_PRIVATE_KEY_FILE"]).is_file()
    assert env["ANSIBLE_REMOTE_USER"] == "ubuntu"
    status = public_ssh_status()
    assert status["configured"] is True
    assert status["source"] == "mounted"


def test_ssh_api_roundtrip(client) -> None:
    empty = client.get("/api/ssh")
    assert empty.status_code == 200
    assert empty.json()["configured"] is False

    denied = client.put(
        "/api/ssh",
        json={"private_key": _SAMPLE_KEY, "remote_user": "ubuntu"},
        headers={"X-User-Id": "viewer"},
    )
    assert denied.status_code == 403

    saved = client.put("/api/ssh", json={"private_key": _SAMPLE_KEY, "remote_user": "ubuntu"})
    assert saved.status_code == 200
    body = saved.json()
    assert body["configured"] is True
    assert body["remote_user"] == "ubuntu"
    assert "BEGIN" not in str(body)

    setup = client.get("/api/repository/setup")
    ids = {c["id"]: c for c in setup.json()["checks"]}
    assert ids["ssh"]["status"] in {"ok", "warn", "fail"}
    if ids["ssh"]["status"] != "fail":
        assert ids["ssh"]["status"] == "ok"

    cleared = client.delete("/api/ssh")
    assert cleared.status_code == 200
    assert cleared.json()["configured"] is False
