from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.indexing.inventory import discover_inventory_path

_INVENTORY_HOST_FILES = (
    "hosts.yml",
    "hosts.yaml",
    "inventory.yml",
    "inventory.yaml",
    "hosts.ini",
    "hosts",
    "inventory.ini",
)


@dataclass(frozen=True)
class ProjectLayout:
    id: str
    inventory_dir: Path | None
    playbooks_dir: Path | None


@dataclass(frozen=True)
class RepoLayout:
    projects: list[ProjectLayout]
    requirements_rel: str | None


def find_requirements_rel(repo_path: Path) -> str | None:
    for rel in (
        "requirements.yml",
        "requirements.yaml",
        "ansible-galaxy/requirements.yml",
        "ansible-galaxy/requirements.yaml",
        "roles/requirements.yml",
        "roles/requirements.yaml",
    ):
        if (repo_path / rel).is_file():
            return rel
    return None


def detect_repo_layout(repo_path: Path) -> RepoLayout:
    """Detect multi-project (inventories/<P>/) or flat (inventory/) layouts.

    Multi-project IDs come only from inventories/<P>/ that contain a real hosts
    inventory file. Playbook-only folders (e.g. playbooks/common) are not projects.
    Optional allowlist: .ansible-lens/projects.yml
    """
    root = repo_path
    requirements_rel = find_requirements_rel(root)

    inventories_root = root / "inventories"
    inventory_flat = root / "inventory"
    playbooks_root = root / "playbooks"
    has_flat_inventory = (
        inventory_flat.is_dir() and discover_inventory_path(inventory_flat) is not None
    )

    multi_ids = _discover_multi_project_ids(inventories_root)
    multi_ids = _apply_projects_allowlist(root, multi_ids)
    if multi_ids and _is_genuine_multi_project(
        multi_ids,
        playbooks_root,
        has_flat_inventory=has_flat_inventory,
    ):
        projects = [
            ProjectLayout(
                id=project_id,
                inventory_dir=(inventories_root / project_id)
                if (inventories_root / project_id).is_dir()
                else None,
                playbooks_dir=(playbooks_root / project_id)
                if (playbooks_root / project_id).is_dir()
                else None,
            )
            for project_id in multi_ids
        ]
        return RepoLayout(projects=projects, requirements_rel=requirements_rel)

    flat_inv = _pick_flat_inventory_dir(inventories_root, inventory_flat)
    flat_pb = _pick_flat_playbooks_dir(playbooks_root)
    if flat_inv is None and flat_pb is None:
        return RepoLayout(projects=[], requirements_rel=requirements_rel)

    return RepoLayout(
        projects=[ProjectLayout(id="default", inventory_dir=flat_inv, playbooks_dir=flat_pb)],
        requirements_rel=requirements_rel,
    )


def _discover_multi_project_ids(inventories_root: Path) -> list[str]:
    """Only inventories/<name>/ with an actual hosts/inventory file become projects."""
    names: set[str] = set()
    if not inventories_root.is_dir():
        return []
    for path in inventories_root.iterdir():
        if path.is_dir() and not path.name.startswith(".") and _has_inventory_hosts_file(path):
            names.add(path.name)
    return sorted(names)


def _apply_projects_allowlist(repo_path: Path, project_ids: list[str]) -> list[str]:
    """If .ansible-lens/projects.yml lists projects, keep only that intersection."""
    allowed = _load_projects_allowlist(repo_path)
    if allowed is None:
        return project_ids
    allow = set(allowed)
    return [pid for pid in project_ids if pid in allow]


def _load_projects_allowlist(repo_path: Path) -> list[str] | None:
    config_path = repo_path / ".ansible-lens" / "projects.yml"
    if not config_path.is_file():
        return None
    try:
        payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    if payload is None:
        return None
    raw: Any
    if isinstance(payload, dict):
        raw = payload.get("projects", payload.get("include"))
    else:
        raw = payload
    if not isinstance(raw, list):
        return None
    names = [str(item).strip() for item in raw if str(item).strip()]
    return names or None


def _is_genuine_multi_project(
    multi_ids: list[str],
    playbooks_root: Path,
    *,
    has_flat_inventory: bool,
) -> bool:
    """Do not let a UI-created inventories/default overlay hide a tracked inventory/ tree."""
    if not multi_ids:
        return False
    if not has_flat_inventory:
        return True
    if len(multi_ids) >= 2:
        return True
    only = multi_ids[0]
    nested = playbooks_root / only
    return nested.is_dir() and _has_playbook_files(nested)


def _has_inventory_hosts_file(path: Path) -> bool:
    return any((path / name).is_file() for name in _INVENTORY_HOST_FILES)


def _looks_like_project_inventory(path: Path) -> bool:
    """Kept for callers/tests; prefer _has_inventory_hosts_file for project discovery."""
    if _has_inventory_hosts_file(path):
        return True
    markers = ("group_vars", "host_vars")
    if any((path / name).exists() for name in markers):
        return True
    discovered = discover_inventory_path(path)
    return discovered is not None and discovered != path


def _has_playbook_files(path: Path) -> bool:
    return any(path.glob("*.yml")) or any(path.glob("*.yaml")) or any(
        p.suffix in {".yml", ".yaml"} for p in path.rglob("*") if p.is_file()
    )


def _pick_flat_inventory_dir(inventories_root: Path, inventory_flat: Path) -> Path | None:
    for candidate in (inventory_flat, inventories_root):
        if candidate.is_dir() and discover_inventory_path(candidate) is not None:
            return candidate
    return None


def _pick_flat_playbooks_dir(playbooks_root: Path) -> Path | None:
    if not playbooks_root.is_dir():
        return None
    if any(playbooks_root.glob("*.yml")) or any(playbooks_root.glob("*.yaml")):
        return playbooks_root
    return None
