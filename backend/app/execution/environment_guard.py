from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.domain.models import RepositoryIndex
from app.indexing.environments import PROTECTED_ENV_IDS, normalize_environment_id

_STAGING_ENV_IDS = frozenset({"staging"})


@dataclass(slots=True)
class RunTarget:
    hosts: list[str]
    environments: set[str] = field(default_factory=set)
    protected_hosts: list[str] = field(default_factory=list)
    staging_hosts: list[str] = field(default_factory=list)


def resolve_run_target(
    index: RepositoryIndex,
    repo_root: Path,
    *,
    project: str,
    playbook: str,
    inventory: str | None,
    limit: str | None,
) -> RunTarget:
    """Hosts a run can touch and their environments. Unclear patterns widen to every project host."""
    hosts = {name: h for (pid, name), h in index.hosts.items() if pid == project}
    groups = {name: g for (pid, name), g in index.groups.items() if pid == project}

    patterns = _play_host_patterns(repo_root / playbook)
    if patterns is None:
        targets = set(hosts)
    else:
        targets = set()
        for pattern in patterns:
            targets |= _resolve_pattern(pattern, hosts, groups)
    if limit:
        targets &= _resolve_pattern(limit, hosts, groups)

    catalog = index.environment_catalog
    protected_ids = set(PROTECTED_ENV_IDS)
    if catalog is not None:
        protected_ids |= {env.id for env in catalog.environments if env.protected}
    path_envs = _environments_in_path(inventory or "") | _environments_in_path(project)

    target = RunTarget(hosts=sorted(targets))
    for name in target.hosts:
        envs = set(path_envs)
        if catalog is not None:
            envs |= set(catalog.host_environments.get((project, name), []))
        target.environments |= envs
        if envs & protected_ids:
            target.protected_hosts.append(name)
        elif envs & _STAGING_ENV_IDS:
            target.staging_hosts.append(name)
    return target


def _environments_in_path(text: str) -> set[str]:
    found: set[str] = set()
    for token in re.split(r"[^a-z0-9]+", text.lower()):
        env = normalize_environment_id(token)
        if env in PROTECTED_ENV_IDS or env in _STAGING_ENV_IDS:
            found.add(env)
    return found


def _play_host_patterns(path: Path) -> list[str] | None:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    if not isinstance(data, list):
        return None
    patterns: list[str] = []
    for play in data:
        if not isinstance(play, dict):
            continue
        if "import_playbook" in play or "ansible.builtin.import_playbook" in play:
            return None
        raw = play.get("hosts")
        if raw is None:
            continue
        values = raw if isinstance(raw, list) else [raw]
        for value in values:
            text = str(value)
            if "{{" in text or "{%" in text:
                return None
            patterns.append(text)
    return patterns


def _resolve_pattern(pattern: str, hosts: dict, groups: dict) -> set[str]:
    # Exclusions (!) and intersections (&) are ignored, so the result is never narrower than Ansible's.
    tokens = [t.strip() for t in re.split(r"[,:]", pattern) if t.strip()]
    positive = [t.lstrip("&") for t in tokens if not t.startswith("!")]
    if not positive:
        return set(hosts)
    names: set[str] = set()
    for token in positive:
        if token in {"all", "*"}:
            return set(hosts)
        if "{{" in token or token.startswith("~"):
            return set(hosts)
        if token in groups:
            names.update(groups[token].hosts)
        elif token in hosts:
            names.add(token)
        elif any(ch in token for ch in "*?["):
            names.update(h for h in hosts if fnmatch.fnmatch(h, token))
            for gname, group in groups.items():
                if fnmatch.fnmatch(gname, token):
                    names.update(group.hosts)
    return names
