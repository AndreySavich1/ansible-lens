from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.indexing.store import store
from app.main import create_app
from app.persistence.db import reset_db_connection

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "ansible-infra"


@pytest.fixture()
def fixture_repo() -> Path:
    return FIXTURE_ROOT


@pytest.fixture()
def client(fixture_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("ANSIBLE_INFRA_PATH", str(fixture_repo))
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    get_settings.cache_clear()
    reset_db_connection()
    settings = Settings(ansible_infra_path=fixture_repo, database_path=db_file, auth_required=False)
    store.initialize(settings)
    from app.services.pending_edits import clear_edits

    clear_edits()
    app = create_app()
    from app.security.rbac import create_user, get_user

    if get_user("operator") is None:
        create_user(
            username="operator",
            display_name="Operator",
            global_role="operator",
            project_roles={"BIZDEV": "operator", "OPS": "operator"},
            must_change_password=False,
        )
    if get_user("viewer") is None:
        create_user(
            username="viewer",
            display_name="Viewer",
            global_role="viewer",
            project_roles={"BIZDEV": "viewer", "OPS": "viewer"},
            must_change_password=False,
        )
    if get_user("ivan") is None:
        create_user(
            username="ivan",
            display_name="Ivan",
            global_role="operator",
            project_roles={"BIZDEV": "operator", "OPS": "viewer"},
            must_change_password=False,
        )
    with TestClient(app) as test_client:
        yield test_client
    reset_db_connection()
    get_settings.cache_clear()
