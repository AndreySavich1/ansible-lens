from __future__ import annotations

import threading


_sync_lock = threading.Lock()


def try_acquire_sync_lock() -> bool:
    return _sync_lock.acquire(blocking=False)


def release_sync_lock() -> None:
    if _sync_lock.locked():
        _sync_lock.release()


def is_sync_in_progress() -> bool:
    return _sync_lock.locked()
