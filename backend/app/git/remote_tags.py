from __future__ import annotations

import os
import re
import subprocess
import time
from urllib.parse import urlsplit, urlunsplit

from app.git.gitlab import _sort_tags_desc


_TAG_REF_RE = re.compile(r"refs/tags/(.+?)(?:\^\{\})?$")


class GitRemoteTagsProvider:
    """Fetch role tags via `git ls-remote --tags` (works without GitLab API config)."""

    def __init__(self, *, token: str | None = None, timeout: float = 30.0, cache_ttl: float = 120.0) -> None:
        self.token = token
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self._cache: dict[str, tuple[float, list[str]]] = {}

    def list_tags(self, repository: str) -> list[str]:
        repo = (repository or "").strip()
        if not repo:
            return []
        if not (repo.startswith("http://") or repo.startswith("https://") or repo.startswith("git@")):
            return []

        now = time.time()
        cached = self._cache.get(repo)
        if cached and now - cached[0] < self.cache_ttl:
            return list(cached[1])

        auth_url = _build_auth_url(repo, self.token)
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        try:
            result = subprocess.run(
                ["git", "ls-remote", "--tags", "--refs", auth_url],
                capture_output=True,
                text=True,
                check=False,
                timeout=self.timeout,
                env=env,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        if result.returncode != 0:
            return []

        tags: list[str] = []
        for line in (result.stdout or "").splitlines():
            parts = line.split()
            if len(parts) < 2:
                continue
            match = _TAG_REF_RE.search(parts[1])
            if not match:
                continue
            tag = match.group(1)
            if tag.endswith("^{}"):
                continue
            tags.append(tag)

        ordered = _sort_tags_desc(tags)
        self._cache[repo] = (now, ordered)
        return list(ordered)

    def latest_tag(self, repository: str) -> str | None:
        tags = self.list_tags(repository)
        return tags[0] if tags else None


def _build_auth_url(repo_url: str, token: str | None) -> str:
    if not token or not repo_url.startswith("http"):
        return repo_url
    parts = urlsplit(repo_url)
    user = "x-access-token" if "github.com" in parts.netloc.lower() else "oauth2"
    netloc = f"{user}:{token}@{parts.netloc}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
