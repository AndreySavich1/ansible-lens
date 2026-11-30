from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from app.domain.models import ProjectRecord, RepositoryIndex
from app.indexing.git_state import read_git_state, role_short_name
from app.domain.models import VariableOccurrence
from app.indexing.inventory import ParsedInventory, discover_inventory_path, parse_inventory_full
from app.security.redaction import is_vault_value, looks_like_secret_key
from app.indexing.layout import detect_repo_layout
from app.indexing.playbooks import discover_playbooks
from app.indexing.requirements import discover_local_roles, parse_requirements
from app.indexing.environments import build_environment_catalog
from app.indexing.variables import collect_project_variables, collect_role_defaults
from app.security.paths import PathTraversalError, resolve_under

logger = logging.getLogger(__name__)


def scan_repository(repo_path: Path | str) -> RepositoryIndex:
    root = Path(repo_path).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"ansible infra path does not exist: {root}")

    git = read_git_state(root)
    index = RepositoryIndex(git=git, indexed_at=datetime.now(timezone.utc).isoformat())

    layout = detect_repo_layout(root)
    roles, collections = parse_requirements(root, layout.requirements_rel or "requirements.yml")
    roles = roles + discover_local_roles(root, roles)
    index.roles = roles
    index.collections = collections
    role_shorts = {r.short: r.name for r in roles}

    for project in layout.projects:
        project_id = project.id
        inv_dir = project.inventory_dir
        pb_dir = project.playbooks_dir
        inv_path = discover_inventory_path(inv_dir) if inv_dir and inv_dir.is_dir() else None
        inventory_rel = (
            str(inv_dir.relative_to(root)).replace("\\", "/") if inv_dir and inv_dir.is_dir() else ""
        )
        playbooks_rel = (
            str(pb_dir.relative_to(root)).replace("\\", "/") if pb_dir and pb_dir.is_dir() else ""
        )

        hosts: dict = {}
        groups: dict = {}
        playbooks: list = []
        index_error = ""
        try:
            variables = []
            if inv_path is not None:
                parsed = parse_inventory_full(root, project_id, inv_path)
                hosts, groups = parsed.hosts, parsed.groups
                variables.extend(_inventory_variables(project_id, parsed))
            playbooks = discover_playbooks(root, project_id, pb_dir) if pb_dir and pb_dir.is_dir() else []
            _attach_roles_to_hosts(hosts, groups, playbooks, role_shorts)
            if inv_dir and inv_dir.is_dir():
                variables.extend(collect_project_variables(root, project_id, inv_dir))
            variables.extend(collect_role_defaults(root, project_id))
        except Exception as exc:
            logger.warning("indexing project %s failed: %s", project_id, exc)
            source = str(inv_path.relative_to(root)) if inv_path is not None else project_id
            index_error = f"{source}: {exc}"
            hosts, groups, playbooks, variables = {}, {}, [], []

        index.playbooks.extend(playbooks)
        for host in hosts.values():
            index.hosts[(project_id, host.name)] = host
        for group in groups.values():
            index.groups[(project_id, group.name)] = group
        index.variables.extend(variables)

        index.projects[project_id] = ProjectRecord(
            id=project_id,
            inventory_path=inventory_rel,
            playbooks_path=playbooks_rel,
            description=_project_description(project_id),
            host_count=len(hosts),
            group_count=len(groups),
            playbook_count=len(playbooks),
            index_error=index_error,
        )

    index.environment_catalog = build_environment_catalog(root, index)
    return index


def assert_project_path(repo_path: Path, relative: str) -> Path:
    try:
        return resolve_under(repo_path, relative)
    except PathTraversalError as exc:
        raise ValueError(str(exc)) from exc


def _inventory_variables(project: str, parsed: ParsedInventory) -> list[VariableOccurrence]:
    """Group and `all` vars written inside the inventory file itself."""
    for host in parsed.hosts.values():
        host.inventory_source = parsed.source
    scoped = [("all", "all", parsed.all_vars)]
    scoped += [("group", name, group.variables) for name, group in parsed.groups.items()]
    found: list[VariableOccurrence] = []
    for scope, ref, values in scoped:
        for key, value in values.items():
            found.append(
                VariableOccurrence(
                    name=key,
                    project=project,
                    value=value,
                    file=parsed.source,
                    line=parsed.lines.get((ref, key)),
                    scope=scope,
                    scope_ref=ref,
                    is_secret=looks_like_secret_key(key) or is_vault_value(value),
                    from_inventory=True,
                )
            )
    return found


def _project_description(project_id: str) -> str:
    if project_id == "default":
        return "Default Ansible project"
    return f"Ansible project {project_id}"


def _attach_roles_to_hosts(hosts: dict, groups: dict, playbooks: list, role_shorts: dict[str, str]) -> None:
    for playbook in playbooks:
        pattern = playbook.hosts_pattern or ""
        target_hosts = _resolve_hosts_pattern(pattern, hosts, groups)
        short_roles = [role_short_name(r) for r in playbook.roles]
        for host_name in target_hosts:
            host = hosts.get(host_name)
            if not host:
                continue
            if playbook.path not in host.playbooks:
                host.playbooks.append(playbook.path)
            for short in short_roles:
                if short not in host.roles:
                    host.roles.append(short)
                _ = role_shorts.get(short, short)


def _resolve_hosts_pattern(pattern: str, hosts: dict, groups: dict) -> list[str]:
    if not pattern or pattern.strip() == "all":
        return list(hosts.keys())

    names: set[str] = set()
    tokens = []
    for chunk in pattern.replace(",", ":").split(":"):
        token = chunk.strip()
        if token:
            tokens.append(token)

    for token in tokens:
        if token in groups:
            names.update(groups[token].hosts)
        elif token in hosts:
            names.add(token)
    return sorted(names)
