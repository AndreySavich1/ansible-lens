from __future__ import annotations

from typing import Protocol


class GitProvider(Protocol):
    """Abstraction over Git hosting for role repositories."""

    def list_tags(self, repository: str) -> list[str]:
        """Return SemVer-ish tags newest-first when possible."""

    def latest_tag(self, repository: str) -> str | None:
        tags = self.list_tags(repository)
        return tags[0] if tags else None
