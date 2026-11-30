from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from app.domain.models import CollectionRequirement, RoleRequirement
from app.indexing.git_state import role_short_name
from app.security.paths import resolve_under


def parse_requirements(repo_path: Path, relative: str = "requirements.yml") -> tuple[list[RoleRequirement], list[CollectionRequirement]]:
    path = resolve_under(repo_path, relative)
    if not path.is_file():
        return [], []

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    roles_raw = data.get("roles") or []
    collections_raw = data.get("collections") or []

    roles: list[RoleRequirement] = []
    for entry in roles_raw:
        roles.append(_parse_role_entry(entry))

    collections: list[CollectionRequirement] = []
    for entry in collections_raw:
        if isinstance(entry, str):
            collections.append(CollectionRequirement(name=entry, version=None))
        elif isinstance(entry, dict):
            collections.append(
                CollectionRequirement(
                    name=str(entry.get("name") or entry.get("src") or ""),
                    version=_as_str(entry.get("version")),
                )
            )
    return roles, collections


_ROLE_MARKERS = ("tasks", "defaults", "meta", "handlers", "vars", "templates", "files")


def _parse_role_entry(entry: Any) -> RoleRequirement:
    if isinstance(entry, str):
        name = installed_role_name(entry)
        return RoleRequirement(name=name, short=_short(name), src=entry, version=None)

    if not isinstance(entry, dict):
        raise ValueError(f"unsupported requirements role entry: {entry!r}")

    src = _as_str(entry.get("src") or entry.get("name") or "") or ""
    name = _as_str(entry.get("name")) or installed_role_name(src)
    return RoleRequirement(
        name=name,
        short=_short(name),
        src=src or name,
        version=_as_str(entry.get("version")),
        scm=_as_str(entry.get("scm")),
    )


def installed_role_name(src: str) -> str:
    """Directory name ansible-galaxy installs a role under when `name` is not given."""
    src = src.strip()
    if "://" in src or src.startswith("git@") or src.endswith(".git") or "/" in src:
        base = src.split(",", 1)[0].rstrip("/").split("/")[-1].split(":")[-1]
        return base.removesuffix(".git").removesuffix(".tar.gz")
    return src


def _short(name: str) -> str:
    # Galaxy ids (namespace.role) are matched verbatim; repo-style names drop the ansible-role- prefix.
    if "." in name and not name.startswith("ansible-role-"):
        return name
    return role_short_name(name)


def discover_local_roles(repo_path: Path, known: list[RoleRequirement]) -> list[RoleRequirement]:
    """Roles kept in the repository's roles/ directory and not listed in requirements."""
    roles_dir = repo_path / "roles"
    if not roles_dir.is_dir():
        return []
    taken = {r.short for r in known} | {r.name for r in known}
    found: list[RoleRequirement] = []
    for role_dir in sorted(roles_dir.iterdir()):
        if not role_dir.is_dir() or role_dir.name.startswith("."):
            continue
        if not any((role_dir / marker).is_dir() for marker in _ROLE_MARKERS):
            continue
        name = role_dir.name
        if name in taken or _short(name) in taken:
            continue
        found.append(
            RoleRequirement(name=name, short=_short(name), src=f"roles/{name}", version=None, local=True)
        )
    return found


def _as_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)
