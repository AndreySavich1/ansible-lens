from __future__ import annotations

from typing import Any

from app.domain.models import RepositoryIndex
from app.persistence.integration import get_integration, set_integration

META_KEY = "project_meta"


def get_project_meta() -> dict[str, dict[str, str]]:
    raw = get_integration(META_KEY) or {}
    projects = raw.get("projects")
    if not isinstance(projects, dict):
        return {}
    out: dict[str, dict[str, str]] = {}
    for project_id, entry in projects.items():
        if not isinstance(project_id, str) or not project_id.strip():
            continue
        if isinstance(entry, dict):
            label = str(entry.get("label") or project_id).strip() or project_id
            description = str(entry.get("description") or "").strip()
        elif isinstance(entry, str):
            label = entry.strip() or project_id
            description = ""
        else:
            continue
        out[project_id] = {"label": label, "description": description}
    return out


def save_project_meta(projects: dict[str, dict[str, str]]) -> None:
    set_integration(META_KEY, {"projects": projects})


def ensure_project_meta(index: RepositoryIndex) -> dict[str, dict[str, str]]:
    """Seed display labels for every discovered project id (clone/reindex)."""
    current = get_project_meta()
    changed = False
    for project_id in index.projects:
        if project_id not in current:
            current[project_id] = {
                "label": project_id,
                "description": index.projects[project_id].description or "",
            }
            changed = True
        else:
            # Keep custom label; fill empty description from scanner if missing.
            if not current[project_id].get("description") and index.projects[project_id].description:
                current[project_id]["description"] = index.projects[project_id].description
                changed = True
    # Drop meta for projects that no longer exist in the index.
    stale = [pid for pid in current if pid not in index.projects]
    for pid in stale:
        del current[pid]
        changed = True
    if changed:
        save_project_meta(current)
    return current


def update_project_meta(
    project_id: str,
    *,
    label: str | None = None,
    description: str | None = None,
) -> dict[str, str]:
    current = get_project_meta()
    entry = dict(current.get(project_id) or {"label": project_id, "description": ""})
    if label is not None:
        cleaned = label.strip()
        if not cleaned:
            raise ValueError("label must not be empty")
        if len(cleaned) > 64:
            raise ValueError("label must be at most 64 characters")
        entry["label"] = cleaned
    if description is not None:
        entry["description"] = description.strip()[:240]
    current[project_id] = entry
    save_project_meta(current)
    return entry


def project_display(project_id: str, fallback_description: str = "") -> dict[str, str]:
    meta = get_project_meta().get(project_id) or {}
    return {
        "label": str(meta.get("label") or project_id),
        "description": str(meta.get("description") or fallback_description or ""),
    }
