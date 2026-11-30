from __future__ import annotations

import logging
from pathlib import Path

from app.config import get_settings
from app.indexing.store import store
from app.services.project_meta import ensure_project_meta
from app.services.repository_config import get_repository_settings, save_repository_settings
from app.services.repository_sync import RepoSyncError, clone_or_update_repo

logger = logging.getLogger(__name__)


def bootstrap_repository_from_env() -> bool:
    """Connect and index a repository from LENS_REPO_* settings on first startup."""
    if get_repository_settings():
        return False

    settings = get_settings()
    repo_url = (settings.lens_repo_url or "").strip()
    if not repo_url:
        return False

    repo_name = (settings.lens_repo_name or "ansible-infra").strip() or "ansible-infra"
    branch = (settings.lens_repo_branch or "").strip()
    token = (settings.lens_repo_token or "").strip() or None
    target = settings.repos_root.expanduser().resolve() / repo_name

    try:
        result = clone_or_update_repo(
            repo_url=repo_url,
            token=token,
            branch=branch,
            target_dir=target,
        )
    except RepoSyncError as exc:
        logger.warning("env repository bootstrap failed: %s", exc)
        return False

    resolved_branch = str(result.get("branch") or branch or "main")
    save_repository_settings(
        repo_url=repo_url,
        branch=resolved_branch,
        path=str(target),
        name=repo_name,
        token=token,
        keep_existing_token=False,
    )
    index = store.set_repo_path(target)
    ensure_project_meta(index)
    logger.info("indexed repository from LENS_REPO_URL (%s)", repo_name)
    return True


def initialize_index_store() -> None:
    """Pick the active index: saved repo, env bootstrap, dev fixture, or empty."""
    from app.persistence.integration import get_integration

    cfg = get_integration("repository")
    if cfg and cfg.get("path"):
        try:
            index = store.set_repo_path(Path(str(cfg["path"])))
            ensure_project_meta(index)
            return
        except Exception:
            logger.exception("failed to index saved repository at %s", cfg.get("path"))

    if bootstrap_repository_from_env():
        return

    settings = get_settings()
    if settings.ansible_infra_path is not None:
        path = settings.ansible_infra_path.expanduser().resolve()
        if path.is_dir():
            index = store.initialize(settings)
            ensure_project_meta(index)
            return

    store.set_unconfigured()
