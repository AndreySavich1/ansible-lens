from __future__ import annotations

import httpx

from app.git.gitlab import GitLabProvider


def test_merge_request_sends_oauth_token_as_bearer(monkeypatch) -> None:
    seen: dict[str, str] = {}

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> bool:
            return False

        def post(self, url, headers, json):
            seen["url"] = url
            seen["authorization"] = headers.get("Authorization", "")
            seen["private"] = headers.get("PRIVATE-TOKEN", "")
            return httpx.Response(201, json={"web_url": "https://gitlab.example/mr/1", "iid": 1})

    monkeypatch.setattr(httpx, "Client", FakeClient)
    opened = GitLabProvider(base_url="https://gitlab.example", token="oauth-token").create_merge_request(
        "https://gitlab.example/product-team/devops/ansible/ansible-infra.git",
        source_branch="lens/eripid-04",
        target_branch="main",
        title="Add host",
        description="Add host",
    )
    assert seen["authorization"] == "Bearer oauth-token"
    assert seen["private"] == ""
    assert "product-team%2Fdevops%2Fansible%2Fansible-infra" in seen["url"]
    assert opened["web_url"] == "https://gitlab.example/mr/1"


def test_merge_request_reports_gitlab_401(monkeypatch) -> None:
    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> bool:
            return False

        def post(self, url, headers, json):
            return httpx.Response(401, json={"error": "invalid_token"})

    monkeypatch.setattr(httpx, "Client", FakeClient)
    try:
        GitLabProvider(base_url="https://gitlab.example", token="oauth-token").create_merge_request(
            "group/project",
            source_branch="lens/host",
            target_branch="main",
            title="Add host",
            description="Add host",
        )
        raised = False
        detail = ""
    except RuntimeError as exc:
        raised = True
        detail = str(exc)
    assert raised
    assert "401" in detail
    assert "invalid_token" in detail
    assert "api scope" in detail
