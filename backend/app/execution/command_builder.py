from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.domain.models import RepositoryIndex
from app.security.paths import PathTraversalError, resolve_under, safe_relpath

_UNSAFE = re.compile(r"[;|&`$<>\\\n\r]|\$\(")
_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9_.:@/=+,*-]+$")


class CommandBuildError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class PreviewRequest:
    project: str
    inventory: str | None = None
    playbook: str | None = None
    check: bool = True
    diff: bool = True
    limit: str | None = None
    tags: tuple[str, ...] = ()
    extra_vars: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class BuiltCommand:
    argv: list[str]
    cwd: str
    project: str
    inventory: str
    playbook: str
    check: bool
    diff: bool
    limit: str | None
    tags: list[str]


def build_preview_command(
    repo_path: Path,
    index: RepositoryIndex,
    request: PreviewRequest,
) -> BuiltCommand:
    root = repo_path.resolve()
    if request.project not in index.projects:
        raise CommandBuildError(f"unknown project: {request.project}")

    project = index.projects[request.project]
    inventory_rel = request.inventory or project.inventory_path
    playbook_rel = request.playbook

    if not playbook_rel:
        project_playbooks = [pb.path for pb in index.playbooks if pb.project == request.project]
        if not project_playbooks:
            raise CommandBuildError(f"no playbooks discovered for project {request.project}")
        playbook_rel = project_playbooks[0]

    _assert_safe_relative(inventory_rel, "inventory")
    _assert_safe_relative(playbook_rel, "playbook")

    known_playbooks = {pb.path for pb in index.playbooks if pb.project == request.project}
    if playbook_rel not in known_playbooks:
        raise CommandBuildError(f"playbook not in allowlist for project: {playbook_rel}")

    inv_root = (project.inventory_path or "").rstrip("/")
    pb_root = (project.playbooks_path or "").rstrip("/")
    if inv_root:
        if inventory_rel != inv_root and not inventory_rel.startswith(f"{inv_root}/"):
            raise CommandBuildError("inventory must belong to the selected project")
    elif not inventory_rel:
        raise CommandBuildError("project has no inventory path")
    if pb_root:
        if playbook_rel != pb_root and not playbook_rel.startswith(f"{pb_root}/"):
            raise CommandBuildError("playbook must belong to the selected project")
    else:
        raise CommandBuildError("project has no playbooks path")

    try:
        inventory_path = resolve_under(root, inventory_rel)
        playbook_path = resolve_under(root, playbook_rel)
    except PathTraversalError as exc:
        raise CommandBuildError(str(exc)) from exc

    if not inventory_path.exists():
        raise CommandBuildError(f"inventory path does not exist: {inventory_rel}")
    if not playbook_path.is_file():
        raise CommandBuildError(f"playbook path does not exist: {playbook_rel}")

    limit = _validate_optional_token(request.limit, "limit")
    tags = [_validate_required_token(tag, "tag") for tag in request.tags]
    for item in request.extra_vars:
        _validate_extra_var(item)

    argv = [
        "ansible-playbook",
        "-i",
        inventory_rel,
        playbook_rel,
    ]
    if request.check:
        argv.append("--check")
    if request.diff:
        argv.append("--diff")
    if limit:
        argv.extend(["--limit", limit])
    if tags:
        argv.extend(["--tags", ",".join(tags)])
    for item in request.extra_vars:
        argv.extend(["-e", item])

    # Ensure returned inventory/playbook are normalized relative paths
    inventory_out = safe_relpath(root, inventory_path) if inventory_path.is_file() else inventory_rel
    if inventory_path.is_dir():
        inventory_out = inventory_rel

    return BuiltCommand(
        argv=argv,
        cwd=str(root),
        project=request.project,
        inventory=inventory_out,
        playbook=playbook_rel,
        check=request.check,
        diff=request.diff,
        limit=limit,
        tags=tags,
    )


def _assert_safe_relative(value: str, field: str) -> None:
    if not value or value.startswith("/") or ".." in Path(value).parts:
        raise CommandBuildError(f"invalid {field} path")
    if _UNSAFE.search(value):
        raise CommandBuildError(f"unsafe characters in {field}")


def _validate_optional_token(value: str | None, field: str) -> str | None:
    if value is None or value == "":
        return None
    return _validate_required_token(value, field)


def _validate_required_token(value: str, field: str) -> str:
    if _UNSAFE.search(value) or not _SAFE_TOKEN.match(value):
        raise CommandBuildError(f"invalid {field}: {value!r}")
    return value


def _validate_extra_var(value: str) -> None:
    # Allow key=value only, no shell fragments.
    if "=" not in value or _UNSAFE.search(value):
        raise CommandBuildError(f"invalid extra var: {value!r}")
    key, _ = value.split("=", 1)
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key):
        raise CommandBuildError(f"invalid extra var key: {key!r}")
