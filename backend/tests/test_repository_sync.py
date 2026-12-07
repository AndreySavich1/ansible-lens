from __future__ import annotations

import subprocess
from pathlib import Path

from app.indexing.git_state import read_git_state
from app.services.repository_sync import ensure_clean_origin, sync_repo_and_roles


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True)
    _git(path, "init")
    _git(path, "config", "user.email", "test@example.com")
    _git(path, "config", "user.name", "Test")
    (path / "README.md").write_text("ok\n", encoding="utf-8")
    _git(path, "add", "README.md")
    _git(path, "commit", "-m", "init")


def test_ensure_clean_origin_strips_token(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _init_repo(repo)
    _git(
        repo,
        "remote",
        "add",
        "origin",
        "https://oauth2:glpat-SECRET@gitlab.com/group/repo.git",
    )
    ensure_clean_origin(repo, "https://gitlab.com/group/repo.git")
    state = read_git_state(repo)
    assert state.remote_url == "https://gitlab.com/group/repo.git"
    assert "SECRET" not in (state.remote_url or "")


def test_read_git_state_rewrites_leaky_origin(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _init_repo(repo)
    _git(
        repo,
        "remote",
        "add",
        "origin",
        "https://oauth2:glpat-SECRET@gitlab.com/group/repo.git",
    )
    state = read_git_state(repo)
    assert "SECRET" not in (state.remote_url or "")
    assert state.remote_url == "https://gitlab.com/group/repo.git"
    stored = subprocess.run(
        ["git", "config", "--get", "remote.origin.url"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    assert stored.stdout.strip() == "https://gitlab.com/group/repo.git"


def test_sync_repo_and_roles_pulls_when_only_untracked(tmp_path: Path, monkeypatch) -> None:
    repo = tmp_path / "repo"
    _init_repo(repo)
    (repo / "inventories").mkdir()
    (repo / "inventories" / "hosts.ini").write_text("a\n", encoding="utf-8")

    called = {"sync": False}

    def fake_sync(**_kwargs):
        called["sync"] = True
        return {"status": "synced", "branch": "main", "stdout": "", "stderr": ""}

    monkeypatch.setattr("app.services.repository_sync.sync_repo", fake_sync)
    monkeypatch.setattr(
        "app.services.repository_sync.run_role_sync",
        lambda *_args, **_kwargs: {
            "status": "ok",
            "returncode": 0,
            "stdout": "",
            "stderr": "",
            "requirements": "requirements.yml",
        },
    )

    result = sync_repo_and_roles(
        repo_url="https://gitlab.com/group/repo.git",
        token=None,
        branch="main",
        target_dir=repo,
    )
    assert called["sync"] is True
    assert result["sync_status"] == "synced"
    assert result["status"] == "ok"
    assert result["role_sync_status"] == "ok"


def test_sync_repo_and_roles_blocks_tracked_dirty(tmp_path: Path) -> None:
    from app.services.repository_sync import RepoSyncError

    repo = tmp_path / "repo"
    _init_repo(repo)
    (repo / "README.md").write_text("changed\n", encoding="utf-8")

    try:
        sync_repo_and_roles(
            repo_url="https://gitlab.com/group/repo.git",
            token=None,
            branch="main",
            target_dir=repo,
        )
        raised = False
    except RepoSyncError as exc:
        raised = True
        assert "tracked files" in str(exc)
        assert "README.md" in str(exc)
    assert raised


def test_sync_discard_local_resets_tracked_edits(tmp_path: Path) -> None:
    import pytest

    from app.services.repository_sync import RepoSyncError, sync_repo

    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", str(origin)], check=True, capture_output=True, text=True)
    seed = tmp_path / "seed"
    _init_repo(seed)
    _git(seed, "branch", "-M", "main")
    _git(seed, "remote", "add", "origin", str(origin))
    _git(seed, "push", "-u", "origin", "main")
    work = tmp_path / "work"
    subprocess.run(["git", "clone", str(origin), str(work)], check=True, capture_output=True, text=True)
    (work / "README.md").write_text("changed\n", encoding="utf-8")
    (work / "scratch.txt").write_text("untracked\n", encoding="utf-8")

    with pytest.raises(RepoSyncError, match="tracked files"):
        sync_repo(repo_url=str(origin), token=None, branch="main", target_dir=work)

    sync_repo(repo_url=str(origin), token=None, branch="main", target_dir=work, discard_local=True)
    assert (work / "README.md").read_text(encoding="utf-8") == "ok\n"
    assert (work / "scratch.txt").read_text(encoding="utf-8") == "untracked\n"


def test_sync_treats_untracked_copy_of_tracked_file_as_local_edit(tmp_path: Path) -> None:
    """Git 2.56 can report a dirty tracked file as untracked on checkout."""
    import pytest

    from app.services.repository_sync import RepoSyncError, sync_repo

    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", str(origin)], check=True, capture_output=True, text=True)
    seed = tmp_path / "seed"
    _init_repo(seed)
    _git(seed, "branch", "-M", "main")
    _git(seed, "remote", "add", "origin", str(origin))
    _git(seed, "push", "-u", "origin", "main")
    work = tmp_path / "work"
    subprocess.run(["git", "clone", str(origin), str(work)], check=True, capture_output=True, text=True)
    _git(work, "rm", "--cached", "README.md")
    (work / "README.md").write_text("changed\n", encoding="utf-8")
    (work / "scratch.txt").write_text("untracked\n", encoding="utf-8")

    with pytest.raises(RepoSyncError, match="tracked files"):
        sync_repo(repo_url=str(origin), token=None, branch="main", target_dir=work)

    sync_repo(repo_url=str(origin), token=None, branch="main", target_dir=work, discard_local=True)
    assert (work / "README.md").read_text(encoding="utf-8") == "ok\n"
    assert (work / "scratch.txt").read_text(encoding="utf-8") == "untracked\n"


def test_expired_discard_restores_committed_file(tmp_path: Path) -> None:
    from app.services.change_request import restore_edit

    repo = tmp_path / "repo"
    _init_repo(repo)
    target = repo / "inventories" / "ERIP" / "hosts.yml"
    target.parent.mkdir(parents=True)
    target.write_text("keep\n", encoding="utf-8")
    _git(repo, "add", "inventories/ERIP/hosts.yml")
    _git(repo, "commit", "-m", "hosts")
    target.write_text("keep\nnew-host\n", encoding="utf-8")

    result = restore_edit(repo, "gone-token", relative_path="inventories/ERIP/hosts.yml")
    assert result["status"] == "reverted"
    assert target.read_text(encoding="utf-8") == "keep\n"


def test_expired_discard_leaves_feature_branch(tmp_path: Path) -> None:
    from app.services.change_request import restore_edit

    repo = tmp_path / "repo"
    _init_repo(repo)
    target = repo / "inventories" / "ERIP" / "hosts.yml"
    target.parent.mkdir(parents=True)
    target.write_text("keep\n", encoding="utf-8")
    _git(repo, "add", "inventories/ERIP/hosts.yml")
    _git(repo, "commit", "-m", "hosts")
    _git(repo, "checkout", "-b", "lens/eripid-04")
    target.write_text("keep\nnew-host\n", encoding="utf-8")
    _git(repo, "add", "inventories/ERIP/hosts.yml")
    _git(repo, "commit", "-m", "add host")

    restore_edit(repo, "gone-token", relative_path="inventories/ERIP/hosts.yml")
    head = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert head != "lens/eripid-04"
    assert "new-host" not in target.read_text(encoding="utf-8")


def _origin_with_clone(tmp_path: Path) -> tuple[Path, Path, Path]:
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(origin)], check=True, capture_output=True, text=True)
    seed = tmp_path / "seed"
    _init_repo(seed)
    _git(seed, "branch", "-M", "main")
    _git(seed, "remote", "add", "origin", str(origin))
    _git(seed, "push", "-u", "origin", "main")
    work = tmp_path / "work"
    subprocess.run(
        ["git", "clone", "--single-branch", "--branch", "main", str(origin), str(work)],
        check=True,
        capture_output=True,
        text=True,
    )
    (seed / "README.md").write_text("someone else\n", encoding="utf-8")
    _git(seed, "commit", "-am", "teammate change")
    _git(seed, "push", "origin", "main")
    return origin, seed, work


def _rev(repo: Path, ref: str) -> str:
    return subprocess.run(
        ["git", "rev-parse", ref], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_merge_request_base_is_latest_remote_commit(tmp_path: Path) -> None:
    from app.services.change_request import _base_ref

    origin, seed, work = _origin_with_clone(tmp_path)
    base = _base_ref(work, "main", str(origin))
    assert _rev(work, base) == _rev(seed, "HEAD")


def test_sync_updates_remote_tracking_branch(tmp_path: Path) -> None:
    from app.services.repository_sync import sync_repo

    origin, seed, work = _origin_with_clone(tmp_path)
    sync_repo(repo_url=str(origin), token=None, branch="main", target_dir=work)
    assert _rev(work, "origin/main") == _rev(seed, "HEAD")
    assert _rev(work, "HEAD") == _rev(seed, "HEAD")


def test_git_timeout_becomes_sync_error(monkeypatch) -> None:
    import pytest

    from app.services.repository_sync import RepoSyncError, _run_git

    def slow(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd="git fetch", timeout=120)

    monkeypatch.setattr("app.services.repository_sync.subprocess.run", slow)
    with pytest.raises(RepoSyncError, match="timed out"):
        _run_git(["git", "fetch"], timeout=120)


def test_sync_lock_released_after_unexpected_error(client, monkeypatch) -> None:
    import pytest

    from app.services.sync_guard import is_sync_in_progress, release_sync_lock

    monkeypatch.setattr(
        "app.services.repository_config.get_repository_settings",
        lambda: {"repo_url": "https://gitlab.example/g/r.git", "branch": "main", "path": "/tmp/nowhere"},
    )

    def boom(**_kwargs):
        raise RuntimeError("index exploded")

    monkeypatch.setattr("app.api.routes.sync_repo", boom)
    monkeypatch.setattr("app.api.routes.sync_repo_and_roles", boom)
    try:
        for path in ("/api/repository/sync", "/api/repository/sync-roles"):
            with pytest.raises(RuntimeError):
                client.post(path)
            assert not is_sync_in_progress()
    finally:
        release_sync_lock()


def test_auto_sync_survives_unexpected_error(monkeypatch) -> None:
    from app.services.auto_sync import AutoSyncWorker
    from app.services.sync_guard import is_sync_in_progress

    saved: dict = {}
    monkeypatch.setattr(
        "app.services.auto_sync.get_integration",
        lambda key: {"path": "/tmp/nowhere", "repo_url": "https://gitlab.example/g/r.git"}
        if key == "repository"
        else None,
    )
    monkeypatch.setattr("app.services.auto_sync.set_integration", lambda key, value: saved.update({key: value}))
    monkeypatch.setattr("app.services.auto_sync.record_audit", lambda **_kwargs: None)
    monkeypatch.setattr(
        "app.services.repository_config.get_repository_token",
        lambda: None,
    )

    def boom(**_kwargs):
        raise RuntimeError("index exploded")

    monkeypatch.setattr("app.services.auto_sync.sync_repo_and_roles", boom)
    AutoSyncWorker()._run_once()
    assert saved["repository_last_sync"]["status"] == "failed"
    assert "index exploded" in saved["repository_last_sync"]["error"]
    assert not is_sync_in_progress()


def test_public_sync_error_rewrites_stale_galaxy_missing(monkeypatch) -> None:
    from app.services.repo_health import public_sync_error

    monkeypatch.setattr("app.services.repo_health._which", lambda name: "/usr/bin/ansible-galaxy")
    out = public_sync_error("ansible-galaxy not found: [Errno 2] No such file or directory")
    assert out is not None
    assert "ansible-galaxy not found: [Errno 2]" not in out
    assert "installed now" in out
