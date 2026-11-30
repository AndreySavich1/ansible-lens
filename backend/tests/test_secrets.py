from __future__ import annotations

from app.persistence.db import init_db, reset_db_connection
from app.security.secrets import decrypt_secret, encrypt_secret
from app.services.repository_config import (
    clear_repository_token,
    get_repository_settings,
    get_repository_token,
    repository_has_token,
    save_repository_settings,
)


def test_encrypt_decrypt_roundtrip(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("REPO_TOKEN_KEY", "test-key-for-unit")
    from app.config import get_settings

    get_settings.cache_clear()
    reset_db_connection()
    init_db()

    cipher = encrypt_secret("glpat-secret-value")
    assert cipher.startswith("enc:v1:")
    assert "glpat-secret-value" not in cipher
    assert decrypt_secret(cipher) == "glpat-secret-value"


def test_repository_token_persist_and_clear(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("REPO_TOKEN_KEY", "test-key-for-unit")
    from app.config import get_settings

    get_settings.cache_clear()
    reset_db_connection()
    init_db()

    save_repository_settings(
        repo_url="https://gitlab.example/group/repo.git",
        branch="main",
        path=str(tmp_path / "repo"),
        name="ansible-infra",
        token="glpat-abc",
    )
    assert repository_has_token()
    assert get_repository_token() == "glpat-abc"

    # Re-save without token keeps existing.
    save_repository_settings(
        repo_url="https://gitlab.example/group/repo.git",
        branch="main",
        path=str(tmp_path / "repo"),
        name="ansible-infra",
        token=None,
        keep_existing_token=True,
    )
    assert get_repository_token() == "glpat-abc"

    from app.services.repository_config import set_repository_token

    set_repository_token("glpat-new")
    assert get_repository_token() == "glpat-new"

    clear_repository_token()
    assert not repository_has_token()
    assert get_repository_token() is None


def test_save_repository_settings_strips_url_token(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("REPO_TOKEN_KEY", "test-key-for-unit")
    from app.config import get_settings

    get_settings.cache_clear()
    reset_db_connection()
    init_db()

    save_repository_settings(
        repo_url="https://oauth2:glpat-from-url@gitlab.example/group/repo.git",
        branch="main",
        path=str(tmp_path / "repo"),
        name="ansible-infra",
        token=None,
    )
    cfg = get_repository_settings()
    assert cfg is not None
    assert cfg["repo_url"] == "https://gitlab.example/group/repo.git"
    assert "glpat-from-url" not in cfg["repo_url"]
    assert get_repository_token() == "glpat-from-url"
