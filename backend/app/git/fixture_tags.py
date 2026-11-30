from __future__ import annotations

from pathlib import Path

import yaml

from app.git.gitlab import _sort_tags_desc


class FixtureTagsProvider:
    """Offline tag source for local fixture / CI without GitLab access.

    Reads `.ansible-lens/role_tags.yml` (or legacy `.ansible-explorer/`) inside the control repo.
    This is NOT UI mock-data — it is a YAML catalog next to ansible-infra.
    """

    def __init__(self, repo_path: Path) -> None:
        self.repo_path = repo_path
        self._cache: dict[str, list[str]] | None = None

    def list_tags(self, repository: str) -> list[str]:
        short = _short_from_repo(repository)
        catalog = self._load()
        tags = catalog.get(short) or catalog.get(repository) or []
        return _sort_tags_desc([str(t) for t in tags])

    def latest_tag(self, repository: str) -> str | None:
        tags = self.list_tags(repository)
        return tags[0] if tags else None

    def _load(self) -> dict[str, list[str]]:
        if self._cache is not None:
            return self._cache
        for rel in (".ansible-lens/role_tags.yml", ".ansible-explorer/role_tags.yml"):
            path = self.repo_path / rel
            if path.is_file():
                break
        else:
            self._cache = {}
            return self._cache
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            self._cache = {}
            return self._cache
        self._cache = {str(k): list(v or []) for k, v in data.items()}
        return self._cache


def _short_from_repo(repository: str) -> str:
    base = repository.rstrip("/").split("/")[-1].removesuffix(".git")
    if base.startswith("ansible-role-"):
        return base[len("ansible-role-") :]
    return base
