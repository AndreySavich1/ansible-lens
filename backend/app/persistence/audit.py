from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.persistence.db import get_conn


def record_audit(
    *,
    user_id: str,
    action: str,
    object_type: str,
    object_id: str | None = None,
    project: str | None = None,
    before: Any = None,
    after: Any = None,
    git_revision: str | None = None,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    event = {
        "id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "action": action,
        "object_type": object_type,
        "object_id": object_id,
        "project": project,
        "before": before,
        "after": after,
        "git_revision": git_revision,
        "meta": meta or {},
    }
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO audit_events (
          id, timestamp, user_id, action, object_type, object_id, project,
          before_json, after_json, git_revision, meta_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event["id"],
            event["timestamp"],
            event["user_id"],
            event["action"],
            event["object_type"],
            event["object_id"],
            event["project"],
            json.dumps(before) if before is not None else None,
            json.dumps(after) if after is not None else None,
            git_revision,
            json.dumps(meta or {}),
        ),
    )
    conn.commit()
    return event


def list_audit(limit: int = 100, project: str | None = None) -> list[dict[str, Any]]:
    conn = get_conn()
    if project:
        rows = conn.execute(
            """
            SELECT * FROM audit_events
            WHERE project IS NULL OR project = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (project, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audit_events ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_event(row) for row in rows]


def _row_to_event(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "timestamp": row["timestamp"],
        "user": row["user_id"],
        "action": row["action"],
        "object": row["object_type"],
        "object_id": row["object_id"],
        "project": row["project"],
        "before": json.loads(row["before_json"]) if row["before_json"] else None,
        "after": json.loads(row["after_json"]) if row["after_json"] else None,
        "git_revision": row["git_revision"],
        "meta": json.loads(row["meta_json"] or "{}"),
    }
