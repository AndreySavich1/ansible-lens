from __future__ import annotations

import subprocess
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.execution.command_builder import BuiltCommand
from app.execution.parser import ParsedRun


@dataclass(slots=True)
class RunRecord:
    id: str
    mode: str
    status: str
    project: str
    inventory: str
    playbook: str
    check: bool
    diff: bool
    limit: str | None
    tags: list[str]
    argv: list[str]
    git_commit: str | None
    started_at: str
    ended_at: str | None = None
    duration_ms: int | None = None
    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    summary: dict[str, Any] = field(default_factory=dict)
    hosts: list[dict[str, Any]] = field(default_factory=list)
    tasks: list[dict[str, Any]] = field(default_factory=list)
    diffs: list[dict[str, Any]] = field(default_factory=list)
    snapshot: dict[str, Any] = field(default_factory=dict)
    preview_of: str | None = None
    error: str | None = None


class RunStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._runs: dict[str, RunRecord] = {}

    def get(self, run_id: str) -> RunRecord | None:
        with self._lock:
            if run_id in self._runs:
                return self._runs[run_id]
        try:
            from app.persistence.runs import load_run

            run = load_run(run_id)
        except Exception:
            return None
        if run is not None:
            with self._lock:
                self._runs[run.id] = run
        return run

    def list(self, project: str | None = None) -> list[RunRecord]:
        try:
            from app.persistence.runs import list_runs as db_list

            persisted = db_list(project)
        except Exception:
            persisted = []
        with self._lock:
            memory = list(self._runs.values())
        by_id = {r.id: r for r in persisted}
        for run in memory:
            by_id[run.id] = run
        runs = list(by_id.values())
        if project:
            runs = [r for r in runs if r.project == project]
        return sorted(runs, key=lambda r: r.started_at, reverse=True)

    def create_running(
        self,
        *,
        mode: str,
        command: BuiltCommand,
        git_commit: str | None,
        snapshot: dict[str, Any],
        preview_of: str | None = None,
        user_id: str | None = None,
    ) -> RunRecord:
        run = RunRecord(
            id=str(uuid.uuid4()),
            mode=mode,
            status="running",
            project=command.project,
            inventory=command.inventory,
            playbook=command.playbook,
            check=command.check,
            diff=command.diff,
            limit=command.limit,
            tags=list(command.tags),
            argv=list(command.argv),
            git_commit=git_commit,
            started_at=datetime.now(timezone.utc).isoformat(),
            snapshot=snapshot,
            preview_of=preview_of,
        )
        with self._lock:
            self._runs[run.id] = run
        self._persist(run, user_id=user_id)
        return run

    def finalize(
        self,
        run_id: str,
        *,
        returncode: int,
        stdout: str,
        stderr: str,
        parsed: ParsedRun,
        user_id: str | None = None,
    ) -> RunRecord:
        with self._lock:
            run = self._runs[run_id]
            ended = datetime.now(timezone.utc)
            started = datetime.fromisoformat(run.started_at)
            run.ended_at = ended.isoformat()
            run.duration_ms = int((ended - started).total_seconds() * 1000)
            run.returncode = returncode
            run.stdout = _safe_log(stdout)
            run.stderr = _safe_log(stderr)
            run.status = parsed.status
            run.summary = {
                "ok": parsed.ok,
                "changed": parsed.changed,
                "failed": parsed.failed,
                "skipped": parsed.skipped,
                "unreachable": parsed.unreachable,
            }
            run.hosts = [
                {
                    "host": h.host,
                    "status": h.status,
                    "ok": h.ok,
                    "changed": h.changed,
                    "failed": h.failed,
                    "skipped": h.skipped,
                    "unreachable": h.unreachable,
                }
                for h in parsed.hosts
            ]
            run.tasks = [
                {
                    "host": t.host,
                    "role": t.role,
                    "task": t.task,
                    "action": t.action,
                    "status": t.status,
                    "diff": t.diff,
                }
                for t in parsed.tasks
            ]
            run.diffs = parsed.diffs
        self._persist(run, user_id=user_id)
        return run

    def update_logs(self, run_id: str, stdout: str, stderr: str) -> None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is None or run.status != "running":
                return
            run.stdout = _safe_log(stdout)
            run.stderr = _safe_log(stderr)
        self._persist(run)

    def fail(self, run_id: str, error: str, stdout: str = "", stderr: str = "", user_id: str | None = None) -> RunRecord:
        with self._lock:
            run = self._runs[run_id]
            ended = datetime.now(timezone.utc)
            started = datetime.fromisoformat(run.started_at)
            run.ended_at = ended.isoformat()
            run.duration_ms = int((ended - started).total_seconds() * 1000)
            run.status = "failed"
            run.error = error
            run.stdout = _safe_log(stdout)
            run.stderr = _safe_log(stderr)
        self._persist(run, user_id=user_id)
        return run

    def _persist(self, run: RunRecord, user_id: str | None = None) -> None:
        try:
            from app.persistence.runs import save_run

            save_run(run, user_id=user_id)
        except Exception:
            # Persistence must not break execution path in early boot/tests.
            pass


run_store = RunStore()


def _safe_log(text: str) -> str:
    from app.security.redaction import redact_log_text

    return redact_log_text(text)


def execute_command(
    command: BuiltCommand,
    *,
    timeout_sec: int | None = None,
    on_output: Any = None,
) -> tuple[int, str, str]:
    """Run ansible-playbook, streaming stdout/stderr to ``on_output(stdout, stderr)``."""
    import time

    from app.config import get_settings

    if timeout_sec is None:
        timeout_sec = get_settings().lens_run_timeout_sec

    try:
        proc = subprocess.Popen(
            command.argv,
            cwd=command.cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=False,
            env=_ansible_env(Path(command.cwd)),
            start_new_session=True,
        )
    except FileNotFoundError as exc:
        return 127, "", f"ansible-playbook not found: {exc}"

    stdout_parts: list[str] = []
    stderr_parts: list[str] = []
    stream_lock = threading.Lock()

    def _read(pipe: Any, parts: list[str]) -> None:
        if pipe is None:
            return
        try:
            for line in iter(pipe.readline, ""):
                with stream_lock:
                    parts.append(line)
        finally:
            pipe.close()

    out_thread = threading.Thread(target=_read, args=(proc.stdout, stdout_parts), daemon=True)
    err_thread = threading.Thread(target=_read, args=(proc.stderr, stderr_parts), daemon=True)
    out_thread.start()
    err_thread.start()

    deadline = time.monotonic() + timeout_sec
    last_emit = 0.0

    def _snapshot() -> tuple[str, str]:
        with stream_lock:
            return "".join(stdout_parts), "".join(stderr_parts)

    while True:
        finished = proc.poll() is not None
        now = time.monotonic()
        if on_output is not None and (finished or now - last_emit >= 0.4):
            snapped_out, snapped_err = _snapshot()
            on_output(snapped_out, snapped_err)
            last_emit = now
        if finished:
            break
        if now >= deadline:
            _kill_process_group(proc)
            proc.wait(timeout=5)
            out_thread.join(timeout=2)
            err_thread.join(timeout=2)
            stdout, stderr = _snapshot()
            notice = f"Lens stopped the run after {timeout_sec} seconds (LENS_RUN_TIMEOUT_SEC)."
            stderr = f"{stderr.rstrip()}\n{notice}\n" if stderr.strip() else f"{notice}\n"
            if on_output is not None:
                on_output(stdout, stderr)
            return 124, stdout, stderr
        time.sleep(0.2)

    out_thread.join(timeout=2)
    err_thread.join(timeout=2)
    stdout, stderr = _snapshot()
    if on_output is not None:
        on_output(stdout, stderr)
    code = proc.returncode if proc.returncode is not None else 1
    return code, stdout, stderr


def _kill_process_group(proc: subprocess.Popen[str]) -> None:
    import os
    import signal

    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, AttributeError):
        proc.kill()


_ANSIBLE_DEFAULT_ROLES = ("~/.ansible/roles", "/usr/share/ansible/roles", "/etc/ansible/roles")


def _roles_search_path(repo_root: Path, current: str) -> list[str]:
    """Setting ANSIBLE_ROLES_PATH hides roles_path from ansible.cfg, so carry it over."""
    import configparser
    import os

    paths = [p for p in current.split(os.pathsep) if p]
    cfg_file = repo_root / "ansible.cfg"
    if cfg_file.is_file():
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            parser.read(cfg_file, encoding="utf-8")
            configured = parser.get("defaults", "roles_path", fallback="")
        except configparser.Error:
            configured = ""
        for raw in configured.split(os.pathsep):
            raw = raw.strip()
            if raw:
                expanded = Path(raw).expanduser()
                paths.append(str(expanded if expanded.is_absolute() else repo_root / expanded))
    paths.append(str(repo_root / "roles"))
    if not current:
        paths.extend(_ANSIBLE_DEFAULT_ROLES)
    return list(dict.fromkeys(paths))


def _ansible_env(repo_root: Path | None = None) -> dict[str, str]:
    import os

    env = os.environ.copy()
    if repo_root is not None:
        env["ANSIBLE_ROLES_PATH"] = os.pathsep.join(
            _roles_search_path(repo_root, env.get("ANSIBLE_ROLES_PATH", ""))
        )
    env.setdefault("ANSIBLE_FORCE_COLOR", "0")
    env.setdefault("ANSIBLE_HOST_KEY_CHECKING", "False")
    env.setdefault("ANSIBLE_RETRY_FILES_ENABLED", "False")
    try:
        from app.services.ssh_config import apply_ssh_env

        apply_ssh_env(env)
    except Exception:
        pass
    for key in (
        "ANSIBLE_VAULT_PASSWORD_FILE",
        "ANSIBLE_VAULT_PASSWORD",
        "LENS_VAULT_PASSWORD",
        "LENS_VAULT_PASSWORD_FILE",
    ):
        env.pop(key, None)
    return env


def build_snapshot(
    *,
    git_commit: str | None,
    requirements_roles: list[dict[str, Any]],
    command: BuiltCommand,
) -> dict[str, Any]:
    return {
        "git_commit": git_commit,
        "requirements_roles": requirements_roles,
        "inventory": command.inventory,
        "playbook": command.playbook,
        "parameters": {
            "check": command.check,
            "diff": command.diff,
            "limit": command.limit,
            "tags": command.tags,
        },
    }
