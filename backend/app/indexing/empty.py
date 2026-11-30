from __future__ import annotations

from datetime import datetime, timezone

from app.domain.models import GitState, RepositoryIndex
from app.indexing.environments import DEFAULT_ENVIRONMENTS, EnvironmentCatalog, EnvironmentRecord


def empty_environment_catalog() -> EnvironmentCatalog:
    return EnvironmentCatalog(
        detected=False,
        source="default",
        environments=[
            EnvironmentRecord(
                id=str(item["id"]),
                label=str(item["label"]),
                protected=bool(item.get("protected")),
                source="default",
            )
            for item in DEFAULT_ENVIRONMENTS
        ],
    )


def empty_repository_index() -> RepositoryIndex:
    return RepositoryIndex(
        git=GitState(
            name="",
            path="",
            branch=None,
            commit=None,
            commit_message=None,
            author=None,
            dirty=False,
            remote_url=None,
        ),
        indexed_at=datetime.now(timezone.utc).isoformat(),
        environment_catalog=empty_environment_catalog(),
    )
