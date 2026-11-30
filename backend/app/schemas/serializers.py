from __future__ import annotations

from app.config import get_settings
from app.domain.models import RepositoryIndex
from app.indexing.git_state import role_short_name
from app.indexing.environments import host_matches_environment
from app.indexing.store import store
from app.schemas.models import (
    CollectionOut,
    GroupOut,
    HostOut,
    InventoryOut,
    PlaybookOut,
    ProjectDetail,
    ProjectSummary,
    RepositoryState,
    RoleOut,
    EnvironmentOut,
    EnvironmentsOut,
)
from app.security.redaction import redact_value, strip_git_url_userinfo


def to_repository_state(index: RepositoryIndex) -> RepositoryState:
    from pathlib import Path

    from app.config import _DEFAULT_FIXTURE
    from app.services.repository_config import get_repository_settings

    g = index.git
    cfg = get_repository_settings()
    configured = store.is_configured or bool(cfg and cfg.get("path"))
    using_fixture = bool(g.path) and Path(g.path).resolve() == _DEFAULT_FIXTURE.resolve()
    if not configured:
        data_source = "unconfigured"
    elif using_fixture:
        data_source = "fixture"
    else:
        data_source = "live"
    return RepositoryState(
        name=g.name,
        path=g.path,
        branch=g.branch,
        commit=g.commit,
        commit_message=g.commit_message,
        author=g.author,
        dirty=g.dirty,
        remote_url=strip_git_url_userinfo(g.remote_url),
        indexed_at=index.indexed_at,
        project_count=len(index.projects),
        role_count=len(index.roles),
        role_defaults_count=sum(1 for v in index.variables if v.scope == "role-default"),
        data_source=data_source,
        using_fixture=using_fixture,
        configured=configured,
    )


def to_project_summary(index: RepositoryIndex, project_id: str) -> ProjectSummary:
    from app.services.project_meta import project_display

    p = index.projects[project_id]
    display = project_display(project_id, p.description)
    return ProjectSummary(
        id=p.id,
        label=display["label"],
        description=display["description"] or p.description,
        inventory_path=p.inventory_path,
        playbooks_path=p.playbooks_path,
        host_count=p.host_count,
        group_count=p.group_count,
        playbook_count=p.playbook_count,
        index_error=p.index_error,
    )


def to_project_detail(index: RepositoryIndex, project_id: str) -> ProjectDetail:
    base = to_project_summary(index, project_id)
    groups = sorted(g.name for (pid, _), g in index.groups.items() if pid == project_id)
    playbooks = sorted(pb.path for pb in index.playbooks if pb.project == project_id)
    return ProjectDetail(**base.model_dump(), groups=groups, playbooks=playbooks)


def to_host(index: RepositoryIndex, project_id: str, host_name: str) -> HostOut:
    host = index.hosts[(project_id, host_name)]
    redacted = {k: redact_value(k, v) for k, v in host.variables.items()}
    catalog = index.environment_catalog
    environments = []
    if catalog is not None:
        environments = list(catalog.host_environments.get((project_id, host_name), []))
    return HostOut(
        name=host.name,
        project=host.project,
        ip=host.ansible_host,
        groups=sorted(host.groups),
        roles=sorted(host.roles),
        playbooks=list(host.playbooks),
        variables=redacted,
        environments=environments,
    )


def to_group(index: RepositoryIndex, project_id: str, group_name: str) -> GroupOut:
    group = index.groups[(project_id, group_name)]
    return GroupOut(
        name=group.name,
        project=group.project,
        hosts=sorted(group.hosts),
        children=sorted(group.children),
        parents=sorted(group.parents),
    )


def to_inventory(
    index: RepositoryIndex,
    project_id: str,
    *,
    environment: str | None = None,
) -> InventoryOut:
    project = index.projects[project_id]
    catalog = index.environment_catalog
    hosts = [
        to_host(index, project_id, h.name)
        for (pid, _), h in sorted(index.hosts.items())
        if pid == project_id and host_matches_environment(catalog, project_id, h.name, environment)
    ]
    visible_host_names = {host.name for host in hosts}
    groups = [
        to_group(index, project_id, g.name)
        for (pid, _), g in sorted(index.groups.items())
        if pid == project_id
        and (
            not environment
            or catalog is None
            or not catalog.detected
            or any(host in visible_host_names for host in g.hosts)
        )
    ]
    return InventoryOut(project=project_id, path=project.inventory_path, hosts=hosts, groups=groups)


def to_environments(index: RepositoryIndex) -> EnvironmentsOut:
    catalog = index.environment_catalog
    if catalog is None:
        return EnvironmentsOut(detected=False, source="default", filters_hosts=False, environments=[])
    return EnvironmentsOut(
        detected=catalog.detected,
        source=catalog.source,
        filters_hosts=catalog.detected,
        environments=[
            EnvironmentOut(
                id=item.id,
                label=item.label,
                protected=item.protected,
                source=item.source,
                host_count=item.host_count,
            )
            for item in catalog.environments
        ],
    )


def to_playbook(pb) -> PlaybookOut:
    return PlaybookOut(
        path=pb.path,
        project=pb.project,
        name=pb.name,
        hosts_pattern=pb.hosts_pattern,
        roles=list(pb.roles),
    )


def to_role(index: RepositoryIndex, short_or_name: str) -> RoleOut | None:
    role = next((r for r in index.roles if r.short == short_or_name or r.name == short_or_name), None)
    if role is None:
        return None

    used_by: set[str] = set()
    playbooks: list[str] = []
    host_count = 0
    for pb in index.playbooks:
        pb_shorts = {role_short_name(r) for r in pb.roles}
        if role.short in pb_shorts or role.name in pb.roles:
            used_by.add(pb.project)
            playbooks.append(pb.path)

    for (project_id, _), host in index.hosts.items():
        if role.short in host.roles:
            host_count += 1
            used_by.add(project_id)

    return RoleOut(
        name=role.name,
        short=role.short,
        version=role.version,
        latest=None,
        update_available=False,
        src=role.src,
        local=role.local,
        used_by=sorted(used_by),
        hosts=host_count,
        playbooks=sorted(set(playbooks)),
    )


def list_roles(index: RepositoryIndex) -> list[RoleOut]:
    from app.git.factory import build_git_provider
    from pathlib import Path

    provider = build_git_provider(Path(index.git.path))
    out: list[RoleOut] = []
    for role in index.roles:
        item = to_role(index, role.short)
        if not item:
            continue
        if role.local:
            out.append(item)
            continue
        tags = provider.list_tags(role.src) or provider.list_tags(role.short)
        latest = tags[0] if tags else role.version
        out.append(
            item.model_copy(
                update={
                    "latest": latest,
                    "update_available": bool(latest and role.version and latest != role.version),
                }
            )
        )
    return out


def list_collections(index: RepositoryIndex) -> list[CollectionOut]:
    return [CollectionOut(name=c.name, version=c.version) for c in index.collections]
