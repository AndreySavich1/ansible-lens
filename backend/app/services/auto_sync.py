from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime
from pathlib import Path

from app.indexing.store import store
from app.persistence.audit import record_audit
from app.persistence.integration import get_integration, set_integration
from app.services.repository_sync import RepoSyncError, sync_repo_and_roles
from app.services.sync_guard import release_sync_lock, try_acquire_sync_lock

logger = logging.getLogger(__name__)


class AutoSyncWorker:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_loop, name="repo-auto-sync", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _run_loop(self) -> None:
        while not self._stop.is_set():
            config = get_integration("repository_auto_sync") or {}
            enabled = bool(config.get("enabled", False))
            interval_minutes = int(config.get("interval_minutes", 15) or 15)
            interval_seconds = max(60, interval_minutes * 60)

            if enabled:
                try:
                    self._run_once()
                except Exception:
                    logger.exception("auto-sync iteration failed")

            self._stop.wait(interval_seconds if enabled else 15)

    def _run_once(self) -> None:
        repo_cfg = get_integration("repository")
        if not repo_cfg:
            return

        path_raw = str(repo_cfg.get("path") or "").strip()
        repo_url = str(repo_cfg.get("repo_url") or "").strip()
        if not path_raw or not repo_url:
            return

        if not try_acquire_sync_lock():
            return
        try:
            from app.services.project_meta import ensure_project_meta
            from app.services.repository_config import get_repository_token

            result = sync_repo_and_roles(
                repo_url=repo_url,
                token=get_repository_token(),
                branch=str(repo_cfg.get("branch") or "main"),
                target_dir=Path(path_raw),
            )
            index = store.set_repo_path(Path(path_raw))
            ensure_project_meta(index)
            set_integration(
                "repository_last_sync",
                {
                    "status": result.get("status", "ok"),
                    "error": None,
                    "sync_status": result.get("sync_status"),
                    "role_sync_status": result.get("role_sync_status"),
                    "mode": "auto",
                    "at": datetime.now(UTC).isoformat(),
                },
            )
            record_audit(
                user_id="system",
                action="repository.auto_sync",
                object_type="repository",
                object_id=repo_cfg.get("name") or "ansible-infra",
                after={
                    "status": result.get("status"),
                    "projects": sorted(index.projects),
                },
                git_revision=index.git.commit,
            )
        except Exception as exc:
            if not isinstance(exc, RepoSyncError):
                logger.exception("auto-sync failed")
            set_integration(
                "repository_last_sync",
                {
                    "status": "failed",
                    "error": str(exc) or exc.__class__.__name__,
                    "mode": "auto",
                    "at": datetime.now(UTC).isoformat(),
                },
            )
            record_audit(
                user_id="system",
                action="repository.auto_sync_failed",
                object_type="repository",
                object_id=repo_cfg.get("name") or "ansible-infra",
                after={"error": str(exc)},
            )
        finally:
            release_sync_lock()


auto_sync_worker = AutoSyncWorker()
