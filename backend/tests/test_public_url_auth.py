from starlette.requests import Request

from app.security.public_url import resolve_public_url
from app.security.session import cookie_should_be_secure


def _request(
    *,
    path: str = "/api/auth/callback/gitlab",
    headers: dict[str, str] | None = None,
) -> Request:
    header_lines = [f"{key.lower()}: {value}" for key, value in (headers or {}).items()]
    raw = "\r\n".join(
        [
            f"GET {path} HTTP/1.1",
            *header_lines,
            "",
            "",
        ]
    )
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "path": path.split("?", 1)[0],
        "raw_path": path.encode(),
        "query_string": path.split("?", 1)[1].encode() if "?" in path else b"",
        "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        "scheme": "http",
        "server": ("127.0.0.1", 8000),
        "client": ("127.0.0.1", 12345),
    }
    return Request(scope)


def test_session_cookie_secure_follows_request_proto_not_public_url() -> None:
    http_request = _request(headers={"x-forwarded-proto": "http", "host": "localhost:4242"})
    https_request = _request(headers={"x-forwarded-proto": "https", "host": "localhost:4242"})
    assert cookie_should_be_secure(http_request) is False
    assert cookie_should_be_secure(https_request) is True


def test_resolve_public_url_prefers_redirect_origin() -> None:
    request = _request(headers={"host": "127.0.0.1:8000"})
    assert (
        resolve_public_url(request, "http://localhost:4242")
        == "http://localhost:4242"
    )


def test_resolve_public_url_uses_forwarded_host_behind_proxy() -> None:
    request = _request(
        headers={
            "host": "127.0.0.1:8000",
            "x-forwarded-host": "localhost:4242",
            "x-forwarded-proto": "http",
        }
    )
    assert resolve_public_url(request) == "http://localhost:4242"


def test_callback_error_redirects_to_frontend_not_api(client) -> None:
    response = client.get(
        "/api/auth/callback/gitlab",
        params={"error": "access_denied"},
        headers={
            "X-Forwarded-Host": "localhost:4242",
            "X-Forwarded-Proto": "http",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["location"].startswith("http://localhost:4242/login?")
