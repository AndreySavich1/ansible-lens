from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from app.security.paths import resolve_under, safe_relpath
from app.services.pending_edits import remember_edit, remember_edits

_SAFE_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
_SAFE_IP = re.compile(r"^[A-Za-z0-9.:_-]+$")


class WriteError(ValueError):
    pass


def _validate_name(value: str, field: str) -> str:
    if not value or not _SAFE_NAME.match(value) or ".." in value:
        raise WriteError(f"invalid {field}: {value!r}")
    return value


def _inventory_dir(repo: Path, project: str) -> Path:
    from app.indexing.layout import detect_repo_layout

    _validate_name(project, "project")
    layout = detect_repo_layout(repo)
    for item in layout.projects:
        if item.id == project and item.inventory_dir is not None:
            return item.inventory_dir
    raise WriteError(f"unknown project: {project}")


def _inventory_file(repo: Path, project: str) -> Path:
    inv_dir = _inventory_dir(repo, project)
    # Prefer existing YAML hosts inventory — never create hosts.ini beside hosts.yml
    # (that shadowed the real inventory on reindex).
    for name in (
        "hosts.yml",
        "hosts.yaml",
        "inventory.yml",
        "inventory.yaml",
        "hosts.ini",
        "hosts",
        "inventory.ini",
    ):
        candidate = inv_dir / name
        if candidate.is_file():
            return candidate
    inv_dir.mkdir(parents=True, exist_ok=True)
    path = inv_dir / "hosts.yml"
    if not path.exists():
        path.write_text("---\nall:\n  children: {}\n", encoding="utf-8")
    return path


def _is_yaml_inventory(path: Path) -> bool:
    return path.suffix.lower() in {".yml", ".yaml"}


def _roundtrip_yaml():
    from ruamel.yaml import YAML

    writer = YAML(typ="rt")
    writer.preserve_quotes = True
    writer.width = 4096
    return writer


def _load_yaml_mapping(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    try:
        data = _roundtrip_yaml().load(text)
    except Exception:
        data = yaml.safe_load(text)
    data = data or {}
    if not isinstance(data, dict):
        raise WriteError(f"{path.name} must be a YAML mapping")
    return data


def _dump_yaml_mapping(path: Path, data: dict[str, Any]) -> None:
    if type(data).__module__.startswith("ruamel"):
        from io import StringIO

        buf = StringIO()
        _roundtrip_yaml().dump(data, buf)
        text = buf.getvalue()
        if text and not text.endswith("\n"):
            text += "\n"
        path.write_text(text, encoding="utf-8")
        return
    dumped = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    if not dumped.lstrip().startswith("---"):
        dumped = "---\n" + dumped
    path.write_text(dumped, encoding="utf-8")


def _yaml_all_children(data: dict[str, Any]) -> dict[str, Any]:
    all_node = data.setdefault("all", {})
    if not isinstance(all_node, dict):
        raise WriteError("inventory.yml all: must be a mapping")
    children = all_node.setdefault("children", {})
    if not isinstance(children, dict):
        raise WriteError("inventory.yml children must be a mapping")
    return children


def _yaml_remove_host_from_tree(node: dict[str, Any], host: str) -> bool:
    removed = False
    hosts = node.get("hosts")
    if isinstance(hosts, dict) and host in hosts:
        del hosts[host]
        removed = True
    children = node.get("children")
    if isinstance(children, dict):
        for child in children.values():
            if isinstance(child, dict) and _yaml_remove_host_from_tree(child, host):
                removed = True
    return removed


def _yaml_ensure_group(children: dict[str, Any], group: str) -> dict[str, Any]:
    node = children.get(group)
    if not isinstance(node, dict):
        node = {}
        children[group] = node
    return node


def _parse_ini_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            current = stripped[1:-1]
            sections.setdefault(current, [])
            continue
        if current is None:
            continue
        sections[current].append(stripped)
    return sections


def _dump_ini_sections(sections: dict[str, list[str]]) -> str:
    blocks: list[str] = []
    for name, lines in sections.items():
        blocks.append(f"[{name}]")
        blocks.extend(lines)
        blocks.append("")
    return "\n".join(blocks).rstrip() + "\n"


def add_host(
    repo: Path,
    project: str,
    *,
    name: str,
    ansible_host: str | None = None,
    groups: list[str] | None = None,
) -> dict[str, Any]:
    host = _validate_name(name, "host")
    if ansible_host and not _SAFE_IP.match(ansible_host):
        raise WriteError(f"invalid ansible_host: {ansible_host!r}")
    group_list = [_validate_name(g, "group") for g in (groups or [])]
    if not group_list:
        raise WriteError("at least one group is required")

    path = _inventory_file(repo, project)
    change_token = _remember_current(repo, [path])
    if _is_yaml_inventory(path):
        data = _load_yaml_mapping(path)
        children = _yaml_all_children(data)
        _yaml_remove_host_from_tree({"children": children}, host)
        for group in group_list:
            node = _yaml_ensure_group(children, group)
            hosts_node = node.setdefault("hosts", {})
            if not isinstance(hosts_node, dict):
                hosts_node = {}
                node["hosts"] = hosts_node
            entry: dict[str, Any] = {}
            if ansible_host:
                entry["ansible_host"] = ansible_host
            hosts_node[host] = entry
        _dump_yaml_mapping(path, data)
        return {
            "project": project,
            "host": host,
            "ansible_host": ansible_host,
            "groups": group_list,
            "file": safe_relpath(repo, path),
            "change_token": change_token,
        }

    sections = _parse_ini_sections(path.read_text(encoding="utf-8"))

    # Remove existing occurrences of host from all plain groups
    for section, lines in list(sections.items()):
        if ":" in section:
            continue
        sections[section] = [ln for ln in lines if ln.split()[0] != host]

    primary = group_list[0]
    host_line = f"{host} ansible_host={ansible_host}" if ansible_host else host
    sections.setdefault(primary, [])
    sections[primary].append(host_line)
    for g in group_list[1:]:
        sections.setdefault(g, [])
        if host not in [ln.split()[0] for ln in sections[g]]:
            sections[g].append(host)

    path.write_text(_dump_ini_sections(sections), encoding="utf-8")
    return {
        "project": project,
        "host": host,
        "ansible_host": ansible_host,
        "groups": group_list,
        "file": safe_relpath(repo, path),
        "change_token": change_token,
    }


def _remember_current(repo: Path, paths: list[Path]) -> str:
    files: list[tuple[str, str | None]] = []
    for path in paths:
        text = path.read_text(encoding="utf-8") if path.is_file() else None
        files.append((safe_relpath(repo, path), text))
    return remember_edits(files)


def _host_var_paths(repo: Path, project: str, host: str) -> list[Path]:
    inv_dir = _inventory_dir(repo, project)
    found: list[Path] = []
    for ext in (".yml", ".yaml"):
        host_vars = inv_dir / "host_vars" / f"{host}{ext}"
        if host_vars.is_file():
            found.append(host_vars)
    return found


def remove_host(repo: Path, project: str, name: str) -> dict[str, Any]:
    host = _validate_name(name, "host")
    path = _inventory_file(repo, project)
    extras = _host_var_paths(repo, project, host)
    change_token = _remember_current(repo, [path, *extras])
    deleted_vars = [safe_relpath(repo, item) for item in extras]
    if _is_yaml_inventory(path):
        data = _load_yaml_mapping(path)
        children = _yaml_all_children(data)
        removed = _yaml_remove_host_from_tree({"children": children}, host)
        if not removed:
            raise WriteError(f"host not found: {host}")
        _dump_yaml_mapping(path, data)
        for host_vars in extras:
            host_vars.unlink(missing_ok=True)
        return {
            "project": project,
            "host": host,
            "file": safe_relpath(repo, path),
            "removed": True,
            "deleted_vars": deleted_vars,
            "change_token": change_token,
        }

    sections = _parse_ini_sections(path.read_text(encoding="utf-8"))
    removed = False
    for section, lines in list(sections.items()):
        if ":" in section:
            continue
        kept = [ln for ln in lines if ln.split()[0] != host]
        if len(kept) != len(lines):
            removed = True
        sections[section] = kept
    if not removed:
        raise WriteError(f"host not found: {host}")
    path.write_text(_dump_ini_sections(sections), encoding="utf-8")
    for host_vars in extras:
        host_vars.unlink(missing_ok=True)
    return {
        "project": project,
        "host": host,
        "file": safe_relpath(repo, path),
        "removed": True,
        "deleted_vars": deleted_vars,
        "change_token": change_token,
    }


def add_group(repo: Path, project: str, *, name: str, children: list[str] | None = None) -> dict[str, Any]:
    group = _validate_name(name, "group")
    kids = [_validate_name(c, "child") for c in (children or [])]
    path = _inventory_file(repo, project)
    if _is_yaml_inventory(path):
        data = _load_yaml_mapping(path)
        children = _yaml_all_children(data)
        node = _yaml_ensure_group(children, group)
        if kids:
            nested = node.setdefault("children", {})
            if not isinstance(nested, dict):
                nested = {}
                node["children"] = nested
            for child in kids:
                nested.setdefault(child, {})
                _yaml_ensure_group(children, child)
        if not isinstance(node.get("hosts"), dict):
            node["hosts"] = {}
        _dump_yaml_mapping(path, data)
        return {
            "project": project,
            "group": group,
            "children": kids,
            "file": safe_relpath(repo, path),
        }

    sections = _parse_ini_sections(path.read_text(encoding="utf-8"))
    if kids:
        section = f"{group}:children"
        sections.setdefault(section, [])
        for child in kids:
            if child not in sections[section]:
                sections[section].append(child)
            sections.setdefault(child, [])
    else:
        sections.setdefault(group, [])
    path.write_text(_dump_ini_sections(sections), encoding="utf-8")
    return {
        "project": project,
        "group": group,
        "children": kids,
        "file": safe_relpath(repo, path),
    }


def _group_vars_file(inv_dir: Path, ref: str) -> Path:
    candidates = [
        inv_dir / "group_vars" / f"{ref}.yml",
        inv_dir / "group_vars" / f"{ref}.yaml",
        inv_dir / "group_vars" / ref / "vars.yml",
        inv_dir / "group_vars" / ref / "main.yml",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return inv_dir / "group_vars" / ref / "vars.yml"


def _format_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str):
        if (
            value == ""
            or value.lower() in {"true", "false", "null", "yes", "no", "~"}
            or re.search(r"[:#{}[\],&*!|>%@`'\"]|\s", value)
        ):
            return json.dumps(value, ensure_ascii=False)
        return value
    return json.dumps(value, ensure_ascii=False)


def _format_key_block(key: str, value: Any) -> str:
    if isinstance(value, (dict, list)):
        dumped = yaml.safe_dump({key: value}, sort_keys=False, allow_unicode=True)
        return dumped if dumped.endswith("\n") else dumped + "\n"
    return f"{key}: {_format_scalar(value)}\n"


def _find_key_span(lines: list[str], key: str) -> tuple[int, int] | None:
    pattern = re.compile(rf"{re.escape(key)}\s*:")
    for index, line in enumerate(lines):
        if not line or line[0].isspace() or line.startswith("---") or line.startswith("..."):
            continue
        if not pattern.match(line):
            continue
        end = index + 1
        while end < len(lines):
            nxt = lines[end]
            if nxt.startswith(" ") or nxt.startswith("\t"):
                end += 1
                continue
            if not nxt.strip():
                look = end + 1
                while look < len(lines) and not lines[look].strip():
                    look += 1
                if look < len(lines) and (lines[look].startswith(" ") or lines[look].startswith("\t")):
                    end = look
                    continue
                break
            break
        while end > index + 1 and not lines[end - 1].strip():
            end -= 1
        return index, end
    return None


def patch_yaml_key(text: str, key: str, value: Any) -> str:
    """Replace or append one top-level key without rewriting the rest of the file."""
    block = _format_key_block(key, value).rstrip("\n")
    if not text.strip():
        return block + "\n"
    lines = text.splitlines()
    span = _find_key_span(lines, key)
    if span is None:
        suffix = text if text.endswith("\n") or not text else text + "\n"
        return suffix + block + "\n"
    start, end = span
    merged = lines[:start] + block.splitlines() + lines[end:]
    body = "\n".join(merged)
    if text.endswith("\n"):
        body += "\n"
    return body


def _previous_key_value(text: str | None, key: str) -> Any:
    if not text:
        return None
    try:
        loaded = yaml.safe_load(text) or {}
    except yaml.YAMLError:
        return None
    if isinstance(loaded, dict):
        return loaded.get(key)
    return None


def set_variable(
    repo: Path,
    project: str,
    *,
    name: str,
    value: Any,
    scope: str,
    scope_ref: str,
) -> dict[str, Any]:
    _validate_name(project, "project")
    var_name = _validate_name(name, "variable")
    if looks_secret_write(var_name):
        raise WriteError("refusing to write secret-like keys via API; use vault workflow")
    if scope == "role-default" or "roles/" in scope or "roles/" in scope_ref:
        raise WriteError("role variables are read-only; override them in inventory")

    inv_dir = _inventory_dir(repo, project)
    if scope == "host":
        ref = _validate_name(scope_ref, "host")
        path = inv_dir / "host_vars" / f"{ref}.yml"
    elif scope in {"group", "service", "all"}:
        ref = _validate_name(scope_ref, "group")
        if ref == "all":
            path = _group_vars_file(inv_dir, "all")
        else:
            path = _group_vars_file(inv_dir, ref)
    else:
        raise WriteError(f"unsupported scope: {scope}")

    if "roles" in path.parts:
        raise WriteError("role variables are read-only; override them in inventory")

    path.parent.mkdir(parents=True, exist_ok=True)
    previous_text = path.read_text(encoding="utf-8") if path.is_file() else None
    before = _previous_key_value(previous_text, var_name)
    path.write_text(patch_yaml_key(previous_text or "", var_name, value), encoding="utf-8")
    relative = safe_relpath(repo, path)
    return {
        "project": project,
        "name": var_name,
        "value": value,
        "scope": scope,
        "scope_ref": scope_ref,
        "file": relative,
        "before": before,
        "change_token": remember_edit(relative, previous_text),
    }


def add_requirement_role(
    repo: Path,
    *,
    name: str,
    src: str,
    version: str | None = None,
) -> dict[str, Any]:
    from app.indexing.git_state import role_short_name

    role_name = _validate_name((name or "").strip(), "role")
    short = role_short_name(role_name)
    if not src or any(ch in src for ch in ";|&`$") or src.strip().startswith("javascript:"):
        raise WriteError("invalid role src")
    if version and (not _SAFE_NAME.match(version.lstrip("v")) and not re.match(r"^v?\d+(\.\d+)*$", version)):
        # allow SemVer-ish tags
        if not re.match(r"^v?[0-9A-Za-z][0-9A-Za-z._-]*$", version):
            raise WriteError(f"invalid version: {version!r}")

    from app.indexing.layout import find_requirements_rel

    rel = find_requirements_rel(repo) or "requirements.yml"
    path = resolve_under(repo, rel)
    text = path.read_text(encoding="utf-8") if path.is_file() else "---\nroles: []\n"
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        data = {}
    roles = data.get("roles") or []
    if not isinstance(roles, list):
        raise WriteError("requirements.yml roles must be a list")

    for entry in roles:
        if isinstance(entry, dict):
            existing_name = str(entry.get("name") or "")
            existing_src = str(entry.get("src") or "")
            if existing_name in {role_name, short} or existing_src.rstrip("/").endswith(role_name):
                raise WriteError(f"role already present: {role_name}")
            if existing_name and role_short_name(existing_name) == short:
                raise WriteError(f"role already present: {role_name}")

    entry: dict[str, Any] = {"src": src, "name": role_name}
    if version:
        entry["version"] = version
    roles.append(entry)
    data["roles"] = roles
    dumped = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    if not dumped.lstrip().startswith("---"):
        dumped = "---\n" + dumped
    path.write_text(dumped, encoding="utf-8")
    return {"name": role_name, "short": short, "src": src, "version": version, "file": rel}


def looks_secret_write(name: str) -> bool:
    lower = name.lower()
    return lower.startswith("vault_") or any(
        hint in lower for hint in ("password", "secret", "token", "private_key", "api_key")
    )
