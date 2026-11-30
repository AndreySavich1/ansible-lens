from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.indexing.environments import EnvironmentCatalog


@dataclass(slots=True)
class GitState:
    name: str
    path: str
    branch: str | None
    commit: str | None
    commit_message: str | None
    author: str | None
    dirty: bool
    remote_url: str | None = None


@dataclass(slots=True)
class RoleRequirement:
    name: str
    short: str
    src: str
    version: str | None
    scm: str | None = None
    local: bool = False


@dataclass(slots=True)
class CollectionRequirement:
    name: str
    version: str | None = None


@dataclass(slots=True)
class HostRecord:
    name: str
    project: str
    ansible_host: str | None = None
    variables: dict[str, Any] = field(default_factory=dict)
    groups: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    playbooks: list[str] = field(default_factory=list)
    inventory_source: str = ""


@dataclass(slots=True)
class GroupRecord:
    name: str
    project: str
    hosts: list[str] = field(default_factory=list)
    children: list[str] = field(default_factory=list)
    parents: list[str] = field(default_factory=list)
    variables: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PlaybookRecord:
    path: str
    project: str
    name: str | None
    hosts_pattern: str | None
    roles: list[str] = field(default_factory=list)


@dataclass(slots=True)
class VariableOccurrence:
    name: str
    project: str
    value: Any
    file: str
    line: int | None
    scope: str
    scope_ref: str | None
    is_secret: bool = False
    from_inventory: bool = False


@dataclass(slots=True)
class ProjectRecord:
    id: str
    inventory_path: str
    playbooks_path: str
    description: str = ""
    host_count: int = 0
    group_count: int = 0
    playbook_count: int = 0
    index_error: str = ""


@dataclass(slots=True)
class RepositoryIndex:
    git: GitState
    projects: dict[str, ProjectRecord] = field(default_factory=dict)
    hosts: dict[tuple[str, str], HostRecord] = field(default_factory=dict)
    groups: dict[tuple[str, str], GroupRecord] = field(default_factory=dict)
    playbooks: list[PlaybookRecord] = field(default_factory=list)
    roles: list[RoleRequirement] = field(default_factory=list)
    collections: list[CollectionRequirement] = field(default_factory=list)
    variables: list[VariableOccurrence] = field(default_factory=list)
    indexed_at: str = ""
    environment_catalog: EnvironmentCatalog | None = None
