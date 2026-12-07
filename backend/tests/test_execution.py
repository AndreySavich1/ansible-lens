from pathlib import Path

import pytest

from app.execution.command_builder import CommandBuildError, PreviewRequest, build_preview_command
from app.execution.parser import parse_ansible_output
from app.indexing.scanner import scan_repository


def test_build_preview_command_allowlist(fixture_repo: Path) -> None:
    index = scan_repository(fixture_repo)
    cmd = build_preview_command(
        fixture_repo,
        index,
        PreviewRequest(
            project="BIZDEV",
            playbook="playbooks/BIZDEV/observability.yml",
            check=True,
            diff=True,
        ),
    )
    assert cmd.argv[0] == "ansible-playbook"
    assert "--check" in cmd.argv
    assert "--diff" in cmd.argv
    assert "playbooks/BIZDEV/observability.yml" in cmd.argv
    assert "-i" in cmd.argv


@pytest.mark.parametrize(
    "payload",
    [
        PreviewRequest(project="BIZDEV", playbook="playbooks/BIZDEV/observability.yml; rm -rf /"),
        PreviewRequest(project="BIZDEV", playbook="playbooks/OPS/observability.yml"),
        PreviewRequest(project="BIZDEV", playbook="../../etc/passwd"),
        PreviewRequest(project="BIZDEV", playbook="playbooks/BIZDEV/observability.yml", limit="all;id"),
        PreviewRequest(project="BIZDEV", playbook="playbooks/BIZDEV/observability.yml", tags=("a$(id)",)),
    ],
)
def test_command_builder_rejects_injection(fixture_repo: Path, payload: PreviewRequest) -> None:
    index = scan_repository(fixture_repo)
    with pytest.raises(CommandBuildError):
        build_preview_command(fixture_repo, index, payload)


def test_parse_ansible_output_recap_and_diff() -> None:
    stdout = """
PLAY [Observability stack] *****************************************************

TASK [ansible-role-grafana : Configure grafana] ********************************
changed: [biz-ci-cd-demo]
--- before: /etc/grafana/grafana.ini
+++ after: /etc/grafana/grafana.ini
@@ -1,2 +1,2 @@
-http_port = 3000
+http_port = 3200

TASK [ansible-role-docker : Ensure docker] *************************************
ok: [biz-ci-cd-demo]

PLAY RECAP *********************************************************************
biz-ci-cd-demo         : ok=1    changed=1    unreachable=0    failed=0    skipped=0
"""
    parsed = parse_ansible_output(stdout, returncode=0)
    assert parsed.status == "completed"
    assert parsed.changed == 1
    assert parsed.ok == 1
    assert parsed.tasks[0].status == "changed"
    assert parsed.tasks[0].role == "ansible-role-grafana"
    assert parsed.diffs and "http_port = 3200" in (parsed.diffs[0]["diff"] or "")


def test_run_defaults_roundtrip(client) -> None:
    current = client.get("/api/settings/run-defaults")
    assert current.status_code == 200
    assert current.json()["check_diff"] is True

    denied = client.put(
        "/api/settings/run-defaults",
        headers={"X-User-Id": "viewer"},
        json={"check_diff": False},
    )
    assert denied.status_code == 403

    updated = client.put("/api/settings/run-defaults", json={"check_diff": False})
    assert updated.status_code == 200
    assert updated.json()["check_diff"] is False


def test_preview_returns_run_id(client) -> None:
    import time

    response = client.post(
        "/api/runs/preview",
        json={
            "project": "BIZDEV",
            "playbook": "playbooks/BIZDEV/observability.yml",
            "check": True,
            "diff": True,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"]
    assert body["status"] in {"running", "completed", "failed"}
    status = body["status"]
    for _ in range(50):
        if status != "running":
            break
        time.sleep(0.1)
        polled = client.get(f"/api/runs/{body['id']}")
        assert polled.status_code == 200
        status = polled.json()["status"]
    assert status in {"completed", "failed"}
    logs = client.get(f"/api/runs/{body['id']}/logs")
    assert logs.status_code == 200
    assert "stdout" in logs.json()


def test_preview_api_rejects_bad_playbook(client) -> None:
    response = client.post(
        "/api/runs/preview",
        json={
            "project": "BIZDEV",
            "playbook": "playbooks/BIZDEV/nope.yml",
            "check": True,
            "diff": True,
        },
    )
    assert response.status_code == 400


def _command(tmp_path: Path, argv: list[str]):
    from app.execution.command_builder import BuiltCommand

    return BuiltCommand(
        argv=argv,
        cwd=str(tmp_path),
        project="P",
        inventory="inventories/P",
        playbook="playbooks/P/site.yml",
        check=False,
        diff=False,
        limit=None,
        tags=[],
    )


def test_run_timeout_is_reported_even_with_stderr(tmp_path: Path) -> None:
    from app.execution.store import execute_command

    argv = ["sh", "-c", "echo warming up >&2; sleep 5"]
    code, _stdout, stderr = execute_command(_command(tmp_path, argv), timeout_sec=1)
    assert code == 124
    assert "warming up" in stderr
    assert "Lens stopped the run after 1 seconds" in stderr


def test_run_timeout_defaults_to_one_hour() -> None:
    from app.config import Settings

    assert Settings().lens_run_timeout_sec == 3600


def test_ansible_env_adds_repo_roles(tmp_path: Path, monkeypatch) -> None:
    from app.execution.store import _ansible_env

    monkeypatch.setenv("ANSIBLE_ROLES_PATH", "/opt/shared-roles")
    monkeypatch.setenv("ANSIBLE_VAULT_PASSWORD_FILE", "/run/lens_vault_pass")
    monkeypatch.setenv("LENS_VAULT_PASSWORD", "secret")
    env = _ansible_env(tmp_path)
    assert "ANSIBLE_VAULT_PASSWORD_FILE" not in env
    assert "LENS_VAULT_PASSWORD" not in env
    paths = env["ANSIBLE_ROLES_PATH"].split(":")
    assert str(tmp_path / "roles") in paths
    assert "/opt/shared-roles" in paths

    monkeypatch.delenv("ANSIBLE_ROLES_PATH")
    (tmp_path / "ansible.cfg").write_text("[defaults]\nroles_path = galaxy_roles:/srv/roles\n", encoding="utf-8")
    paths = _ansible_env(tmp_path)["ANSIBLE_ROLES_PATH"].split(":")
    assert paths[:3] == [str(tmp_path / "galaxy_roles"), "/srv/roles", str(tmp_path / "roles")]
    assert "/etc/ansible/roles" in paths


def test_parser_reads_fatal_unreachable_loop_and_delegate_lines() -> None:
    stdout = "\n".join(
        [
            "PLAY [web] *****",
            "TASK [nginx : install] *****",
            'fatal: [web1]: FAILED! => {"changed": false, "msg": "No package nginx"}',
            'fatal: [web2]: UNREACHABLE! => {"changed": false, "unreachable": true}',
            'failed: [web3] (item=nginx) => {"ansible_loop_var": "item", "item": "nginx"}',
            "ok: [web4 -> localhost]",
            "changed: [web5] => (item=conf)",
        ]
    )
    parsed = parse_ansible_output(stdout, "", 2)
    by_host = {h.host: h for h in parsed.hosts}
    assert set(by_host) == {"web1", "web2", "web3", "web4", "web5"}
    assert by_host["web1"].status == "failed"
    assert by_host["web2"].status == "unreachable"
    assert by_host["web3"].status == "failed"
    assert by_host["web4"].ok == 1
    assert by_host["web5"].status == "changed"
    assert parsed.failed == 2
    assert parsed.unreachable == 1
    failed_tasks = [t for t in parsed.tasks if t.status == "failed"]
    assert {t.task for t in failed_tasks} == {"install"}
    assert all(t.role == "nginx" for t in failed_tasks)
