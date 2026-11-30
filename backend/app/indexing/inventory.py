from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from app.domain.models import GroupRecord, HostRecord
from app.security.paths import safe_relpath


META_GROUPS = {"all", "ungrouped"}
MAX_RANGE_HOSTS = 10_000


class _InventoryLoader(yaml.SafeLoader):
    pass


def _construct_vault(loader: yaml.SafeLoader, node: yaml.Node) -> str:
    if isinstance(node, yaml.ScalarNode):
        return f"!vault {loader.construct_scalar(node)}"
    return "!vault"


_InventoryLoader.add_constructor("!vault", _construct_vault)


@dataclass(slots=True)
class ParsedInventory:
    hosts: dict[str, HostRecord] = field(default_factory=dict)
    groups: dict[str, GroupRecord] = field(default_factory=dict)
    all_vars: dict[str, Any] = field(default_factory=dict)
    lines: dict[tuple[str, str], int] = field(default_factory=dict)
    source: str = ""


def discover_inventory_path(project_dir: Path) -> Path | None:
    if not project_dir.is_dir():
        return None
    # Prefer YAML hosts files over hosts.ini so a UI-created empty/partial
    # hosts.ini cannot shadow the real hosts.yml inventory.
    for candidate in (
        project_dir / "hosts.yml",
        project_dir / "hosts.yaml",
        project_dir / "inventory.yml",
        project_dir / "inventory.yaml",
        project_dir / "hosts.ini",
        project_dir / "hosts",
        project_dir / "inventory.ini",
    ):
        if candidate.is_file():
            return candidate
    # directory inventory
    if any(project_dir.iterdir()):
        return project_dir
    return None


def parse_inventory_ini(repo_path: Path, project: str, inventory_file: Path) -> ParsedInventory:
    parsed = ParsedInventory(source=safe_relpath(repo_path, inventory_file))
    hosts, groups = parsed.hosts, parsed.groups
    children_map: dict[str, list[str]] = {}
    section, kind = "ungrouped", "hosts"

    for lineno, raw in enumerate(inventory_file.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped[0] in "#;":
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            section, _, suffix = stripped[1:-1].strip().partition(":")
            kind = suffix if suffix in {"children", "vars"} else "hosts"
            if section not in META_GROUPS:
                groups.setdefault(section, GroupRecord(name=section, project=project))
            continue

        if kind == "children":
            child = stripped.split()[0]
            kids = children_map.setdefault(section, [])
            if child not in kids:
                kids.append(child)
            continue

        if kind == "vars":
            key, sep, value = stripped.partition("=")
            if not sep or not key.strip():
                continue
            key = key.strip()
            target = parsed.all_vars if section == "all" else groups[section].variables if section in groups else None
            if target is None:
                continue
            target[key] = _unquote(value.strip())
            parsed.lines[(section, key)] = lineno
            continue

        tokens = _split_tokens(stripped)
        if not tokens:
            continue
        inline: dict[str, Any] = {}
        for token in tokens[1:]:
            key, sep, value = token.partition("=")
            if sep and key:
                inline[key] = _parse_literal(value)
        for host_name in expand_host_pattern(tokens[0]):
            host = hosts.setdefault(host_name, HostRecord(name=host_name, project=project))
            host.variables.update(inline)
            if "ansible_host" in inline:
                host.ansible_host = str(inline["ansible_host"])
            if section in groups:
                if section not in host.groups:
                    host.groups.append(section)
                if host_name not in groups[section].hosts:
                    groups[section].hosts.append(host_name)

    for parent, kids in children_map.items():
        if parent in META_GROUPS:
            continue
        group = groups.setdefault(parent, GroupRecord(name=parent, project=project))
        group.children = kids
        for child in kids:
            child_group = groups.setdefault(child, GroupRecord(name=child, project=project))
            if parent not in child_group.parents:
                child_group.parents.append(parent)

    _expand_group_hosts(groups)
    return parsed


def parse_inventory_yaml(repo_path: Path, project: str, inventory_file: Path) -> ParsedInventory:
    parsed = ParsedInventory(source=safe_relpath(repo_path, inventory_file))
    hosts, groups = parsed.hosts, parsed.groups
    data = yaml.load(inventory_file.read_text(encoding="utf-8"), Loader=_InventoryLoader) or {}

    def walk(name: str, node: Any) -> None:
        if not isinstance(node, dict):
            return
        if name not in META_GROUPS:
            groups.setdefault(name, GroupRecord(name=name, project=project))
        children = node.get("children") or {}
        if isinstance(children, dict):
            if name in groups:
                groups[name].children = [str(c) for c in children]
            for child_name, child_node in children.items():
                child_name = str(child_name)
                walk(child_name, child_node or {})
                if name not in META_GROUPS and child_name in groups and name not in groups[child_name].parents:
                    groups[child_name].parents.append(name)
        hosts_node = node.get("hosts") or {}
        if isinstance(hosts_node, dict):
            for pattern, host_vars in hosts_node.items():
                for host_name in expand_host_pattern(str(pattern)):
                    host = hosts.setdefault(host_name, HostRecord(name=host_name, project=project))
                    if isinstance(host_vars, dict):
                        host.variables.update(host_vars)
                        if "ansible_host" in host_vars:
                            host.ansible_host = str(host_vars["ansible_host"])
                    if name not in META_GROUPS:
                        if name not in host.groups:
                            host.groups.append(name)
                        if host_name not in groups[name].hosts:
                            groups[name].hosts.append(host_name)
        vars_node = node.get("vars") or {}
        if isinstance(vars_node, dict):
            if name == "all":
                parsed.all_vars.update(vars_node)
            elif name in groups:
                groups[name].variables.update(vars_node)

    if isinstance(data, dict):
        all_node = data.get("all")
        if isinstance(all_node, dict):
            walk("all", all_node)
        else:
            for key, value in data.items():
                walk(str(key), value or {})

    _expand_group_hosts(groups)
    return parsed


def parse_inventory_full(repo_path: Path, project: str, inventory_path: Path) -> ParsedInventory:
    if inventory_path.is_dir():
        discovered = discover_inventory_path(inventory_path)
        if not discovered or not discovered.is_file():
            return ParsedInventory()
        inventory_path = discovered

    if inventory_path.suffix.lower() in {".yml", ".yaml"}:
        parsed = parse_inventory_yaml(repo_path, project, inventory_path)
    else:
        parsed = parse_inventory_ini(repo_path, project, inventory_path)
    _attach_parent_groups_to_hosts(parsed.hosts, parsed.groups)
    return parsed


def parse_inventory(repo_path: Path, project: str, inventory_path: Path) -> tuple[dict[str, HostRecord], dict[str, GroupRecord]]:
    parsed = parse_inventory_full(repo_path, project, inventory_path)
    return parsed.hosts, parsed.groups


_RANGE_RE = re.compile(r"\[([0-9]+|[a-zA-Z]):([0-9]+|[a-zA-Z])(?::([0-9]+))?\]")


def expand_host_pattern(pattern: str) -> list[str]:
    """Expand Ansible host ranges such as web[01:03] or db-[a:c]."""
    match = _RANGE_RE.search(pattern)
    if not match:
        return [pattern]
    start, end, step_raw = match.group(1), match.group(2), match.group(3)
    step = int(step_raw) if step_raw else 1
    if step < 1:
        return [pattern]
    if start.isdigit() and end.isdigit():
        width = len(start) if start.startswith("0") and len(start) > 1 else 0
        values = [str(i).zfill(width) for i in range(int(start), int(end) + 1, step)]
    elif start.isalpha() and end.isalpha():
        values = [chr(c) for c in range(ord(start), ord(end) + 1, step)]
    else:
        return [pattern]
    head, tail = pattern[: match.start()], pattern[match.end() :]
    expanded: list[str] = []
    for value in values:
        for rest in expand_host_pattern(tail):
            expanded.append(f"{head}{value}{rest}")
            if len(expanded) >= MAX_RANGE_HOSTS:
                return expanded
    return expanded


def _expand_group_hosts(groups: dict[str, GroupRecord]) -> None:
    changed = True
    while changed:
        changed = False
        for group in groups.values():
            for child_name in group.children:
                child = groups.get(child_name)
                if not child:
                    continue
                for host_name in child.hosts:
                    if host_name not in group.hosts:
                        group.hosts.append(host_name)
                        changed = True


def _attach_parent_groups_to_hosts(
    hosts: dict[str, HostRecord],
    groups: dict[str, GroupRecord],
) -> None:
    """Ensure host.groups includes every inventory group that lists the host."""
    for group in groups.values():
        for host_name in group.hosts:
            host = hosts.get(host_name)
            if host is None:
                continue
            if group.name not in host.groups and group.name not in META_GROUPS:
                host.groups.append(group.name)


_TOKEN_RE = re.compile(r"""(?:[^\s"']+|"[^"]*"|'[^']*')+""")


def _split_tokens(line: str) -> list[str]:
    # Quotes are kept so inline values can be read as Python literals, like Ansible does.
    tokens: list[str] = []
    for token in _TOKEN_RE.findall(line):
        if token.startswith("#"):
            break
        tokens.append(token)
    return tokens


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        return text[1:-1]
    return text


def _parse_literal(value: str) -> Any:
    try:
        return ast.literal_eval(value)
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return _unquote(value)
