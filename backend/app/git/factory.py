from __future__ import annotations

from pathlib import Path

from app.config import Settings, get_settings
from app.git.fixture_tags import FixtureTagsProvider
from app.git.gitlab import GitLabProvider
from app.git.provider import GitProvider
from app.git.remote_tags import GitRemoteTagsProvider


class CompositeGitProvider:
    """Try providers in order until tags are returned."""

    def __init__(self, *providers: GitProvider) -> None:
        self.providers = [p for p in providers if p is not None]

    def list_tags(self, repository: str) -> list[str]:
        for provider in self.providers:
            try:
                tags = provider.list_tags(repository)
            except Exception:
                continue
            if tags:
                return tags
        return []

    def latest_tag(self, repository: str) -> str | None:
        tags = self.list_tags(repository)
        return tags[0] if tags else None


def build_git_provider(repo_path: Path, settings: Settings | None = None) -> GitProvider:
    settings = settings or get_settings()
    token = settings.gitlab_token
    try:
        from app.services.repository_config import get_repository_token

        stored = get_repository_token()
        if stored:
            token = stored
    except Exception:
        pass

    providers: list[GitProvider] = []
    if settings.gitlab_base_url:
        providers.append(GitLabProvider(base_url=settings.gitlab_base_url, token=token or settings.gitlab_token))
    providers.append(GitRemoteTagsProvider(token=token or settings.gitlab_token))
    providers.append(FixtureTagsProvider(repo_path))
    return CompositeGitProvider(*providers)
