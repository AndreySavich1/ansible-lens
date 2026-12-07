from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from app.security.redaction import redact_embedded_credentials, strip_git_url_userinfo


class RepoSyncError(RuntimeError):
    def __init__(self, message: str) -> None:
        super().__init__(redact_embedded_credentials(message) or message)


def run_role_sync(
    target_dir: Path,
    requirements_rel: str | None = None,
    *,
    token: str | None = None,
) -> dict:
    from app.indexing.layout import find_requirements_rel

    rel = requirements_rel or find_requirements_rel(target_dir) or "requirements.yml"
    roles_path = target_dir / "roles"
    roles_path.mkdir(parents=True, exist_ok=True)

    req_path = target_dir / rel
    temp_req: Path | None = None
    # Prefer absolute path so ansible-galaxy never needs a file inside the git tree.
    galaxy_req = str(req_path if req_path.is_file() else rel)
    if token and req_path.is_file():
        temp_req = _write_authed_requirements(req_path, token)
        galaxy_req = str(temp_req)

    argv = [
        "ansible-galaxy",
        "install",
        "-r",
        galaxy_req,
        "--roles-path",
        str(roles_path),
        "--force",
    ]
    try:
        result = subprocess.run(
            argv,
            cwd=target_dir,
            capture_output=True,
            text=True,
            check=False,
            timeout=600,
            shell=False,
        )
    except FileNotFoundError as exc:
        raise RepoSyncError(f"ansible-galaxy not found: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RepoSyncError(f"ansible-galaxy timed out: {exc}") from exc
    finally:
        if temp_req is not None:
            temp_req.unlink(missing_ok=True)

    return {
        "status": "ok" if result.returncode == 0 else "failed",
        "returncode": result.returncode,
        "stdout": redact_embedded_credentials(result.stdout or "") or "",
        "stderr": redact_embedded_credentials(result.stderr or "") or "",
        "requirements": rel,
    }


def _write_authed_requirements(req_path: Path, token: str) -> Path:
    """Rewrite role src URLs with the connect token into a temp file outside the repo."""
    import tempfile

    import yaml

    # Keep original file bytes intact — only rewrite a throwaway copy for galaxy.
    raw = req_path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw) or {}
    roles = data.get("roles") if isinstance(data, dict) else None
    if isinstance(roles, list):
        for entry in roles:
            if not isinstance(entry, dict):
                continue
            src = entry.get("src")
            if isinstance(src, str) and src.startswith("http"):
                entry["src"] = build_auth_url(src, token)
            elif isinstance(src, str) and src.startswith("git+http"):
                bare = src.removeprefix("git+")
                entry["src"] = "git+" + build_auth_url(bare, token)

    fd, name = tempfile.mkstemp(prefix="ax-requirements-", suffix=req_path.suffix or ".yml")
    out = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            yaml.safe_dump(data, handle, sort_keys=False)
    except Exception:
        out.unlink(missing_ok=True)
        raise
    return out


def _cleanup_explorer_artifacts(target_dir: Path) -> None:
    for path in target_dir.rglob(".ax-requirements-authed*"):
        if path.is_file():
            path.unlink(missing_ok=True)


def build_auth_url(repo_url: str, token: str | None) -> str:
    repo_url = repo_url.strip()
    if not token or not repo_url.startswith("http"):
        return repo_url
    parts = urlsplit(repo_url)
    # GitLab accepts oauth2:<token>@host; GitHub prefers x-access-token:<token>
    user = "oauth2"
    if "github.com" in parts.netloc.lower():
        user = "x-access-token"
    netloc = f"{user}:{token}@{parts.netloc}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def _run_git(argv: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        return subprocess.run(
            argv,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        command = " ".join(redact_embedded_credentials(part) or "" for part in argv[:4])
        raise RepoSyncError(f"{command} timed out after {timeout}s") from exc


def list_remote_heads(*, repo_url: str, token: str | None) -> list[str]:
    auth_url = build_auth_url(repo_url, token)
    result = _run_git(["git", "ls-remote", "--heads", auth_url], timeout=60)
    if result.returncode != 0:
        raise RepoSyncError(
            (result.stderr or result.stdout or "git ls-remote failed").strip()
            or "cannot list remote branches (check URL/token)"
        )
    heads: list[str] = []
    for line in (result.stdout or "").splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        ref = parts[1]
        if ref.startswith("refs/heads/"):
            heads.append(ref.removeprefix("refs/heads/"))
    return heads


def detect_default_branch(*, repo_url: str, token: str | None) -> str:
    auth_url = build_auth_url(repo_url, token)
    result = _run_git(["git", "ls-remote", "--symref", auth_url, "HEAD"], timeout=60)
    if result.returncode == 0:
        for line in (result.stdout or "").splitlines():
            # e.g. ref: refs/heads/master\tHEAD
            if line.startswith("ref:") and "refs/heads/" in line:
                ref = line.split()[1] if len(line.split()) > 1 else ""
                if ref.startswith("refs/heads/"):
                    return ref.removeprefix("refs/heads/")
    heads = list_remote_heads(repo_url=repo_url, token=token)
    for preferred in ("main", "master"):
        if preferred in heads:
            return preferred
    if heads:
        return heads[0]
    raise RepoSyncError("remote has no branches")


def clone_or_update_repo(*, repo_url: str, token: str | None, branch: str, target_dir: Path) -> dict:
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    requested = (branch or "").strip()
    resolved_branch = requested or detect_default_branch(repo_url=repo_url, token=token)

    if (target_dir / ".git").exists():
        return sync_repo(repo_url=repo_url, token=token, branch=resolved_branch, target_dir=target_dir)

    # Leftover failed clone directory blocks git clone.
    if target_dir.exists() and any(target_dir.iterdir()):
        raise RepoSyncError(
            f"target directory is not empty: {target_dir}. Remove it or choose another local folder name."
        )
    if target_dir.exists():
        target_dir.rmdir()

    auth_url = build_auth_url(repo_url, token)
    argv = [
        "git",
        "clone",
        "--branch",
        resolved_branch,
        "--single-branch",
        auth_url,
        str(target_dir),
    ]
    result = _run_git(argv, timeout=180)
    if result.returncode != 0:
        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
        err = (result.stderr or result.stdout or "git clone failed").strip()
        if "not found in upstream" in err.lower() or "remote branch" in err.lower():
            try:
                heads = list_remote_heads(repo_url=repo_url, token=token)
            except RepoSyncError:
                heads = []
            hint = f" Available branches: {', '.join(heads[:12])}" if heads else ""
            raise RepoSyncError(f"branch '{resolved_branch}' not found on remote.{hint}") from None
        raise RepoSyncError(err)
    ensure_clean_origin(target_dir, repo_url)
    return {
        "status": "cloned",
        "path": str(target_dir),
        "branch": resolved_branch,
        "stdout": redact_embedded_credentials(result.stdout) or "",
        "stderr": redact_embedded_credentials(result.stderr) or "",
    }


def ensure_clean_origin(target_dir: Path, repo_url: str) -> None:
    """Keep origin as a public URL; fetch/clone pass the token separately."""
    clean = strip_git_url_userinfo(repo_url) or repo_url
    if not clean or not (target_dir / ".git").exists():
        return
    _run_git(["git", "-C", str(target_dir), "remote", "set-url", "origin", clean], timeout=10)


def _porcelain_status(target_dir: Path) -> str:
    status = _run_git(["git", "-C", str(target_dir), "status", "--porcelain"], timeout=20)
    if status.returncode != 0:
        raise RepoSyncError(status.stderr.strip() or "git status failed")
    dirty = (status.stdout or "").strip()
    if dirty:
        _cleanup_explorer_artifacts(target_dir)
        status = _run_git(["git", "-C", str(target_dir), "status", "--porcelain"], timeout=20)
        if status.returncode != 0:
            raise RepoSyncError(status.stderr.strip() or "git status failed")
        dirty = (status.stdout or "").strip()
    return dirty


def _tracked_dirty_names(dirty: str) -> list[str]:
    names: list[str] = []
    for line in dirty.splitlines():
        raw = line.rstrip()
        if not raw or raw.startswith("??") or raw.startswith("!!") or raw.startswith("##"):
            continue
        names.append(_porcelain_path(raw))
    return [name for name in names if name]


def _untracked_names(dirty: str) -> list[str]:
    names: list[str] = []
    for line in dirty.splitlines():
        raw = line.rstrip()
        if raw.startswith("??") or raw.startswith("!!"):
            name = _porcelain_path(raw)
            if name:
                names.append(name)
    return names


def _porcelain_path(line: str) -> str:
    """Parse a git status --porcelain v1 line into a path."""
    if len(line) >= 4 and line[2] == " ":
        rest = line[3:]
    else:
        parts = line.split(None, 1)
        rest = parts[1] if len(parts) > 1 else line.strip()
    if " -> " in rest:
        rest = rest.split(" -> ", 1)[-1]
    return rest.strip().strip('"')


def _dirty_names_error(names: list[str]) -> RepoSyncError:
    shown = ", ".join(names[:8])
    more = f" (+{len(names) - 8} more)" if len(names) > 8 else ""
    detail = f" ({shown}{more})" if shown else ""
    return RepoSyncError(
        "tracked files have uncommitted local edits; commit or reset them before "
        f"pulling remote{detail}"
    )


def _head_tree_paths(target_dir: Path) -> set[str]:
    listed = _run_git(
        ["git", "-C", str(target_dir), "ls-tree", "-r", "--name-only", "HEAD"],
        timeout=20,
    )
    if listed.returncode != 0:
        return set()
    return {line.strip() for line in (listed.stdout or "").splitlines() if line.strip()}


def _collides_with_tree(name: str, tree: set[str]) -> bool:
    prefix = name.rstrip("/")
    if not prefix:
        return False
    if prefix in tree:
        return True
    folder = prefix + "/"
    return any(path.startswith(folder) for path in tree)


def _blocking_edit_names(target_dir: Path) -> list[str]:
    """Local edits that a pull would overwrite.

    Newer Git can report a modified tracked file as untracked during checkout
    (``would be overwritten by checkout``) while ``status`` only shows ``??``.
    Those paths still belong to HEAD, so they block a sync the same way.
    """
    dirty = _porcelain_status(target_dir)
    names = _tracked_dirty_names(dirty)
    seen = set(names)
    tree = _head_tree_paths(target_dir)
    for name in _untracked_names(dirty):
        if name not in seen and _collides_with_tree(name, tree):
            names.append(name)
            seen.add(name)
    others = _run_git(
        ["git", "-C", str(target_dir), "ls-files", "-o", "--exclude-standard"],
        timeout=20,
    )
    if others.returncode == 0:
        for line in (others.stdout or "").splitlines():
            name = line.strip()
            if name and name not in seen and _collides_with_tree(name, tree):
                names.append(name)
                seen.add(name)
    diff = _run_git(
        ["git", "-C", str(target_dir), "diff-files", "--name-only"],
        timeout=20,
    )
    if diff.returncode == 0:
        for line in (diff.stdout or "").splitlines():
            name = line.strip()
            if name and name not in seen:
                names.append(name)
                seen.add(name)
    return names


def _overwrite_names(message: str) -> list[str]:
    names: list[str] = []
    for line in message.splitlines():
        stripped = line.strip()
        if (
            not stripped
            or stripped.startswith("error:")
            or stripped.startswith("Please ")
            or stripped == "Aborting"
        ):
            continue
        names.append(stripped)
    return names


def _restore_colliding_untracked(target_dir: Path) -> None:
    """Put committed content back over untracked files that occupy tracked paths."""
    dirty = _porcelain_status(target_dir)
    tree = _head_tree_paths(target_dir)
    collisions = [name for name in _untracked_names(dirty) if _collides_with_tree(name, tree)]
    others = _run_git(
        ["git", "-C", str(target_dir), "ls-files", "-o", "--exclude-standard"],
        timeout=20,
    )
    if others.returncode == 0:
        seen = set(collisions)
        for line in (others.stdout or "").splitlines():
            name = line.strip()
            if name and name not in seen and _collides_with_tree(name, tree):
                collisions.append(name)
                seen.add(name)
    if not collisions:
        return
    restored = _run_git(
        ["git", "-C", str(target_dir), "checkout", "HEAD", "--", *collisions],
        timeout=60,
    )
    if restored.returncode != 0:
        raise RepoSyncError((restored.stderr or restored.stdout or "git checkout failed").strip())


def sync_repo(
    *,
    repo_url: str,
    token: str | None,
    branch: str,
    target_dir: Path,
    discard_local: bool = False,
) -> dict:
    if not (target_dir / ".git").exists():
        raise RepoSyncError(f"repo is not initialized at {target_dir}")

    ensure_clean_origin(target_dir, repo_url)
    if discard_local:
        reset = _run_git(["git", "-C", str(target_dir), "reset", "--hard", "HEAD"], timeout=60)
        if reset.returncode != 0:
            raise RepoSyncError((reset.stderr or reset.stdout or "git reset failed").strip())
        _restore_colliding_untracked(target_dir)
    else:
        blocking = _blocking_edit_names(target_dir)
        if blocking:
            raise _dirty_names_error(blocking)

    resolved_branch = (branch or "").strip() or detect_default_branch(repo_url=repo_url, token=token)
    auth_url = build_auth_url(repo_url, token)
    steps = [
        [
            "git",
            "-C",
            str(target_dir),
            "fetch",
            auth_url,
            f"+refs/heads/{resolved_branch}:refs/remotes/origin/{resolved_branch}",
        ],
        ["git", "-C", str(target_dir), "checkout", resolved_branch],
        ["git", "-C", str(target_dir), "reset", "--hard", "FETCH_HEAD"],
    ]
    all_out: list[str] = []
    all_err: list[str] = []
    for cmd in steps:
        r = _run_git(cmd, timeout=120)
        all_out.append(r.stdout or "")
        all_err.append(r.stderr or "")
        if r.returncode != 0:
            message = (r.stderr or r.stdout or "git sync failed").strip()
            if "would be overwritten" in message:
                if discard_local and cmd[3] == "checkout":
                    forced = _run_git(
                        ["git", "-C", str(target_dir), "checkout", "-f", resolved_branch],
                        timeout=120,
                    )
                    all_out.append(forced.stdout or "")
                    all_err.append(forced.stderr or "")
                    if forced.returncode == 0:
                        continue
                    message = (forced.stderr or forced.stdout or message).strip()
                names = _overwrite_names(message) or _blocking_edit_names(target_dir)
                raise _dirty_names_error(names)
            raise RepoSyncError(message)

    ensure_clean_origin(target_dir, repo_url)
    return {
        "status": "synced",
        "path": str(target_dir),
        "branch": resolved_branch,
        "stdout": redact_embedded_credentials("".join(all_out)) or "",
        "stderr": redact_embedded_credentials("".join(all_err)) or "",
    }


def sync_repo_and_roles(
    *,
    repo_url: str,
    token: str | None,
    branch: str,
    target_dir: Path,
    discard_local: bool = False,
) -> dict:
    """Fetch/reset from remote, then install Galaxy roles. Untracked files are kept."""
    synced = sync_repo(
        repo_url=repo_url,
        token=token,
        branch=branch,
        target_dir=target_dir,
        discard_local=discard_local,
    )
    roles = run_role_sync(target_dir, token=token)
    return {
        "status": "ok" if roles["returncode"] == 0 else "failed",
        "path": str(target_dir),
        "branch": synced.get("branch"),
        "sync_status": synced["status"],
        "role_sync_status": roles["status"],
        "stdout": f"{synced.get('stdout', '')}\n{roles.get('stdout', '')}".strip(),
        "stderr": f"{synced.get('stderr', '')}\n{roles.get('stderr', '')}".strip(),
    }
