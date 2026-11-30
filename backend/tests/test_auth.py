from app.persistence.integration import set_integration
from app.security.oauth import OAuthIdentity
from app.security.oauth_config import OAUTH_KEY
from app.security.passwords import DEFAULT_ADMIN_PASSWORD
from app.security.rbac import upsert_oauth_user


def test_auth_providers_optional_by_default(client) -> None:
    response = client.get("/api/auth/providers")
    assert response.status_code == 200
    body = response.json()
    assert body["required"] is False
    assert body["password"] is True
    assert body["allow_registration"] is True
    assert body["providers"] == []


def test_me_still_defaults_to_admin_without_oauth(client) -> None:
    response = client.get("/api/me")
    assert response.status_code == 200
    assert response.json()["username"] == "admin"


def test_oauth_required_blocks_anonymous(client) -> None:
    set_integration(
        OAUTH_KEY,
        {
            "public_url": "http://localhost:4242",
            "default_role": "viewer",
            "providers": {
                "gitlab": {
                    "enabled": True,
                    "client_id": "id",
                    "client_secret": "secret",
                    "base_url": "https://gitlab.example",
                }
            },
        },
    )
    response = client.get("/api/me")
    assert response.status_code == 401
    listed = client.get("/api/auth/providers")
    assert listed.status_code == 200
    body = listed.json()
    assert body["required"] is True
    assert body["providers"][0]["id"] == "gitlab"


def test_admin_can_save_auth_config(client) -> None:
    response = client.put(
        "/api/auth/config",
        headers={"X-User-Id": "admin"},
        json={
            "public_url": "http://localhost:4242",
            "default_role": "operator",
            "providers": {
                "github": {
                    "enabled": True,
                    "client_id": "gh-app",
                    "client_secret": "gh-secret",
                }
            },
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["default_role"] == "operator"
    assert body["providers"]["github"]["enabled"] is True
    assert body["providers"]["github"]["has_secret"] is True
    assert body["providers"]["github"]["client_id"] == "gh-app"


def test_upsert_oauth_user_provisions_viewer(client) -> None:
    user = upsert_oauth_user(
        OAuthIdentity(
            provider="gitlab",
            subject="42",
            username="andrey",
            display_name="Andrey",
            email="andrey@example.com",
        )
    )
    assert user.username == "andrey"
    assert user.global_role == "viewer"
    assert user.auth_provider == "gitlab"
    again = upsert_oauth_user(
        OAuthIdentity(
            provider="gitlab",
            subject="42",
            username="andrey",
            display_name="Andrey Petrov",
            email="andrey@example.com",
        )
    )
    assert again.id == user.id
    assert again.display_name == "Andrey Petrov"


def test_gitlab_oauth_token_is_stored_encrypted(client) -> None:
    from app.persistence.db import get_conn
    from app.security.oauth_tokens import gitlab_credentials
    from app.security.rbac import user_to_dict

    user = upsert_oauth_user(
        OAuthIdentity(
            provider="gitlab",
            subject="99",
            username="andrey",
            display_name="Andrey",
            email="andrey@example.com",
            access_token="secret-token-value",
            refresh_token="refresh-token-value",
            expires_in=3600,
        )
    )
    creds = gitlab_credentials(user.id)
    assert creds is not None
    assert creds["access_token"] == "secret-token-value"
    assert creds["email"] == "andrey@example.com"
    row = get_conn().execute("SELECT oauth_token FROM users WHERE id = ?", (user.id,)).fetchone()
    assert row["oauth_token"]
    assert "secret-token-value" not in row["oauth_token"]
    public = user_to_dict(user)
    assert public["gitlab_linked"] is True
    assert "secret-token-value" not in str(public)
    me = client.get("/api/me", headers={"X-User-Id": user.id})
    assert me.status_code == 200
    assert me.json()["gitlab_linked"] is True
    assert "secret-token-value" not in me.text


def test_login_redirects_to_gitlab(client) -> None:
    set_integration(
        OAUTH_KEY,
        {
            "public_url": "http://localhost:4242",
            "default_role": "viewer",
            "providers": {
                "gitlab": {
                    "enabled": True,
                    "client_id": "id",
                    "client_secret": "secret",
                    "base_url": "https://gitlab.example",
                }
            },
        },
    )
    response = client.get("/api/auth/login/gitlab", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert location.startswith("https://gitlab.example/oauth/authorize")
    assert "client_id=id" in location
    assert "scope=api" in location
    assert "ax_oauth_state" in response.cookies


def test_password_login_register_and_forced_change(tmp_path, monkeypatch, fixture_repo) -> None:
    from fastapi.testclient import TestClient

    from app.config import Settings, get_settings
    from app.indexing.store import store
    from app.main import create_app
    from app.persistence.db import reset_db_connection

    db_file = tmp_path / "auth.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ANSIBLE_INFRA_PATH", str(fixture_repo))
    get_settings.cache_clear()
    reset_db_connection()
    store.initialize(Settings(ansible_infra_path=fixture_repo, database_path=db_file, auth_required=True))
    app = create_app()
    with TestClient(app) as client:
        blocked = client.get("/api/me")
        assert blocked.status_code == 401

        bad = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        assert bad.status_code == 401
        assert client.get("/api/auth/providers").json()["default_credentials"] is True

        login = client.post("/api/auth/login", json={"username": "admin", "password": DEFAULT_ADMIN_PASSWORD})
        assert login.status_code == 200
        assert login.json()["result"]["must_change_password"] is True
        assert login.json()["result"]["uses_default_password"] is True
        assert client.post("/api/auth/password/skip").status_code == 400
        set_cookie = login.headers.get("set-cookie", "")
        assert "ax_session=" in set_cookie
        assert "httponly" in set_cookie.lower()
        assert "max-age=" in set_cookie.lower()
        assert "secure" not in set_cookie.lower()
        for _ in range(5):
            assert client.get("/api/me").status_code == 200
        assert client.get("/api/repository").status_code == 200
        assert client.get("/api/projects").status_code == 200

        changed = client.post(
            "/api/auth/password",
            json={"current_password": DEFAULT_ADMIN_PASSWORD, "new_password": "newadmin1"},
        )
        assert changed.status_code == 200
        assert changed.json()["result"]["must_change_password"] is False
        assert changed.json()["result"]["uses_default_password"] is False
        assert client.get("/api/auth/providers").json()["default_credentials"] is False

        projects = client.get("/api/projects")
        assert projects.status_code == 200

        created = client.post(
            "/api/users",
            json={
                "username": "alice",
                "display_name": "Alice",
                "global_role": "operator",
                "password": "alicepass",
                "must_change_password": False,
            },
        )
        assert created.status_code == 200
        assert created.json()["has_password"] is True

        client.post("/api/auth/logout")
        alice = client.post("/api/auth/login", json={"username": "alice", "password": "alicepass"})
        assert alice.status_code == 200
        client.post("/api/auth/logout")

        registered = client.post(
            "/api/auth/register",
            json={"username": "bob", "password": "bobpass1", "display_name": "Bob"},
        )
        assert registered.status_code == 200
        assert registered.json()["result"]["global_role"] == "viewer"
    reset_db_connection()
    get_settings.cache_clear()


def test_header_cannot_replace_session_user_when_auth_required(tmp_path, monkeypatch, fixture_repo) -> None:
    from fastapi.testclient import TestClient

    from app.config import Settings, get_settings
    from app.indexing.store import store
    from app.main import create_app
    from app.persistence.db import reset_db_connection

    db_file = tmp_path / "auth.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ANSIBLE_INFRA_PATH", str(fixture_repo))
    get_settings.cache_clear()
    reset_db_connection()
    store.initialize(Settings(ansible_infra_path=fixture_repo, database_path=db_file, auth_required=True))
    app = create_app()
    with TestClient(app) as client:
        client.post("/api/auth/login", json={"username": "admin", "password": DEFAULT_ADMIN_PASSWORD})
        client.post(
            "/api/users",
            json={
                "username": "andrey",
                "display_name": "Andrey",
                "global_role": "admin",
                "password": "andreypass",
                "must_change_password": False,
            },
        )
        client.post("/api/auth/logout")
        client.post("/api/auth/login", json={"username": "andrey", "password": "andreypass"})
        me = client.get("/api/me", headers={"X-User-Id": "admin"})
        assert me.status_code == 200
        assert me.json()["username"] == "andrey"
    reset_db_connection()
    get_settings.cache_clear()


def test_parallel_me_requests_keep_session(tmp_path, monkeypatch, fixture_repo) -> None:
    import asyncio

    from httpx import ASGITransport, AsyncClient

    from app.config import Settings, get_settings
    from app.indexing.store import store
    from app.main import create_app
    from app.persistence.db import reset_db_connection

    db_file = tmp_path / "auth-parallel.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ANSIBLE_INFRA_PATH", str(fixture_repo))
    get_settings.cache_clear()
    reset_db_connection()
    store.initialize(Settings(ansible_infra_path=fixture_repo, database_path=db_file, auth_required=True))
    app = create_app()

    async def run() -> None:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            login = await client.post(
                "/api/auth/login",
                json={"username": "admin", "password": DEFAULT_ADMIN_PASSWORD},
            )
            assert login.status_code == 200

            async def hit() -> int:
                response = await client.get("/api/me")
                return response.status_code

            codes = await asyncio.gather(*[hit() for _ in range(40)])
            assert codes == [200] * 40

    asyncio.run(run())
    reset_db_connection()
    get_settings.cache_clear()

