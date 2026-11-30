from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(slots=True)
class TaskResult:
    host: str
    role: str | None
    task: str
    action: str | None
    status: str
    diff: str | None = None


@dataclass(slots=True)
class HostResult:
    host: str
    status: str
    ok: int = 0
    changed: int = 0
    failed: int = 0
    skipped: int = 0
    unreachable: int = 0
    tasks: list[TaskResult] = field(default_factory=list)


@dataclass(slots=True)
class ParsedRun:
    status: str
    ok: int = 0
    changed: int = 0
    failed: int = 0
    skipped: int = 0
    unreachable: int = 0
    hosts: list[HostResult] = field(default_factory=list)
    tasks: list[TaskResult] = field(default_factory=list)
    diffs: list[dict] = field(default_factory=list)


_PLAY_RE = re.compile(r"^PLAY \[(.+)]")
_TASK_RE = re.compile(r"^TASK \[(.+)]")
_RESULT_RE = re.compile(
    r"^(ok|changed|failed|skipping|unreachable|fatal): \[([^\]]+?)(?: -> [^\]]+)?\]"
    r"(?::\s*(\w+)!)?(?:\s*\(item=.*?\))?(?:\s*=>\s*(.*))?$",
    re.IGNORECASE,
)
_RECAP_RE = re.compile(
    r"^(\S+)\s+:\s+ok=(\d+)\s+changed=(\d+)\s+unreachable=(\d+)\s+failed=(\d+)(?:\s+skipped=(\d+))?",
)
_ROLE_TASK_RE = re.compile(r"^([^:]+)\s*:\s*(.+)$")


def parse_ansible_output(stdout: str, stderr: str = "", returncode: int = 0) -> ParsedRun:
    lines = (stdout or "").splitlines()
    current_task: str | None = None
    current_role: str | None = None
    current_diff_host: str | None = None
    diff_buf: list[str] = []
    tasks: list[TaskResult] = []
    hosts: dict[str, HostResult] = {}

    def flush_diff() -> None:
        nonlocal diff_buf, current_diff_host
        if current_diff_host and diff_buf and tasks:
            text = "\n".join(diff_buf)
            # attach to latest task for host if possible
            for task in reversed(tasks):
                if task.host == current_diff_host and task.diff is None:
                    task.diff = text
                    break
            else:
                tasks[-1].diff = text
        diff_buf = []
        current_diff_host = None

    for raw in lines:
        line = raw.rstrip("\n")
        if line.startswith("--- before") or line.startswith("+++ after") or line.startswith("@@") or line.startswith("+") or line.startswith("-"):
            if current_diff_host is not None or diff_buf:
                diff_buf.append(line)
            continue
        if line.startswith("diff --git") or line.startswith("--- ") or line.startswith("+++ "):
            diff_buf.append(line)
            continue

        flush_diff()

        play_m = _PLAY_RE.match(line)
        if play_m:
            continue

        task_m = _TASK_RE.match(line)
        if task_m:
            label = task_m.group(1).strip()
            role_m = _ROLE_TASK_RE.match(label)
            if role_m:
                current_role = role_m.group(1).strip()
                current_task = role_m.group(2).strip()
            else:
                current_role = None
                current_task = label
            continue

        result_m = _RESULT_RE.match(line)
        if result_m:
            status = result_m.group(1).lower()
            if status == "skipping":
                status = "skipped"
            if status in {"fatal", "failed"}:
                marker = (result_m.group(3) or "").upper()
                status = "unreachable" if marker == "UNREACHABLE" else "failed"
            host = result_m.group(2)
            host_rec = hosts.setdefault(host, HostResult(host=host, status="ok"))
            task = TaskResult(
                host=host,
                role=current_role,
                task=current_task or "unknown",
                action=None,
                status=status,
            )
            tasks.append(task)
            host_rec.tasks.append(task)
            if status == "ok":
                host_rec.ok += 1
            elif status == "changed":
                host_rec.changed += 1
                host_rec.status = "changed"
            elif status == "failed":
                host_rec.failed += 1
                host_rec.status = "failed"
            elif status == "skipped":
                host_rec.skipped += 1
            elif status == "unreachable":
                host_rec.unreachable += 1
                host_rec.status = "unreachable"
            current_diff_host = host
            continue

        recap_m = _RECAP_RE.match(line)
        if recap_m:
            host = recap_m.group(1)
            host_rec = hosts.setdefault(host, HostResult(host=host, status="ok"))
            host_rec.ok = int(recap_m.group(2))
            host_rec.changed = int(recap_m.group(3))
            host_rec.unreachable = int(recap_m.group(4))
            host_rec.failed = int(recap_m.group(5))
            host_rec.skipped = int(recap_m.group(6) or 0)
            if host_rec.failed:
                host_rec.status = "failed"
            elif host_rec.unreachable:
                host_rec.status = "unreachable"
            elif host_rec.changed:
                host_rec.status = "changed"
            continue

        if current_diff_host is not None and line.strip():
            # continuation under a host result may be JSON or diff crumbs
            if line.startswith("{") or line.startswith("}"):
                continue
            diff_buf.append(line)

    flush_diff()

    ok = sum(h.ok for h in hosts.values())
    changed = sum(h.changed for h in hosts.values())
    failed = sum(h.failed for h in hosts.values())
    skipped = sum(h.skipped for h in hosts.values())
    unreachable = sum(h.unreachable for h in hosts.values())

    if returncode != 0 and failed == 0 and unreachable == 0:
        status = "failed"
    elif failed or unreachable:
        status = "failed"
    elif returncode != 0:
        status = "failed"
    else:
        status = "completed"

    diffs = [
        {
            "host": t.host,
            "task": t.task,
            "role": t.role,
            "diff": t.diff,
        }
        for t in tasks
        if t.diff
    ]

    # If ansible crashed before PLAY RECAP, keep stderr hint via failed status
    if not hosts and (stderr or returncode != 0):
        status = "failed"

    return ParsedRun(
        status=status,
        ok=ok,
        changed=changed,
        failed=failed,
        skipped=skipped,
        unreachable=unreachable,
        hosts=list(hosts.values()),
        tasks=tasks,
        diffs=diffs,
    )
