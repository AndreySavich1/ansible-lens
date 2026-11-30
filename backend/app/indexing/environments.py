from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from app.domain.models import HostRecord, RepositoryIndex

ENV_VAR_KEYS = ("ansible_lens_environment", "deployment_environment", "environment", "env")

# Normalized env id -> display label
ENV_LABELS: dict[str, str] = {
    "development": "Development",
    "dev": "Development",
    "staging": "Staging",
    "stage": "Staging",
    "stg": "Staging",
    "production": "Production",
    "prod": "Production",
    "prd": "Production",
    "test": "Test",
    "qa": "QA",
    "uat": "UAT",
    "demo": "Demo",
}

PROTECTED_ENV_IDS = frozenset({"production", "prod", "prd"})

DEFAULT_ENVIRONMENTS: list[dict[str, Any]] = [
    {"id": "development", "label": "Development", "protected": False},
    {"id": "staging", "label": "Staging", "protected": False},
    {"id": "production", "label": "Production", "protected": True},
]

_HOST_SUFFIX_RE = re.compile(
    r"-(?P<env>dev|development|staging|stage|stg|prod|production|demo|test|qa|uat)$",
    re.IGNORECASE,
)


@dataclass(slots=True)
class EnvironmentRecord:
    id: str
    label: str
    protected: bool = False
    source: str = "heuristic"
    host_count: int = 0


@dataclass(slots=True)
class EnvironmentCatalog:
    detected: bool
    source: str
    environments: list[EnvironmentRecord] = field(default_factory=list)
    host_environments: dict[tuple[str, str], list[str]] = field(default_factory=dict)


@dataclass(slots=True)
class _EnvRule:
    id: str
    label: str
    protected: bool
    groups: set[str]
    group_patterns: list[str]
    host_suffixes: list[str]
    host_var_values: set[str]


def _normalize_env_id(raw: str) -> str:
    token = raw.strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "dev": "development",
        "stage": "staging",
        "stg": "staging",
        "prod": "production",
        "prd": "production",
    }
    return aliases.get(token, token)


def _label_for(env_id: str, override: str | None = None) -> str:
    if override:
        return override
    return ENV_LABELS.get(env_id, env_id.replace("_", " ").title())


def _load_config_rules(repo_path: Path) -> list[_EnvRule] | None:
    config_path = repo_path / ".ansible-lens" / "environments.yml"
    if not config_path.is_file():
        return None
    try:
        payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    if not isinstance(payload, dict):
        return None
    rows = payload.get("environments")
    if not isinstance(rows, list):
        return None

    rules: list[_EnvRule] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        env_id = _normalize_env_id(str(row.get("id") or ""))
        if not env_id:
            continue
        match = row.get("match") if isinstance(row.get("match"), dict) else row
        groups = {
            str(g).strip().lower()
            for g in (match.get("groups") or row.get("groups") or [])
            if str(g).strip()
        }
        group_patterns = [
            str(p).strip().lower()
            for p in (match.get("group_patterns") or row.get("group_patterns") or [])
            if str(p).strip()
        ]
        host_suffixes = [
            str(s).strip().lower()
            for s in (match.get("host_suffixes") or row.get("host_suffixes") or [])
            if str(s).strip()
        ]
        host_var_values = {
            _normalize_env_id(str(v))
            for v in (match.get("host_var_values") or row.get("host_var_values") or [])
            if str(v).strip()
        }
        if match.get("host_var_value"):
            host_var_values.add(_normalize_env_id(str(match["host_var_value"])))
        rules.append(
            _EnvRule(
                id=env_id,
                label=_label_for(env_id, str(row.get("label") or "").strip() or None),
                protected=bool(row.get("protected", env_id in PROTECTED_ENV_IDS)),
                groups=groups,
                group_patterns=group_patterns,
                host_suffixes=host_suffixes,
                host_var_values=host_var_values,
            )
        )
    return rules or None


def _heuristic_rules(index: RepositoryIndex) -> list[_EnvRule]:
    discovered: dict[str, _EnvRule] = {}

    def ensure(env_id: str) -> _EnvRule:
        env_id = _normalize_env_id(env_id)
        if env_id not in discovered:
            discovered[env_id] = _EnvRule(
                id=env_id,
                label=_label_for(env_id),
                protected=env_id in PROTECTED_ENV_IDS,
                groups=set(),
                group_patterns=[],
                host_suffixes=[],
                host_var_values=set(),
            )
        return discovered[env_id]

    for (_project, _name), group in index.groups.items():
        gname = group.name.lower()
        if gname in ENV_LABELS or _normalize_env_id(gname) in ENV_LABELS:
            ensure(_normalize_env_id(gname)).groups.add(gname)
        for token in ("development", "staging", "production", "demo", "test", "qa", "uat"):
            if gname == token or gname.endswith(f"_{token}") or gname.startswith(f"{token}_"):
                ensure(token).groups.add(gname)

    for suffix in ("-dev", "-development", "-staging", "-stage", "-stg", "-prod", "-production", "-demo", "-test", "-qa", "-uat"):
        ensure(_normalize_env_id(suffix.lstrip("-"))).host_suffixes.append(suffix)

    return list(discovered.values())


def _group_matches(rule: _EnvRule, group_name: str) -> bool:
    gname = group_name.lower()
    if gname in rule.groups:
        return True
    return any(fnmatch.fnmatch(gname, pattern) for pattern in rule.group_patterns)


def _host_suffix_matches(rule: _EnvRule, host_name: str) -> bool:
    hname = host_name.lower()
    for suffix in rule.host_suffixes:
        if hname.endswith(suffix):
            return True
    match = _HOST_SUFFIX_RE.search(hname)
    if match and _normalize_env_id(match.group("env")) == rule.id:
        return True
    return False


def _host_var_matches(rule: _EnvRule, host: HostRecord) -> bool:
    if not rule.host_var_values:
        return False
    for key in ENV_VAR_KEYS:
        raw = host.variables.get(key)
        if raw is None:
            continue
        if _normalize_env_id(str(raw)) in rule.host_var_values:
            return True
    return False


def _match_host(host: HostRecord, rules: list[_EnvRule]) -> list[str]:
    matched: set[str] = set()
    for rule in rules:
        if any(_group_matches(rule, group) for group in host.groups):
            matched.add(rule.id)
            continue
        if _host_suffix_matches(rule, host.name):
            matched.add(rule.id)
            continue
        if _host_var_matches(rule, host):
            matched.add(rule.id)
    return sorted(matched)


def build_environment_catalog(repo_path: Path, index: RepositoryIndex) -> EnvironmentCatalog:
    config_rules = _load_config_rules(repo_path)
    source = "config" if config_rules else "heuristic"
    rules = config_rules or _heuristic_rules(index)

    host_environments: dict[tuple[str, str], list[str]] = {}
    env_host_counts: dict[str, int] = {}

    for key, host in index.hosts.items():
        envs = _match_host(host, rules)
        if envs:
            host_environments[key] = envs
            for env_id in envs:
                env_host_counts[env_id] = env_host_counts.get(env_id, 0) + 1

    if not env_host_counts:
        total_hosts = len(index.hosts)
        environments = [
            EnvironmentRecord(
                id=row["id"],
                label=row["label"],
                protected=bool(row["protected"]),
                source="default",
                host_count=total_hosts,
            )
            for row in DEFAULT_ENVIRONMENTS
        ]
        return EnvironmentCatalog(
            detected=False,
            source="default",
            environments=environments,
            host_environments={},
        )

    env_ids = sorted(env_host_counts.keys(), key=lambda e: (e not in PROTECTED_ENV_IDS, e))
    rule_by_id = {rule.id: rule for rule in rules}
    environments = [
        EnvironmentRecord(
            id=env_id,
            label=rule_by_id.get(env_id, _EnvRule(env_id, _label_for(env_id), env_id in PROTECTED_ENV_IDS, set(), [], [], set())).label,
            protected=rule_by_id.get(env_id, _EnvRule(env_id, "", env_id in PROTECTED_ENV_IDS, set(), [], [], set())).protected,
            source=source,
            host_count=env_host_counts.get(env_id, 0),
        )
        for env_id in env_ids
    ]
    return EnvironmentCatalog(
        detected=True,
        source=source,
        environments=environments,
        host_environments=host_environments,
    )


def host_matches_environment(
    catalog: EnvironmentCatalog | None,
    project: str,
    host: str,
    environment: str | None,
) -> bool:
    if not environment or catalog is None or not catalog.detected:
        return True
    envs = catalog.host_environments.get((project, host), [])
    if not envs:
        return True
    return _normalize_env_id(environment) in envs


def normalize_environment_id(environment: str | None) -> str | None:
    if not environment:
        return None
    return _normalize_env_id(environment)
