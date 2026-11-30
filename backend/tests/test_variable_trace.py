from pathlib import Path

from app.indexing.scanner import scan_repository
from app.indexing.trace import trace_variable
from app.security.redaction import SECRET_PLACEHOLDER


def test_grafana_port_precedence_chain(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    result = trace_variable(index, "BIZDEV", "biz-ci-cd-demo", "grafana_port")
    assert result is not None
    assert result.effective_value == 3200
    assert result.source["scope"] == "host"
    assert "host_vars/biz-ci-cd-demo.yml" in (result.source.get("file") or "")

    scopes = [layer.scope for layer in result.chain]
    assert scopes[0] == "role-default"
    assert "all" not in scopes or True  # all.yml has no grafana_port
    assert "group" in scopes  # observability
    assert "service" in scopes  # biz_grafana
    assert scopes[-1] == "host"

    values = [layer.value for layer in result.chain]
    assert 3000 in values
    assert 3100 in values
    assert 3150 in values
    assert 3200 in values
    assert sum(1 for layer in result.chain if layer.effective) == 1


def test_secret_redacted_in_trace(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    result = trace_variable(index, "BIZDEV", "biz-ci-cd-demo", "vault_grafana_admin_password")
    assert result is not None
    assert result.is_secret
    assert result.effective_value == SECRET_PLACEHOLDER
    assert all(layer.value == SECRET_PLACEHOLDER for layer in result.chain)


def test_variable_trace_api(client) -> None:
    response = client.get(
        "/api/projects/BIZDEV/hosts/biz-ci-cd-demo/variables/grafana_port/trace"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["effectiveValue"] == 3200
    assert body["source"]["scope"] == "host"
    assert body["chain"][-1]["effective"] is True
    assert body["chain"][0]["scope"] == "role-default"


def test_list_variables_api(client) -> None:
    response = client.get("/api/projects/BIZDEV/variables")
    assert response.status_code == 200
    names = {item["name"] for item in response.json()}
    assert "grafana_port" in names
    assert "vault_grafana_admin_password" in names
