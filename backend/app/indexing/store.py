from __future__ import annotations

import threading
from pathlib import Path

from app.config import Settings, get_settings
from app.domain.models import RepositoryIndex
from app.indexing.empty import empty_repository_index
from app.indexing.scanner import scan_repository


class IndexStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._index: RepositoryIndex | None = None
        self._repo_path: Path | None = None

    @property
    def is_configured(self) -> bool:
        return self._repo_path is not None

    @property
    def repo_path(self) -> Path:
        if self._repo_path is None:
            raise RuntimeError("repository is not configured")
        return self._repo_path

    def set_unconfigured(self) -> RepositoryIndex:
        with self._lock:
            self._repo_path = None
            self._index = empty_repository_index()
            return self._index

    def initialize(self, settings: Settings | None = None) -> RepositoryIndex:
        settings = settings or get_settings()
        if settings.ansible_infra_path is None:
            return self.set_unconfigured()
        path = settings.ansible_infra_path.expanduser().resolve()
        with self._lock:
            self._repo_path = path
            self._index = scan_repository(path)
            return self._index

    def get(self) -> RepositoryIndex:
        with self._lock:
            if self._index is None:
                return self.set_unconfigured()
            return self._index

    def reindex(self) -> RepositoryIndex:
        with self._lock:
            if self._repo_path is None:
                return self.get()
            self._index = scan_repository(self._repo_path)
            return self._index

    def set_repo_path(self, path: Path) -> RepositoryIndex:
        path = path.expanduser().resolve()
        with self._lock:
            self._repo_path = path
            self._index = scan_repository(path)
            return self._index


store = IndexStore()
