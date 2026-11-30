from __future__ import annotations

import json
from typing import Any

from app.persistence.db import get_conn


def set_integration(key: str, value: dict[str, Any]) -> None:
    conn = get_conn()
    conn.execute(
        "INSERT INTO integration_settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )
    conn.commit()


def get_integration(key: str) -> dict[str, Any] | None:
    conn = get_conn()
    row = conn.execute("SELECT value FROM integration_settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    try:
        value = json.loads(row["value"])
    except Exception:
        return None
    return value if isinstance(value, dict) else None


def list_integrations() -> dict[str, dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT key, value FROM integration_settings").fetchall()
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        try:
            value = json.loads(row["value"])
        except Exception:
            continue
        if isinstance(value, dict):
            out[row["key"]] = value
    return out
