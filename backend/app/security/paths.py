from __future__ import annotations

from pathlib import Path


class PathTraversalError(ValueError):
    pass


def resolve_under(root: Path, relative: str | Path) -> Path:
    """Resolve a path and ensure it stays under root."""
    root = root.resolve()
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root):
        raise PathTraversalError(f"path escapes repository root: {relative}")
    return candidate


def safe_relpath(root: Path, path: Path) -> str:
    root = root.resolve()
    path = path.resolve()
    if not path.is_relative_to(root):
        raise PathTraversalError(f"path escapes repository root: {path}")
    return str(path.relative_to(root)).replace("\\", "/")
