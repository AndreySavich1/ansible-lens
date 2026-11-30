from pathlib import Path

from app.indexing.layout import detect_repo_layout
from app.indexing.inventory import parse_inventory
from app.indexing.requirements import parse_requirements
from app.indexing.scanner import scan_repository
from app.security.paths import PathTraversalError, resolve_under


def test_discover_projects(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    assert set(index.projects) == {"BIZDEV", "OPS"}


def test_bizdev_inventory_membership(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    host = index.hosts[("BIZDEV", "biz-ci-cd-demo")]
    assert host.ansible_host == "10.54.14.231"
    assert "biz_grafana" in host.groups
    assert "biz_prometheus" in host.groups
    assert "observability" in host.groups

    grafana = index.groups[("BIZDEV", "biz_grafana")]
    assert grafana.hosts == ["biz-ci-cd-demo"]

    observability = index.groups[("BIZDEV", "observability")]
    assert "biz-ci-cd-demo" in observability.hosts
    assert "biz-db-demo" in observability.hosts


def test_ops_hosts(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    assert {name for (pid, name) in index.hosts if pid == "OPS"} == {
        "ops-01",
        "ops-02",
        "ops-03",
    }
    assert index.hosts[("OPS", "ops-01")].ansible_host == "10.52.8.11"


def test_requirements_roles(fixture_repo: Path) -> None:
    roles, collections = parse_requirements(fixture_repo)
    shorts = {r.short for r in roles}
    assert "grafana" in shorts
    assert "docker" in shorts
    grafana = next(r for r in roles if r.short == "grafana")
    assert grafana.version == "v2.4.1"
    assert any(c.name == "community.general" for c in collections)


def test_playbook_role_attachment(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    host = index.hosts[("BIZDEV", "biz-ci-cd-demo")]
    assert "grafana" in host.roles
    assert "docker" in host.roles
    assert any(p.endswith("observability.yml") for p in host.playbooks)


def test_variables_and_vault_flagged(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    names = {(v.name, v.scope_ref) for v in index.variables if v.project == "BIZDEV"}
    assert ("grafana_port", "biz_grafana") in names or any(v.name == "grafana_port" for v in index.variables)
    secrets = [v for v in index.variables if v.is_secret]
    assert any(v.name == "vault_grafana_admin_password" for v in secrets)


def test_path_traversal_rejected(fixture_repo: Path) -> None:
    try:
        resolve_under(fixture_repo, "../../etc/passwd")
        raised = False
    except PathTraversalError:
        raised = True
    assert raised


def test_parse_inventory_ini_direct(fixture_repo: Path) -> None:
    hosts, groups = parse_inventory(fixture_repo, "BIZDEV", fixture_repo / "inventories" / "BIZDEV" / "hosts.ini")
    assert "biz-app-demo" in hosts
    assert "biz_nodes" in groups
    assert set(groups["biz_nodes"].hosts) == {
        "biz-ci-cd-demo",
        "biz-app-demo",
        "biz-db-demo",
    }


def test_flat_layout_detection(tmp_path: Path) -> None:
    inv = tmp_path / "inventory"
    inv.mkdir()
    (inv / "inventory.yml").write_text(
        "all:\n  children:\n    web:\n      hosts:\n        web1: {ansible_host: 10.0.0.1}\n",
        encoding="utf-8",
    )
    pb = tmp_path / "playbooks"
    pb.mkdir()
    (pb / "site.yml").write_text("- hosts: web\n  roles: [demo.role]\n", encoding="utf-8")
    req = tmp_path / "ansible-galaxy"
    req.mkdir()
    (req / "requirements.yml").write_text(
        "roles:\n  - name: demo.role\n    src: https://example/demo.role.git\n    version: v1.0.0\n",
        encoding="utf-8",
    )

    layout = detect_repo_layout(tmp_path)
    assert layout.requirements_rel == "ansible-galaxy/requirements.yml"
    assert len(layout.projects) == 1
    assert layout.projects[0].id == "default"

    index = scan_repository(tmp_path)
    assert set(index.projects) == {"default"}
    assert ("default", "web1") in index.hosts
    assert index.hosts[("default", "web1")].ansible_host == "10.0.0.1"
    assert any(r.short == "demo.role" for r in index.roles)
    assert any(pb.path.endswith("site.yml") for pb in index.playbooks)


def test_flat_inventory_not_shadowed_by_inventories_default(tmp_path: Path) -> None:
    inv = tmp_path / "inventory"
    inv.mkdir()
    (inv / "inventory.yml").write_text(
        "all:\n  children:\n    web:\n      hosts:\n        git-host: {ansible_host: 10.1.0.1}\n",
        encoding="utf-8",
    )
    overlay = tmp_path / "inventories" / "default"
    overlay.mkdir(parents=True)
    (overlay / "hosts.ini").write_text("[biz_nodes]\n", encoding="utf-8")
    pb = tmp_path / "playbooks"
    pb.mkdir()
    (pb / "site.yml").write_text("- hosts: web\n  tasks: []\n", encoding="utf-8")

    layout = detect_repo_layout(tmp_path)
    assert len(layout.projects) == 1
    assert layout.projects[0].id == "default"
    assert layout.projects[0].inventory_dir == inv

    index = scan_repository(tmp_path)
    assert ("default", "git-host") in index.hosts
    assert index.projects["default"].inventory_path == "inventory"


def test_discover_three_inventory_projects(tmp_path: Path) -> None:
    for name in ("ALPHA", "BETA", "GAMMA"):
        inv = tmp_path / "inventories" / name
        inv.mkdir(parents=True)
        (inv / "hosts.ini").write_text(
            f"[web]\n{name.lower()}-1 ansible_host=10.0.0.1\n",
            encoding="utf-8",
        )
        pb = tmp_path / "playbooks" / name
        pb.mkdir(parents=True)
        (pb / "site.yml").write_text("---\n- hosts: web\n  tasks: []\n", encoding="utf-8")

    layout = detect_repo_layout(tmp_path)
    assert [p.id for p in layout.projects] == ["ALPHA", "BETA", "GAMMA"]

    index = scan_repository(tmp_path)
    assert set(index.projects) == {"ALPHA", "BETA", "GAMMA"}


def test_broken_inventory_does_not_hide_other_projects(tmp_path: Path) -> None:
    def project(name: str, filename: str, text: str) -> None:
        inv = tmp_path / "inventories" / name
        inv.mkdir(parents=True)
        (inv / filename).write_text(text, encoding="utf-8")
        pb = tmp_path / "playbooks" / name
        pb.mkdir(parents=True)
        (pb / "site.yml").write_text("---\n- hosts: web\n  tasks: []\n", encoding="utf-8")

    project(
        "VAULTED",
        "hosts.yml",
        "all:\n  children:\n    web:\n      hosts:\n        v1:\n          ansible_become_pass: !vault |\n"
        "            $ANSIBLE_VAULT;1.1;AES256\n            6162636465\n",
    )
    project("LOOSE", "hosts.ini", "loose-1\n[web]\nweb-1\nweb-1\n")
    project("BROKEN", "hosts.yml", "all: [unclosed\n")

    index = scan_repository(tmp_path)
    assert set(index.projects) == {"VAULTED", "LOOSE", "BROKEN"}
    vaulted = index.hosts[("VAULTED", "v1")]
    assert "$ANSIBLE_VAULT" in str(vaulted.variables["ansible_become_pass"])
    assert ("LOOSE", "loose-1") in index.hosts
    assert ("LOOSE", "web-1") in index.hosts
    assert index.projects["LOOSE"].index_error == ""
    assert index.projects["BROKEN"].index_error
    assert index.projects["BROKEN"].host_count == 0


def test_playbook_only_folder_is_not_a_project(tmp_path: Path) -> None:
    inv = tmp_path / "inventories" / "BIZDEV"
    inv.mkdir(parents=True)
    (inv / "hosts.yml").write_text(
        "---\nall:\n  children:\n    web:\n      hosts:\n        h1: {ansible_host: 10.0.0.1}\n",
        encoding="utf-8",
    )
    pb = tmp_path / "playbooks" / "BIZDEV"
    pb.mkdir(parents=True)
    (pb / "site.yml").write_text("---\n- hosts: web\n  tasks: []\n", encoding="utf-8")
    common = tmp_path / "playbooks" / "common"
    common.mkdir(parents=True)
    (common / "helper.yml").write_text("---\n- hosts: localhost\n  tasks: []\n", encoding="utf-8")
    # inventories/DevOps with only group_vars — not a project
    devops = tmp_path / "inventories" / "DevOps" / "group_vars"
    devops.mkdir(parents=True)
    (devops / "all.yml").write_text("foo: 1\n", encoding="utf-8")

    layout = detect_repo_layout(tmp_path)
    assert [p.id for p in layout.projects] == ["BIZDEV"]


def test_projects_allowlist_filters_inventory_projects(tmp_path: Path) -> None:
    for name in ("BIZDEV", "ERIPID", "K3S"):
        inv = tmp_path / "inventories" / name
        inv.mkdir(parents=True)
        (inv / "hosts.yml").write_text(
            f"---\nall:\n  children:\n    web:\n      hosts:\n        {name.lower()}-1: {{}}\n",
            encoding="utf-8",
        )
        pb = tmp_path / "playbooks" / name
        pb.mkdir(parents=True)
        (pb / "site.yml").write_text("---\n- hosts: web\n  tasks: []\n", encoding="utf-8")

    cfg = tmp_path / ".ansible-lens"
    cfg.mkdir()
    (cfg / "projects.yml").write_text("projects:\n  - BIZDEV\n  - ERIPID\n", encoding="utf-8")

    layout = detect_repo_layout(tmp_path)
    assert [p.id for p in layout.projects] == ["BIZDEV", "ERIPID"]


def test_host_vars_directories_belong_to_their_host(tmp_path: Path) -> None:
    from app.indexing.variables import collect_project_variables

    inv = tmp_path / "inventories" / "P"
    (inv / "host_vars" / "web1").mkdir(parents=True)
    (inv / "host_vars" / "web1" / "main.yml").write_text("port: 1\n", encoding="utf-8")
    (inv / "host_vars" / "web1" / "vault.yml").write_text("token: x\n", encoding="utf-8")
    (inv / "host_vars" / "db.example.com").write_text("port: 2\n", encoding="utf-8")
    (inv / "host_vars" / "cache.yml").write_text("port: 3\n", encoding="utf-8")

    refs = {(o.name, o.scope_ref) for o in collect_project_variables(tmp_path, "P", inv)}
    assert ("port", "web1") in refs
    assert ("token", "web1") in refs
    assert ("port", "db.example.com") in refs
    assert ("port", "cache") in refs
    assert not any(ref in {"main", "vault"} for _name, ref in refs)


def test_ini_inventory_vars_ranges_and_precedence(tmp_path: Path) -> None:
    from app.indexing.trace import trace_variable

    inv = tmp_path / "inventories" / "P"
    inv.mkdir(parents=True)
    (inv / "hosts.ini").write_text(
        "[web]\n"
        "web[01:03] http_port=8080 label=\"a b\"\n"
        "db-[a:b].example.com\n"
        "\n"
        "[web:vars]\n"
        "app_version=1.10\n"
        "region = eu  \n"
        "\n"
        "[all:vars]\n"
        "ntp_server=time.example.com\n"
        "region=global\n",
        encoding="utf-8",
    )
    (inv / "group_vars").mkdir()
    (inv / "group_vars" / "web.yml").write_text("region: from-group-vars\n", encoding="utf-8")
    pb = tmp_path / "playbooks" / "P"
    pb.mkdir(parents=True)
    (pb / "site.yml").write_text("- hosts: web\n  tasks: []\n", encoding="utf-8")

    index = scan_repository(tmp_path)
    names = {name for (_p, name) in index.hosts}
    assert {"web01", "web02", "web03", "db-a.example.com", "db-b.example.com"} <= names

    web01 = index.hosts[("P", "web01")]
    assert web01.variables["http_port"] == 8080
    assert web01.variables["label"] == "a b"

    def effective(var: str):
        result = trace_variable(index, "P", "web01", var)
        assert result is not None
        return result.effective_value, result.source.get("file")

    assert effective("app_version") == ("1.10", "inventories/P/hosts.ini")
    assert effective("ntp_server")[0] == "time.example.com"
    assert effective("region") == ("from-group-vars", "inventories/P/group_vars/web.yml")
    assert effective("http_port")[0] == 8080


def test_roles_keep_their_real_names_and_local_roles_are_indexed(tmp_path: Path) -> None:
    from app.schemas.serializers import list_roles

    inv = tmp_path / "inventories" / "P"
    inv.mkdir(parents=True)
    (inv / "hosts.ini").write_text("[web]\nweb1\n", encoding="utf-8")
    pb = tmp_path / "playbooks" / "P"
    pb.mkdir(parents=True)
    (pb / "site.yml").write_text(
        "- hosts: web\n  roles:\n    - nginx\n    - geerlingguy.redis\n    - { role: grafana }\n",
        encoding="utf-8",
    )
    (tmp_path / "requirements.yml").write_text(
        "roles:\n"
        "  - src: geerlingguy.redis\n"
        "  - src: git@git.example.com:infra/ansible-role-grafana.git\n"
        "    version: v1.0.0\n",
        encoding="utf-8",
    )
    (tmp_path / "roles" / "nginx" / "tasks").mkdir(parents=True)
    (tmp_path / "roles" / "ansible-role-grafana" / "defaults").mkdir(parents=True)
    (tmp_path / "roles" / "not-a-role").mkdir(parents=True)

    index = scan_repository(tmp_path)
    assert index.playbooks[0].roles == ["nginx", "geerlingguy.redis", "grafana"]

    by_short = {r.short: r for r in index.roles}
    assert by_short["grafana"].name == "ansible-role-grafana"
    assert by_short["grafana"].local is False
    assert by_short["geerlingguy.redis"].name == "geerlingguy.redis"
    assert by_short["nginx"].local is True
    assert "not-a-role" not in by_short
    assert len(index.roles) == 3

    used = {r.short for r in list_roles(index) if "P" in r.used_by}
    assert used == {"nginx", "geerlingguy.redis", "grafana"}
