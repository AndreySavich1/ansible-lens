#!/usr/bin/env python3
"""Live smoke against a running Ansible Lens (no playbook/apply)."""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from http.cookiejar import CookieJar

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4242"
USER = "admin"
PASSWORD = "LensAdmin4242"


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.failures: list[str] = []
        self.oks: list[str] = []

    def request(self, method: str, path: str, body: object | None = None) -> tuple[int, object]:
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(req, timeout=60) as resp:
                raw = resp.read().decode()
                parsed: object = json.loads(raw) if raw else None
                return resp.status, parsed
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode()
            try:
                parsed = json.loads(raw) if raw else {"detail": raw}
            except json.JSONDecodeError:
                parsed = {"detail": raw}
            return exc.code, parsed

    def check(self, name: str, cond: bool, detail: str = "") -> None:
        if cond:
            self.oks.append(name)
            print(f"  OK  {name}")
        else:
            self.failures.append(f"{name}: {detail}")
            print(f" FAIL {name}: {detail}")


def main() -> int:
    c = Client(BASE)
    print(f"== live smoke {BASE} (no playbook runs) ==")

    status, body = c.request("GET", "/api/health")
    c.check("health", status == 200 and isinstance(body, dict) and body.get("status") == "ok", str(body))

    status, body = c.request("POST", "/api/auth/login", {"username": USER, "password": PASSWORD})
    c.check("login", status == 200, str(body))
    if status != 200:
        print("cannot continue without login")
        return 1

    status, me = c.request("GET", "/api/me")
    c.check("me", status == 200 and isinstance(me, dict) and me.get("global_role") == "admin", str(me))

    status, providers = c.request("GET", "/api/auth/providers")
    c.check("auth providers", status == 200 and isinstance(providers, dict), str(providers))

    status, repo = c.request("GET", "/api/repository")
    c.check(
        "repository live",
        status == 200
        and isinstance(repo, dict)
        and repo.get("data_source") == "live"
        and "oauth2:" not in str(repo.get("remote_url") or ""),
        str(repo)[:400],
    )
    c.check("remote has no token", isinstance(repo, dict) and "@gitlab." not in str(repo.get("remote_url") or ""), str(repo.get("remote_url")))

    status, setup = c.request("GET", "/api/repository/setup")
    c.check("setup", status == 200 and isinstance(setup, dict), str(setup)[:300])
    if isinstance(setup, dict):
        ids = {x["id"]: x["status"] for x in setup.get("checks") or []}
        c.check("setup git", ids.get("git") == "ok", str(ids))
        c.check("setup layout", ids.get("layout") == "ok", str(ids))

    status, conn = c.request("GET", "/api/repository/connection")
    c.check(
        "connection",
        status == 200 and isinstance(conn, dict) and conn.get("configured") is True,
        str(conn),
    )
    if isinstance(conn, dict):
        c.check("connection url clean", "oauth2:" not in str(conn.get("repo_url") or ""), str(conn.get("repo_url")))

    status, auto = c.request("GET", "/api/repository/auto-sync")
    c.check("auto-sync get", status == 200 and isinstance(auto, dict), str(auto))

    status, fs = c.request("GET", "/api/repository/fs?path=")
    c.check(
        "fs root has inventory",
        status == 200 and isinstance(fs, dict) and any(e.get("name") == "inventory" for e in fs.get("entries") or []),
        str(fs)[:400],
    )
    status, inv_file = c.request("GET", "/api/repository/fs?path=inventory/inventory.yml")
    c.check(
        "fs inventory.yml",
        status == 200 and isinstance(inv_file, dict) and "front-pvm-dev" in str(inv_file.get("content") or ""),
        str(inv_file)[:200],
    )

    status, projects = c.request("GET", "/api/projects")
    c.check("projects", status == 200 and isinstance(projects, list) and projects, str(projects)[:300])
    project = projects[0]["id"] if isinstance(projects, list) and projects else "default"
    c.check("project is default", project == "default", project)
    c.check(
        "inventory_path is inventory/",
        isinstance(projects, list) and projects and projects[0].get("inventory_path") == "inventory",
        str(projects[0] if isinstance(projects, list) and projects else None),
    )

    status, detail = c.request("GET", f"/api/projects/{project}")
    c.check("project detail", status == 200 and isinstance(detail, dict), str(detail)[:200])

    status, hosts = c.request("GET", f"/api/projects/{project}/hosts")
    host_names = [h["name"] for h in hosts] if isinstance(hosts, list) else []
    c.check("hosts from git", status == 200 and "front-pvm-dev" in host_names and len(host_names) >= 8, str(host_names))

    status, groups = c.request("GET", f"/api/projects/{project}/groups")
    group_names = [g["name"] for g in groups] if isinstance(groups, list) else []
    c.check("groups from git", status == 200 and "dev-front" in group_names, str(group_names))

    status, inventory = c.request("GET", f"/api/projects/{project}/inventory")
    c.check("inventory", status == 200 and isinstance(inventory, dict), str(inventory)[:200])

    status, playbooks = c.request("GET", f"/api/projects/{project}/playbooks")
    c.check("playbooks", status == 200 and isinstance(playbooks, list) and len(playbooks) >= 1, str(playbooks)[:200])

    status, env = c.request("GET", "/api/environments")
    c.check("environments", status == 200 and isinstance(env, dict), str(env)[:200])

    status, roles = c.request("GET", "/api/roles")
    c.check("roles catalog", status == 200 and isinstance(roles, list) and roles, str(roles)[:200])
    role_short = None
    if isinstance(roles, list) and roles:
        role_short = roles[0].get("short") or roles[0].get("name")
        status, one = c.request("GET", f"/api/roles/{role_short}")
        c.check("role detail", status == 200 and isinstance(one, dict), str(one)[:200])
        status, impact = c.request("GET", f"/api/roles/{role_short}/impact")
        c.check("role impact", status == 200 and isinstance(impact, dict), str(impact)[:200])
        status, versions = c.request("GET", f"/api/roles/{role_short}/versions")
        c.check(
            "role versions",
            status in {200, 400} and isinstance(versions, dict),
            str(versions)[:300],
        )
        if status == 200 and versions.get("current"):
            status, proposal = c.request(
                "POST",
                f"/api/roles/{role_short}/propose-version",
                {"version": versions.get("current"), "apply": False},
            )
            c.check("propose-version dry-run", status == 200 and isinstance(proposal, dict) and proposal.get("applied") is False, str(proposal)[:200])

    status, cols = c.request("GET", "/api/collections")
    c.check("collections", status == 200 and isinstance(cols, list), str(cols)[:200])

    status, variables = c.request("GET", f"/api/projects/{project}/variables")
    c.check("variables", status == 200 and isinstance(variables, list), str(type(variables)))
    if isinstance(variables, list) and variables:
        sample = variables[0]
        vname = sample.get("name")
        status, trace = c.request(
            "GET",
            f"/api/projects/{project}/hosts/front-pvm-dev/variables/{vname}/trace",
        )
        c.check("variable trace", status in {200, 404}, str(trace)[:200] if isinstance(trace, dict) else str(trace))

    status, host = c.request("GET", f"/api/projects/{project}/hosts/front-pvm-dev")
    c.check("host detail", status == 200 and isinstance(host, dict) and bool(host.get("ip")), str(host)[:200])

    status, users = c.request("GET", "/api/users")
    c.check("users list", status == 200 and isinstance(users, list), str(users)[:200])
    status, rbac = c.request("GET", "/api/rbac")
    c.check("rbac matrix", status == 200, str(rbac)[:200])

    status, activity = c.request("GET", "/api/activity?limit=20")
    c.check("activity", status == 200 and isinstance(activity, list), str(activity)[:200])

    status, runs = c.request("GET", "/api/runs")
    c.check("runs list", status == 200 and isinstance(runs, list), str(runs)[:200])

    # Writes that we revert
    status, created_user = c.request(
        "POST",
        "/api/users",
        {
            "username": "lens_smoke",
            "display_name": "Lens Smoke",
            "global_role": "viewer",
            "password": "SmokeTest4242",
        },
    )
    c.check("create user", status == 200 and isinstance(created_user, dict), str(created_user))
    uid = created_user.get("id") if isinstance(created_user, dict) else None
    if uid:
        status, patched = c.request("PATCH", f"/api/users/{uid}", {"display_name": "Lens Smoke 2"})
        c.check("patch user", status == 200 and isinstance(patched, dict), str(patched))
        status, deleted = c.request("DELETE", f"/api/users/{uid}")
        c.check("delete user", status == 200, str(deleted))

    status, patched_proj = c.request("PATCH", f"/api/projects/{project}", {"label": "default-smoke"})
    c.check("patch project label", status == 200 and isinstance(patched_proj, dict), str(patched_proj)[:200])
    c.request("PATCH", f"/api/projects/{project}", {"label": "default"})

    status, var_w = c.request(
        "POST",
        f"/api/projects/{project}/variables",
        {"name": "lens_smoke_flag", "value": "1", "scope": "group", "scope_ref": "dev-front"},
    )
    c.check("write group var", status == 200 and isinstance(var_w, dict), str(var_w))

    status, addh = c.request(
        "POST",
        f"/api/projects/{project}/hosts",
        {"name": "lens-smoke-host", "ansible_host": "10.9.9.9", "groups": ["dev-front"]},
    )
    c.check("add yaml host", status == 200, str(addh))
    status, hosts2 = c.request("GET", f"/api/projects/{project}/hosts")
    names2 = [h["name"] for h in hosts2] if isinstance(hosts2, list) else []
    c.check("yaml host indexed", "lens-smoke-host" in names2, str(names2))
    status, delh = c.request("DELETE", f"/api/projects/{project}/hosts/lens-smoke-host")
    c.check("delete yaml host", status == 200, str(delh))

    status, addg = c.request("POST", f"/api/projects/{project}/groups", {"name": "lens_smoke_group", "children": []})
    c.check("add yaml group", status == 200, str(addg))

    status, reindex = c.request("POST", "/api/repository/reindex")
    c.check("reindex", status == 200 and isinstance(reindex, dict), str(reindex)[:200])

    status, gitsync = c.request("POST", "/api/repository/sync")
    c.check("git sync endpoint reachable", status in {200, 400}, str(gitsync)[:400])

    print()
    print(f"passed={len(c.oks)} failed={len(c.failures)}")
    for item in c.failures:
        print(" -", item)
    return 1 if c.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
