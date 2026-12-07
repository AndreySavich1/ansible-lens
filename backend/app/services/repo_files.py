from __future__ import annotations

import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from app.indexing.git_state import read_git_state
from app.security.paths import PathTraversalError, resolve_under, safe_relpath
from app.security.redaction import redact_log_text
from app.services.vault_config import maybe_decrypt_file_content

SKIP_DIR_NAMES = {
    ".git",
    "__pycache__",
    ".venv",
    "node_modules",
    ".pytest_cache",
    "collections",
}
MAX_FILE_BYTES = 256 * 1024
MAX_DIR_ENTRIES = 400
TEXT_SUFFIXES = {
    ".yml",
    ".yaml",
    ".ini",
    ".cfg",
    ".conf",
    ".md",
    ".txt",
    ".json",
    ".j2",
    ".toml",
}
TEXT_NAMES = {"hosts", "ansible.cfg", "makefile", "dockerfile", "inventory"}
README_NAMES = ("README.md", "readme.md", "README.rst", "README.txt", "README")
IMAGE_MEDIA = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}
MAX_IMAGE_BYTES = 4 * 1024 * 1024


def inspect_path(repo: Path, relative: str, *, reveal: bool = False) -> dict:
    rel = (relative or "").strip().lstrip("/")
    if rel in {".", "./"}:
        rel = ""
    root = repo.resolve()
    target = root if not rel else resolve_under(root, rel)
    display = safe_relpath(root, target) if target != root else ""
    parent = str(Path(display).parent).replace("\\", "/") if display else None
    if parent == ".":
        parent = ""

    if not target.exists():
        return {
            "path": display,
            "kind": "missing",
            "parent": parent,
            "entries": [],
            "content": None,
            "truncated": False,
            "binary": False,
            "size": 0,
            "git": None,
            "history": [],
            "web_url": None,
            "redacted": False,
        }

    git = read_git_state(root)
    if target.is_dir():
        return {
            "path": display,
            "kind": "dir",
            "parent": parent,
            "entries": _list_dir(root, target),
            "content": None,
            "truncated": False,
            "binary": False,
            "size": 0,
            "git": _git_blob(git.commit, git.author, git.commit_message),
            "history": [],
            "web_url": _web_url(git.remote_url, git.branch, display) if display else git.remote_url,
            "redacted": False,
        }

    raw, truncated, binary, size = _read_file(target)
    content = None
    redacted = False
    vault_decrypted = False
    if not binary:
        display_raw, vault_decrypted = maybe_decrypt_file_content(target, raw) if reveal else (raw, False)
        if vault_decrypted:
            content = display_raw
            redacted = False
        else:
            content = redact_log_text(raw)
            redacted = content != raw
    history = _file_history(root, display)
    latest = history[0] if history else _git_blob(git.commit, git.author, git.commit_message)
    return {
        "path": display,
        "kind": "file",
        "parent": parent if parent is not None else "",
        "entries": [],
        "content": content,
        "truncated": truncated,
        "binary": binary,
        "size": size,
        "git": latest,
        "history": history,
        "web_url": _web_url(git.remote_url, git.branch, display),
        "redacted": redacted,
        "vault_decrypted": vault_decrypted,
    }


def _list_dir(root: Path, directory: Path) -> list[dict]:
    entries: list[dict] = []
    try:
        children = sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError:
        return []
    for child in children:
        if child.name in SKIP_DIR_NAMES or child.name.startswith("."):
            continue
        try:
            rel = safe_relpath(root, child)
        except PathTraversalError:
            continue
        kind = "dir" if child.is_dir() else "file"
        size = child.stat().st_size if kind == "file" else 0
        entries.append({"name": child.name, "path": rel, "kind": kind, "size": size})
        if len(entries) >= MAX_DIR_ENTRIES:
            break
    return entries


def _read_file(path: Path) -> tuple[str, bool, bool, int]:
    size = path.stat().st_size
    suffix = path.suffix.lower()
    name = path.name.lower()
    if size > MAX_FILE_BYTES * 4:
        return "", True, True, size
    try:
        data = path.read_bytes()[: MAX_FILE_BYTES + 1]
    except OSError:
        return "", False, True, size
    truncated = len(data) > MAX_FILE_BYTES
    data = data[:MAX_FILE_BYTES]
    if b"\x00" in data:
        return "", truncated, True, size
    if suffix not in TEXT_SUFFIXES and name not in TEXT_NAMES and suffix != "":
        # still try utf-8 for extensionless text
        if suffix:
            return "", truncated, True, size
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("utf-8", errors="replace")
        return text, truncated, True, size
    return text, truncated, False, size


def _file_history(repo: Path, relative: str) -> list[dict]:
    if not relative or not (repo / ".git").exists():
        return []
    try:
        result = subprocess.run(
            [
                "git",
                "log",
                "-8",
                "--date=short",
                "--pretty=format:%h\t%an\t%ad\t%s",
                "--",
                relative,
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
            timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode != 0 or not result.stdout.strip():
        return []
    out: list[dict] = []
    for line in result.stdout.splitlines():
        parts = line.split("\t", 3)
        if len(parts) < 4:
            continue
        out.append(
            {
                "commit": parts[0],
                "author": parts[1],
                "date": parts[2],
                "message": parts[3],
            }
        )
    return out


def _git_blob(commit: str | None, author: str | None, message: str | None) -> dict | None:
    if not commit and not author and not message:
        return None
    return {"commit": commit, "author": author, "date": None, "message": message}


def _web_url(remote: str | None, branch: str | None, relative: str) -> str | None:
    if not remote or not relative:
        return None
    https = _remote_to_https(remote)
    if not https:
        return None
    host = urlsplit(https).netloc.lower()
    ref = branch or "HEAD"
    if "github.com" in host or "gitea" in host:
        return f"{https}/blob/{ref}/{relative}"
    # GitLab-style
    return f"{https}/-/blob/{ref}/{relative}"


def readme_for_directory(repo: Path, directory: str) -> dict | None:
    """Return the first README in a repository directory, or None."""
    rel = (directory or "").strip().strip("/")
    root = repo.resolve()
    target = root if not rel else resolve_under(root, rel)
    if not target.is_dir():
        return None
    for name in README_NAMES:
        candidate = target / name
        if not candidate.is_file():
            continue
        inspected = inspect_path(repo, safe_relpath(root, candidate), reveal=False)
        content = inspected.get("content")
        if inspected.get("kind") != "file" or not content:
            continue
        return {"path": inspected["path"], "content": content, "directory": rel}
    return None


def readme_for_role(repo: Path, *, name: str, short: str, src: str) -> dict | None:
    """Look for a role README under its source path and the usual roles/ checkout."""
    from app.indexing.requirements import installed_role_name

    dirs: list[str] = []
    source = (src or "").strip().rstrip("/")
    if source and "://" not in source and not source.startswith("git@"):
        dirs.append(source)
    for folder in (name, short, installed_role_name(source) if source else ""):
        if folder:
            dirs.append(f"roles/{folder}")
    seen: set[str] = set()
    for directory in dirs:
        if directory in seen:
            continue
        seen.add(directory)
        try:
            found = readme_for_directory(repo, directory)
        except PathTraversalError:
            continue
        if found:
            return found
    return None


def read_image_bytes(repo: Path, relative: str) -> tuple[bytes, str]:
    """Read a raster or SVG image from the repository. Rejects other file types."""
    rel = (relative or "").strip().lstrip("/")
    if not rel:
        raise ValueError("path required")
    target = resolve_under(repo.resolve(), rel)
    if not target.is_file():
        raise FileNotFoundError(rel)
    media = IMAGE_MEDIA.get(target.suffix.lower())
    if media is None:
        raise ValueError("not an image")
    size = target.stat().st_size
    if size > MAX_IMAGE_BYTES:
        raise ValueError("image too large")
    return target.read_bytes(), media


def _remote_to_https(remote: str) -> str | None:
    remote = remote.strip().removesuffix(".git")
    if remote.startswith("git@"):
        # git@host:group/repo
        host_path = remote[4:]
        if ":" not in host_path:
            return None
        host, path = host_path.split(":", 1)
        return f"https://{host}/{path}"
    if remote.startswith("ssh://git@"):
        rest = remote.removeprefix("ssh://git@")
        return f"https://{rest}"
    if remote.startswith("http://") or remote.startswith("https://"):
        from app.security.redaction import strip_git_url_userinfo

        cleaned = strip_git_url_userinfo(remote) or remote
        parts = urlsplit(cleaned)
        host = parts.netloc.rsplit("@", 1)[-1]
        return f"{parts.scheme}://{host}{parts.path.removesuffix('.git')}"
    return None
