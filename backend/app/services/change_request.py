from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from app.security.paths import PathTraversalError, resolve_under
from app.services.pending_edits import PendingEdit, get_edit, list_edits, pop_edit
from app.services.repository_sync import build_auth_url


class ChangeRequestError(ValueError):
    pass


def restore_edit(repo: Path, token: str, *, relative_path: str | None = None) -> dict[str, str]:
    pending = pop_edit(token)
    if pending is None:
        # The snapshot is gone after a failed merge request. Put the named
        # inventory file back to the committed copy so discard still works.
        if relative_path and relative_path.strip():
            restored = _restore_committed_file(repo, relative_path.strip())
            return {"file": restored, "status": "reverted"}
        raise ChangeRequestError("edit expired; save the change again")
    _restore_pending(repo, pending)
    return {"file": pending.relative_path, "status": "reverted"}


def open_merge_request(
    repo: Path,
    token: str,
    *,
    variable: str,
    branch: str,
    comment: str,
    author_name: str,
    author_email: str,
    access_token: str | None = None,
) -> dict[str, str]:
    """Commit the pending inventory edit on a new branch and open a merge request.

    The commit, push, and GitLab merge request use the signed-in person's
    account. The checked-out branch is restored afterwards so the edit does
    not stay on the current branch.
    """
    feature = _validate_branch(branch)
    message = _validate_comment(comment)
    title = next((line.strip() for line in message.splitlines() if line.strip()), message)[:240]
    author, email = _git_identity(author_name, author_email)

    pending = get_edit(token)
    if pending is None:
        raise ChangeRequestError("edit expired; save the change again")
    if not (repo / ".git").exists():
        raise ChangeRequestError("repository is not a git checkout")
    if not pending.files:
        raise ChangeRequestError("edited file is missing")

    relative = pending.relative_path
    wanted = {snap.relative_path for snap in pending.files}
    states = _current_states(repo, pending)
    parked = _park_other_edits(repo, token, wanted)
    original = ""
    try:
        _reject_unrelated_changes(repo, wanted)
        original = _git_text(repo, ["rev-parse", "--abbrev-ref", "HEAD"]) or "HEAD"
        default_branch = _default_branch(repo)
        if feature in {original, default_branch, f"origin/{default_branch}"}:
            raise ChangeRequestError("choose a new branch name")

        push_url = _push_url(repo, access_token)
        base = _base_ref(repo, default_branch, push_url, access_token)
        _restore_pending(repo, pending)
        checkout = _git(repo, ["checkout", "-B", feature, base])
        if checkout.returncode != 0:
            _return_states(repo, original, states)
            raise ChangeRequestError(_public_detail(checkout, access_token) or "could not create branch")

        conflicts = _apply_onto_base(pending, states)
        if conflicts:
            _abort_branch(repo, original, feature, states)
            raise ChangeRequestError(
                f"{', '.join(conflicts)} changed in {default_branch} since your edit. "
                "Sync the repository and make the change again."
            )
        add = _git(repo, ["add", "-A", "--", *sorted(wanted)])
        if add.returncode != 0:
            _abort_branch(repo, original, feature, states)
            raise ChangeRequestError(_public_detail(add, access_token) or "could not stage the variable file")
        commit = _git(
            repo,
            [
                "-c",
                f"user.name={author}",
                "-c",
                f"user.email={email}",
                "commit",
                "-m",
                message,
            ],
        )
        if commit.returncode != 0:
            _abort_branch(repo, original, feature, states)
            raise ChangeRequestError(_public_detail(commit, access_token) or "could not commit the variable")

        push = _git(repo, ["push", push_url, f"HEAD:refs/heads/{feature}"])
        if push.returncode != 0 or not _remote_has_branch(repo, push_url, feature):
            _abort_branch(repo, original, feature, states)
            detail = _public_detail(push, access_token) or "git push did not create the remote branch"
            raise ChangeRequestError(detail)

        try:
            opened = _open_gitlab_mr(
                repo,
                source_branch=feature,
                target_branch=default_branch,
                title=title,
                description=message,
                access_token=access_token,
            )
        except Exception as exc:
            # Leave the checkout on the previous branch with the edit still
            # uncommitted, and keep the snapshot so Discard can undo it.
            if original:
                _git(repo, ["checkout", "--force", original])
            _apply_states(states)
            detail = _redact(str(exc), access_token)
            raise ChangeRequestError(
                f"branch {feature} was pushed, but opening the merge request failed: {detail} "
                "The local edit is still in the checkout; discard it or try again."
            ) from exc

        back = _git(repo, ["checkout", original])
        if back.returncode != 0:
            raise ChangeRequestError(_git_detail(back) or "merge request opened, but checkout back failed")
        pop_edit(token)
        return {
            "status": "opened",
            "branch": feature,
            "target_branch": default_branch,
            "file": relative,
            "variable": variable,
            "web_url": str(opened.get("web_url") or ""),
        }
    finally:
        if original:
            _git(repo, ["checkout", original])
        _apply_states(parked)


def _current_states(repo: Path, pending: PendingEdit) -> list[tuple[Path, str | None]]:
    states: list[tuple[Path, str | None]] = []
    for snap in pending.files:
        path = resolve_under(repo, snap.relative_path)
        states.append((path, path.read_text(encoding="utf-8") if path.is_file() else None))
    return states


def _apply_onto_base(pending: PendingEdit, states: list[tuple[Path, str | None]]) -> list[str]:
    """Replay only Lens's edit on top of the checked-out base; return files that conflict."""
    import tempfile

    conflicts: list[str] = []
    for snap, (path, ours) in zip(pending.files, states, strict=True):
        ancestor = snap.previous_text
        theirs = path.read_text(encoding="utf-8") if path.is_file() else None
        if theirs == ancestor or theirs == ours:
            _write_state(path, ours)
            continue
        if ours is None or ancestor is None or theirs is None:
            conflicts.append(snap.relative_path)
            continue
        with tempfile.TemporaryDirectory(prefix="lens-merge-") as tmp:
            files = []
            for name, text in (("ours", ours), ("base", ancestor), ("theirs", theirs)):
                file = Path(tmp) / name
                file.write_text(text, encoding="utf-8")
                files.append(str(file))
            merged = subprocess.run(
                ["git", "merge-file", "-p", *files],
                capture_output=True,
                text=True,
                check=False,
            )
        if merged.returncode != 0:
            conflicts.append(snap.relative_path)
            continue
        _write_state(path, merged.stdout)
    return conflicts


def _apply_states(states: list[tuple[Path, str | None]]) -> None:
    for path, text in states:
        _write_state(path, text)


def _write_state(path: Path, text: str | None) -> None:
    if text is None:
        if path.is_file():
            path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _restore_committed_file(repo: Path, relative_path: str) -> str:
    if relative_path.startswith("/") or ".." in Path(relative_path).parts:
        raise ChangeRequestError("edit expired; save the change again")
    try:
        path = resolve_under(repo, relative_path)
    except PathTraversalError as exc:
        raise ChangeRequestError("edit expired; save the change again") from exc
    if not (repo / ".git").exists():
        raise ChangeRequestError("edit expired; save the change again")
    branch = _git_text(repo, ["rev-parse", "--abbrev-ref", "HEAD"]) or ""
    if branch.startswith("lens/"):
        default = _default_branch(repo)
        switched = _git(repo, ["checkout", "--force", default])
        if switched.returncode != 0:
            raise ChangeRequestError(_git_detail(switched) or "could not leave the merge-request branch")
        return relative_path
    restored = _git(repo, ["checkout", "HEAD", "--", relative_path])
    if restored.returncode != 0:
        tracked = _git(repo, ["ls-files", "--error-unmatch", "--", relative_path])
        if tracked.returncode != 0 and path.is_file():
            path.unlink()
            return relative_path
        raise ChangeRequestError(_git_detail(restored) or "could not discard the edit")
    return relative_path


def _remote_has_branch(repo: Path, url: str, branch: str) -> bool:
    result = _git(repo, ["ls-remote", "--heads", url, f"refs/heads/{branch}"])
    if result.returncode != 0:
        return False
    return bool((result.stdout or "").strip())


def _restore_pending(repo: Path, pending: PendingEdit) -> None:
    for snap in pending.files:
        _write_state(resolve_under(repo, snap.relative_path), snap.previous_text)


def _park_other_edits(repo: Path, token: str, own_paths: set[str]) -> list[tuple[Path, str | None]]:
    """Move other pending edits aside so this merge request commits only its files."""
    parked: list[tuple[Path, str | None]] = []
    for edit in list_edits():
        if edit.token == token:
            continue
        for snap in edit.files:
            if snap.relative_path in own_paths:
                continue
            path = resolve_under(repo, snap.relative_path)
            parked.append((path, path.read_text(encoding="utf-8") if path.is_file() else None))
            _write_state(path, snap.previous_text)
    return parked


def _return_states(repo: Path, original: str, states: list[tuple[Path, str | None]]) -> None:
    _git(repo, ["checkout", original])
    _apply_states(states)


def _abort_branch(repo: Path, original: str, feature: str, states: list[tuple[Path, str | None]]) -> None:
    _git(repo, ["checkout", original])
    _git(repo, ["branch", "-D", feature])
    _apply_states(states)


def _reject_unrelated_changes(repo: Path, wanted: set[str]) -> None:
    status = _git(repo, ["status", "--porcelain"])
    if status.returncode != 0:
        raise ChangeRequestError("could not read git status")
    others: list[str] = []
    for line in (status.stdout or "").splitlines():
        path = _porcelain_path(line)
        if not path or path in wanted:
            continue
        if line.startswith("??") or line.startswith("!!"):
            continue
        others.append(path)
    if others:
        shown = ", ".join(others[:5])
        raise ChangeRequestError(f"working tree has other uncommitted changes: {shown}")


def _porcelain_path(line: str) -> str:
    if len(line) < 4:
        return ""
    rest = line[3:] if line[2] == " " else line.split(None, 1)[-1]
    if " -> " in rest:
        rest = rest.split(" -> ", 1)[-1]
    return rest.strip().strip('"')


def _default_branch(repo: Path) -> str:
    ref = _git_text(repo, ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
    if ref and ref.startswith("origin/"):
        return ref.split("/", 1)[1]
    for name in ("main", "master"):
        if _git(repo, ["rev-parse", "--verify", "--quiet", name]).returncode == 0:
            return name
    current = _git_text(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
    return current or "main"


def _base_ref(repo: Path, default_branch: str, fetch_url: str, access_token: str | None = None) -> str:
    """Base the branch on the remote tip so the MR never reverts teammates' commits."""
    remote = f"origin/{default_branch}"
    fetched = _git(
        repo,
        ["fetch", fetch_url, f"+refs/heads/{default_branch}:refs/remotes/{remote}"],
    )
    if fetched.returncode != 0:
        detail = _public_detail(fetched, access_token)
        raise ChangeRequestError(f"could not fetch the latest {default_branch} from GitLab: {detail}")
    return remote


def _push_url(repo: Path, access_token: str | None) -> str:
    remote = _git_text(repo, ["remote", "get-url", "origin"]) or _git_text(repo, ["config", "--get", "remote.origin.url"])
    if not remote:
        raise ChangeRequestError("no origin remote to push a merge request")
    https = _as_https(remote)
    if https and (https.startswith("http://") or https.startswith("https://")):
        if not access_token:
            raise ChangeRequestError("sign in with GitLab to open this merge request from your account")
        return build_auth_url(https, access_token)
    if remote.startswith("/") or remote.startswith("file:"):
        return remote
    raise ChangeRequestError("origin remote cannot be pushed with your GitLab account")


def _as_https(remote: str) -> str | None:
    text = remote.strip()
    if text.startswith("http://") or text.startswith("https://"):
        return text
    ssh = re.match(r"^git@([^:]+):(.+)$", text)
    if ssh:
        return f"https://{ssh.group(1)}/{ssh.group(2)}"
    ssh_url = re.match(r"^ssh://git@([^/]+)/(.+)$", text)
    if ssh_url:
        return f"https://{ssh_url.group(1)}/{ssh_url.group(2)}"
    return None


def _open_gitlab_mr(
    repo: Path,
    *,
    source_branch: str,
    target_branch: str,
    title: str,
    description: str,
    access_token: str | None,
) -> dict[str, str]:
    if not access_token:
        raise ChangeRequestError("sign in with GitLab to open this merge request from your account")
    remote = _git_text(repo, ["remote", "get-url", "origin"]) or ""
    https = _as_https(remote) or remote
    parts = urlsplit(https if "://" in https else f"https://{https}")
    base = f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""
    if not base:
        raise ChangeRequestError("could not determine GitLab host from origin")
    from app.git.gitlab import GitLabProvider

    provider = GitLabProvider(base_url=base, token=access_token)
    opened = provider.create_merge_request(
        https,
        source_branch=source_branch,
        target_branch=target_branch,
        title=title,
        description=description,
    )
    return {"web_url": str(opened.get("web_url") or "")}


_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,80}$")


def _validate_branch(name: str) -> str:
    branch = name.strip()
    if (
        not _BRANCH_RE.fullmatch(branch)
        or ".." in branch
        or "//" in branch
        or branch.endswith("/")
        or branch.endswith(".")
        or branch.endswith(".lock")
        or "@{" in branch
    ):
        raise ChangeRequestError("invalid branch name")
    return branch


def _validate_comment(text: str) -> str:
    comment = text.replace("\r", "").strip()
    if not comment or len(comment) > 4000 or "\x00" in comment:
        raise ChangeRequestError("comment is required")
    return comment


def _git_identity(name: str, email: str) -> tuple[str, str]:
    safe_name = " ".join(name.replace("\n", " ").replace("\r", " ").split())[:120] or "Ansible Lens"
    safe_email = email.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", safe_email):
        safe_email = "lens@localhost"
    return safe_name, safe_email


def _git(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        env=env,
    )


def _git_text(repo: Path, args: list[str]) -> str | None:
    result = _git(repo, args)
    if result.returncode != 0:
        return None
    text = (result.stdout or "").strip()
    return text or None


def _git_detail(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stderr or result.stdout or "").strip()


def _redact(text: str, secret: str | None) -> str:
    if secret:
        text = text.replace(secret, "***")
    return re.sub(r"(oauth2|x-access-token):[^@\s]+@", r"\1:***@", text)


def _public_detail(result: subprocess.CompletedProcess[str], secret: str | None) -> str:
    return _redact(_git_detail(result), secret)

