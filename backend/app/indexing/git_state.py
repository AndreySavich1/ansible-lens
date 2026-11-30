from __future__ import annotations

import re
import subprocess
from pathlib import Path

from app.domain.models import GitState
from app.security.redaction import strip_git_url_userinfo


def read_git_state(repo_path: Path) -> GitState:
    name = repo_path.name
    if not (repo_path / ".git").exists() and not _is_git_worktree(repo_path):
        return GitState(
            name=name,
            path=str(repo_path),
            branch=None,
            commit=None,
            commit_message=None,
            author=None,
            dirty=False,
            remote_url=None,
        )

    branch = _git(repo_path, ["rev-parse", "--abbrev-ref", "HEAD"])
    commit = _git(repo_path, ["rev-parse", "--short", "HEAD"])
    message = _git(repo_path, ["log", "-1", "--pretty=%s"])
    author = _git(repo_path, ["log", "-1", "--pretty=%an"])
    status = _git(repo_path, ["status", "--porcelain"])
    remote = _sanitize_origin_url(repo_path, _git(repo_path, ["config", "--get", "remote.origin.url"]))
    return GitState(
        name=name,
        path=str(repo_path),
        branch=branch or None,
        commit=commit or None,
        commit_message=message or None,
        author=author or None,
        dirty=bool(status and status.strip()),
        remote_url=remote or None,
    )


def _sanitize_origin_url(repo_path: Path, remote: str | None) -> str | None:
    """Rewrite origin if a clone stored oauth2:token@host, then return the public URL."""
    if not remote:
        return None
    clean = strip_git_url_userinfo(remote)
    if clean and clean != remote:
        _git(repo_path, ["remote", "set-url", "origin", clean])
        return clean
    return remote


def _is_git_worktree(repo_path: Path) -> bool:
    return (repo_path / ".git").is_file()


def _git(repo_path: Path, args: list[str]) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


_ROLE_NAME_RE = re.compile(r"ansible-role-(.+?)(?:\.git)?$")


def role_short_name(name_or_src: str) -> str:
    base = name_or_src.rstrip("/").split("/")[-1]
    base = base.removesuffix(".git")
    match = _ROLE_NAME_RE.search(base)
    if match:
        return match.group(1)
    if base.startswith("ansible-role-"):
        return base[len("ansible-role-") :]
    return base
