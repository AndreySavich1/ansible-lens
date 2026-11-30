from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.indexing.store import store
from app.main import create_app
from app.persistence.db import reset_db_connection

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "ansible-infra"
_PASSWORD = "lens-e2e-vault"


def _encrypt(plaintext: str) -> str:
    vault = pytest.importorskip("ansible.parsing.vault")
    lib = vault.VaultLib([(b"default", vault.VaultSecret(_PASSWORD.encode()))])
    blob = lib.encrypt(plaintext.encode())
    return blob.decode() if isinstance(blob, bytes) else str(blob)


def _indent(blob: str, spaces: int) -> str:
    pad = " " * spaces
    return "\n".join(pad + line for line in blob.strip().splitlines())


@pytest.fixture()
def vault_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("ansible.parsing.vault")
    repo = tmp_path / "ansible-infra"
    shutil.copytree(FIXTURE_ROOT, repo)
    group_vars = repo / "inventories" / "BIZDEV" / "group_vars" / "all"
    group_vars.mkdir(parents=True, exist_ok=True)
    (group_vars / "main.yml").write_text(
        "---\ndb_password: !vault |\n" + _indent(_encrypt("inline-s3cret"), 10) + "\n",
        encoding="utf-8",
    )
    (group_vars / "vault.yml").write_text(_encrypt("vault_api_token: file-s3cret\n"), encoding="utf-8")
    (group_vars / "secrets.yml").write_text(_encrypt("smtp_password: named-s3cret\n"), encoding="utf-8")

    db_file = tmp_path / "vault.db"
    monkeypatch.setenv("ANSIBLE_INFRA_PATH", str(repo))
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    monkeypatch.setenv("REPO_TOKEN_KEY", "test-key-for-unit")
    monkeypatch.setenv("LENS_VAULT_RUNTIME_PASSWORD_FILE", str(tmp_path / "vault_pass"))
    for name in ("LENS_VAULT_PASSWORD_FILE", "ANSIBLE_VAULT_PASSWORD_FILE", "LENS_VAULT_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    reset_db_connection()
    store.initialize(Settings(ansible_infra_path=repo, database_path=db_file, auth_required=False))
    with TestClient(create_app()) as client:
        yield client
    reset_db_connection()
    get_settings.cache_clear()


def _host_value(client: TestClient, name: str, user: str = "admin") -> object:
    rows = client.get("/api/projects/BIZDEV/variables", headers={"X-User-Id": user}).json()
    item = next(row for row in rows if row["name"] == name)
    return item["hosts"][0]["effectiveValue"]


def test_vault_values_appear_after_password_is_saved(vault_client: TestClient) -> None:
    assert _host_value(vault_client, "db_password") == "[ SECRET ]"

    saved = vault_client.put("/api/vault", json={"password": _PASSWORD})
    assert saved.status_code == 200

    assert _host_value(vault_client, "db_password") == "inline-s3cret"
    assert _host_value(vault_client, "vault_api_token") == "file-s3cret"
    assert _host_value(vault_client, "smtp_password") == "named-s3cret"

    cleared = vault_client.delete("/api/vault")
    assert cleared.status_code == 200
    assert _host_value(vault_client, "db_password") == "[ SECRET ]"
    rows = vault_client.get("/api/projects/BIZDEV/variables").json()
    assert "vault_api_token" not in {row["name"] for row in rows}

    vault_client.put("/api/vault", json={"password": _PASSWORD})


def test_viewer_does_not_see_decrypted_vault(vault_client: TestClient) -> None:
    from app.security.rbac import create_user, get_user

    if get_user("viewer") is None:
        create_user(username="viewer", display_name="Viewer", global_role="viewer", must_change_password=False)
    if get_user("operator") is None:
        create_user(username="operator", display_name="Operator", global_role="operator", must_change_password=False)
    assert vault_client.put("/api/vault", json={"password": _PASSWORD}).status_code == 200

    assert _host_value(vault_client, "db_password", "viewer") == "[ SECRET ]"
    assert _host_value(vault_client, "smtp_password", "viewer") == "[ SECRET ]"
    assert _host_value(vault_client, "db_password", "operator") == "inline-s3cret"

    trace = vault_client.get(
        "/api/projects/BIZDEV/hosts/biz-ci-cd-demo/variables/db_password/trace",
        headers={"X-User-Id": "viewer"},
    ).json()
    assert trace["effectiveValue"] == "[ SECRET ]"
    assert all(layer["value"] == "[ SECRET ]" for layer in trace["chain"] if layer["is_secret"])

    path = "inventories/BIZDEV/group_vars/all/main.yml"
    as_viewer = vault_client.get("/api/repository/fs", params={"path": path}, headers={"X-User-Id": "viewer"}).json()
    as_admin = vault_client.get("/api/repository/fs", params={"path": path}, headers={"X-User-Id": "admin"}).json()
    assert "inline-s3cret" not in (as_viewer["content"] or "")
    assert not as_viewer.get("vault_decrypted")
    assert "inline-s3cret" in (as_admin["content"] or "")

    trace = vault_client.get(
        "/api/projects/BIZDEV/hosts/biz-ci-cd-demo/variables/db_password/trace"
    ).json()
    assert trace["effectiveValue"] == "inline-s3cret"
