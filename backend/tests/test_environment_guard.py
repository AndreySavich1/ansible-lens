from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.execution.environment_guard import resolve_run_target
from app.indexing.scanner import scan_repository


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture()
def shop_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "infra"
    _write(
        repo / "inventories" / "SHOP" / "hosts.ini",
        "[web_production]\nshop-1\n\n[web_staging]\nshop-2\n\n[tools]\nshop-3\n",
    )
    playbooks = repo / "playbooks" / "SHOP"
    _write(playbooks / "prod.yml", "- hosts: web_production\n  tasks: []\n")
    _write(playbooks / "stage.yml", "- hosts: web_staging\n  tasks: []\n")
    _write(playbooks / "tools.yml", "- hosts: tools\n  tasks: []\n")
    _write(playbooks / "everything.yml", "- hosts: all\n  tasks: []\n")
    _write(playbooks / "dynamic.yml", "- hosts: \"{{ target }}\"\n  tasks: []\n")
    _write(playbooks / "two_plays.yml", "- hosts: tools\n  tasks: []\n- hosts: web_production\n  tasks: []\n")
    _write(repo / "inventories" / "LIVE-PROD" / "hosts.ini", "[app]\nlive-1\n")
    _write(repo / "playbooks" / "LIVE-PROD" / "site.yml", "- hosts: app\n  tasks: []\n")
    return repo


def _target(repo: Path, playbook: str, limit: str | None = None, project: str = "SHOP"):
    index = scan_repository(repo)
    return resolve_run_target(
        index,
        repo,
        project=project,
        playbook=f"playbooks/{project}/{playbook}",
        inventory=f"inventories/{project}",
        limit=limit,
    )


def test_target_follows_play_hosts_and_limit(shop_repo: Path) -> None:
    assert _target(shop_repo, "prod.yml").protected_hosts == ["shop-1"]
    assert _target(shop_repo, "stage.yml").staging_hosts == ["shop-2"]
    assert _target(shop_repo, "tools.yml").protected_hosts == []
    assert _target(shop_repo, "everything.yml", limit="shop-3").protected_hosts == []
    assert _target(shop_repo, "everything.yml", limit="web_*").protected_hosts == ["shop-1"]


def test_unclear_targets_are_treated_as_every_host(shop_repo: Path) -> None:
    assert _target(shop_repo, "dynamic.yml").protected_hosts == ["shop-1"]
    assert _target(shop_repo, "two_plays.yml").protected_hosts == ["shop-1"]
    assert _target(shop_repo, "everything.yml", limit="!shop-1").protected_hosts == ["shop-1"]


def test_environment_in_project_name_protects_all_hosts(shop_repo: Path) -> None:
    assert _target(shop_repo, "site.yml", project="LIVE-PROD").protected_hosts == ["live-1"]


@pytest.fixture()
def shop_client(shop_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from app.config import Settings, get_settings
    from app.indexing.store import store
    from app.main import create_app
    from app.persistence.db import reset_db_connection
    from app.security.rbac import create_user

    db_file = tmp_path / "guard.db"
    monkeypatch.setenv("ANSIBLE_INFRA_PATH", str(shop_repo))
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    monkeypatch.setattr("app.api.routes.launch_playbook", lambda *args, **kwargs: None)
    get_settings.cache_clear()
    reset_db_connection()
    store.initialize(Settings(ansible_infra_path=shop_repo, database_path=db_file, auth_required=False))
    with TestClient(create_app()) as client:
        create_user(username="op", display_name="Op", global_role="operator", must_change_password=False)
        yield client
    reset_db_connection()
    get_settings.cache_clear()


def _preview(client: TestClient, playbook: str, *, user: str, check: bool = True, limit: str | None = None):
    body = {"project": "SHOP", "playbook": f"playbooks/SHOP/{playbook}", "check": check, "diff": check}
    if limit:
        body["limit"] = limit
    return client.post(
        "/api/runs/preview",
        json=body,
        headers={"X-User-Id": user, "X-Environment": "development"},
    )


def _finish(run_id: str, status: str) -> None:
    from app.execution.store import run_store

    run = run_store.get(run_id)
    assert run is not None
    run.status = status


def _apply(client: TestClient, run_id: str):
    return client.post(f"/api/runs/{run_id}/apply", headers={"X-User-Id": "admin"})


def test_apply_needs_one_successful_check_preview(shop_client: TestClient) -> None:
    running = _preview(shop_client, "tools.yml", user="admin").json()["id"]
    assert _apply(shop_client, running).status_code == 400

    failed = _preview(shop_client, "tools.yml", user="admin").json()["id"]
    _finish(failed, "failed")
    assert _apply(shop_client, failed).status_code == 400

    real = _preview(shop_client, "tools.yml", user="admin", check=False).json()["id"]
    _finish(real, "completed")
    assert _apply(shop_client, real).status_code == 400

    good = _preview(shop_client, "tools.yml", user="admin").json()["id"]
    _finish(good, "completed")
    assert _apply(shop_client, good).status_code == 200
    assert _apply(shop_client, good).status_code == 409


def test_operator_cannot_apply_to_production_hosts(shop_client: TestClient) -> None:
    preview = _preview(shop_client, "prod.yml", user="op")
    assert preview.status_code == 200
    run_id = preview.json()["id"]
    denied = shop_client.post(
        f"/api/runs/{run_id}/apply",
        headers={"X-User-Id": "op", "X-Environment": "development"},
    )
    assert denied.status_code == 403
    assert "shop-1" in denied.json()["detail"]

    staging = _preview(shop_client, "stage.yml", user="op").json()["id"]
    _finish(staging, "completed")
    allowed = shop_client.post(
        f"/api/runs/{staging}/apply",
        headers={"X-User-Id": "op", "X-Environment": "development"},
    )
    assert allowed.status_code == 200


def test_preview_without_check_is_guarded_like_apply(shop_client: TestClient) -> None:
    assert _preview(shop_client, "prod.yml", user="op", check=False).status_code == 403
    assert _preview(shop_client, "everything.yml", user="op", check=False, limit="shop-3").status_code == 200
    assert _preview(shop_client, "prod.yml", user="admin", check=False).status_code == 200
