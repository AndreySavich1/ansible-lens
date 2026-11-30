from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from app.domain.models import PlaybookRecord
from app.security.paths import safe_relpath


def discover_playbooks(repo_path: Path, project: str, playbooks_dir: Path) -> list[PlaybookRecord]:
    if not playbooks_dir.is_dir():
        return []

    records: list[PlaybookRecord] = []
    for path in sorted(playbooks_dir.rglob("*.yml")):
        records.extend(_parse_playbook_file(repo_path, project, path))
    for path in sorted(playbooks_dir.rglob("*.yaml")):
        if path.suffix == ".yml":
            continue
        records.extend(_parse_playbook_file(repo_path, project, path))
    return records


def _parse_playbook_file(repo_path: Path, project: str, path: Path) -> list[PlaybookRecord]:
    rel = safe_relpath(repo_path, path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return [
            PlaybookRecord(path=rel, project=project, name=None, hosts_pattern=None, roles=[]),
        ]

    if not isinstance(data, list):
        return [
            PlaybookRecord(path=rel, project=project, name=path.stem, hosts_pattern=None, roles=[]),
        ]

    # One API record per file, roles aggregated across plays
    roles: list[str] = []
    play_name: str | None = None
    hosts_pattern: str | None = None
    for play in data:
        if not isinstance(play, dict):
            continue
        if play_name is None and play.get("name"):
            play_name = str(play["name"])
        if hosts_pattern is None and play.get("hosts") is not None:
            hosts_pattern = str(play["hosts"])
        for role in _extract_roles(play.get("roles") or []):
            if role not in roles:
                roles.append(role)
        for role in _extract_roles_from_tasks(play.get("tasks") or []):
            if role not in roles:
                roles.append(role)
        for role in _extract_roles_from_tasks(play.get("pre_tasks") or []):
            if role not in roles:
                roles.append(role)
        for role in _extract_roles_from_tasks(play.get("post_tasks") or []):
            if role not in roles:
                roles.append(role)

    return [
        PlaybookRecord(
            path=rel,
            project=project,
            name=play_name or path.stem,
            hosts_pattern=hosts_pattern,
            roles=roles,
        )
    ]


def _extract_roles(entries: Any) -> list[str]:
    roles: list[str] = []
    if not isinstance(entries, list):
        return roles
    for entry in entries:
        name = _role_name(entry)
        if name:
            roles.append(name)
    return roles


def _extract_roles_from_tasks(tasks: Any) -> list[str]:
    roles: list[str] = []
    if not isinstance(tasks, list):
        return roles
    for task in tasks:
        if not isinstance(task, dict):
            continue
        for key in ("include_role", "import_role"):
            if key in task:
                name = _role_name(task[key])
                if name:
                    roles.append(name)
    return roles


def _role_name(entry: Any) -> str | None:
    if isinstance(entry, str):
        return entry.strip() or None
    if isinstance(entry, dict):
        raw = entry.get("role") or entry.get("name")
        if raw:
            return str(raw).strip() or None
    return None
