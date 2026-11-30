from pathlib import Path

from app.git.factory import build_git_provider
from app.indexing.scanner import scan_repository
from app.services.roles import propose_requirements_bump, role_impact, role_versions


def test_role_versions_from_fixture_catalog(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    provider = build_git_provider(fixture_repo)
    versions = role_versions(index, provider, "grafana")
    assert versions["current"] == "v2.4.1"
    assert versions["latest"] == "v2.5.0"
    assert versions["update_available"] is True
    assert "v2.5.0" in versions["tags"]


def test_role_impact(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    impact = role_impact(index, "grafana")
    assert "BIZDEV" in impact["projects"]
    assert "OPS" in impact["projects"]
    assert impact["host_count"] >= 1
    assert any("observability.yml" in p for p in impact["playbooks"])
    assert impact["risk"] in {"low", "medium", "high"}
    assert impact["rollout"]
    assert impact["rollout"][0]["order"] == 1


def test_requirements_proposal_diff(fixture_repo: Path, tmp_path: Path) -> None:
    # copy requirements to temp to avoid mutating shared fixture for other tests permanently
    import shutil

    work = tmp_path / "infra"
    shutil.copytree(fixture_repo, work)
    proposal = propose_requirements_bump(work, "grafana", "v2.5.0")
    assert proposal["from"] == "v2.4.1"
    assert proposal["to"] == "v2.5.0"
    assert "v2.4.1" in proposal["diff"]
    assert "v2.5.0" in proposal["diff"]
    assert proposal["applied"] is False


def test_role_versions_api(client) -> None:
    response = client.get("/api/roles/grafana/versions")
    assert response.status_code == 200
    body = response.json()
    assert body["latest"] == "v2.5.0"
    assert body["update_available"] is True


def test_role_impact_api(client) -> None:
    response = client.get("/api/roles/grafana/impact")
    assert response.status_code == 200
    assert "BIZDEV" in response.json()["projects"]


def test_propose_version_api_no_apply(client) -> None:
    response = client.post(
        "/api/roles/grafana/propose-version",
        json={"version": "v2.5.0", "apply": False},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["applied"] is False
    assert "diff" in body and body["diff"]
    # ensure fixture file unchanged
    pinned = client.get("/api/roles/grafana").json()["version"]
    assert pinned == "v2.4.1"


def test_repository_reports_fixture_source(client) -> None:
    response = client.get("/api/repository")
    assert response.status_code == 200
    body = response.json()
    assert body["using_fixture"] is True
    assert body["data_source"] == "fixture"
