from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass


@dataclass(slots=True)
class FileEdit:
    relative_path: str
    previous_text: str | None


@dataclass(slots=True)
class PendingEdit:
    token: str
    files: tuple[FileEdit, ...]

    @property
    def relative_path(self) -> str:
        return self.files[0].relative_path if self.files else ""

    @property
    def previous_text(self) -> str | None:
        return self.files[0].previous_text if self.files else None


_LOCK = threading.Lock()
_ITEMS: dict[str, PendingEdit] = {}
_PERSIST = False


def remember_edit(relative_path: str, previous_text: str | None) -> str:
    return remember_edits([(relative_path, previous_text)])


def enable_persistence() -> None:
    """Load edits saved before the last restart. Off in unit tests that never open the DB."""
    global _PERSIST
    _PERSIST = True
    for edit in _read_all():
        with _LOCK:
            _ITEMS.setdefault(edit.token, edit)


def disable_persistence() -> None:
    global _PERSIST
    _PERSIST = False


def remember_edits(files: list[tuple[str, str | None]]) -> str:
    token = uuid.uuid4().hex
    snaps = tuple(FileEdit(path, text) for path, text in files)
    edit = PendingEdit(token=token, files=snaps)
    with _LOCK:
        _ITEMS[token] = edit
    _save(edit)
    return token


def get_edit(token: str) -> PendingEdit | None:
    with _LOCK:
        return _ITEMS.get(token)


def list_edits() -> list[PendingEdit]:
    with _LOCK:
        return list(_ITEMS.values())


def clear_edits() -> None:
    with _LOCK:
        _ITEMS.clear()
    if not _PERSIST:
        return
    try:
        conn = _conn()
    except Exception:
        return
    conn.execute("DELETE FROM pending_edits")
    conn.commit()


def pop_edit(token: str) -> PendingEdit | None:
    with _LOCK:
        edit = _ITEMS.pop(token, None)
    if _PERSIST:
        try:
            conn = _conn()
            conn.execute("DELETE FROM pending_edits WHERE token = ?", (token,))
            conn.commit()
        except Exception:
            pass
    return edit


def _conn():
    from app.persistence.db import get_conn

    return get_conn()


def _save(edit: PendingEdit) -> None:
    if not _PERSIST:
        return
    payload = json.dumps(
        [{"path": item.relative_path, "previous": item.previous_text} for item in edit.files]
    )
    try:
        conn = _conn()
        conn.execute(
            "INSERT INTO pending_edits (token, files_json) VALUES (?, ?) "
            "ON CONFLICT(token) DO UPDATE SET files_json = excluded.files_json",
            (edit.token, payload),
        )
        conn.commit()
    except Exception:
        return


def _read_all() -> list[PendingEdit]:
    try:
        conn = _conn()
        rows = conn.execute("SELECT token, files_json FROM pending_edits").fetchall()
    except Exception:
        return []
    found: list[PendingEdit] = []
    for row in rows:
        try:
            raw = json.loads(row["files_json"])
        except json.JSONDecodeError:
            continue
        if not isinstance(raw, list):
            continue
        files = tuple(
            FileEdit(str(item.get("path") or ""), item.get("previous"))
            for item in raw
            if isinstance(item, dict) and item.get("path")
        )
        if files:
            found.append(PendingEdit(token=str(row["token"]), files=files))
    return found
