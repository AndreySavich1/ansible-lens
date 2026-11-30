from app.security.redaction import SECRET_PLACEHOLDER, redact_value


def test_api_health(client) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_api_projects(client) -> None:
    response = client.get("/api/projects")
    assert response.status_code == 200
    body = response.json()
    ids = {p["id"] for p in body}
    assert ids == {"BIZDEV", "OPS"}
    for project in body:
        assert project["label"]
        assert project["id"] in {"BIZDEV", "OPS"}


def test_api_update_project_label(client) -> None:
    headers = {"X-User-Id": "admin"}
    patched = client.patch(
        "/api/projects/BIZDEV",
        headers=headers,
        json={"label": "Biz Dev", "description": "Business development"},
    )
    assert patched.status_code == 200
    assert patched.json()["id"] == "BIZDEV"
    assert patched.json()["label"] == "Biz Dev"
    assert patched.json()["description"] == "Business development"

    listed = client.get("/api/projects")
    biz = next(p for p in listed.json() if p["id"] == "BIZDEV")
    assert biz["label"] == "Biz Dev"
    assert next(p for p in listed.json() if p["id"] == "OPS")["id"] == "OPS"


def test_api_inventory_and_hosts(client) -> None:
    inv = client.get("/api/projects/BIZDEV/inventory")
    assert inv.status_code == 200
    body = inv.json()
    assert body["project"] == "BIZDEV"
    host_names = {h["name"] for h in body["hosts"]}
    assert "biz-ci-cd-demo" in host_names

    hosts = client.get("/api/projects/BIZDEV/hosts")
    assert hosts.status_code == 200
    ci = next(h for h in hosts.json() if h["name"] == "biz-ci-cd-demo")
    assert ci["ip"] == "10.54.14.231"
    assert "biz_grafana" in ci["groups"]


def test_api_roles(client) -> None:
    response = client.get("/api/roles")
    assert response.status_code == 200
    roles = response.json()
    grafana = next(r for r in roles if r["short"] == "grafana")
    assert grafana["version"] == "v2.4.1"
    assert "BIZDEV" in grafana["used_by"]


def test_api_role_detail(client) -> None:
    response = client.get("/api/roles/grafana")
    assert response.status_code == 200
    assert response.json()["name"] == "ansible-role-grafana"


def test_api_reindex(client) -> None:
    response = client.post("/api/repository/reindex")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["repository"]["project_count"] == 2


def test_secret_redaction_unit() -> None:
    assert redact_value("vault_grafana_admin_password", "super-secret") == SECRET_PLACEHOLDER
    assert redact_value("grafana_port", 3200) == 3200
