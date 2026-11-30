from pathlib import Path

from app.indexing.environments import build_environment_catalog, host_matches_environment
from app.indexing.scanner import scan_repository


def test_fixture_detects_demo_hosts_from_suffix() -> None:
    fixture = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ansible-infra"
    index = scan_repository(fixture)
    catalog = index.environment_catalog
    assert catalog is not None
    assert catalog.detected is True
    assert catalog.source == "heuristic"
    env_ids = {env.id for env in catalog.environments}
    assert "demo" in env_ids
    assert catalog.host_environments.get(("BIZDEV", "biz-ci-cd-demo")) == ["demo"]
    assert host_matches_environment(catalog, "BIZDEV", "biz-ci-cd-demo", "demo")
    # Hosts without env markers stay visible in every scoped view.
    assert host_matches_environment(catalog, "OPS", "ops-01", "demo")


def test_repo_without_env_markers_falls_back_to_defaults() -> None:
    from app.domain.models import GroupRecord, HostRecord, ProjectRecord, RepositoryIndex
    from app.indexing.git_state import read_git_state

    fixture = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ansible-infra"
    git = read_git_state(fixture)
    index = RepositoryIndex(git=git)
    index.projects["BIZDEV"] = ProjectRecord(
        id="BIZDEV",
        inventory_path="inventories/BIZDEV",
        playbooks_path="playbooks/BIZDEV",
    )
    index.hosts[("BIZDEV", "web-01")] = HostRecord(
        name="web-01",
        project="BIZDEV",
        ansible_host="10.0.0.1",
        groups=["app"],
    )
    index.groups[("BIZDEV", "app")] = GroupRecord(name="app", project="BIZDEV", hosts=["web-01"])

    catalog = build_environment_catalog(fixture, index)
    assert catalog.detected is False
    assert catalog.source == "default"
    assert [env.id for env in catalog.environments] == ["development", "staging", "production"]
    assert host_matches_environment(catalog, "BIZDEV", "web-01", "staging")


def test_explicit_config_file_overrides_heuristics(tmp_path: Path) -> None:
    from app.domain.models import GroupRecord, HostRecord, ProjectRecord, RepositoryIndex
    from app.indexing.git_state import read_git_state

    (tmp_path / ".ansible-lens").mkdir()
    (tmp_path / ".ansible-lens" / "environments.yml").write_text(
        """
environments:
  - id: production
    label: Prod
    protected: true
    groups: [prod_web]
""".strip(),
        encoding="utf-8",
    )
    git = read_git_state(tmp_path)
    index = RepositoryIndex(git=git)
    index.projects["default"] = ProjectRecord(
        id="default",
        inventory_path="inventory",
        playbooks_path="playbooks",
    )
    index.hosts[("default", "web-prod")] = HostRecord(
        name="web-prod",
        project="default",
        groups=["prod_web"],
    )
    index.groups[("default", "prod_web")] = GroupRecord(
        name="prod_web",
        project="default",
        hosts=["web-prod"],
    )

    catalog = build_environment_catalog(tmp_path, index)
    assert catalog.detected is True
    assert catalog.source == "config"
    assert catalog.environments[0].label == "Prod"
    assert catalog.host_environments[("default", "web-prod")] == ["production"]


def test_environments_api(client) -> None:
    response = client.get("/api/environments")
    assert response.status_code == 200
    body = response.json()
    assert "detected" in body
    assert "environments" in body
    assert len(body["environments"]) >= 1


def test_hosts_filter_by_environment(client) -> None:
    all_hosts = client.get("/api/projects/BIZDEV/hosts").json()
    demo_hosts = client.get("/api/projects/BIZDEV/hosts", params={"environment": "demo"}).json()
    assert len(demo_hosts) <= len(all_hosts)
    if demo_hosts:
        assert all("demo" in (host.get("environments") or []) for host in demo_hosts)
