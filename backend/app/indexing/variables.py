from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from app.domain.models import VariableOccurrence
from app.security.paths import safe_relpath
from app.security.redaction import is_vault_value, looks_like_secret_key


class _LineLoader(yaml.SafeLoader):
    pass


def _construct_vault(loader: yaml.SafeLoader, node: yaml.Node) -> str:
    # Keep encrypted blob opaque; never attempt decryption.
    if isinstance(node, yaml.ScalarNode):
        return f"!vault {loader.construct_scalar(node)}"
    return "!vault"


def _construct_mapping(loader: yaml.SafeLoader, node: yaml.MappingNode) -> dict[str, Any]:
    mapping: dict[str, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=False)
        value = loader.construct_object(value_node, deep=False)
        if isinstance(key, str):
            mapping[key] = value
            mapping[f"__line__:{key}"] = key_node.start_mark.line + 1
    return mapping


_LineLoader.add_constructor("!vault", _construct_vault)
_LineLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_mapping,
)


def load_vars_file(path: Path) -> tuple[dict[str, Any], dict[str, int]]:
    if not path.is_file():
        return {}, {}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return {}, {}
    text = raw
    if raw.lstrip().startswith("$ANSIBLE_VAULT"):
        from app.services.vault_config import decrypt_vault_ciphertext

        decrypted = decrypt_vault_ciphertext(raw)
        if not decrypted:
            return {}, {}
        text = decrypted
    try:
        data = yaml.load(text, Loader=_LineLoader) or {}
    except yaml.YAMLError:
        return {}, {}
    if not isinstance(data, dict):
        return {}, {}
    values: dict[str, Any] = {}
    lines: dict[str, int] = {}
    for key, value in data.items():
        if key.startswith("__line__:"):
            continue
        values[key] = value
        line_key = f"__line__:{key}"
        if line_key in data and isinstance(data[line_key], int):
            lines[key] = data[line_key]
    return values, lines


def collect_role_defaults(repo_path: Path, project: str) -> list[VariableOccurrence]:
    """Read roles/*/defaults/main.yml — generated roles/ tree, not Git source."""
    roles_dir = repo_path / "roles"
    if not roles_dir.is_dir():
        return []

    found: list[VariableOccurrence] = []
    for role_dir in sorted(roles_dir.iterdir()):
        if not role_dir.is_dir() or role_dir.name.startswith("."):
            continue
        for rel in ("defaults/main.yml", "defaults/main.yaml"):
            path = role_dir / rel
            if not path.is_file():
                continue
            values, lines = load_vars_file(path)
            file_rel = safe_relpath(repo_path, path)
            for key, value in values.items():
                found.append(
                    VariableOccurrence(
                        name=key,
                        project=project,
                        value=value,
                        file=file_rel,
                        line=lines.get(key),
                        scope="role-default",
                        scope_ref=role_dir.name,
                        is_secret=looks_like_secret_key(key) or is_vault_value(value),
                    )
                )
    return found


def collect_project_variables(
    repo_path: Path,
    project: str,
    inventory_dir: Path,
) -> list[VariableOccurrence]:
    occurrences: list[VariableOccurrence] = []

    # inventory-local group_vars / host_vars
    for base_name, scope_kind in (("group_vars", "group"), ("host_vars", "host")):
        base = inventory_dir / base_name
        if not base.exists():
            continue
        occurrences.extend(_scan_vars_tree(repo_path, project, base, scope_kind))

    # optional repo-root group_vars/host_vars (shared location — still tagged by discovery context)
    for base_name, scope_kind in (("group_vars", "group"), ("host_vars", "host")):
        base = repo_path / base_name
        if base.is_dir():
            occurrences.extend(_scan_vars_tree(repo_path, project, base, scope_kind, scope_prefix="root"))

    return occurrences


def _scan_vars_tree(
    repo_path: Path,
    project: str,
    base: Path,
    scope_kind: str,
    scope_prefix: str | None = None,
) -> list[VariableOccurrence]:
    found: list[VariableOccurrence] = []
    if base.is_file():
        return found

    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        if not _is_vars_file(base, path):
            continue
        rel = safe_relpath(repo_path, path)
        scope_ref = _scope_ref(base, path, scope_kind)
        is_vault_file = "vault" in path.name.lower()
        encrypted_file = False
        try:
            encrypted_file = path.read_text(encoding="utf-8").lstrip().startswith("$ANSIBLE_VAULT")
        except OSError:
            encrypted_file = False
        values, lines = load_vars_file(path)
        for key, value in values.items():
            secret = is_vault_file or encrypted_file or looks_like_secret_key(key) or is_vault_value(value)
            found.append(
                VariableOccurrence(
                    name=key,
                    project=project,
                    value=value,
                    file=rel,
                    line=lines.get(key),
                    scope="all" if scope_ref in {None, "all"} and scope_kind == "group" else scope_kind,
                    scope_ref=scope_ref,
                    is_secret=secret,
                )
            )
    return found


_VARS_SUFFIXES = {".yml", ".yaml", ".json", ""}
_NOT_VARS_SUFFIXES = {".md", ".txt", ".j2", ".bak", ".orig", ".swp", ".retry", ".ini", ".cfg", ".sh", ".py"}


def _is_vars_file(base: Path, path: Path) -> bool:
    if path.name.startswith("."):
        return False
    suffix = path.suffix.lower()
    if suffix in _VARS_SUFFIXES:
        return True
    # A top-level file named after a dotted host or group, e.g. host_vars/db.example.com.
    return len(path.relative_to(base).parts) == 1 and suffix not in _NOT_VARS_SUFFIXES


def _scope_ref(base: Path, path: Path, scope_kind: str) -> str | None:
    # host_vars/web1.yml, host_vars/web1/main.yml and extensionless host_vars/web1.example.com
    # all name the host (or group) the same way Ansible does.
    parts = path.relative_to(base).parts
    if len(parts) > 1:
        return parts[0]
    if path.suffix.lower() in {".yml", ".yaml", ".json"}:
        return path.stem
    return path.name
