from __future__ import annotations

import threading
from typing import Any

from app.execution.command_builder import BuiltCommand


def launch_playbook(
    run_id: str,
    command: BuiltCommand,
    *,
    user_id: str | None,
    action: str,
    project: str,
    before: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    """Finish a run that was already stored with status ``running``."""

    def _work() -> None:
        from app.execution.parser import parse_ansible_output
        from app.execution.store import execute_command, run_store
        from app.persistence.audit import record_audit

        try:
            code, stdout, stderr = execute_command(
                command,
                on_output=lambda out, err: run_store.update_logs(run_id, out, err),
            )
            parsed = parse_ansible_output(stdout, stderr, code)
            finalized = run_store.finalize(
                run_id,
                returncode=code,
                stdout=stdout,
                stderr=stderr,
                parsed=parsed,
                user_id=user_id,
            )
            record_audit(
                user_id=user_id or "system",
                action=action,
                object_type="run",
                object_id=finalized.id,
                project=project,
                before=before,
                after={"status": finalized.status, "summary": finalized.summary},
                git_revision=finalized.git_commit,
                meta=meta or {},
            )
        except Exception as exc:
            run_store.fail(run_id, str(exc), user_id=user_id)
            record_audit(
                user_id=user_id or "system",
                action=action,
                object_type="run",
                object_id=run_id,
                project=project,
                before=before,
                after={"status": "failed", "error": str(exc)},
                meta=meta or {},
            )

    threading.Thread(target=_work, name=f"lens-run-{run_id[:8]}", daemon=True).start()
