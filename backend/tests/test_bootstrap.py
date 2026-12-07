from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.indexing.store import store
from app.main import create_app
from app.persistence.db import reset_db_connection


@pytest.fixture()
def client_unconfigured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "test.db"
    monkeypatch.delenv("ANSIBLE_INFRA_PATH", raising=False)
    monkeypatch.delenv("LENS_REPO_URL", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    get_settings.cache_clear()
    reset_db_connection()
    store.set_unconfigured()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    reset_db_connection()
    get_settings.cache_clear()


def test_pending_edit_survives_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.persistence.db import init_db
    from app.services.pending_edits import enable_persistence, get_edit, remember_edits

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("REPO_TOKEN_KEY", "test-key")
    get_settings.cache_clear()
    reset_db_connection()
    init_db()
    token = remember_edits([("inventories/ERIP/hosts.yml", "old\n")])
    from app.services import pending_edits

    with pending_edits._LOCK:
        pending_edits._ITEMS.clear()
    assert get_edit(token) is None
    enable_persistence()
    restored = get_edit(token)
    assert restored is not None
    assert restored.previous_text == "old\n"
    reset_db_connection()
    get_settings.cache_clear()


def test_connection_follows_new_database_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.persistence.db import get_conn
    from app.security.rbac import get_user

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "a.db"))
    monkeypatch.setenv("REPO_TOKEN_KEY", "test-key")
    get_settings.cache_clear()
    reset_db_connection()
    first = get_conn()
    assert get_user("admin") is not None

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "b.db"))
    get_settings.cache_clear()
    second = get_conn()
    assert second is not first
    assert get_user("admin") is not None
    opened = second.execute("PRAGMA database_list").fetchone()["file"]
    assert Path(opened).resolve() == (tmp_path / "b.db").resolve()
    reset_db_connection()
    get_settings.cache_clear()


def test_restart_fails_orphaned_playbook(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.persistence.db import get_conn, init_db
    from app.persistence.runs import fail_orphaned_runs

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("REPO_TOKEN_KEY", "test-key")
    get_settings.cache_clear()
    reset_db_connection()
    init_db()
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO runs (
          id, mode, status, project, inventory, playbook, check_mode, diff,
          tags_json, argv_json, started_at, stdout, stderr, summary_json,
          hosts_json, tasks_json, diffs_json, snapshot_json
        ) VALUES ('run-1', 'preview', 'running', 'ERIP', 'inv', 'site.yml', 1, 1,
                  '[]', '[]', '2026-01-01T00:00:00+00:00', '', '', '{}', '[]', '[]', '[]', '{}')
        """
    )
    conn.commit()
    assert fail_orphaned_runs() == 1
    status = conn.execute("SELECT status, error FROM runs WHERE id = 'run-1'").fetchone()
    assert status["status"] == "failed"
    assert "restarted" in status["error"]
    reset_db_connection()
    get_settings.cache_clear()


def test_unconfigured_starts_empty(client_unconfigured: TestClient) -> None:
    connection = client_unconfigured.get("/api/repository/connection")
    assert connection.status_code == 200
    assert connection.json()["configured"] is False

    repo = client_unconfigured.get("/api/repository")
    assert repo.status_code == 200
    body = repo.json()
    assert body["configured"] is False
    assert body["data_source"] == "unconfigured"
    assert body["project_count"] == 0

    projects = client_unconfigured.get("/api/projects")
    assert projects.status_code == 200
    assert projects.json() == []


def test_unconfigured_writes_return_400(client_unconfigured: TestClient) -> None:
    headers = {"X-User-Id": "admin"}
    role = client_unconfigured.post(
        "/api/roles",
        headers=headers,
        json={"name": "grafana", "src": "git+https://example.com/grafana.git"},
    )
    assert role.status_code == 400
    assert "not configured" in role.json()["detail"]

    sync = client_unconfigured.post("/api/roles/sync", headers=headers)
    assert sync.status_code == 400

    preview = client_unconfigured.post(
        "/api/runs/preview",
        headers=headers,
        json={"project": "x", "inventory": "x", "playbook": "site.yml"},
    )
    assert preview.status_code == 400


def test_bootstrap_skips_without_env(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.bootstrap import bootstrap_repository_from_env

    monkeypatch.delenv("LENS_REPO_URL", raising=False)
    get_settings.cache_clear()
    assert bootstrap_repository_from_env() is False
