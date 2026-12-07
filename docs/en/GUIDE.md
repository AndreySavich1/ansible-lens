<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="120" height="120" />
</p>

<h1 align="center">Ansible Lens — Complete Guide</h1>

<p align="center">
  User and technical documentation (EN)<br/>
  <em>For handing off into a working repository and adopting with a team</em>
</p>

<p align="center">
  <a href="README.md">Docs index</a> ·
  <a href="CONTAINER_ENV.md">SSH and env into the container</a> ·
  <a href="../ru/GUIDE.md">Guide (RU)</a> ·
  <a href="../../README.md">README</a>
</p>

---

Document for handing off into a working repository and adopting with a team.  
Contains both **user** and **technical** sections. This document does not change application code.

---

## Table of contents

1. [For leadership: why this matters](#1-for-leadership-why-this-matters)
2. [For users](#2-for-users)
3. [Installation and startup](#3-installation-and-startup)
4. [Connecting an Ansible repository](#4-connecting-an-ansible-repository)
5. [SSH and environments](#5-ssh-and-environments)
6. [UI sections](#6-ui-sections)
7. [A typical workday](#7-a-typical-workday)
8. [Technical architecture](#8-technical-architecture)
9. [Configuration and deployment](#9-configuration-and-deployment)
10. [Transferring an image without host internet](#10-transferring-an-image-without-host-internet)
11. [Updates and backups](#11-updates-and-backups)
12. [Security](#12-security)
13. [Common problems](#13-common-problems)
14. [Adoption checklist](#14-adoption-checklist)
15. [Appendix: passing variables into the container](#15-appendix-passing-variables-into-the-container)

---

## 1. For leadership: why this matters

### The problem

A large Ansible repository is hard to “see as a whole”: hosts in YAML/INI, variables in layers, roles from Galaxy, unclear which playbook owns what. Preview/apply is usually done by hand in a terminal; history and audit are scattered.

### The solution

**Ansible Lens** is an internal web console on top of **your** Git repository with Ansible.

- Ansible **remains** the engine (`ansible-playbook` inside the container).
- Source of truth is **Git** (inventory, vars, playbooks), not a separate host database.
- Lens provides a map, variable tracing, preview (`--check --diff`), apply, and run history.

### Why adopt it

| Effect | How |
| --- | --- |
| Lower production risk | Mandatory preview with diff before apply |
| Faster incident analysis | Variable Trace: where a value comes from and who “wins” |
| Onboarding | New people see structure without knowing the whole repo |
| Transparency | History + Activity: who ran what |
| Low cost | One Docker container, no AWX / heavy platform |

### What it is not

- Not a replacement for Ansible / Git.
- Not AWX, Semaphore, or CI “instead of” Ansible.
- Not a separate server inventory — only what is in the repository inventory.

---

## 2. For users

### 2.1. In one sentence

Lens is a “map and control panel” over an ansible repository: explore infrastructure, understand variables, safely preview changes, and apply them when needed.

### 2.2. First login

1. Open the UI: `http://<host>:4242` (or your `LENS_PORT` / public URL).
2. Default login: **`admin`** / **`LensAdmin4242`**.
3. Lens asks for a new password right after the first login and cannot be used until it is changed. The login page stops showing the default credentials once they are no longer valid.
4. Use **one** canonical URL (always `localhost` or always the FQDN) — otherwise session cookies break.

Until a repository is connected, the app is empty — that is expected.

### 2.3. Header: project and environment

- **Project** — an Ansible project from `inventories/<name>/` (with a hosts file).
- **Environment** (Development / Staging / Production) — permission and host-filter context, **not** a separate inventory.  
  Apply on **production** is stricter (confirmation + usually Admin rights).

### 2.4. Basic scenarios

**Browse hosts** → Hosts / Inventory.  
**Where does a variable come from** → Variables → pick a host and variable → precedence ladder on the right.  
**Safe run** → Deployments → playbook + limit (+ tags) → Preview → review the diff.  
**Apply** → Apply only after a successful preview of the same command.  
**History** → Runs.  
**Who did what** → Activity.

### 2.5. Team rules

1. On early runs always set **Limit** (host or group).
2. Preview first, then Apply.
3. Tags are Ansible task tags, not role names (`docker` ≠ `clinty.docker`).
4. Hosts and vars are edited in Git (or deliberately via Lens forms); after changes — Sync + Reindex.

---

## 3. Installation and startup

### 3.1. Requirements

| What | Why |
| --- | --- |
| Docker + Docker Compose | Run the service |
| Ansible Git repository | Inventory, playbooks, roles |
| Clone token (for private) | First clone / sync |
| Network to Git and to target hosts over SSH | Indexing and runs |
| Deploy SSH key | Preview/apply to hosts |
| Public key in `authorized_keys` on hosts | Otherwise SSH will refuse |

You do **not** need a separate Ansible install on the Lens host — it is inside the image.

### 3.2. Quick start (build on the host)

```bash
git clone <ansible-lens-repository-URL>.git
cd ansible-lens
docker compose up -d --build
```

UI: **http://localhost:4242**.

Data: Docker volume `lens-data` → inside the container `/data` (SQLite, repo clones, collections).

### 3.3. Optional `.env`

```bash
cp .env.example .env
# fill in only what you need (see section 9)
```

---

## 4. Connecting an Ansible repository

### Via UI

1. **Settings → Repository**.
2. URL, branch, token (for private).
3. Clone.
4. **Reindex** (and Sync roles / Galaxy if needed).

### Via env (auto-connect on first start)

```bash
LENS_REPO_URL=https://gitlab.example.com/org/ansible-infra.git
LENS_REPO_TOKEN=...
LENS_REPO_BRANCH=main
LENS_REPO_NAME=ansible-infra
AUTH_PUBLIC_URL=https://lens.example.com
REPO_TOKEN_KEY=long-random-string
```

After `docker compose up -d --build` the repository is pulled automatically.

### What should appear

In the project selector — folders `inventories/<name>/` **with a hosts file**.  
Playbook-only folders (for example `playbooks/common`) do **not** become projects.

Narrow the project list in the ansible repository:

```yaml
# .ansible-lens/projects.yml
projects:
  - BIZDEV
  - ERIPID
```

---

## 5. SSH and environments

> **Detailed step-by-step guide** (`.env`, override, `docker exec`, offline, common errors):  
> **[CONTAINER_ENV.md](CONTAINER_ENV.md)** — how to pass all variables into the container.

### 5.1. SSH for runs (mount recommended)

This is **not** configuring an SSH role on servers. This is the key the **Lens container** uses to reach managed hosts during Preview/Apply.

```bash
cp docker-compose.override.example.yml docker-compose.override.yml
```

In `.env`:

```bash
LENS_SSH_KEY=/home/deploy/.ssh/id_ed25519
# ANSIBLE_REMOTE_USER=deploy   # if inventory does not set ansible_user
```

```bash
docker compose up -d
```

Inside:

1. The key is mounted as `/run/lens_host_key` (ro).
2. Entrypoint copies it to `/tmp/lens_ssh_key` with mode `600`.
3. For playbooks, `ANSIBLE_PRIVATE_KEY_FILE` is set.

In inventory, prefer:

```yaml
ansible_user: deploy
# ansible_ssh_private_key_file: /tmp/lens_ssh_key   # explicitly if needed
```

Do not point at `~/.ssh/...` from a developer laptop — that path does not exist in the container.

**Alternative:** Settings → SSH — paste a private key (stored encrypted). For production, prefer mount.

### 5.2. Ansible Vault

Lens does not decrypt Ansible Vault.

- Encrypted values and whole vault files stay `[ SECRET ]` in Variables, Variable Trace, and Repository.
- Settings has no Vault section, and Lens does not ask for a vault password.
- Preview and Apply do not receive `ANSIBLE_VAULT_PASSWORD` or `ANSIBLE_VAULT_PASSWORD_FILE`. Those variables are stripped from the playbook environment even if the container has them.

A playbook that must decrypt vault at runtime will fail in Lens. Run that playbook outside Lens, or keep the values it needs in a form Ansible can read without a vault password.

### 5.3. Environment in the header

Permission context and (when markers exist) host filtering. Hosts without env markers are often visible in all environments.

---

## 6. UI sections

| Section | Path | Purpose |
| --- | --- | --- |
| Overview | `/` | Repo and index summary. The repository README is at the bottom. |
| Infrastructure | `/infrastructure` | Relationship map; pin click → inspector below. README at the bottom. |
| Services | `/services` | Services / playbooks |
| Hosts | `/hosts` | Hosts from inventory |
| Variables | `/variables` | Variable Trace, search, edit vars (by permission) |
| Inventory | `/inventory` | Group structure |
| Deployments | `/deployments` | Preview / Apply: config, command preview, tasks, diff |
| Runs | `/runs` | Run history, filters, mobile cards |
| Activity | `/activity` | Action audit |
| Roles / Shared | `/roles`, `/shared` | Roles and requirements. A role README is at the bottom of the role page. |
| Repository | `/repository` | Browse clone files. Vault content stays `[ SECRET ]`. |
| Settings | `/settings` | Repo, sync, health, SSH, sign-in |
| Profile | `/profile` | Password, users (admin) |

### Deployments (brief)

1. Configure — playbook, limit, tags. Suggestions are grouped and come only from the current project.
2. Preview — dry-run `--check --diff`. This can be turned off in Settings.
3. Apply — the same command without `--check`.

On screen: stepper, command preview, summary tiles, hosts touched / tasks with diff, Task explorer, Review changes with colored diff and links into Variables.

---

## 7. A typical workday

1. Settings → Sync repository (+ Sync roles when Galaxy updates).
2. Reindex after material inventory/playbook edits.
3. Select project / environment.
4. Deployments → limit → Preview → review diff.
5. Apply when needed.
6. Runs / Activity — control and audit.

Without Reindex the UI may show a stale picture.

---

## 8. Technical architecture

### 8.1. High-level diagram

```
Engineer → browser (UI)
              ↓  /api/*
         Ansible Lens (one Docker container)
           nginx → Node SSR (UI) + FastAPI (API)
              ↓
         /data: SQLite + Git clone + collections
              ↓
         ansible-playbook / ansible-galaxy
              ↓ SSH
         target hosts
```

### 8.2. Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, TanStack Router/Start, Tailwind |
| Backend | FastAPI, in-memory repo index, SQLite (settings, audit, runs, sessions) |
| Execution | `ansible-playbook` and `ansible-galaxy` in the container |
| Delivery | One multi-stage Dockerfile, port 4242 |

### 8.3. What is stored where

| Data | Location |
| --- | --- |
| Hosts, groups, vars, playbooks | Git (clone under `/data/repos/...`) |
| Index for UI | API process memory (rebuilt by Reindex/Sync) |
| Users, tokens, SSH key (encrypted), runs, audit | SQLite `/data/ansible-lens.db` |
| Galaxy collections | `/data/ansible/collections` etc. |

**Important:** `docker compose up --force-recreate` does **not** delete the volume.  
Full Lens data reset: `docker compose down -v`.

### 8.4. Projects and inventory

- A project = `inventories/<name>/` with a real hosts file (`hosts.yml` preferred over `hosts.ini`).
- When adding hosts via UI, writes go into the existing YAML inventory; `hosts.ini` must not shadow `hosts.yml`.
- Allowlist: `.ansible-lens/projects.yml` in the ansible repo.
- Environments: heuristics / `.ansible-lens/environments.yml`.

### 8.5. Preview / Apply

1. UI sends a request to the API.
2. API builds a safe `ansible-playbook` argv (project inventory, playbook allowlist, limit, tags).
3. The SSH key is injected into the environment when one is configured. Vault passwords are not.
4. Result is parsed (tasks, diff, summary) and written to run history.
5. Apply repeats that command **without** `--check`.

### 8.6. Secrets and redaction

- Names, `vault_*` values and `$ANSIBLE_VAULT` blobs are secret. They are shown as `[ SECRET ]` and are not decrypted.
- The Git token and a stored SSH key are encrypted with `REPO_TOKEN_KEY` and keys under `/data/.secrets`.
- Writing “secret-like” keys through the vars API is intentionally restricted.

### 8.7. CI

GitHub Actions (`.github/workflows/ci.yml`):

1. **api** — pytest backend.
2. **web** — `npm ci`, typecheck, lint, build.
3. **docker** — image build without push.

CI does **not** deploy to your host.

### 8.8. Lens repository layout (reference)

```
ansible-lens/
  src/                 # UI
  backend/app/         # FastAPI, indexing, execution, security
  docker/              # entrypoint, nginx
  Dockerfile
  docker-compose.yml
  docker-compose.override.example.yml
  docker-compose.prod.example.yml
  .env.example
  docs/                # this documentation
```

---

## 9. Configuration and deployment

### 9.1. Main variables

| Variable | Purpose |
| --- | --- |
| `AUTH_PUBLIC_URL` | Public UI URL (OAuth) |
| `AUTH_REQUIRED` | Require login |
| `LENS_PORT` | Host port (default 4242) |
| `LENS_REPO_*` | Auto-connect repo |
| `LENS_SSH_KEY` | Path to private key on the host |
| `LENS_IMAGE_TAG` | Image tag for offline compose |
| `ANSIBLE_REMOTE_USER` | Fallback SSH user |
| `REPO_TOKEN_KEY` | Stable key for encrypting secrets in the DB |
| `DATABASE_PATH` / `REPOS_ROOT` | Paths inside the container |
| `ANSIBLE_INFRA_PATH` | **Dev only** — local checkout instead of clone |

Full template: [`.env.example`](../../.env.example).

### 9.2. Compose files

| File | Role |
| --- | --- |
| `docker-compose.yml` | Base service + volume |
| `docker-compose.override.example.yml` | SSH key mount example → copy to `docker-compose.override.yml` (gitignore) |
| `docker-compose.prod.example.yml` | Offline: `image:` without build on the host |

Do not commit `.env` or `docker-compose.override.yml` with secrets.

---

## 10. Transferring an image without host internet

When the work host has no access to Docker Hub / PyPI / npm:

### On the build machine

```bash
cd ansible-lens
docker build -t ansible-lens:1.0.0 .
docker save ansible-lens:1.0.0 | gzip > ansible-lens-1.0.0.tar.gz
scp ansible-lens-1.0.0.tar.gz user@host:/tmp/
```

### On the host

```bash
gunzip -c /tmp/ansible-lens-1.0.0.tar.gz | docker load
docker images | grep ansible-lens

cp docker-compose.prod.example.yml docker-compose.prod.yml
# in .env: LENS_IMAGE_TAG=1.0.0

docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.override.yml up -d --no-build --force-recreate
```

The name/tag after `docker load` must match `image:` in compose.  
If compose looks for `:latest` but you have `:1.0.0` — fix the tag or `docker tag ...`.

---

## 11. Updates and backups

### Updating Lens code

```bash
cd ansible-lens
git pull
docker compose up -d --build
# or offline: new tar → load → up --no-build --force-recreate
```

After update: Sync + Reindex if needed. Hard refresh the browser.

### Backup

Back up the `lens-data` volume (or the directory with SQLite and `repos/`).  
Keep `REPO_TOKEN_KEY` and the host SSH key separately.

### Full Lens reset (does not touch the Git remote)

```bash
docker compose down -v
docker compose up -d --build   # or --no-build with a ready image
```

After reset, reconnect the repo. Hosts come back as they are **in Git**, not “from Lens memory”.

---

## 12. Security

1. UI only on an internal network / VPN; auth enabled.
2. Change the `admin` password immediately.
3. Prefer mounting the SSH key, not pasting it into Settings. Lens does not accept a vault password.
4. Do not commit `.env`, keys, or override files with secrets.
5. Production Apply — only with limit and after preview.
6. Rotate Git tokens and `REPO_TOKEN_KEY` per company policy.
7. Run logs are redacted, but do not rely on that alone for compliance.

---

## 13. Common problems

| Symptom | What to check |
| --- | --- |
| Empty UI / no hosts | Repo connected? Reindex? Hosts present in Git inventory? |
| One host instead of many | Extra `hosts.ini` beside a full `hosts.yml` in the clone/Git? Sync + Reindex |
| Extra projects | Only `inventories/<name>/` with hosts; allowlist `.ansible-lens/projects.yml` |
| After recreate “everything as before” | Volume `lens-data` still alive; or `LENS_REPO_*` recloned the same Git |
| SSH unreachable | Public key, user, network, private key mount; not `~/.ssh` from a laptop |
| Nearly empty preview | Wrong `--tags` |
| Vault value is `[ SECRET ]` | Expected. Lens does not decrypt vault in the UI or in playbook runs |
| Stale UI | `--build` / new image + hard refresh |
| Port 4242 “wrong” | One Docker daemon / one listener |
| White screen / API 500 | Settings/container logs; UI shows backend error instead of a blank screen |

---

## 14. Adoption checklist

1. Host with Docker networked to Git and target machines.
2. Deploy Lens (`up --build` or offline load).
3. Change admin password; create users / OAuth if needed.
4. Set `AUTH_PUBLIC_URL` and `REPO_TOKEN_KEY`.
5. Connect ansible repository + token → Reindex.
6. Mount the SSH key.
7. Verify Hosts / Variables / Infrastructure.
8. First Preview with `--limit` on one host/group.
9. Review diff → Apply only deliberately.
10. Back up the volume; restrict UI access.
11. Train the team on Preview → Apply and Variable Trace.

---

## 15. Appendix: passing variables into the container

The full guide lives in a separate document (convenient to hand to admins alone):

### → [CONTAINER_ENV.md](CONTAINER_ENV.md)

Briefly:

```bash
cp .env.example .env
# LENS_SSH_KEY=...
# REPO_TOKEN_KEY=...
# AUTH_PUBLIC_URL=...

cp docker-compose.override.example.yml docker-compose.override.yml
docker compose up -d --force-recreate
```

| On the host | In the container |
| --- | --- |
| `$LENS_SSH_KEY` | `/run/lens_host_key` → `/tmp/lens_ssh_key` |

Check: Settings → health (SSH ok) or `docker exec … ls /run/lens_host_key`.

---

## Where to look in the repository

| File | Contents |
| --- | --- |
| [`README.md`](../../README.md) | EN quick start |
| [`docs/en/README.md`](README.md) | English docs index |
| [`docs/ru/README.md`](../ru/README.md) | Russian docs index |
| [`docs/en/GUIDE.md`](GUIDE.md) | This document |
| [`docs/ru/GUIDE.md`](../ru/GUIDE.md) | Full guide (RU) |
| [`docs/en/CONTAINER_ENV.md`](CONTAINER_ENV.md) | SSH and env into the container |
| [`docs/ru/CONTAINER_ENV.md`](../ru/CONTAINER_ENV.md) | Same guide (RU) |
| [`.env.example`](../../.env.example) | All env vars |
| [`docker-compose.yml`](../../docker-compose.yml) | Base compose |
| [`docker-compose.override.example.yml`](../../docker-compose.override.example.yml) | SSH key mount |
| [`docker-compose.prod.example.yml`](../../docker-compose.prod.example.yml) | Offline image |
| [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) | CI |

If the UI diverges from the document — current behavior after `git pull` and image rebuild takes priority.

---

<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="56" height="56" /><br/>
  <sub>Ansible Lens · Visual control plane for Ansible</sub>
</p>
