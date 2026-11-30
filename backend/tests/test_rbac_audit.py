def test_me_default_admin(client) -> None:
    response = client.get("/api/me")
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "admin"
    assert body["global_role"] == "admin"
    assert body["effective_role"] == "admin"
    assert "deploy_production" in body["permissions"]


def test_me_project_effective_role(client) -> None:
    response = client.get("/api/me", params={"project": "OPS"}, headers={"X-User-Id": "ivan"})
    assert response.status_code == 200
    body = response.json()
    assert body["effective_role"] == "viewer"
    assert body["permissions"] == ["view"]


def test_rbac_matrix(client) -> None:
    response = client.get("/api/rbac")
    assert response.status_code == 200
    body = response.json()
    roles = {row["role"] for row in body["roles"]}
    assert roles == {"viewer", "operator", "admin"}
    assert "view" in body["permissions"]


def test_admin_can_create_and_update_user(client) -> None:
    created = client.post(
        "/api/users",
        json={
            "username": "alice",
            "display_name": "Alice",
            "global_role": "viewer",
            "project_roles": {"BIZDEV": "operator"},
        },
    )
    assert created.status_code == 200
    assert created.json()["id"] == "alice"
    assert created.json()["project_roles"]["BIZDEV"] == "operator"

    updated = client.patch(
        "/api/users/alice",
        json={"global_role": "operator", "project_roles": {"OPS": "viewer"}},
    )
    assert updated.status_code == 200
    assert updated.json()["global_role"] == "operator"
    assert updated.json()["project_roles"] == {"OPS": "viewer"}

    denied = client.post(
        "/api/users",
        headers={"X-User-Id": "viewer"},
        json={"username": "bob", "display_name": "Bob", "global_role": "viewer"},
    )
    assert denied.status_code == 403


def test_viewer_cannot_preview(client) -> None:
    response = client.post(
        "/api/runs/preview",
        headers={"X-User-Id": "viewer"},
        json={"project": "BIZDEV", "playbook": "playbooks/BIZDEV/observability.yml", "check": True, "diff": True},
    )
    assert response.status_code == 403


def test_operator_can_preview_but_not_prod_apply(client, monkeypatch) -> None:
    monkeypatch.setattr("app.api.routes.launch_playbook", lambda *args, **kwargs: None)
    preview = client.post(
        "/api/runs/preview",
        headers={"X-User-Id": "operator"},
        json={"project": "BIZDEV", "playbook": "playbooks/BIZDEV/observability.yml", "check": True, "diff": True},
    )
    assert preview.status_code == 200
    run_id = preview.json()["id"]
    from app.execution.store import run_store

    finished = run_store.get(run_id)
    assert finished is not None
    finished.status = "completed"

    denied = client.post(
        f"/api/runs/{run_id}/apply",
        headers={"X-User-Id": "operator", "X-Environment": "production"},
    )
    assert denied.status_code == 403

    allowed = client.post(
        f"/api/runs/{run_id}/apply",
        headers={"X-User-Id": "operator", "X-Environment": "staging"},
    )
    assert allowed.status_code == 200


def test_activity_records_preview(client) -> None:
    client.post(
        "/api/runs/preview",
        headers={"X-User-Id": "admin"},
        json={"project": "BIZDEV", "playbook": "playbooks/BIZDEV/observability.yml", "check": True, "diff": True},
    )
    activity = client.get("/api/activity", headers={"X-User-Id": "admin"})
    assert activity.status_code == 200
    actions = {item["action"] for item in activity.json()}
    assert "run.preview" in actions


def test_ivan_ops_is_viewer_only(client) -> None:
    # Ivan is operator on BIZDEV, viewer on OPS
    ok = client.post(
        "/api/runs/preview",
        headers={"X-User-Id": "ivan"},
        json={"project": "BIZDEV", "playbook": "playbooks/BIZDEV/site.yml", "check": True, "diff": True},
    )
    assert ok.status_code == 200

    denied = client.post(
        "/api/runs/preview",
        headers={"X-User-Id": "ivan"},
        json={"project": "OPS", "playbook": "playbooks/OPS/observability.yml", "check": True, "diff": True},
    )
    assert denied.status_code == 403
