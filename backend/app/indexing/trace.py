from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.domain.models import GroupRecord, RepositoryIndex, VariableOccurrence
from app.security.redaction import SECRET_PLACEHOLDER, is_vault_value, redact_value


# Lower number = lower precedence (overridden by higher).
SCOPE_PRECEDENCE = {
    "role-default": 10,
    "all": 20,
    "group": 30,
    "service": 40,
    "host": 50,
}
# Vars written in the inventory file lose to group_vars/ and host_vars/ files of the same scope.
INVENTORY_FILE_OFFSET = 1


@dataclass(slots=True)
class TraceLayer:
    scope: str
    scope_label: str
    source: str
    line: int | None
    value: Any
    precedence: int
    effective: bool
    is_secret: bool = False


@dataclass(slots=True)
class VariableTraceResult:
    name: str
    project: str
    host: str
    effective_value: Any
    source: dict[str, Any]
    chain: list[TraceLayer]
    is_secret: bool


def classify_group_scope(group_name: str, group: GroupRecord | None) -> str:
    if group_name in {"all", "ungrouped"}:
        return "all"
    if group and group.children:
        return "group"
    return "service"


def collect_layers_for_variable(
    index: RepositoryIndex,
    project: str,
    host_name: str,
    variable: str,
) -> list[TraceLayer]:
    host = index.hosts.get((project, host_name))
    if host is None:
        return []

    layers: list[TraceLayer] = []
    host_groups = set(host.groups)

    for occ in index.variables:
        if occ.project != project or occ.name != variable:
            continue

        if occ.scope == "role-default":
            if _role_applies_to_host(occ.scope_ref or "", host.roles):
                layers.append(_layer_from_occurrence(occ))
            continue

        if occ.scope == "host" or (occ.scope_ref == host_name and "host_vars" in occ.file):
            if occ.scope_ref and occ.scope_ref != host_name:
                continue
            layers.append(_layer_from_occurrence(occ, scope_override="host"))
            continue

        if occ.scope == "all" or occ.scope_ref == "all":
            layers.append(_layer_from_occurrence(occ, scope_override="all"))
            continue

        ref = occ.scope_ref
        if not ref or ref not in host_groups:
            continue
        group = index.groups.get((project, ref))
        scope = classify_group_scope(ref, group)
        layers.append(_layer_from_occurrence(occ, scope_override=scope))

    if variable in host.variables:
        layers.append(
            TraceLayer(
                scope="host",
                scope_label=f"host inventory ({host_name})",
                source=host.inventory_source or f"inventories/{project}",
                line=None,
                value=host.variables[variable],
                precedence=SCOPE_PRECEDENCE["host"] - INVENTORY_FILE_OFFSET,
                effective=False,
                is_secret=is_vault_value(host.variables[variable]),
            )
        )

    layers.sort(key=lambda layer: (layer.precedence, layer.source, layer.line or 0))

    deduped: list[TraceLayer] = []
    seen: set[tuple[str, str, str]] = set()
    for layer in layers:
        key = (layer.scope, layer.source, repr(layer.value))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(layer)

    if deduped:
        for layer in deduped:
            layer.effective = False
        deduped[-1].effective = True

    return deduped


def trace_variable(
    index: RepositoryIndex,
    project: str,
    host_name: str,
    variable: str,
    *,
    repo_root: Path | None = None,
    reveal: bool = False,
) -> VariableTraceResult | None:
    if (project, host_name) not in index.hosts:
        return None

    chain = collect_layers_for_variable(index, project, host_name, variable)
    if not chain:
        return VariableTraceResult(
            name=variable,
            project=project,
            host=host_name,
            effective_value=None,
            source={},
            chain=[],
            is_secret=False,
        )

    winner = next((layer for layer in reversed(chain) if layer.effective), chain[-1])
    is_secret = winner.is_secret
    effective = (
        _trace_display_value(variable, winner, repo_root, reveal)
        if is_secret
        else redact_value(variable, winner.value)
    )

    redacted_chain: list[TraceLayer] = []
    for layer in chain:
        value = (
            _trace_display_value(variable, layer, repo_root, reveal)
            if layer.is_secret
            else redact_value(variable, layer.value)
        )
        redacted_chain.append(
            TraceLayer(
                scope=layer.scope,
                scope_label=layer.scope_label,
                source=layer.source,
                line=layer.line,
                value=value,
                precedence=layer.precedence,
                effective=layer.effective,
                is_secret=layer.is_secret,
            )
        )

    return VariableTraceResult(
        name=variable,
        project=project,
        host=host_name,
        effective_value=effective,
        source={
            "file": winner.source,
            "line": winner.line,
            "scope": winner.scope,
        },
        chain=redacted_chain,
        is_secret=is_secret,
    )


def _trace_display_value(variable: str, layer: TraceLayer, repo_root: Path | None, reveal: bool) -> Any:
    from app.services.vault_config import reveal_secret_value, vault_has_password

    if not layer.is_secret:
        return redact_value(variable, layer.value)
    if not reveal or not vault_has_password():
        return SECRET_PLACEHOLDER
    return reveal_secret_value(
        variable=variable,
        value=layer.value,
        source_file=layer.source,
        repo_root=repo_root,
    )


def list_host_variable_names(index: RepositoryIndex, project: str, host_name: str) -> list[str]:
    host = index.hosts.get((project, host_name))
    if host is None:
        return []
    names: set[str] = set(host.variables.keys())
    host_groups = set(host.groups)
    for occ in index.variables:
        if occ.project != project:
            continue
        if occ.scope == "role-default":
            if _role_applies_to_host(occ.scope_ref or "", host.roles):
                names.add(occ.name)
            continue
        if occ.scope == "host" and occ.scope_ref == host_name:
            names.add(occ.name)
            continue
        if occ.scope == "all" or occ.scope_ref == "all":
            names.add(occ.name)
            continue
        if occ.scope_ref and occ.scope_ref in host_groups:
            names.add(occ.name)
    return sorted(names)


def _role_applies_to_host(role_ref: str, host_roles: list[str]) -> bool:
    """Match role dir / requirements name against host-attached role shorts."""
    if not role_ref:
        return False
    candidates = {
        role_ref,
        role_ref.removeprefix("ansible-role-"),
        role_ref.split(".")[-1],
        role_ref.split("/")[-1],
    }
    host_set = set(host_roles)
    if candidates & host_set:
        return True
    for hr in host_roles:
        hr_tail = hr.split(".")[-1].removeprefix("ansible-role-")
        if hr_tail in candidates or hr in candidates:
            return True
        if any(c.endswith("." + hr_tail) or c == hr_tail for c in candidates):
            return True
    return False


def list_project_variable_summaries(
    index: RepositoryIndex,
    project: str,
    *,
    repo_root: Path | None = None,
    reveal: bool = False,
) -> list[dict[str, Any]]:
    hosts = [h for (pid, _), h in index.hosts.items() if pid == project]
    summaries: dict[str, dict[str, Any]] = {}
    for host in hosts:
        for name in list_host_variable_names(index, project, host.name):
            result = trace_variable(index, project, host.name, name, repo_root=repo_root, reveal=reveal)
            if result is None:
                continue
            bucket = summaries.setdefault(
                name,
                {
                    "name": name,
                    "project": project,
                    "hosts": [],
                    "sample_effective": result.effective_value,
                    "is_secret": result.is_secret,
                },
            )
            bucket["hosts"].append(
                {
                    "host": host.name,
                    "effectiveValue": result.effective_value,
                    "scope": result.source.get("scope"),
                    "file": result.source.get("file"),
                }
            )
            if result.is_secret:
                bucket["is_secret"] = True
    return sorted(summaries.values(), key=lambda item: item["name"])


def _layer_from_occurrence(occ: VariableOccurrence, scope_override: str | None = None) -> TraceLayer:
    scope = scope_override or occ.scope
    if scope == "role-default":
        label = f"role default ({occ.scope_ref})"
    elif scope == "all":
        label = "all"
    elif scope == "service":
        label = f"service ({occ.scope_ref})"
    elif scope == "group":
        label = f"group ({occ.scope_ref})"
    elif scope == "host":
        label = f"host ({occ.scope_ref})"
    else:
        label = scope

    return TraceLayer(
        scope=scope,
        scope_label=label,
        source=occ.file,
        line=occ.line,
        value=occ.value,
        precedence=SCOPE_PRECEDENCE.get(scope, 0) - (INVENTORY_FILE_OFFSET if occ.from_inventory else 0),
        effective=False,
        is_secret=occ.is_secret,
    )
