from __future__ import annotations

import json
from typing import Any

from app.execution.store import RunRecord
from app.persistence.db import get_conn


def save_run(run: RunRecord, user_id: str | None = None) -> None:
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO runs (
          id, mode, status, project, inventory, playbook, check_mode, diff,
          limit_hosts, tags_json, argv_json, git_commit, started_at, ended_at,
          duration_ms, returncode, stdout, stderr, summary_json, hosts_json,
          tasks_json, diffs_json, snapshot_json, preview_of, error, user_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          status=excluded.status,
          ended_at=excluded.ended_at,
          duration_ms=excluded.duration_ms,
          returncode=excluded.returncode,
          stdout=excluded.stdout,
          stderr=excluded.stderr,
          summary_json=excluded.summary_json,
          hosts_json=excluded.hosts_json,
          tasks_json=excluded.tasks_json,
          diffs_json=excluded.diffs_json,
          snapshot_json=excluded.snapshot_json,
          error=excluded.error,
          user_id=COALESCE(excluded.user_id, runs.user_id)
        """,
        (
            run.id,
            run.mode,
            run.status,
            run.project,
            run.inventory,
            run.playbook,
            1 if run.check else 0,
            1 if run.diff else 0,
            run.limit,
            json.dumps(run.tags),
            json.dumps(run.argv),
            run.git_commit,
            run.started_at,
            run.ended_at,
            run.duration_ms,
            run.returncode,
            run.stdout,
            run.stderr,
            json.dumps(run.summary),
            json.dumps(run.hosts),
            json.dumps(run.tasks),
            json.dumps(run.diffs),
            json.dumps(run.snapshot),
            run.preview_of,
            run.error,
            user_id,
        ),
    )
    conn.commit()


def fail_orphaned_runs() -> int:
    """A restarted process no longer has the playbook thread. Stop the spinner."""
    from datetime import datetime, timezone

    conn = get_conn()
    now = datetime.now(timezone.utc).isoformat()
    cursor = conn.execute(
        """
        UPDATE runs
        SET status = 'failed',
            ended_at = COALESCE(ended_at, ?),
            error = COALESCE(NULLIF(error, ''), 'Lens restarted while this playbook was running')
        WHERE status = 'running'
        """,
        (now,),
    )
    conn.commit()
    return int(cursor.rowcount or 0)


def load_run(run_id: str) -> RunRecord | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        return None
    return _row_to_run(row)


def list_runs(project: str | None = None) -> list[RunRecord]:
    conn = get_conn()
    if project:
        rows = conn.execute(
            "SELECT * FROM runs WHERE project = ? ORDER BY started_at DESC",
            (project,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM runs ORDER BY started_at DESC").fetchall()
    return [_row_to_run(row) for row in rows]


def _row_to_run(row: Any) -> RunRecord:
    return RunRecord(
        id=row["id"],
        mode=row["mode"],
        status=row["status"],
        project=row["project"],
        inventory=row["inventory"],
        playbook=row["playbook"],
        check=bool(row["check_mode"]),
        diff=bool(row["diff"]),
        limit=row["limit_hosts"],
        tags=json.loads(row["tags_json"] or "[]"),
        argv=json.loads(row["argv_json"] or "[]"),
        git_commit=row["git_commit"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
        duration_ms=row["duration_ms"],
        returncode=row["returncode"],
        stdout=row["stdout"] or "",
        stderr=row["stderr"] or "",
        summary=json.loads(row["summary_json"] or "{}"),
        hosts=json.loads(row["hosts_json"] or "[]"),
        tasks=json.loads(row["tasks_json"] or "[]"),
        diffs=json.loads(row["diffs_json"] or "[]"),
        snapshot=json.loads(row["snapshot_json"] or "{}"),
        preview_of=row["preview_of"],
        error=row["error"],
    )
