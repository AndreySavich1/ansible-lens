from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.indexing.store import store
from app.main import create_app
from app.persistence.db import reset_db_connection
from app.services.writers import add_group, add_host, add_requirement_role, remove_host, set_variable

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "ansible-infra"


@pytest.fixture()
def writable_repo(tmp_path: Path) -> Path:
    dest = tmp_path / "ansible-infra"
    shutil.copytree(FIXTURE_ROOT, dest)
    return dest


@pytest.fixture()
def write_client(writable_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "write.db"
    monkeypatch.setenv("ANSIBLE_INFRA_PATH", str(writable_repo))
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    get_settings.cache_clear()
    reset_db_connection()
    settings = Settings(ansible_infra_path=writable_repo, database_path=db_file, auth_required=False)
    store.initialize(settings)
    from app.services.pending_edits import clear_edits

    clear_edits()
    app = create_app()
    from app.security.rbac import create_user, get_user

    if get_user("viewer") is None:
        create_user(
            username="viewer",
            display_name="Viewer",
            global_role="viewer",
            must_change_password=False,
        )
    with TestClient(app) as test_client:
        yield test_client
    reset_db_connection()
    get_settings.cache_clear()


def test_add_and_remove_host(writable_repo: Path) -> None:
    result = add_host(
        writable_repo,
        "BIZDEV",
        name="biz-new-demo",
        ansible_host="10.54.14.240",
        groups=["biz_nodes", "biz_grafana"],
    )
    assert result["host"] == "biz-new-demo"
    text = (writable_repo / "inventories/BIZDEV/hosts.ini").read_text(encoding="utf-8")
    assert "biz-new-demo ansible_host=10.54.14.240" in text
    assert "biz-new-demo" in text

    removed = remove_host(writable_repo, "BIZDEV", "biz-new-demo")
    assert removed["removed"] is True
    text2 = (writable_repo / "inventories/BIZDEV/hosts.ini").read_text(encoding="utf-8")
    assert "biz-new-demo" not in text2
    host_vars = writable_repo / "inventories/BIZDEV/host_vars/biz-new-demo.yml"
    host_vars.parent.mkdir(parents=True, exist_ok=True)
    host_vars.write_text("foo: 1\n", encoding="utf-8")
    add_host(
        writable_repo,
        "BIZDEV",
        name="biz-new-demo",
        groups=["biz_nodes"],
    )
    remove_host(writable_repo, "BIZDEV", "biz-new-demo")
    assert not host_vars.exists()


def test_set_variable_keeps_neighboring_keys(writable_repo: Path) -> None:
    path = writable_repo / "inventories/BIZDEV/group_vars/biz_grafana/vars.yml"
    original = path.read_text(encoding="utf-8")
    assert "grafana_datasources:" in original
    var = set_variable(
        writable_repo,
        "BIZDEV",
        name="grafana_port",
        value=3100,
        scope="group",
        scope_ref="biz_grafana",
    )
    updated = path.read_text(encoding="utf-8")
    assert "grafana_port: 3100" in updated
    assert "grafana_datasources:" in updated
    assert "Prometheus" in updated
    assert var["change_token"]

    from app.services.change_request import restore_edit

    restore_edit(writable_repo, var["change_token"])
    assert path.read_text(encoding="utf-8") == original


def test_set_variable_rejects_role_scope(writable_repo: Path) -> None:
    from app.services.writers import WriteError

    with pytest.raises(WriteError, match="read-only"):
        set_variable(
            writable_repo,
            "BIZDEV",
            name="grafana_port",
            value=1,
            scope="role-default",
            scope_ref="grafana",
        )


def test_add_group_and_variable(writable_repo: Path) -> None:
    group = add_group(writable_repo, "BIZDEV", name="biz_newsvc", children=[])
    assert group["group"] == "biz_newsvc"
    var = set_variable(
        writable_repo,
        "BIZDEV",
        name="grafana_port",
        value=3100,
        scope="group",
        scope_ref="biz_grafana",
    )
    assert var["name"] == "grafana_port"
    data = yaml.safe_load((writable_repo / "inventories/BIZDEV/group_vars/biz_grafana/vars.yml").read_text())
    assert data["grafana_port"] == 3100


def test_yaml_inventory_host_and_group(tmp_path: Path) -> None:
    inv = tmp_path / "inventory"
    inv.mkdir()
    (inv / "inventory.yml").write_text(
        "---\nall:\n  children:\n    web:\n      hosts:\n        web1: {ansible_host: 10.0.0.1}\n",
        encoding="utf-8",
    )
    (tmp_path / "playbooks").mkdir()
    (tmp_path / "playbooks" / "site.yml").write_text("- hosts: web\n  tasks: []\n", encoding="utf-8")

    added = add_host(
        tmp_path,
        "default",
        name="lens-test-host",
        ansible_host="10.9.9.9",
        groups=["web"],
    )
    assert added["file"] == "inventory/inventory.yml"
    data = yaml.safe_load((inv / "inventory.yml").read_text())
    assert "lens-test-host" in data["all"]["children"]["web"]["hosts"]
    assert data["all"]["children"]["web"]["hosts"]["lens-test-host"]["ansible_host"] == "10.9.9.9"

    group = add_group(tmp_path, "default", name="lens_test_group", children=["web"])
    assert group["group"] == "lens_test_group"
    data = yaml.safe_load((inv / "inventory.yml").read_text())
    assert "lens_test_group" in data["all"]["children"]

    removed = remove_host(tmp_path, "default", "lens-test-host")
    assert removed["removed"] is True
    data = yaml.safe_load((inv / "inventory.yml").read_text())
    assert "lens-test-host" not in data["all"]["children"]["web"]["hosts"]


def test_add_requirement_role(writable_repo: Path) -> None:
    result = add_requirement_role(
        writable_repo,
        name="telegraf",
        src="git+https://example.com/roles/ansible-role-telegraf.git",
        version="v1.0.0",
    )
    assert result["name"] == "telegraf"
    data = yaml.safe_load((writable_repo / "requirements.yml").read_text())
    names = [r.get("name") for r in data["roles"]]
    assert "telegraf" in names
    assert "ansible-role-telegraf" not in names


def test_api_host_crud(write_client: TestClient) -> None:
    headers = {"X-User-Id": "admin"}
    created = write_client.post(
        "/api/projects/BIZDEV/hosts",
        headers=headers,
        json={"name": "biz-api-host", "ansible_host": "10.1.2.3", "groups": ["biz_nodes"]},
    )
    assert created.status_code == 200, created.text
    hosts = write_client.get("/api/projects/BIZDEV/hosts", headers=headers)
    assert any(h["name"] == "biz-api-host" for h in hosts.json())

    deleted = write_client.delete("/api/projects/BIZDEV/hosts/biz-api-host", headers=headers)
    assert deleted.status_code == 200


def test_api_group_crud(write_client: TestClient) -> None:
    headers = {"X-User-Id": "admin"}
    created = write_client.post(
        "/api/projects/BIZDEV/groups",
        headers=headers,
        json={"name": "biz_newgroup", "children": []},
    )
    assert created.status_code == 200, created.text
    groups = write_client.get("/api/projects/BIZDEV/groups", headers=headers)
    assert groups.status_code == 200
    assert any(g["name"] == "biz_newgroup" for g in groups.json())


def test_api_variable_and_role(write_client: TestClient) -> None:
    headers = {"X-User-Id": "admin"}
    var = write_client.post(
        "/api/projects/BIZDEV/variables",
        headers=headers,
        json={"name": "app_env", "value": "demo", "scope": "host", "scope_ref": "biz-ci-cd-demo"},
    )
    assert var.status_code == 200, var.text

    role = write_client.post(
        "/api/roles",
        headers=headers,
        json={
            "name": "vector",
            "src": "git+https://example.com/roles/ansible-role-vector.git",
            "version": "v0.1.0",
        },
    )
    assert role.status_code == 200, role.text


def test_viewer_cannot_write(write_client: TestClient) -> None:
    headers = {"X-User-Id": "viewer"}
    resp = write_client.post(
        "/api/projects/BIZDEV/hosts",
        headers=headers,
        json={"name": "blocked-host", "groups": ["biz_nodes"]},
    )
    assert resp.status_code == 403


def test_add_host_uses_existing_hosts_yml_not_hosts_ini(tmp_path: Path) -> None:
    inv = tmp_path / "inventories" / "BIZDEV"
    inv.mkdir(parents=True)
    (inv / "hosts.yml").write_text(
        "---\nall:\n  children:\n    web:\n      hosts:\n        keep-me: {ansible_host: 10.0.0.1}\n",
        encoding="utf-8",
    )
    (tmp_path / "playbooks" / "BIZDEV").mkdir(parents=True)
    (tmp_path / "playbooks" / "BIZDEV" / "site.yml").write_text(
        "---\n- hosts: web\n  tasks: []\n",
        encoding="utf-8",
    )

    added = add_host(
        tmp_path,
        "BIZDEV",
        name="new-host",
        ansible_host="10.0.0.2",
        groups=["web"],
    )
    assert added["file"] == "inventories/BIZDEV/hosts.yml"
    assert not (inv / "hosts.ini").exists()
    data = yaml.safe_load((inv / "hosts.yml").read_text())
    hosts = data["all"]["children"]["web"]["hosts"]
    assert "keep-me" in hosts
    assert hosts["new-host"]["ansible_host"] == "10.0.0.2"
    assert added["change_token"]
    from app.services.change_request import restore_edit

    restore_edit(tmp_path, added["change_token"])
    restored = yaml.safe_load((inv / "hosts.yml").read_text())
    assert "new-host" not in restored["all"]["children"]["web"]["hosts"]


def test_add_host_keeps_yaml_comments(tmp_path: Path) -> None:
    inv = tmp_path / "inventories" / "ERIP"
    inv.mkdir(parents=True)
    original = (
        "---\n"
        "# inventory for ERIP\n"
        "all:\n"
        "  children:\n"
        "    web:  # web tier\n"
        "      hosts:\n"
        "        keep-me:\n"
        "          ansible_host: 10.0.0.1\n"
    )
    (inv / "hosts.yml").write_text(original, encoding="utf-8")
    (tmp_path / "playbooks" / "ERIP").mkdir(parents=True)
    (tmp_path / "playbooks" / "ERIP" / "site.yml").write_text("---\n- hosts: web\n  tasks: []\n", encoding="utf-8")

    add_host(tmp_path, "ERIP", name="new-host", ansible_host="10.0.0.2", groups=["web"])
    text = (inv / "hosts.yml").read_text(encoding="utf-8")
    assert "# inventory for ERIP" in text
    assert "# web tier" in text
    assert "keep-me" in text
    assert "new-host" in text
    assert "10.0.0.1" in text


def test_index_prefers_hosts_yml_over_hosts_ini(tmp_path: Path) -> None:
    from app.indexing.scanner import scan_repository

    inv = tmp_path / "inventories" / "BIZDEV"
    inv.mkdir(parents=True)
    (inv / "hosts.yml").write_text(
        "---\nall:\n  children:\n    web:\n      hosts:\n        real-1: {ansible_host: 10.0.0.1}\n"
        "        real-2: {ansible_host: 10.0.0.2}\n",
        encoding="utf-8",
    )
    (inv / "hosts.ini").write_text("[web]\norphan ansible_host=9.9.9.9\n", encoding="utf-8")
    (tmp_path / "playbooks" / "BIZDEV").mkdir(parents=True)
    (tmp_path / "playbooks" / "BIZDEV" / "site.yml").write_text(
        "---\n- hosts: web\n  tasks: []\n",
        encoding="utf-8",
    )

    index = scan_repository(tmp_path)
    assert ("BIZDEV", "real-1") in index.hosts
    assert ("BIZDEV", "real-2") in index.hosts
    assert ("BIZDEV", "orphan") not in index.hosts


def test_merge_request_keeps_current_branch_clean(writable_repo: Path, write_client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import subprocess

    def git(*args: str, cwd: Path = writable_repo) -> None:
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)

    git("init", "-b", "main")
    git("config", "user.email", "lens@example.com")
    git("config", "user.name", "Lens Test")
    git("add", ".")
    git("commit", "-m", "init")
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True, text=True)
    git("remote", "add", "origin", str(bare))
    git("push", "-u", "origin", "HEAD")

    monkeypatch.setattr(
        "app.services.change_request._open_gitlab_mr",
        lambda *args, **kwargs: {"web_url": "https://gitlab.example/mr/1"},
    )
    target = writable_repo / "inventories/BIZDEV/group_vars/biz_grafana/vars.yml"
    before = target.read_text(encoding="utf-8")
    headers = {"X-User-Id": "admin"}
    saved = write_client.post(
        "/api/projects/BIZDEV/variables",
        headers=headers,
        json={"name": "grafana_port", "value": 4242, "scope": "group", "scope_ref": "biz_grafana"},
    )
    assert saved.status_code == 200, saved.text
    token = saved.json()["result"]["change_token"]
    opened = write_client.post(
        "/api/projects/BIZDEV/variables/merge-request",
        headers=headers,
        json={
            "token": token,
            "variable": "grafana_port",
            "branch": "lens/grafana-port-test",
            "comment": "Set grafana_port for biz_grafana",
        },
    )
    assert opened.status_code == 200, opened.text
    assert opened.json()["result"]["web_url"] == "https://gitlab.example/mr/1"
    assert opened.json()["result"]["branch"] == "lens/grafana-port-test"
    assert target.read_text(encoding="utf-8") == before
    branch = opened.json()["result"]["branch"]
    log = subprocess.run(
        ["git", "log", "-1", "--format=%an%n%ae%n%s", branch],
        cwd=writable_repo,
        check=True,
        capture_output=True,
        text=True,
    )
    assert log.stdout.splitlines() == [
        "Admin",
        "admin@users.noreply.gitlab",
        "Set grafana_port for biz_grafana",
    ]
    show = subprocess.run(
        ["git", "show", f"{branch}:inventories/BIZDEV/group_vars/biz_grafana/vars.yml"],
        cwd=writable_repo,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "grafana_port: 4242" in show.stdout
    assert "grafana_datasources:" in show.stdout


def test_merge_request_keeps_teammate_changes_in_same_file(
    writable_repo: Path, write_client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import subprocess

    def git(*args: str, cwd: Path = writable_repo) -> str:
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout

    git("init", "-b", "main")
    git("config", "user.email", "lens@example.com")
    git("config", "user.name", "Lens Test")
    git("add", ".")
    git("commit", "-m", "init")
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], check=True, capture_output=True, text=True)
    git("remote", "add", "origin", str(bare))
    git("push", "-u", "origin", "HEAD")

    rel = "inventories/BIZDEV/group_vars/biz_grafana/vars.yml"
    teammate = tmp_path / "teammate"
    subprocess.run(["git", "clone", str(bare), str(teammate)], check=True, capture_output=True, text=True)
    git("config", "user.email", "t@example.com", cwd=teammate)
    git("config", "user.name", "Teammate", cwd=teammate)
    with (teammate / rel).open("a", encoding="utf-8") as handle:
        handle.write("teammate_flag: true\n")
    git("commit", "-am", "teammate", cwd=teammate)
    git("push", "origin", "main", cwd=teammate)

    monkeypatch.setattr(
        "app.services.change_request._open_gitlab_mr",
        lambda *args, **kwargs: {"web_url": "https://gitlab.example/mr/2"},
    )
    headers = {"X-User-Id": "admin"}
    saved = write_client.post(
        "/api/projects/BIZDEV/variables",
        headers=headers,
        json={"name": "grafana_port", "value": 4242, "scope": "group", "scope_ref": "biz_grafana"},
    )
    token = saved.json()["result"]["change_token"]
    opened = write_client.post(
        "/api/projects/BIZDEV/variables/merge-request",
        headers=headers,
        json={"token": token, "variable": "grafana_port", "branch": "lens/port", "comment": "port"},
    )
    assert opened.status_code == 200, opened.text
    content = git("show", f"lens/port:{rel}")
    assert "grafana_port: 4242" in content
    assert "teammate_flag: true" in content
    assert git("rev-parse", "lens/port~1").strip() == git("rev-parse", "HEAD", cwd=teammate).strip()


def test_https_push_requires_the_signed_in_gitlab_token(tmp_path: Path) -> None:
    import subprocess

    from app.services.change_request import ChangeRequestError, _push_url

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True, text=True)
    subprocess.run(
        ["git", "remote", "add", "origin", "https://gitlab.example/group/repo.git"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    with pytest.raises(ChangeRequestError, match="sign in with GitLab"):
        _push_url(repo, None)


def test_merge_request_rejects_bad_branch(write_client: TestClient) -> None:
    response = write_client.post(
        "/api/projects/BIZDEV/variables/merge-request",
        headers={"X-User-Id": "admin"},
        json={"token": "missing", "variable": "grafana_port", "branch": "bad branch", "comment": "hello"},
    )
    assert response.status_code == 400
    assert "invalid branch" in response.text
