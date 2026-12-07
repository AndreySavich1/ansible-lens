from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HealthResponse(APIModel):
    status: str = "ok"


class RepositoryState(APIModel):
    name: str
    path: str
    branch: str | None = None
    commit: str | None = None
    commit_message: str | None = None
    author: str | None = None
    dirty: bool = False
    remote_url: str | None = None
    indexed_at: str
    project_count: int = 0
    role_count: int = 0
    role_defaults_count: int = 0
    data_source: str = "live"  # live | fixture | unconfigured
    using_fixture: bool = False
    configured: bool = False


class ProjectSummary(APIModel):
    id: str
    label: str
    description: str
    inventory_path: str
    playbooks_path: str
    host_count: int
    group_count: int
    playbook_count: int
    index_error: str = ""


class ProjectDetail(ProjectSummary):
    groups: list[str] = Field(default_factory=list)
    playbooks: list[str] = Field(default_factory=list)


class ProjectUpdateRequest(APIModel):
    label: str | None = None
    description: str | None = None


class HostOut(APIModel):
    name: str
    project: str
    ip: str | None = None
    groups: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    playbooks: list[str] = Field(default_factory=list)
    variables: dict[str, Any] = Field(default_factory=dict)
    environments: list[str] = Field(default_factory=list)


class EnvironmentOut(APIModel):
    id: str
    label: str
    protected: bool = False
    source: str = "default"
    host_count: int = 0


class EnvironmentsOut(APIModel):
    detected: bool
    source: str
    filters_hosts: bool
    environments: list[EnvironmentOut] = Field(default_factory=list)


class GroupOut(APIModel):
    name: str
    project: str
    hosts: list[str] = Field(default_factory=list)
    children: list[str] = Field(default_factory=list)
    parents: list[str] = Field(default_factory=list)


class InventoryOut(APIModel):
    project: str
    path: str
    hosts: list[HostOut]
    groups: list[GroupOut]


class PlaybookOut(APIModel):
    path: str
    project: str
    name: str | None = None
    hosts_pattern: str | None = None
    roles: list[str] = Field(default_factory=list)


class RoleOut(APIModel):
    name: str
    short: str
    version: str | None = None
    latest: str | None = None
    update_available: bool = False
    src: str
    local: bool = False
    used_by: list[str] = Field(default_factory=list)
    hosts: int = 0
    playbooks: list[str] = Field(default_factory=list)


class CollectionOut(APIModel):
    name: str
    version: str | None = None


class ReindexResponse(APIModel):
    status: str
    repository: RepositoryState


class TraceSource(APIModel):
    file: str | None = None
    line: int | None = None
    scope: str | None = None


class TraceChainItem(APIModel):
    scope: str
    scope_label: str
    source: str
    line: int | None = None
    value: Any = None
    precedence: int
    effective: bool
    is_secret: bool = False


class VariableTraceOut(APIModel):
    name: str
    project: str
    host: str
    effectiveValue: Any = None
    source: TraceSource
    chain: list[TraceChainItem] = Field(default_factory=list)
    is_secret: bool = False


class VariableHostEffective(APIModel):
    host: str
    effectiveValue: Any = None
    scope: str | None = None
    file: str | None = None


class VariableSummaryOut(APIModel):
    name: str
    project: str
    hosts: list[VariableHostEffective] = Field(default_factory=list)
    sample_effective: Any = None
    is_secret: bool = False


class PreviewRunRequest(APIModel):
    project: str
    inventory: str | None = None
    playbook: str | None = None
    check: bool = True
    diff: bool = True
    limit: str | None = None
    tags: list[str] = Field(default_factory=list)


class RunSummary(APIModel):
    id: str
    mode: str
    status: str
    project: str
    inventory: str
    playbook: str
    check: bool
    diff: bool
    limit: str | None = None
    tags: list[str] = Field(default_factory=list)
    git_commit: str | None = None
    started_at: str
    ended_at: str | None = None
    duration_ms: int | None = None
    summary: dict[str, Any] = Field(default_factory=dict)
    preview_of: str | None = None
    error: str | None = None


class RunDetail(RunSummary):
    argv: list[str] = Field(default_factory=list)
    hosts: list[dict[str, Any]] = Field(default_factory=list)
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    diffs: list[dict[str, Any]] = Field(default_factory=list)
    snapshot: dict[str, Any] = Field(default_factory=dict)
    returncode: int | None = None


class RunLogs(APIModel):
    id: str
    stdout: str
    stderr: str


class RoleVersionsOut(APIModel):
    name: str
    short: str
    src: str
    current: str | None = None
    latest: str | None = None
    update_available: bool = False
    tags: list[str] = Field(default_factory=list)


class RoleImpactHost(APIModel):
    project: str
    host: str
    ip: str = ""


class RoleImpactRollout(APIModel):
    order: int
    project: str
    playbook: str
    host_count: int = 0
    note: str = ""


class RoleImpactOut(APIModel):
    role: str
    short: str
    version: str | None = None
    projects: list[str] = Field(default_factory=list)
    playbooks: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    hosts: list[RoleImpactHost] = Field(default_factory=list)
    host_count: int = 0
    risk: str = "low"
    rollout: list[RoleImpactRollout] = Field(default_factory=list)


class RoleVersionProposalRequest(APIModel):
    version: str
    apply: bool = False


class RoleVersionProposalOut(APIModel):
    role: str
    from_version: str | None = Field(default=None, serialization_alias="from")
    to: str
    file: str
    diff: str
    proposed: str
    applied: bool = False
    model_config = ConfigDict(from_attributes=True, populate_by_name=True, ser_json_by_alias=True)


class RoleSyncOut(APIModel):
    status: str
    returncode: int
    stdout: str
    stderr: str


class ActivityEventOut(APIModel):
    id: str
    timestamp: str
    user: str
    action: str
    object: str
    object_id: str | None = None
    project: str | None = None
    before: Any = None
    after: Any = None
    git_revision: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)


class UserOut(APIModel):
    id: str
    username: str
    display_name: str
    global_role: str
    project_roles: dict[str, str] = Field(default_factory=dict)
    effective_role: str | None = None
    permissions: list[str] = Field(default_factory=list)
    auth_provider: str = "local"
    gitlab_linked: bool = False
    must_change_password: bool = False
    has_password: bool = False
    uses_default_password: bool = False


class UserWriteRequest(APIModel):
    username: str
    display_name: str
    global_role: str = "viewer"
    project_roles: dict[str, str] = Field(default_factory=dict)
    password: str | None = None
    must_change_password: bool = True


class UserUpdateRequest(APIModel):
    display_name: str | None = None
    global_role: str | None = None
    project_roles: dict[str, str] | None = None
    password: str | None = None
    must_change_password: bool | None = None


class RbacRoleInfo(APIModel):
    role: str
    permissions: list[str] = Field(default_factory=list)


class RbacMatrixOut(APIModel):
    roles: list[RbacRoleInfo] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    descriptions: dict[str, str] = Field(default_factory=dict)


class HostWriteRequest(APIModel):
    name: str
    ansible_host: str | None = None
    groups: list[str] = Field(default_factory=list)


class GroupWriteRequest(APIModel):
    name: str
    children: list[str] = Field(default_factory=list)


class VariableWriteRequest(APIModel):
    name: str
    value: Any
    scope: str = "group"  # host | group | all
    scope_ref: str


class VariableChangeRequest(APIModel):
    token: str
    variable: str = "variable"
    branch: str = ""
    comment: str = ""
    file: str = ""


class RunDefaultsOut(APIModel):
    check_diff: bool = True


class RunDefaultsUpdate(APIModel):
    check_diff: bool


class RequirementRoleWriteRequest(APIModel):
    name: str
    src: str
    version: str | None = None


class WriteResult(APIModel):
    status: str = "ok"
    result: dict[str, Any] = Field(default_factory=dict)


class RepoConnectRequest(APIModel):
    repo_url: str
    branch: str = ""  # empty => auto-detect remote default (HEAD)
    token: str | None = None
    name: str = "ansible-infra"


class RepoConnectOut(APIModel):
    status: str
    path: str
    repo_url: str
    branch: str
    using_token: bool
    projects: list[ProjectSummary] = Field(default_factory=list)


class RepoSyncOut(APIModel):
    status: str
    path: str
    stdout: str
    stderr: str


class RepoSyncPipelineOut(APIModel):
    status: str
    path: str
    sync_status: str
    role_sync_status: str
    stdout: str
    stderr: str


class RepoConnectionOut(APIModel):
    configured: bool
    repo_url: str | None = None
    branch: str | None = None
    path: str | None = None
    name: str | None = None
    using_token: bool = False


class RepoTokenUpdateRequest(APIModel):
    token: str


class SshConfigOut(APIModel):
    configured: bool = False
    remote_user: str | None = None
    key_path: str | None = None
    source: str | None = None


class SshConfigUpdateRequest(APIModel):
    private_key: str | None = None
    remote_user: str | None = None


class VaultConfigOut(APIModel):
    configured: bool = False
    source: str | None = None
    password_file: str | None = None
    can_decrypt: bool = False


class VaultConfigUpdateRequest(APIModel):
    password: str | None = None


class VaultEncryptStringRequest(APIModel):
    plaintext: str
    name: str | None = None


class VaultEncryptStringOut(APIModel):
    ciphertext: str


class RepoAutoSyncConfigRequest(APIModel):
    enabled: bool = False
    interval_minutes: int = 15


class RepoAutoSyncConfigOut(APIModel):
    enabled: bool = False
    interval_minutes: int = 15
    sync_in_progress: bool = False
    last_sync_at: str | None = None
    last_sync_status: str | None = None
    last_sync_error: str | None = None
    last_git_sync_status: str | None = None
    last_role_sync_status: str | None = None


class RepoHealthCheckOut(APIModel):
    id: str
    status: str
    label: str
    detail: str


class RepoHealthOut(APIModel):
    status: str
    checks: list[RepoHealthCheckOut] = Field(default_factory=list)


class RepoFsEntryOut(APIModel):
    name: str
    path: str
    kind: str
    size: int = 0


class RepoGitBlameOut(APIModel):
    commit: str | None = None
    author: str | None = None
    date: str | None = None
    message: str | None = None


class RepoFsOut(APIModel):
    path: str
    kind: str
    parent: str | None = None
    entries: list[RepoFsEntryOut] = Field(default_factory=list)
    content: str | None = None
    truncated: bool = False
    binary: bool = False
    size: int = 0
    git: RepoGitBlameOut | None = None
    history: list[RepoGitBlameOut] = Field(default_factory=list)
    web_url: str | None = None
    redacted: bool = False
    vault_decrypted: bool = False


class ReadmeOut(APIModel):
    path: str | None = None
    content: str | None = None
    directory: str = ""


class AuthProviderPublicOut(APIModel):
    id: str
    label: str
    login_path: str


class AuthProvidersOut(APIModel):
    required: bool
    password: bool = True
    allow_registration: bool = True
    providers: list[AuthProviderPublicOut] = Field(default_factory=list)
    default_credentials: bool = False


class AuthConfigOut(APIModel):
    public_url: str = ""
    default_role: str = "viewer"
    required: bool = False
    allow_registration: bool = True
    providers: dict[str, AuthProviderConfigOut] = Field(default_factory=dict)


class AuthProviderConfigOut(APIModel):
    id: str
    label: str
    enabled: bool = False
    client_id: str = ""
    has_secret: bool = False
    base_url: str = ""
    issuer: str = ""
    display_label: str = ""


class AuthProviderConfigIn(APIModel):
    enabled: bool = False
    client_id: str = ""
    client_secret: str = ""
    base_url: str = ""
    issuer: str = ""
    label: str = ""


class AuthConfigUpdateRequest(APIModel):
    public_url: str = ""
    default_role: str = "viewer"
    allow_registration: bool = True
    providers: dict[str, AuthProviderConfigIn] = Field(default_factory=dict)


class PasswordLoginRequest(APIModel):
    username: str
    password: str


class RegisterRequest(APIModel):
    username: str
    password: str
    display_name: str = ""


class ChangePasswordRequest(APIModel):
    current_password: str
    new_password: str
