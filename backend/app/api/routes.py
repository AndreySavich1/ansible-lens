from pathlib import Path
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import Response

from app.execution.command_builder import CommandBuildError, PreviewRequest, build_preview_command
from app.execution.runner import launch_playbook
from app.execution.store import build_snapshot, run_store
from app.git.factory import build_git_provider
from app.indexing.store import store
from app.indexing.trace import list_project_variable_summaries, trace_variable
from app.persistence.audit import list_audit, record_audit
from app.persistence.integration import get_integration, set_integration
from app.schemas.models import (
    ActivityEventOut,
    CollectionOut,
    EnvironmentOut,
    EnvironmentsOut,
    GroupOut,
    GroupWriteRequest,
    HealthResponse,
    HostOut,
    HostWriteRequest,
    InventoryOut,
    PlaybookOut,
    PreviewRunRequest,
    ProjectDetail,
    ProjectSummary,
    ProjectUpdateRequest,
    RbacMatrixOut,
    ReindexResponse,
    RepositoryState,
    RepoAutoSyncConfigOut,
    RepoAutoSyncConfigRequest,
    RepoConnectOut,
    RepoConnectRequest,
    RepoConnectionOut,
    RepoFsOut,
    ReadmeOut,
    RepoHealthOut,
    RepoSyncOut,
    RepoSyncPipelineOut,
    RepoTokenUpdateRequest,
    SshConfigOut,
    SshConfigUpdateRequest,
    VaultConfigOut,
    VaultConfigUpdateRequest,
    VaultEncryptStringOut,
    VaultEncryptStringRequest,
    RequirementRoleWriteRequest,
    RunDefaultsOut,
    RunDefaultsUpdate,
    RoleImpactOut,
    RoleOut,
    RoleSyncOut,
    RoleVersionProposalOut,
    RoleVersionProposalRequest,
    RoleVersionsOut,
    RunDetail,
    RunLogs,
    RunSummary,
    TraceChainItem,
    TraceSource,
    UserOut,
    UserUpdateRequest,
    UserWriteRequest,
    VariableSummaryOut,
    VariableTraceOut,
    VariableChangeRequest,
    VariableWriteRequest,
    WriteResult,
)
from app.domain.models import RepositoryIndex
from app.indexing.environments import host_matches_environment, normalize_environment_id
from app.schemas.serializers import (
    list_collections,
    list_roles,
    to_environments,
    to_group,
    to_host,
    to_inventory,
    to_playbook,
    to_project_detail,
    to_project_summary,
    to_repository_state,
    to_role,
)
from app.security.rbac import (
    DEPLOY_PRODUCTION,
    DEPLOY_STAGING,
    MODIFY_DEPS,
    PREVIEW,
    REVEAL_SECRETS,
    RUN,
    VIEW,
    User,
    create_user,
    delete_user,
    ensure_admin,
    ensure_permission,
    list_users,
    rbac_matrix,
    require_user,
    update_user,
    user_to_dict,
)
from app.services.roles import apply_requirements_bump, propose_requirements_bump, role_impact, role_versions
from app.services.repository_sync import RepoSyncError, clone_or_update_repo, sync_repo, sync_repo_and_roles
from app.services.sync_guard import is_sync_in_progress, release_sync_lock, try_acquire_sync_lock
from app.services.ssh_config import ssh_extra_argv
from app.services.writers import WriteError, add_group, add_host, add_requirement_role, remove_host, set_variable

RUN_DEFAULTS_KEY = "run_defaults"

router = APIRouter()
CurrentUser = Annotated[User, Depends(require_user)]


def _public_repo_url(url: object) -> str | None:
    from app.security.redaction import strip_git_url_userinfo

    return strip_git_url_userinfo(url if isinstance(url, str) else None)


def _require_repo() -> Path:
    if not store.is_configured:
        raise HTTPException(status_code=400, detail="repository is not configured")
    return store.repo_path


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser, project: str | None = None) -> UserOut:
    return UserOut(**user_to_dict(user, project=project))


@router.get("/users", response_model=list[UserOut])
def users(user: CurrentUser) -> list[UserOut]:
    ensure_permission(user, VIEW)
    return [UserOut(**user_to_dict(u)) for u in list_users()]


@router.get("/rbac", response_model=RbacMatrixOut)
def get_rbac_matrix(user: CurrentUser) -> RbacMatrixOut:
    ensure_permission(user, VIEW)
    return RbacMatrixOut(**rbac_matrix())


@router.post("/users", response_model=UserOut)
def create_user_endpoint(body: UserWriteRequest, user: CurrentUser) -> UserOut:
    ensure_admin(user)
    try:
        created = create_user(
            username=body.username,
            display_name=body.display_name,
            global_role=body.global_role,
            project_roles=body.project_roles,
            password=body.password,
            must_change_password=body.must_change_password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=user.id,
        action="users.create",
        object_type="user",
        object_id=created.id,
        after=user_to_dict(created),
        git_revision=store.get().git.commit,
    )
    return UserOut(**user_to_dict(created))


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user_endpoint(user_id: str, body: UserUpdateRequest, user: CurrentUser) -> UserOut:
    ensure_admin(user)
    before = None
    existing = next((u for u in list_users() if u.id == user_id or u.username == user_id), None)
    if existing:
        before = user_to_dict(existing)
    try:
        updated = update_user(
            user_id,
            display_name=body.display_name,
            global_role=body.global_role,
            project_roles=body.project_roles,
            password=body.password,
            must_change_password=body.must_change_password,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"user not found: {user_id}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=user.id,
        action="users.update",
        object_type="user",
        object_id=updated.id,
        before=before,
        after=user_to_dict(updated),
        git_revision=store.get().git.commit,
    )
    return UserOut(**user_to_dict(updated))


@router.delete("/users/{user_id}", response_model=WriteResult)
def delete_user_endpoint(user_id: str, user: CurrentUser) -> WriteResult:
    ensure_admin(user)
    if user.id == user_id or user.username == user_id:
        raise HTTPException(status_code=400, detail="cannot delete the current user")
    try:
        delete_user(user_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"user not found: {user_id}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=user.id,
        action="users.delete",
        object_type="user",
        object_id=user_id,
        git_revision=store.get().git.commit,
    )
    return WriteResult(status="ok", result={"id": user_id})


@router.get("/activity", response_model=list[ActivityEventOut])
def activity(user: CurrentUser, project: str | None = None, limit: int = 100) -> list[ActivityEventOut]:
    ensure_permission(user, VIEW, project)
    return [ActivityEventOut(**event) for event in list_audit(limit=limit, project=project)]


@router.get("/repository", response_model=RepositoryState)
def get_repository(user: CurrentUser) -> RepositoryState:
    ensure_permission(user, VIEW)
    return to_repository_state(store.get())


@router.post("/repository/reindex", response_model=ReindexResponse)
def reindex_repository(user: CurrentUser) -> ReindexResponse:
    ensure_permission(user, MODIFY_DEPS)
    from app.services.project_meta import ensure_project_meta

    index = store.reindex()
    ensure_project_meta(index)
    record_audit(
        user_id=user.id,
        action="reindex",
        object_type="repository",
        object_id=index.git.name,
        git_revision=index.git.commit,
    )
    return ReindexResponse(status="ok", repository=to_repository_state(index))


@router.get("/repository/setup", response_model=RepoHealthOut)
def get_repository_setup(user: CurrentUser) -> RepoHealthOut:
    ensure_permission(user, VIEW)
    from app.services.repo_health import assess_repository_health

    return RepoHealthOut(**assess_repository_health())


@router.get("/repository/fs", response_model=RepoFsOut)
def get_repository_fs(user: CurrentUser, path: str = "") -> RepoFsOut:
    ensure_permission(user, VIEW)
    from app.security.paths import PathTraversalError
    from app.services.repo_files import inspect_path

    try:
        payload = inspect_path(_require_repo(), path, reveal=False)
    except PathTraversalError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RepoFsOut(**payload)


@router.get("/repository/readme", response_model=ReadmeOut)
def get_repository_readme(user: CurrentUser, dir: str = "") -> ReadmeOut:
    ensure_permission(user, VIEW)
    from app.security.paths import PathTraversalError
    from app.services.repo_files import readme_for_directory

    try:
        found = readme_for_directory(_require_repo(), dir)
    except PathTraversalError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not found:
        return ReadmeOut(directory=dir.strip().strip("/"))
    return ReadmeOut(**found)


@router.get("/repository/raw")
def get_repository_raw(user: CurrentUser, path: str) -> Response:
    ensure_permission(user, VIEW)
    from app.security.paths import PathTraversalError
    from app.services.repo_files import read_image_bytes

    try:
        data, media = read_image_bytes(_require_repo(), path)
    except PathTraversalError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(content=data, media_type=media, headers={"Cache-Control": "private, max-age=300"})


@router.get("/repository/connection", response_model=RepoConnectionOut)
def get_repository_connection(user: CurrentUser) -> RepoConnectionOut:
    ensure_permission(user, VIEW)
    from app.services.repository_config import get_repository_settings, repository_has_token

    cfg = get_repository_settings()
    if not cfg:
        return RepoConnectionOut(configured=False)
    return RepoConnectionOut(
        configured=True,
        repo_url=_public_repo_url(cfg.get("repo_url")),
        branch=cfg.get("branch"),
        path=cfg.get("path"),
        name=cfg.get("name"),
        using_token=repository_has_token(),
    )


@router.put("/repository/token", response_model=RepoConnectionOut)
def update_repository_token(body: RepoTokenUpdateRequest, user: CurrentUser) -> RepoConnectionOut:
    ensure_permission(user, MODIFY_DEPS)
    from app.services.repository_config import (
        get_repository_settings,
        repository_has_token,
        set_repository_token,
    )

    cfg = get_repository_settings()
    if not cfg:
        raise HTTPException(status_code=400, detail="repository is not configured — connect first")
    try:
        set_repository_token(body.token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=user.id,
        action="repository.token.set",
        object_type="repository",
        object_id=cfg.get("name") or "ansible-infra",
        after={"using_token": True},
    )
    refreshed = get_repository_settings() or {}
    return RepoConnectionOut(
        configured=True,
        repo_url=_public_repo_url(refreshed.get("repo_url")),
        branch=refreshed.get("branch"),
        path=refreshed.get("path"),
        name=refreshed.get("name"),
        using_token=repository_has_token(),
    )


@router.delete("/repository/token", response_model=RepoConnectionOut)
def clear_repository_token(user: CurrentUser) -> RepoConnectionOut:
    ensure_permission(user, MODIFY_DEPS)
    from app.services.repository_config import (
        clear_repository_token as clear_token,
        get_repository_settings,
        repository_has_token,
    )

    cfg = get_repository_settings()
    if not cfg:
        raise HTTPException(status_code=400, detail="repository is not configured")
    clear_token()
    record_audit(
        user_id=user.id,
        action="repository.token.clear",
        object_type="repository",
        object_id=cfg.get("name") or "ansible-infra",
        after={"using_token": False},
    )
    refreshed = get_repository_settings() or {}
    return RepoConnectionOut(
        configured=True,
        repo_url=_public_repo_url(refreshed.get("repo_url")),
        branch=refreshed.get("branch"),
        path=refreshed.get("path"),
        name=refreshed.get("name"),
        using_token=repository_has_token(),
    )


@router.get("/ssh", response_model=SshConfigOut)
def get_ssh_config(user: CurrentUser) -> SshConfigOut:
    ensure_permission(user, VIEW)
    from app.services.ssh_config import public_ssh_status

    return SshConfigOut(**public_ssh_status())


@router.put("/ssh", response_model=SshConfigOut)
def update_ssh_config(body: SshConfigUpdateRequest, user: CurrentUser) -> SshConfigOut:
    ensure_permission(user, MODIFY_DEPS)
    from app.services.ssh_config import SshConfigError, public_ssh_status, save_ssh_settings

    try:
        status = save_ssh_settings(
            private_key=body.private_key,
            remote_user=body.remote_user,
            keep_existing_key=True,
        )
    except SshConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=user.id,
        action="ssh.set",
        object_type="ssh",
        object_id="managed",
        after={"configured": True, "remote_user": status.get("remote_user")},
    )
    return SshConfigOut(**public_ssh_status())


@router.delete("/ssh", response_model=SshConfigOut)
def delete_ssh_config(user: CurrentUser) -> SshConfigOut:
    ensure_permission(user, MODIFY_DEPS)
    from app.services.ssh_config import clear_ssh_settings

    status = clear_ssh_settings()
    record_audit(
        user_id=user.id,
        action="ssh.clear",
        object_type="ssh",
        object_id="managed",
        after={"configured": False},
    )
    return SshConfigOut(**status)


@router.get("/vault", response_model=VaultConfigOut)
def get_vault_config(user: CurrentUser) -> VaultConfigOut:
    ensure_permission(user, VIEW)
    from app.services.vault_config import public_vault_status

    return VaultConfigOut(**public_vault_status())


@router.put("/vault", response_model=VaultConfigOut)
def update_vault_config(body: VaultConfigUpdateRequest, user: CurrentUser) -> VaultConfigOut:
    ensure_permission(user, MODIFY_DEPS)
    from app.services.vault_config import VaultConfigError, public_vault_status, save_vault_settings

    try:
        save_vault_settings(password=body.password, keep_existing=True)
    except VaultConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.reindex()
    record_audit(
        user_id=user.id,
        action="vault.set",
        object_type="vault",
        object_id="managed",
        after={"configured": True},
    )
    return VaultConfigOut(**public_vault_status())


@router.delete("/vault", response_model=VaultConfigOut)
def delete_vault_config(user: CurrentUser) -> VaultConfigOut:
    ensure_permission(user, MODIFY_DEPS)
    from app.services.vault_config import clear_vault_settings, public_vault_status

    status = clear_vault_settings()
    store.reindex()
    record_audit(
        user_id=user.id,
        action="vault.clear",
        object_type="vault",
        object_id="managed",
        after={"configured": status.get("configured")},
    )
    return VaultConfigOut(**status)


@router.post("/vault/encrypt-string", response_model=VaultEncryptStringOut)
def vault_encrypt_string(body: VaultEncryptStringRequest, user: CurrentUser) -> VaultEncryptStringOut:
    ensure_permission(user, MODIFY_DEPS)
    from app.services.vault_config import VaultConfigError, encrypt_string

    try:
        ciphertext = encrypt_string(body.plaintext, name=body.name)
    except VaultConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=user.id,
        action="vault.encrypt_string",
        object_type="vault",
        object_id=body.name or "secret",
    )
    return VaultEncryptStringOut(ciphertext=ciphertext)


@router.post("/repository/connect", response_model=RepoConnectOut)
def connect_repository(body: RepoConnectRequest, user: CurrentUser) -> RepoConnectOut:
    ensure_permission(user, MODIFY_DEPS)
    from app.config import get_settings
    from app.security.redaction import split_git_url_credentials
    from app.services.project_meta import ensure_project_meta
    from app.services.repository_config import (
        get_repository_token,
        repository_has_token,
        save_repository_settings,
    )

    settings = get_settings()
    repo_name = (body.name or "ansible-infra").strip()
    target = settings.repos_root.expanduser().resolve() / repo_name
    requested_branch = (body.branch or "").strip()
    clean_url, url_token = split_git_url_credentials(body.repo_url.strip())
    incoming_token = (body.token or "").strip() or None
    token = incoming_token or url_token or get_repository_token()

    try:
        result = clone_or_update_repo(
            repo_url=clean_url,
            token=token,
            branch=requested_branch,
            target_dir=target,
        )
    except RepoSyncError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    resolved_branch = str(result.get("branch") or requested_branch or "main")
    save_repository_settings(
        repo_url=clean_url,
        branch=resolved_branch,
        path=str(target),
        name=repo_name,
        token=incoming_token or url_token,
        keep_existing_token=True,
    )
    index = store.set_repo_path(target)
    ensure_project_meta(index)
    projects = [to_project_summary(index, pid) for pid in sorted(index.projects)]
    record_audit(
        user_id=user.id,
        action="repository.connect",
        object_type="repository",
        object_id=repo_name,
        after={
            "path": str(target),
            "branch": resolved_branch,
            "projects": [p.id for p in projects],
            "using_token": repository_has_token(),
        },
        git_revision=index.git.commit,
    )
    return RepoConnectOut(
        status=result.get("status", "connected"),
        path=str(target),
        repo_url=_public_repo_url(clean_url),
        branch=resolved_branch,
        using_token=repository_has_token(),
        projects=projects,
    )


def _record_manual_sync_failure(error: str) -> None:
    set_integration(
        "repository_last_sync",
        {"status": "failed", "error": error, "mode": "manual", "at": datetime.now(UTC).isoformat()},
    )


@router.post("/repository/sync", response_model=RepoSyncOut)
def sync_repository(user: CurrentUser, discard_local: bool = False) -> RepoSyncOut:
    ensure_permission(user, MODIFY_DEPS)
    if not try_acquire_sync_lock():
        raise HTTPException(status_code=409, detail="sync is already in progress")
    try:
        from app.services.project_meta import ensure_project_meta
        from app.services.repository_config import get_repository_settings, get_repository_token

        cfg = get_repository_settings()
        if not cfg:
            raise HTTPException(status_code=400, detail="repository is not configured")
        try:
            result = sync_repo(
                repo_url=str(cfg.get("repo_url") or ""),
                token=get_repository_token(),
                branch=str(cfg.get("branch") or "main"),
                target_dir=Path(str(cfg.get("path") or "")),
                discard_local=discard_local,
            )
        except RepoSyncError as exc:
            _record_manual_sync_failure(str(exc))
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            _record_manual_sync_failure(str(exc))
            raise
        if discard_local:
            from app.services.pending_edits import clear_edits

            clear_edits()

        index = store.set_repo_path(Path(str(cfg.get("path") or "")))
        ensure_project_meta(index)
        set_integration(
            "repository_last_sync",
            {
                "status": result.get("status", "synced"),
                "error": None,
                "mode": "manual",
                "at": datetime.now(UTC).isoformat(),
            },
        )
        record_audit(
            user_id=user.id,
            action="repository.sync",
            object_type="repository",
            object_id=cfg.get("name") or "ansible-infra",
            after={
                "status": result.get("status"),
                "projects": sorted(index.projects),
            },
            git_revision=index.git.commit,
        )
        return RepoSyncOut(
            status=result.get("status", "synced"),
            path=str(cfg.get("path") or ""),
            stdout=result.get("stdout", ""),
            stderr=result.get("stderr", ""),
        )
    finally:
        release_sync_lock()


@router.post("/repository/sync-roles", response_model=RepoSyncPipelineOut)
def sync_repository_and_roles(user: CurrentUser, discard_local: bool = False) -> RepoSyncPipelineOut:
    ensure_permission(user, MODIFY_DEPS)
    if not try_acquire_sync_lock():
        raise HTTPException(status_code=409, detail="sync is already in progress")
    try:
        from app.services.project_meta import ensure_project_meta
        from app.services.repository_config import get_repository_settings, get_repository_token

        cfg = get_repository_settings()
        if not cfg:
            raise HTTPException(status_code=400, detail="repository is not configured")
        try:
            result = sync_repo_and_roles(
                repo_url=str(cfg.get("repo_url") or ""),
                token=get_repository_token(),
                branch=str(cfg.get("branch") or "main"),
                target_dir=Path(str(cfg.get("path") or "")),
                discard_local=discard_local,
            )
        except RepoSyncError as exc:
            _record_manual_sync_failure(str(exc))
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            _record_manual_sync_failure(str(exc))
            raise
        if discard_local:
            from app.services.pending_edits import clear_edits

            clear_edits()

        index = store.set_repo_path(Path(str(cfg.get("path") or "")))
        ensure_project_meta(index)
        set_integration(
            "repository_last_sync",
            {
                "status": result.get("status", "failed"),
                "error": None if result.get("status") != "failed" else "role sync failed",
                "sync_status": result.get("sync_status"),
                "role_sync_status": result.get("role_sync_status"),
                "mode": "manual",
                "at": datetime.now(UTC).isoformat(),
            },
        )
        record_audit(
            user_id=user.id,
            action="repository.sync_roles",
            object_type="repository",
            object_id=cfg.get("name") or "ansible-infra",
            after={
                "status": result.get("status"),
                "projects": sorted(index.projects),
            },
            git_revision=index.git.commit,
        )
        return RepoSyncPipelineOut(
            status=result.get("status", "failed"),
            path=str(cfg.get("path") or ""),
            sync_status=result.get("sync_status", "unknown"),
            role_sync_status=result.get("role_sync_status", "unknown"),
            stdout=result.get("stdout", ""),
            stderr=result.get("stderr", ""),
        )
    finally:
        release_sync_lock()


@router.get("/repository/auto-sync", response_model=RepoAutoSyncConfigOut)
def get_repository_auto_sync(user: CurrentUser) -> RepoAutoSyncConfigOut:
    ensure_permission(user, VIEW)
    cfg = get_integration("repository_auto_sync") or {}
    last = get_integration("repository_last_sync") or {}
    from app.services.repo_health import public_sync_error

    stored_error = last.get("error")
    return RepoAutoSyncConfigOut(
        enabled=bool(cfg.get("enabled", False)),
        interval_minutes=int(cfg.get("interval_minutes", 15) or 15),
        sync_in_progress=is_sync_in_progress(),
        last_sync_at=last.get("at"),
        last_sync_status=last.get("status"),
        last_sync_error=public_sync_error(stored_error if isinstance(stored_error, str) else None),
        last_git_sync_status=last.get("sync_status") if isinstance(last.get("sync_status"), str) else None,
        last_role_sync_status=last.get("role_sync_status") if isinstance(last.get("role_sync_status"), str) else None,
    )


@router.post("/repository/auto-sync", response_model=RepoAutoSyncConfigOut)
def set_repository_auto_sync(body: RepoAutoSyncConfigRequest, user: CurrentUser) -> RepoAutoSyncConfigOut:
    ensure_permission(user, MODIFY_DEPS)
    interval = max(1, int(body.interval_minutes))
    payload = {"enabled": bool(body.enabled), "interval_minutes": interval}
    set_integration("repository_auto_sync", payload)
    record_audit(
        user_id=user.id,
        action="repository.auto_sync.configure",
        object_type="repository",
        object_id="repository_auto_sync",
        after=payload,
        git_revision=store.get().git.commit,
    )
    return RepoAutoSyncConfigOut(**payload)


@router.get("/environments", response_model=EnvironmentsOut)
def get_environments(user: CurrentUser) -> EnvironmentsOut:
    ensure_permission(user, VIEW)
    return to_environments(store.get())


@router.get("/projects", response_model=list[ProjectSummary])
def list_projects(user: CurrentUser) -> list[ProjectSummary]:
    ensure_permission(user, VIEW)
    from app.services.project_meta import ensure_project_meta

    index = store.get()
    ensure_project_meta(index)
    return [to_project_summary(index, pid) for pid in sorted(index.projects)]


@router.get("/projects/{project}", response_model=ProjectDetail)
def get_project(project: str, user: CurrentUser) -> ProjectDetail:
    ensure_permission(user, VIEW)
    from app.services.project_meta import ensure_project_meta

    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    ensure_project_meta(index)
    return to_project_detail(index, project)


@router.patch("/projects/{project}", response_model=ProjectDetail)
def update_project(project: str, body: ProjectUpdateRequest, user: CurrentUser) -> ProjectDetail:
    ensure_permission(user, MODIFY_DEPS)
    from app.services.project_meta import ensure_project_meta, update_project_meta

    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    ensure_project_meta(index)
    try:
        updated = update_project_meta(
            project,
            label=body.label,
            description=body.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=user.id,
        action="projects.update",
        object_type="project",
        object_id=project,
        after=updated,
        git_revision=index.git.commit,
    )
    return to_project_detail(store.get(), project)


@router.get("/projects/{project}/inventory", response_model=InventoryOut)
def get_inventory(project: str, user: CurrentUser, environment: str | None = None) -> InventoryOut:
    ensure_permission(user, VIEW, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    return to_inventory(index, project, environment=environment)


@router.post("/projects/{project}/hosts", response_model=WriteResult)
def create_or_update_host(project: str, body: HostWriteRequest, user: CurrentUser) -> WriteResult:
    ensure_permission(user, MODIFY_DEPS, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    try:
        result = add_host(
            _require_repo(),
            project,
            name=body.name,
            ansible_host=body.ansible_host,
            groups=body.groups,
        )
    except WriteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.reindex()
    record_audit(
        user_id=user.id,
        action="inventory.host.upsert",
        object_type="host",
        object_id=body.name,
        project=project,
        after=result,
        git_revision=store.get().git.commit,
    )
    return WriteResult(status="ok", result=result)


@router.delete("/projects/{project}/hosts/{host}", response_model=WriteResult)
def delete_host(project: str, host: str, user: CurrentUser) -> WriteResult:
    ensure_permission(user, MODIFY_DEPS, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    try:
        result = remove_host(_require_repo(), project, host)
    except WriteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.reindex()
    record_audit(
        user_id=user.id,
        action="inventory.host.delete",
        object_type="host",
        object_id=host,
        project=project,
        after=result,
        git_revision=store.get().git.commit,
    )
    return WriteResult(status="ok", result=result)


@router.post("/projects/{project}/groups", response_model=WriteResult)
def create_group(project: str, body: GroupWriteRequest, user: CurrentUser) -> WriteResult:
    ensure_permission(user, MODIFY_DEPS, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    try:
        result = add_group(_require_repo(), project, name=body.name, children=body.children)
    except WriteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.reindex()
    record_audit(
        user_id=user.id,
        action="inventory.group.upsert",
        object_type="group",
        object_id=body.name,
        project=project,
        after=result,
        git_revision=store.get().git.commit,
    )
    return WriteResult(status="ok", result=result)


@router.post("/projects/{project}/variables", response_model=WriteResult)
def upsert_variable(project: str, body: VariableWriteRequest, user: CurrentUser) -> WriteResult:
    ensure_permission(user, MODIFY_DEPS, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    try:
        result = set_variable(
            _require_repo(),
            project,
            name=body.name,
            value=body.value,
            scope=body.scope,
            scope_ref=body.scope_ref,
        )
    except WriteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.reindex()
    record_audit(
        user_id=user.id,
        action="variables.upsert",
        object_type="variable",
        object_id=body.name,
        project=project,
        before={"value": result.get("before")},
        after=result,
        git_revision=store.get().git.commit,
    )
    return WriteResult(status="ok", result=result)


@router.post("/projects/{project}/variables/revert", response_model=WriteResult)
def revert_variable(project: str, body: VariableChangeRequest, user: CurrentUser) -> WriteResult:
    ensure_permission(user, MODIFY_DEPS, project)
    from app.services.change_request import ChangeRequestError, restore_edit

    try:
        result = restore_edit(_require_repo(), body.token, relative_path=body.file or None)
    except ChangeRequestError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.reindex()
    record_audit(
        user_id=user.id,
        action="variables.revert",
        object_type="variable",
        object_id=body.variable,
        project=project,
        after=result,
        git_revision=store.get().git.commit,
    )
    return WriteResult(status="ok", result=result)


@router.post("/projects/{project}/variables/merge-request", response_model=WriteResult)
def variable_merge_request(project: str, body: VariableChangeRequest, user: CurrentUser) -> WriteResult:
    ensure_permission(user, MODIFY_DEPS, project)
    from app.security.oauth_tokens import GitLabTokenError, gitlab_credentials
    from app.services.change_request import ChangeRequestError, open_merge_request

    try:
        creds = gitlab_credentials(user.id)
        email = (creds or {}).get("email") or f"{user.username}@users.noreply.gitlab"
        result = open_merge_request(
            _require_repo(),
            body.token,
            variable=body.variable,
            branch=body.branch,
            comment=body.comment,
            author_name=user.display_name,
            author_email=email,
            access_token=(creds or {}).get("access_token"),
        )
    except (ChangeRequestError, GitLabTokenError) as exc:
        store.reindex()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.reindex()
    record_audit(
        user_id=user.id,
        action="variables.merge_request",
        object_type="variable",
        object_id=body.variable,
        project=project,
        after=result,
        git_revision=store.get().git.commit,
    )
    return WriteResult(status="ok", result=result)


def _run_defaults() -> dict[str, bool]:
    cfg = get_integration(RUN_DEFAULTS_KEY) or {}
    return {"check_diff": bool(cfg.get("check_diff", True))}


@router.get("/settings/run-defaults", response_model=RunDefaultsOut)
def get_run_defaults(user: CurrentUser) -> RunDefaultsOut:
    ensure_permission(user, VIEW)
    return RunDefaultsOut(**_run_defaults())


@router.put("/settings/run-defaults", response_model=RunDefaultsOut)
def update_run_defaults(body: RunDefaultsUpdate, user: CurrentUser) -> RunDefaultsOut:
    ensure_permission(user, MODIFY_DEPS)
    set_integration(RUN_DEFAULTS_KEY, {"check_diff": body.check_diff})
    record_audit(
        user_id=user.id,
        action="settings.run_defaults",
        object_type="settings",
        object_id="run_defaults",
        after={"check_diff": body.check_diff},
    )
    return RunDefaultsOut(**_run_defaults())


@router.post("/roles", response_model=WriteResult)
def create_requirement_role(body: RequirementRoleWriteRequest, user: CurrentUser) -> WriteResult:
    ensure_permission(user, MODIFY_DEPS)
    try:
        result = add_requirement_role(
            _require_repo(),
            name=body.name,
            src=body.src,
            version=body.version,
        )
    except WriteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.reindex()
    record_audit(
        user_id=user.id,
        action="requirements.role.add",
        object_type="role",
        object_id=result["name"],
        after=result,
        git_revision=store.get().git.commit,
    )
    return WriteResult(status="ok", result=result)


@router.get("/projects/{project}/hosts", response_model=list[HostOut])
def list_hosts(project: str, user: CurrentUser, environment: str | None = None) -> list[HostOut]:
    ensure_permission(user, VIEW, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    catalog = index.environment_catalog
    names = sorted(
        h.name
        for (pid, _), h in index.hosts.items()
        if pid == project and host_matches_environment(catalog, project, h.name, environment)
    )
    return [to_host(index, project, name) for name in names]


@router.get("/projects/{project}/hosts/{host}", response_model=HostOut)
def get_host(project: str, host: str, user: CurrentUser) -> HostOut:
    ensure_permission(user, VIEW, project)
    index = store.get()
    if (project, host) not in index.hosts:
        raise HTTPException(status_code=404, detail=f"host not found: {project}/{host}")
    return to_host(index, project, host)


@router.get("/projects/{project}/groups", response_model=list[GroupOut])
def list_groups(project: str, user: CurrentUser, environment: str | None = None) -> list[GroupOut]:
    ensure_permission(user, VIEW, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    catalog = index.environment_catalog
    visible_hosts = {
        h.name
        for (pid, _), h in index.hosts.items()
        if pid == project and host_matches_environment(catalog, project, h.name, environment)
    }
    names = sorted(
        g.name
        for (pid, _), g in index.groups.items()
        if pid == project
        and (
            not environment
            or catalog is None
            or not catalog.detected
            or any(host in visible_hosts for host in g.hosts)
        )
    )
    return [to_group(index, project, name) for name in names]


@router.get("/projects/{project}/playbooks", response_model=list[PlaybookOut])
def list_project_playbooks(project: str, user: CurrentUser) -> list[PlaybookOut]:
    ensure_permission(user, VIEW, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    return [to_playbook(pb) for pb in index.playbooks if pb.project == project]


@router.get("/projects/{project}/roles", response_model=list[RoleOut])
def list_project_roles(project: str, user: CurrentUser) -> list[RoleOut]:
    ensure_permission(user, VIEW, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    roles = [r for r in list_roles(index) if project in r.used_by]
    return roles


@router.get("/playbooks", response_model=list[PlaybookOut])
def list_all_playbooks(user: CurrentUser) -> list[PlaybookOut]:
    ensure_permission(user, VIEW)
    index = store.get()
    return [to_playbook(pb) for pb in index.playbooks]


@router.get("/roles", response_model=list[RoleOut])
def get_roles(user: CurrentUser) -> list[RoleOut]:
    ensure_permission(user, VIEW)
    return list_roles(store.get())


@router.get("/roles/{role}", response_model=RoleOut)
def get_role(role: str, user: CurrentUser) -> RoleOut:
    ensure_permission(user, VIEW)
    item = to_role(store.get(), role)
    if item is None:
        raise HTTPException(status_code=404, detail=f"role not found: {role}")
    return item


@router.get("/roles/{role}/readme", response_model=ReadmeOut)
def get_role_readme(role: str, user: CurrentUser) -> ReadmeOut:
    ensure_permission(user, VIEW)
    item = to_role(store.get(), role)
    if item is None:
        raise HTTPException(status_code=404, detail=f"role not found: {role}")
    from app.services.repo_files import readme_for_role

    found = readme_for_role(_require_repo(), name=item.name, short=item.short, src=item.src)
    if not found:
        return ReadmeOut()
    return ReadmeOut(**found)


@router.get("/roles/{role}/versions", response_model=RoleVersionsOut)
def get_role_versions(role: str, user: CurrentUser) -> RoleVersionsOut:
    ensure_permission(user, VIEW)
    index = store.get()
    provider = build_git_provider(_require_repo())
    try:
        payload = role_versions(index, provider, role)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"role not found: {role}") from exc
    return RoleVersionsOut(**payload)


@router.get("/roles/{role}/impact", response_model=RoleImpactOut)
def get_role_impact(role: str, user: CurrentUser) -> RoleImpactOut:
    ensure_permission(user, VIEW)
    index = store.get()
    if to_role(index, role) is None:
        raise HTTPException(status_code=404, detail=f"role not found: {role}")
    return RoleImpactOut(**role_impact(index, role))


@router.post("/roles/{role}/propose-version", response_model=RoleVersionProposalOut)
def propose_role_version(role: str, body: RoleVersionProposalRequest, user: CurrentUser) -> RoleVersionProposalOut:
    ensure_permission(user, VIEW)
    if body.apply:
        ensure_permission(user, MODIFY_DEPS)
    if not body.version or ".." in body.version or any(ch in body.version for ch in ";|&`$"):
        raise HTTPException(status_code=400, detail="invalid version")
    index = store.get()
    if to_role(index, role) is None:
        raise HTTPException(status_code=404, detail=f"role not found: {role}")
    before = {"version": to_role(index, role).version if to_role(index, role) else None}
    try:
        if body.apply:
            proposal = apply_requirements_bump(_require_repo(), role, body.version)
            store.reindex()
        else:
            proposal = propose_requirements_bump(_require_repo(), role, body.version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    record_audit(
        user_id=user.id,
        action="requirements.apply" if proposal["applied"] else "requirements.propose",
        object_type="role",
        object_id=role,
        before=before,
        after={"version": proposal["to"]},
        git_revision=store.get().git.commit,
        meta={"diff": proposal["diff"][:4000]},
    )
    return RoleVersionProposalOut(
        role=proposal["role"],
        from_version=proposal["from"],
        to=proposal["to"],
        file=proposal["file"],
        diff=proposal["diff"],
        proposed=proposal["proposed"],
        applied=proposal["applied"],
    )


@router.post("/roles/sync", response_model=RoleSyncOut)
def sync_roles(user: CurrentUser) -> RoleSyncOut:
    """Run ansible-galaxy install -r <requirements> --force (argv only)."""
    ensure_permission(user, MODIFY_DEPS)
    from app.services.repository_config import get_repository_token
    from app.services.repository_sync import RepoSyncError, run_role_sync

    try:
        result = run_role_sync(_require_repo(), token=get_repository_token())
    except RepoSyncError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    store.reindex()
    from app.security.redaction import redact_log_text

    stdout = redact_log_text(result.get("stdout") or "")
    stderr = redact_log_text(result.get("stderr") or "")
    requirements = str(result.get("requirements") or "requirements.yml")
    record_audit(
        user_id=user.id,
        action="roles.sync",
        object_type="requirements",
        object_id=requirements,
        git_revision=store.get().git.commit,
        after={"returncode": result.get("returncode"), "status": result.get("status")},
        meta={
            "argv": ["ansible-galaxy", "install", "-r", requirements, "--roles-path", "roles", "--force"],
            "stdout_tail": stdout[-2000:],
            "stderr_tail": stderr[-2000:],
        },
    )
    return RoleSyncOut(
        status=result.get("status", "failed"),
        returncode=int(result.get("returncode") or 1),
        stdout=stdout,
        stderr=stderr,
    )


@router.get("/collections", response_model=list[CollectionOut])
def get_collections(user: CurrentUser) -> list[CollectionOut]:
    ensure_permission(user, VIEW)
    return list_collections(store.get())


@router.get("/projects/{project}/variables", response_model=list[VariableSummaryOut])
def list_variables(project: str, user: CurrentUser, environment: str | None = None) -> list[VariableSummaryOut]:
    ensure_permission(user, VIEW, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    catalog = index.environment_catalog
    repo_root = store.repo_path if store.is_configured else None
    raw = list_project_variable_summaries(
        index,
        project,
        repo_root=repo_root,
        reveal=False,
    )
    if environment and catalog is not None and catalog.detected:
        filtered = []
        for item in raw:
            hosts = [
                row
                for row in item.get("hosts", [])
                if host_matches_environment(catalog, project, str(row.get("host") or ""), environment)
            ]
            if not hosts:
                continue
            copy = dict(item)
            copy["hosts"] = hosts
            copy["sample_effective"] = hosts[0].get("effectiveValue")
            filtered.append(copy)
        raw = filtered
    return [VariableSummaryOut(**item) for item in raw]


@router.get(
    "/projects/{project}/hosts/{host}/variables/{variable}/trace",
    response_model=VariableTraceOut,
)
def get_variable_trace(project: str, host: str, variable: str, user: CurrentUser) -> VariableTraceOut:
    ensure_permission(user, VIEW, project)
    index = store.get()
    if project not in index.projects:
        raise HTTPException(status_code=404, detail=f"project not found: {project}")
    if (project, host) not in index.hosts:
        raise HTTPException(status_code=404, detail=f"host not found: {project}/{host}")
    repo_root: Path | None = None
    try:
        repo_root = store.repo_path
    except RuntimeError:
        repo_root = None
    result = trace_variable(
        index,
        project,
        host,
        variable,
        repo_root=repo_root,
        reveal=False,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="variable trace unavailable")
    return VariableTraceOut(
        name=result.name,
        project=result.project,
        host=result.host,
        effectiveValue=result.effective_value,
        source=TraceSource(**result.source) if result.source else TraceSource(),
        chain=[
            TraceChainItem(
                scope=layer.scope,
                scope_label=layer.scope_label,
                source=layer.source,
                line=layer.line,
                value=layer.value,
                precedence=layer.precedence,
                effective=layer.effective,
                is_secret=layer.is_secret,
            )
            for layer in result.chain
        ],
        is_secret=result.is_secret,
    )


def _to_run_summary(run) -> RunSummary:
    return RunSummary(
        id=run.id,
        mode=run.mode,
        status=run.status,
        project=run.project,
        inventory=run.inventory,
        playbook=run.playbook,
        check=run.check,
        diff=run.diff,
        limit=run.limit,
        tags=run.tags,
        git_commit=run.git_commit,
        started_at=run.started_at,
        ended_at=run.ended_at,
        duration_ms=run.duration_ms,
        summary=run.summary,
        preview_of=run.preview_of,
        error=run.error,
    )


def _to_run_detail(run) -> RunDetail:
    base = _to_run_summary(run)
    return RunDetail(
        **base.model_dump(),
        argv=run.argv,
        hosts=run.hosts,
        tasks=run.tasks,
        diffs=run.diffs,
        snapshot=run.snapshot,
        returncode=run.returncode,
    )


def _ensure_can_change_hosts(
    user: User,
    index: RepositoryIndex,
    *,
    project: str,
    playbook: str,
    inventory: str | None,
    limit: str | None,
    claimed_environment: str | None,
) -> str:
    """Permission follows the environments of the hosts the run reaches, not the UI selector."""
    from app.execution.environment_guard import resolve_run_target

    target = resolve_run_target(
        index,
        _require_repo(),
        project=project,
        playbook=playbook,
        inventory=inventory,
        limit=limit,
    )
    claimed = normalize_environment_id(claimed_environment) or "development"
    if target.protected_hosts or claimed in {"production", "prod", "prd"}:
        if not user.can(DEPLOY_PRODUCTION, project):
            shown = ", ".join(target.protected_hosts[:8]) or claimed
            raise HTTPException(
                status_code=403,
                detail=f"this run reaches production hosts ({shown}); deploy_production permission is required",
            )
        return "production"
    if target.staging_hosts or claimed == "staging":
        ensure_permission(user, DEPLOY_STAGING, project)
        return "staging"
    ensure_permission(user, RUN, project)
    return claimed


@router.post("/runs/preview", response_model=RunDetail)
def preview_run(
    body: PreviewRunRequest,
    user: CurrentUser,
    x_environment: str | None = Header(default="development", alias="X-Environment"),
) -> RunDetail:
    ensure_permission(user, PREVIEW, body.project)
    index = store.get()
    repo_path = _require_repo()
    try:
        command = build_preview_command(
            repo_path,
            index,
            PreviewRequest(
                project=body.project,
                inventory=body.inventory,
                playbook=body.playbook,
                check=body.check,
                diff=body.diff,
                limit=body.limit,
                tags=tuple(body.tags),
            ),
        )
    except CommandBuildError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not command.check:
        _ensure_can_change_hosts(
            user,
            index,
            project=body.project,
            playbook=command.playbook,
            inventory=command.inventory,
            limit=command.limit,
            claimed_environment=x_environment,
        )

    snapshot = build_snapshot(
        git_commit=index.git.commit,
        requirements_roles=[
            {"name": r.name, "short": r.short, "version": r.version, "src": r.src} for r in index.roles
        ],
        command=command,
    )
    command.argv.extend(ssh_extra_argv())
    run = run_store.create_running(
        mode="preview",
        command=command,
        git_commit=index.git.commit,
        snapshot=snapshot,
        user_id=user.id,
    )
    record_audit(
        user_id=user.id,
        action="run.preview",
        object_type="run",
        object_id=run.id,
        project=body.project,
        after={"status": "running"},
        git_revision=index.git.commit,
        meta={"playbook": run.playbook, "inventory": run.inventory},
    )
    launch_playbook(
        run.id,
        command,
        user_id=user.id,
        action="run.preview",
        project=body.project,
        meta={"playbook": run.playbook, "inventory": run.inventory},
    )
    return _to_run_detail(run)


@router.get("/runs", response_model=list[RunSummary])
def list_runs(user: CurrentUser, project: str | None = None) -> list[RunSummary]:
    ensure_permission(user, VIEW, project)
    return [_to_run_summary(run) for run in run_store.list(project)]


@router.get("/runs/{run_id}", response_model=RunDetail)
def get_run(run_id: str, user: CurrentUser) -> RunDetail:
    run = run_store.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    ensure_permission(user, VIEW, run.project)
    return _to_run_detail(run)


@router.get("/runs/{run_id}/logs", response_model=RunLogs)
def get_run_logs(run_id: str, user: CurrentUser) -> RunLogs:
    run = run_store.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    ensure_permission(user, VIEW, run.project)
    return RunLogs(id=run.id, stdout=run.stdout, stderr=run.stderr)


@router.get("/runs/{run_id}/diff")
def get_run_diff(run_id: str, user: CurrentUser) -> list[dict]:
    run = run_store.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    ensure_permission(user, VIEW, run.project)
    return run.diffs


@router.get("/runs/{run_id}/hosts")
def get_run_hosts(run_id: str, user: CurrentUser) -> list[dict]:
    run = run_store.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    ensure_permission(user, VIEW, run.project)
    return run.hosts


@router.get("/runs/{run_id}/tasks")
def get_run_tasks(run_id: str, user: CurrentUser) -> list[dict]:
    run = run_store.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    ensure_permission(user, VIEW, run.project)
    return run.tasks


@router.post("/runs/{run_id}/apply", response_model=RunDetail)
def apply_run(
    run_id: str,
    user: CurrentUser,
    x_environment: str | None = Header(default="development", alias="X-Environment"),
) -> RunDetail:
    preview = run_store.get(run_id)
    if preview is None:
        raise HTTPException(status_code=404, detail="preview run not found")
    if preview.mode != "preview":
        raise HTTPException(status_code=400, detail="apply requires a preview run id")

    index = store.get()
    env = _ensure_can_change_hosts(
        user,
        index,
        project=preview.project,
        playbook=preview.playbook,
        inventory=preview.inventory,
        limit=preview.limit,
        claimed_environment=x_environment,
    )
    if not preview.check:
        raise HTTPException(
            status_code=400,
            detail="this run already ran without --check, so there is nothing to apply",
        )
    if preview.status != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"preview status is {preview.status}; apply needs a preview that finished without errors",
        )
    already = [
        run
        for run in run_store.list(preview.project)
        if run.mode == "apply" and run.preview_of == preview.id and run.status in {"running", "completed"}
    ]
    if already:
        raise HTTPException(status_code=409, detail=f"this preview was already applied as run {already[0].id}")
    if index.git.commit != preview.git_commit:
        raise HTTPException(
            status_code=409,
            detail=f"git revision changed since preview ({preview.git_commit} → {index.git.commit})",
        )

    try:
        command = build_preview_command(
            _require_repo(),
            index,
            PreviewRequest(
                project=preview.project,
                inventory=preview.inventory,
                playbook=preview.playbook,
                check=False,
                diff=preview.diff,
                limit=preview.limit,
                tags=tuple(preview.tags),
            ),
        )
    except CommandBuildError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    snapshot = build_snapshot(
        git_commit=index.git.commit,
        requirements_roles=[
            {"name": r.name, "short": r.short, "version": r.version, "src": r.src} for r in index.roles
        ],
        command=command,
    )
    command.argv.extend(ssh_extra_argv())
    run = run_store.create_running(
        mode="apply",
        command=command,
        git_commit=index.git.commit,
        snapshot=snapshot,
        preview_of=preview.id,
        user_id=user.id,
    )
    record_audit(
        user_id=user.id,
        action="run.apply",
        object_type="run",
        object_id=run.id,
        project=preview.project,
        before={"preview_id": preview.id},
        after={"status": "running"},
        git_revision=index.git.commit,
        meta={"environment": env, "playbook": run.playbook},
    )
    launch_playbook(
        run.id,
        command,
        user_id=user.id,
        action="run.apply",
        project=preview.project,
        before={"preview_id": preview.id},
        meta={"environment": env, "playbook": run.playbook},
    )
    return _to_run_detail(run)
