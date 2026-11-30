from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

import yaml

from app.domain.models import RepositoryIndex
from app.git.provider import GitProvider
from app.indexing.git_state import role_short_name
from app.security.paths import resolve_under


def role_impact(index: RepositoryIndex, role_key: str) -> dict[str, Any]:
    role = next((r for r in index.roles if r.short == role_key or r.name == role_key), None)
    short = role.short if role else role_short_name(role_key)
    projects: set[str] = set()
    playbooks: list[str] = []
    hosts: list[dict[str, str]] = []
    services: list[str] = []

    for pb in index.playbooks:
        shorts = {role_short_name(r) for r in pb.roles}
        if short in shorts or (role and role.name in pb.roles):
            projects.add(pb.project)
            playbooks.append(pb.path)
            services.append(pb.name or pb.path)

    for (project_id, _), host in index.hosts.items():
        if short in host.roles:
            projects.add(project_id)
            hosts.append({"project": project_id, "host": host.name, "ip": host.ansible_host or ""})

    rollout: list[dict[str, Any]] = []
    for path in sorted(set(playbooks)):
        pb = next((p for p in index.playbooks if p.path == path), None)
        project_id = pb.project if pb else ""
        host_n = 0
        for item in hosts:
            if item["project"] != project_id:
                continue
            host = index.hosts.get((item["project"], item["host"]))
            if host is None:
                continue
            if path in host.playbooks:
                host_n += 1
        if host_n == 0:
            host_n = sum(1 for item in hosts if item["project"] == project_id)
        rollout.append({"project": project_id, "playbook": path, "host_count": host_n})
    rollout.sort(key=lambda item: (item["host_count"], item["project"], item["playbook"]))
    for i, item in enumerate(rollout, start=1):
        item["order"] = i
        item["note"] = "fewer hosts first"

    project_count = len(projects)
    host_count = len(hosts)
    if host_count >= 10 or project_count >= 3:
        risk = "high"
    elif host_count >= 3 or project_count >= 2:
        risk = "medium"
    else:
        risk = "low"

    return {
        "role": role.name if role else short,
        "short": short,
        "version": role.version if role else None,
        "projects": sorted(projects),
        "playbooks": sorted(set(playbooks)),
        "services": sorted(set(services)),
        "hosts": sorted(hosts, key=lambda h: (h["project"], h["host"])),
        "host_count": host_count,
        "risk": risk,
        "rollout": rollout,
    }


def role_versions(index: RepositoryIndex, provider: GitProvider, role_key: str) -> dict[str, Any]:
    role = next((r for r in index.roles if r.short == role_key or r.name == role_key), None)
    if role is None:
        raise KeyError(role_key)
    tags = [] if role.local else provider.list_tags(role.src) or provider.list_tags(role.short)
    latest = tags[0] if tags else role.version
    update_available = bool(latest and role.version and latest != role.version)
    return {
        "name": role.name,
        "short": role.short,
        "src": role.src,
        "current": role.version,
        "latest": latest,
        "update_available": update_available,
        "tags": tags,
    }


def propose_requirements_bump(
    repo_path: Path,
    role_key: str,
    new_version: str,
    *,
    relative: str | None = None,
) -> dict[str, Any]:
    from app.indexing.layout import find_requirements_rel

    relative = relative or find_requirements_rel(repo_path) or "requirements.yml"
    path = resolve_under(repo_path, relative)
    if not path.is_file():
        raise KeyError(f"requirements file not found: {relative}")
    before = path.read_text(encoding="utf-8")
    data = yaml.safe_load(before) or {}
    roles = data.get("roles") or []
    matched = False
    old_version: str | None = None

    for entry in roles:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "")
        src = str(entry.get("src") or "")
        short = role_short_name(name or src)
        if short == role_key or name == role_key or name.endswith(role_key) or short.endswith(role_key):
            old_version = str(entry.get("version")) if entry.get("version") is not None else None
            entry["version"] = new_version
            matched = True
            break

    if not matched:
        raise KeyError(f"role not found in requirements.yml: {role_key}")

    after = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    # Preserve leading --- if present
    if before.lstrip().startswith("---") and not after.lstrip().startswith("---"):
        after = "---\n" + after

    diff = "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"a/{relative}",
            tofile=f"b/{relative}",
        )
    )
    return {
        "role": role_key,
        "from": old_version,
        "to": new_version,
        "file": relative,
        "diff": diff,
        "proposed": after,
        "applied": False,
    }


def apply_requirements_bump(
    repo_path: Path,
    role_key: str,
    new_version: str,
    *,
    relative: str | None = None,
) -> dict[str, Any]:
    proposal = propose_requirements_bump(repo_path, role_key, new_version, relative=relative)
    path = resolve_under(repo_path, proposal["file"])
    path.write_text(proposal["proposed"], encoding="utf-8")
    proposal["applied"] = True
    return proposal
