from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx


class GitLabProvider:
    """GitLab API v4 tag listing.

    `repository` may be:
    - project path: devops/ansible/ansible-roles/ansible-role-grafana
    - SSH URL: git@host:group/project.git
    - HTTPS URL: https://host/group/project.git
    """

    def __init__(self, *, base_url: str, token: str | None = None, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def list_tags(self, repository: str) -> list[str]:
        project = _to_project_path(repository)
        if not project:
            return []
        url = f"{self.base_url}/api/v4/projects/{quote(project, safe='')}/repository/tags"
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(url, headers=self._headers(), params={"per_page": 100})
            response.raise_for_status()
            payload = response.json()
        names = [str(item.get("name")) for item in payload if item.get("name")]
        return _sort_tags_desc(names)

    def latest_tag(self, repository: str) -> str | None:
        tags = self.list_tags(repository)
        return tags[0] if tags else None

    def create_merge_request(
        self,
        repository: str,
        *,
        source_branch: str,
        target_branch: str,
        title: str,
        description: str,
    ) -> dict[str, Any]:
        project = _to_project_path(repository)
        if not project:
            raise RuntimeError("could not parse GitLab project path")
        if not self.token:
            raise RuntimeError("GitLab token is not configured")
        url = f"{self.base_url}/api/v4/projects/{quote(project, safe='')}/merge_requests"
        payload = {
            "source_branch": source_branch,
            "target_branch": target_branch,
            "title": title,
            "description": description,
            "remove_source_branch": True,
        }
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(url, headers=self._headers(), json=payload)
            if response.status_code >= 400:
                raise RuntimeError(_gitlab_error(response))
            data = response.json()
        return {"web_url": data.get("web_url"), "iid": data.get("iid"), "target_branch": target_branch}

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            # OAuth access tokens authenticate only as Bearer. Personal access
            # tokens are accepted the same way; PRIVATE-TOKEN rejects OAuth tokens.
            headers["Authorization"] = f"Bearer {self.token}"
        return headers


_SSH_RE = re.compile(r"^git@[^:]+:(.+?)(?:\.git)?$")
_HTTPS_RE = re.compile(r"^https?://[^/]+/(.+?)(?:\.git)?$")


def _gitlab_error(response: httpx.Response) -> str:
    message = ""
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        raw = body.get("message") or body.get("error_description") or body.get("error") or ""
        message = raw if isinstance(raw, str) else str(raw)
    if not message:
        message = (response.text or "").strip()[:300]
    if response.status_code == 401:
        return (
            "GitLab rejected the sign-in token (401). "
            "Sign out and sign in with GitLab again so the token includes the api scope. "
            f"{message}".strip()
        )
    return f"GitLab API {response.status_code}: {message}".strip()


def _to_project_path(repository: str) -> str | None:
    text = repository.strip()
    if not text:
        return None
    for pattern in (_SSH_RE, _HTTPS_RE):
        match = pattern.match(text)
        if match:
            return match.group(1)
    return text.removesuffix(".git")


def _sort_tags_desc(tags: list[str]) -> list[str]:
    def key(tag: str) -> tuple:
        raw = tag.lstrip("v")
        parts = []
        for chunk in raw.split("."):
            try:
                parts.append(int(chunk))
            except ValueError:
                parts.append(chunk)
        return tuple(parts)

    try:
        return sorted(tags, key=key, reverse=True)
    except TypeError:
        return sorted(tags, reverse=True)
