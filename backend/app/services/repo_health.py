from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Literal

from app.indexing.layout import detect_repo_layout
from app.indexing.store import store
from app.services.repository_config import get_repository_settings, repository_has_token
from app.services.ssh_config import get_ssh_remote_user, ssh_client_path, ssh_has_key
from app.services.vault_config import vault_has_password

CheckStatus = Literal["ok", "warn", "fail"]


def _check(check_id: str, status: CheckStatus, label: str, detail: str) -> dict[str, str]:
    return {"id": check_id, "status": status, "label": label, "detail": detail}


def _which(name: str) -> str | None:
    return shutil.which(name)


def assess_repository_health() -> dict[str, Any]:
    checks: list[dict[str, str]] = []

    git = _which("git")
    checks.append(
        _check("git", "ok" if git else "fail", "git", git or "git is not on PATH")
    )

    galaxy = _which("ansible-galaxy")
    checks.append(
        _check(
            "ansible_galaxy",
            "ok" if galaxy else "warn",
            "ansible-galaxy",
            galaxy or "not on PATH — role install will fail",
        )
    )

    playbook = _which("ansible-playbook")
    checks.append(
        _check(
            "ansible_playbook",
            "ok" if playbook else "warn",
            "ansible-playbook",
            playbook or "not on PATH — check/diff runs will fail",
        )
    )

    cfg = get_repository_settings() or {}
    try:
        repo = store.repo_path
    except RuntimeError:
        repo = Path(str(cfg.get("path") or "")).expanduser() if cfg.get("path") else None

    if repo is None or not str(repo):
        checks.append(_check("repo", "fail", "repository path", "not configured"))
        return {"status": "fail", "checks": checks}

    repo = repo.expanduser()
    if not repo.is_dir():
        checks.append(_check("repo", "fail", "repository path", f"missing: {repo}"))
        return {"status": "fail", "checks": checks}

    git_dir = (repo / ".git").exists()
    checks.append(
        _check(
            "repo",
            "ok" if git_dir else "warn",
            "repository path",
            f"{repo}" + ("" if git_dir else " (no .git — fixture or unpack)"),
        )
    )

    layout = detect_repo_layout(repo)
    project_ids = [p.id for p in layout.projects]
    if project_ids:
        checks.append(
            _check(
                "layout",
                "ok",
                "layout",
                f"{len(project_ids)} project(s): {', '.join(project_ids)}",
            )
        )
    else:
        checks.append(_check("layout", "fail", "layout", "no inventories/playbooks projects found"))

    if layout.requirements_rel:
        checks.append(_check("requirements", "ok", "requirements", layout.requirements_rel))
    else:
        checks.append(
            _check("requirements", "warn", "requirements", "requirements.yml not found")
        )

    if repository_has_token():
        checks.append(_check("token", "ok", "access token", "stored encrypted"))
    else:
        checks.append(
            _check(
                "token",
                "warn",
                "access token",
                "not set — needed for private repo / private roles",
            )
        )

    ssh_bin = ssh_client_path()
    if not ssh_bin:
        checks.append(
            _check("ssh", "fail", "SSH to hosts", "ssh client is not on PATH — playbook runs cannot connect")
        )
    elif ssh_has_key():
        user = get_ssh_remote_user() or "inventory ansible_user"
        checks.append(_check("ssh", "ok", "SSH to hosts", f"key stored · user {user}"))
    else:
        checks.append(
            _check(
                "ssh",
                "warn",
                "SSH to hosts",
                "no private key in Settings — Lens will not be able to log into managed hosts",
            )
        )

    if vault_has_password():
        checks.append(_check("vault", "ok", "Ansible Vault", "password configured — decrypt and playbook runs enabled"))
    else:
        checks.append(
            _check(
                "vault",
                "warn",
                "Ansible Vault",
                "no vault password — encrypted vars stay hidden and vault playbooks may fail",
            )
        )

    try:
        index = store.get()
        if index.git.dirty:
            checks.append(_check("dirty", "warn", "working tree", "uncommitted local changes"))
        else:
            checks.append(_check("dirty", "ok", "working tree", "clean"))
    except Exception:
        checks.append(_check("dirty", "warn", "working tree", "could not read git status"))

    statuses = {c["status"] for c in checks if c["id"] != "dirty"}
    overall: CheckStatus = "ok"
    if "fail" in statuses:
        overall = "fail"
    elif "warn" in statuses:
        overall = "warn"
    return {"status": overall, "checks": checks}


def public_sync_error(message: str | None) -> str | None:
    """Safe last-sync error for the API: strip credentials and drop stale galaxy-missing."""
    from app.security.redaction import redact_embedded_credentials

    if not message:
        return None
    text = redact_embedded_credentials(message) or ""
    if "ansible-galaxy not found" in text and _which("ansible-galaxy"):
        return (
            "Previous sync failed because ansible-galaxy was missing. "
            "It is installed now — retry Sync + install roles."
        )
    return text
