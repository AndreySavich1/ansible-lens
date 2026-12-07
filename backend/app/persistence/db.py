from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from app.config import get_settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  mode TEXT NOT NULL,
  status TEXT NOT NULL,
  project TEXT NOT NULL,
  inventory TEXT NOT NULL,
  playbook TEXT NOT NULL,
  check_mode INTEGER NOT NULL,
  diff INTEGER NOT NULL,
  limit_hosts TEXT,
  tags_json TEXT NOT NULL DEFAULT '[]',
  argv_json TEXT NOT NULL DEFAULT '[]',
  git_commit TEXT,
  started_at TEXT NOT NULL,
  ended_at TEXT,
  duration_ms INTEGER,
  returncode INTEGER,
  stdout TEXT NOT NULL DEFAULT '',
  stderr TEXT NOT NULL DEFAULT '',
  summary_json TEXT NOT NULL DEFAULT '{}',
  hosts_json TEXT NOT NULL DEFAULT '[]',
  tasks_json TEXT NOT NULL DEFAULT '[]',
  diffs_json TEXT NOT NULL DEFAULT '[]',
  snapshot_json TEXT NOT NULL DEFAULT '{}',
  preview_of TEXT,
  error TEXT,
  user_id TEXT
);

CREATE TABLE IF NOT EXISTS pending_edits (
  token TEXT PRIMARY KEY,
  files_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
  id TEXT PRIMARY KEY,
  timestamp TEXT NOT NULL,
  user_id TEXT NOT NULL,
  action TEXT NOT NULL,
  object_type TEXT NOT NULL,
  object_id TEXT,
  project TEXT,
  before_json TEXT,
  after_json TEXT,
  git_revision TEXT,
  meta_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  username TEXT NOT NULL UNIQUE,
  display_name TEXT NOT NULL,
  global_role TEXT NOT NULL,
  project_roles_json TEXT NOT NULL DEFAULT '{}',
  auth_provider TEXT NOT NULL DEFAULT 'local',
  auth_subject TEXT
);

CREATE TABLE IF NOT EXISTS integration_settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);

"""

_lock = threading.RLock()
_local = threading.local()
_seeded_paths: set[str] = set()


def db_path() -> Path:
    settings = get_settings()
    path = settings.database_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_conn() -> sqlite3.Connection:
    """Return a thread-local SQLite connection for the current database path.

    FastAPI runs sync routes on a thread pool. A connection opened for a
    previous test database must not be reused: that database can still have
    OAuth enabled, and the next request then answers 401.
    """
    path = str(db_path())
    conn = getattr(_local, "conn", None)
    if conn is not None and getattr(_local, "path", None) == path:
        return conn
    if conn is not None:
        conn.close()

    conn = sqlite3.connect(path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    _local.conn = conn
    _local.path = path

    with _lock:
        conn.executescript(_SCHEMA)
        _ensure_user_auth_columns(conn)
        _ensure_password_columns(conn)
        _ensure_sessions_table(conn)
        conn.commit()
        if path not in _seeded_paths:
            _seed_users(conn)
            _seeded_paths.add(path)
    return conn


def reset_db_connection() -> None:
    conn = getattr(_local, "conn", None)
    if conn is not None:
        conn.close()
        _local.conn = None
        _local.path = None
    _seeded_paths.clear()
    from app.security.session import reset_session_key_cache
    from app.services.pending_edits import disable_persistence

    reset_session_key_cache()
    disable_persistence()


def init_db() -> None:
    get_conn()
    from app.services.pending_edits import enable_persistence

    enable_persistence()


def _ensure_user_auth_columns(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "auth_provider" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN auth_provider TEXT NOT NULL DEFAULT 'local'")
    if "auth_subject" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN auth_subject TEXT")
    if "oauth_token" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN oauth_token TEXT")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS users_auth_identity "
        "ON users(auth_provider, auth_subject) WHERE auth_subject IS NOT NULL"
    )


def _ensure_sessions_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
          token TEXT PRIMARY KEY,
          user_id TEXT NOT NULL,
          expires_at INTEGER NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS sessions_expires_at ON sessions(expires_at)")


def _ensure_password_columns(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "password_hash" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
    if "must_change_password" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")


def _seed_users(conn: sqlite3.Connection) -> None:
    from app.security.passwords import DEFAULT_ADMIN_PASSWORD, hash_password, verify_password

    existing = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    if not existing:
        conn.execute(
            "INSERT INTO users (id, username, display_name, global_role, project_roles_json, "
            "auth_provider, password_hash, must_change_password) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "admin",
                "admin",
                "Admin",
                "admin",
                "{}",
                "local",
                hash_password(DEFAULT_ADMIN_PASSWORD),
                0,
            ),
        )
        conn.commit()
        return

    admin = conn.execute("SELECT password_hash FROM users WHERE id = 'admin'").fetchone()
    if admin is None:
        return
    stored = admin["password_hash"] if "password_hash" in admin.keys() else None
    if not (stored or "").strip():
        conn.execute(
            "UPDATE users SET password_hash = ?, must_change_password = 0, auth_provider = 'local' WHERE id = 'admin'",
            (hash_password(DEFAULT_ADMIN_PASSWORD),),
        )
        conn.commit()
        return
    # Browsers treat "admin"/"admin" as a leaked password and interrupt login so the session cookie never sticks.
    if verify_password("admin", stored) and not verify_password(DEFAULT_ADMIN_PASSWORD, stored):
        conn.execute(
            "UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = 'admin'",
            (hash_password(DEFAULT_ADMIN_PASSWORD),),
        )
        conn.commit()
