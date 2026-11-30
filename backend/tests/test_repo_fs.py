from pathlib import Path

from app.security.paths import PathTraversalError
from app.services.repo_files import inspect_path
from app.services.repo_health import assess_repository_health


def test_setup_health_on_fixture(client) -> None:
    response = client.get("/api/repository/setup")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ok", "warn"}
    ids = {c["id"]: c["status"] for c in body["checks"]}
    assert ids["layout"] == "ok"
    assert ids["repo"] in {"ok", "warn"}
    layout = next(c for c in body["checks"] if c["id"] == "layout")
    assert "BIZDEV" in layout["detail"]
    assert "OPS" in layout["detail"]


def test_repository_fs_lists_root(client) -> None:
    response = client.get("/api/repository/fs", params={"path": ""})
    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "dir"
    names = {e["name"] for e in body["entries"]}
    assert "inventories" in names
    assert "playbooks" in names


def test_repository_fs_reads_inventory(client) -> None:
    response = client.get(
        "/api/repository/fs",
        params={"path": "inventories/BIZDEV/hosts.ini"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "file"
    assert "biz-ci-cd-demo" in (body["content"] or "")


def test_repository_fs_redacts_vault(client) -> None:
    response = client.get(
        "/api/repository/fs",
        params={"path": "inventories/BIZDEV/group_vars/biz_grafana/vault.yml"},
    )
    assert response.status_code == 200
    body = response.json()
    content = body["content"] or ""
    assert "$ANSIBLE_VAULT" not in content
    assert "[ SECRET ]" in content
    assert body["redacted"] is True


def test_repository_fs_rejects_traversal(client) -> None:
    response = client.get("/api/repository/fs", params={"path": "../etc/passwd"})
    assert response.status_code == 400


def test_inspect_path_unit(fixture_repo: Path) -> None:
    listing = inspect_path(fixture_repo, "inventories")
    assert listing["kind"] == "dir"
    ids = {e["name"] for e in listing["entries"]}
    assert "BIZDEV" in ids
    try:
        inspect_path(fixture_repo, "../../etc/passwd")
        raised = False
    except PathTraversalError:
        raised = True
    assert raised


def test_health_unit_has_layout(fixture_repo: Path) -> None:
    from app.indexing.store import store
    from app.config import Settings, get_settings
    from app.persistence.db import reset_db_connection

    get_settings.cache_clear()
    reset_db_connection()
    store.initialize(Settings(ansible_infra_path=fixture_repo))
    result = assess_repository_health()
    assert result["status"] in {"ok", "warn"}
    layout = next(c for c in result["checks"] if c["id"] == "layout")
    assert layout["status"] == "ok"


def test_health_dirty_does_not_mark_setup_incomplete(fixture_repo: Path, monkeypatch) -> None:
    from app.config import Settings, get_settings
    from app.indexing.store import store
    from app.persistence.db import reset_db_connection

    get_settings.cache_clear()
    reset_db_connection()
    store.initialize(Settings(ansible_infra_path=fixture_repo))

    class FakeGit:
        dirty = True

    class FakeIndex:
        git = FakeGit()

    monkeypatch.setattr(store, "get", lambda: FakeIndex())
    result = assess_repository_health()
    dirty = next(c for c in result["checks"] if c["id"] == "dirty")
    assert dirty["status"] == "warn"
    non_dirty = {c["status"] for c in result["checks"] if c["id"] != "dirty"}
    if "fail" not in non_dirty and "warn" not in non_dirty:
        assert result["status"] == "ok"
