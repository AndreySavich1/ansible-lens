from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_FIXTURE = _BACKEND_ROOT / "tests" / "fixtures" / "ansible-infra"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Dev/tests: point at a local checkout. Production/Docker: leave unset for empty first run.
    ansible_infra_path: Path | None = None
    database_path: Path = _BACKEND_ROOT / "data" / "ansible-lens.db"
    repos_root: Path = _BACKEND_ROOT / "data" / "repos"
    lens_repo_url: str | None = None
    lens_repo_branch: str | None = None
    lens_repo_token: str | None = None
    lens_repo_name: str | None = None
    lens_vault_password: str | None = None
    lens_run_timeout_sec: int = 3600
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    gitlab_base_url: str | None = None
    gitlab_token: str | None = None
    auth_public_url: str | None = None
    auth_default_role: str = "viewer"
    auth_required: bool = True
    gitlab_oauth_client_id: str | None = None
    gitlab_oauth_client_secret: str | None = None
    gitlab_oauth_base_url: str | None = None
    github_oauth_client_id: str | None = None
    github_oauth_client_secret: str | None = None
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: str | None = None
    oidc_label: str | None = None
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:4242",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:4242",
    ]

    @property
    def using_fixture(self) -> bool:
        if self.ansible_infra_path is None:
            return False
        return self.ansible_infra_path.resolve() == _DEFAULT_FIXTURE.resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
