<p align="center">
  <img src="docs/assets/logo.png" alt="Ansible Lens" width="96" height="96" />
</p>

<h1 align="center">Ansible Lens</h1>

<p align="center">
  <strong>A visual control plane for the Ansible repository you already have.</strong><br/>
  Understand inventory, trace every variable to its source, and ship changes with <code>--check --diff</code> first.
</p>

<p align="center">
  <a href="https://github.com/andreysavich1/ansible-lens/actions/workflows/ci.yml"><img src="https://github.com/andreysavich1/ansible-lens/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue.svg" alt="License: Apache 2.0" /></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/ansible--core-2.16%2B-EE0000?logo=ansible&logoColor=white" alt="ansible-core 2.16+" />
  <img src="https://img.shields.io/badge/docker-ready-2496ED?logo=docker&logoColor=white" alt="Docker" />
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#features">Features</a> ·
  <a href="docs/en/GUIDE.md">Documentation</a> ·
  <a href="docs/ru/GUIDE.md">Документация на русском</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

<p align="center">
  <img src="docs/assets/readme-infrastructure.png" alt="Infrastructure map: projects, environments, playbooks, roles and hosts" width="900" />
</p>

---

## Why Ansible Lens

Ansible repositories grow quietly. After a few years nobody can say which of the five places a variable is set in actually wins, which hosts a playbook will touch in production, or what changed since the last run.

Ansible Lens connects to your existing Git repository and turns it into a living map. It does not replace Ansible, introduce a new inventory format, or require agents on your hosts. `ansible-playbook` stays the execution engine; Lens is the layer that makes it understandable and safe to operate as a team.

- **No migration.** Point Lens at the repository you already use. INI and YAML inventories, `group_vars`, `host_vars`, roles and Galaxy requirements work as they are.
- **Git is the source of truth.** Edits made in Lens become a branch and a merge request, never a silent change on disk.
- **Safe by default.** Every apply is preceded by a successful `--check --diff` preview, and production hosts require an explicit permission.

## Features

| | |
| --- | --- |
| **Explore** | Projects, hosts, groups, playbooks and roles in one place, with full-text search and an interactive infrastructure map. |
| **Trace variables** | See every layer that defines a variable for a host, from role defaults to `host_vars`, in Ansible's precedence order, with a link to the exact file and line. |
| **Ansible Vault** | Encrypted values are decrypted for trusted roles and shown as `[ SECRET ]` to everyone else. The password never leaves the server. |
| **Preview, then apply** | Run `ansible-playbook --check --diff` from the browser with live output, review the diff, then apply exactly the same commit. |
| **Production guard** | Lens resolves which hosts a run will reach. If any of them are production, the run needs the `deploy_production` permission, whatever environment was selected in the UI. |
| **Changes as merge requests** | Edit variables and hosts in the UI. Lens commits them to a branch and opens a GitLab merge request on top of the latest main. |
| **Access control** | Viewer, Operator and Admin roles, globally or per project. Sign in with a local account, GitLab, GitHub, Google or any OIDC provider. |
| **Audit trail** | Every sync, edit, preview and apply is recorded with who did it and when. |
| **Repository sync** | Manual and scheduled `git pull` and `ansible-galaxy install`, with visible errors when something fails. |

<table>
  <tr>
    <td width="50%"><img src="docs/assets/readme-variables.png" alt="Variable trace showing the winning value and the layer it comes from" /></td>
    <td width="50%"><img src="docs/assets/readme-deployments.png" alt="Deployment preview with --check --diff before apply" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Variable trace: the winning value and the layer it comes from</sub></td>
    <td align="center"><sub>Deployments: preview with <code>--check --diff</code> before apply</sub></td>
  </tr>
</table>

## Quick start

**Requirements:** Docker with Docker Compose v2.

```bash
git clone https://github.com/andreysavich1/ansible-lens.git
cd ansible-lens
docker compose up -d --build
```

Open [http://localhost:4242](http://localhost:4242) and sign in as `admin` with password `LensAdmin4242`. Lens will ask you to set a new password before you can continue.

Lens starts empty. Connect your repository in **Settings → Repository**, or set `LENS_REPO_URL` (and `LENS_REPO_TOKEN` for private repositories) in `.env` before the first start.

All state — the SQLite database, cloned repositories and encryption keys — lives in the `lens-data` volume. Upgrading is a rebuild and `docker compose up -d`; the volume is kept.

### Running playbooks against real hosts

Lens runs `ansible-playbook` inside the container, using the hosts and connection variables from your inventory. To reach your hosts, mount an SSH key and, if you use Vault, a password file:

```bash
cp docker-compose.override.example.yml docker-compose.override.yml
# set LENS_SSH_KEY and LENS_VAULT_PASSWORD_FILE in .env
docker compose up -d
```

The key and the Vault password can also be uploaded in **Settings**. See [Passing SSH, Vault and secrets into the container](docs/en/CONTAINER_ENV.md) for every option.

### Describing your environments

Lens detects environments from group names, host name suffixes (`web-01-prod`) and `env` / `environment` variables. To make it explicit, add `.ansible-lens/environments.yml` to your repository:

```yaml
environments:
  - id: production
    label: Production
    protected: true
    groups: [prod]
    group_patterns: ["*_prod"]
    host_suffixes: ["-prod"]
  - id: staging
    label: Staging
    groups: [staging]
    host_var_values: [staging]   # matches env: staging / environment: staging
```

Hosts in a `protected` environment can only be changed by users with the `deploy_production` permission.

## Configuration

Everything is optional. The most common settings:

| Variable | Default | Description |
| --- | --- | --- |
| `AUTH_PUBLIC_URL` | `http://localhost:4242` | Public URL of the UI. Required for OAuth redirects. |
| `AUTH_REQUIRED` | `true` | Require sign-in. Disable only for local development. |
| `LENS_PORT` | `4242` | Host port published by Docker Compose. |
| `LENS_REPO_URL` | — | Repository to connect automatically on first start. |
| `LENS_REPO_BRANCH` | remote default | Branch to track. |
| `LENS_REPO_TOKEN` | — | Access token for a private repository. |
| `REPO_TOKEN_KEY` | generated | Stable key used to encrypt stored Git tokens. Set it in production. |
| `LENS_SSH_KEY` | — | Host path to the private key used by `ansible-playbook`. |
| `LENS_VAULT_PASSWORD_FILE` | — | Host path to the Ansible Vault password file. |
| `LENS_RUN_TIMEOUT_SEC` | `3600` | Hard limit for a single playbook run. |

OAuth providers (GitLab, GitHub, Google, OIDC) are configured in **Settings → Sign-in** or through environment variables. The full list is in [`.env.example`](.env.example) and the [guide](docs/en/GUIDE.md).

## Roles and permissions

| Permission | Viewer | Operator | Admin |
| --- | :---: | :---: | :---: |
| Browse inventory, variables, roles, runs | ✓ | ✓ | ✓ |
| See decrypted Vault values | | ✓ | ✓ |
| Run `--check --diff` previews | | ✓ | ✓ |
| Apply to non-production hosts | | ✓ | ✓ |
| Apply to production hosts | | | ✓ |
| Manage users, sign-in and repository settings | | | ✓ |

Roles can be assigned globally or per project.

## Architecture

```mermaid
flowchart LR
    U[Browser] -->|HTTPS| W[Web UI<br/>React + TanStack Start]
    W -->|/api| A[API<br/>FastAPI]
    A --> I[In-memory index<br/>inventory · vars · playbooks · roles]
    A --> D[(SQLite<br/>users · runs · audit)]
    A -->|clone · pull · push| G[(Your Ansible<br/>Git repository)]
    A -->|ansible-playbook<br/>ansible-galaxy| H[Your hosts]
```

- **Web UI** — React, TanStack Router/Start, Tailwind CSS. Server-rendered, English and Russian.
- **API** — Python 3.12, FastAPI. Scans the repository into an in-memory index and rebuilds it on every sync.
- **Storage** — SQLite for users, settings, run history and the audit trail. No external database needed.
- **Execution** — the real `ansible-playbook` and `ansible-galaxy`, in an isolated process group with a time limit.

Both services ship in a single Docker image.

## Development

Requirements: Python 3.12+, Node.js 22+, Git.

```bash
npm install
npm run api:install
npm run dev:all        # API on :8000, UI on :4242, using the sample repository
```

Set `ANSIBLE_INFRA_PATH=/path/to/your/ansible-repo` to develop against your own repository.

```bash
npm run test:api       # backend tests
npm run typecheck      # TypeScript
npm run lint           # ESLint + Prettier
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

## Documentation

| | English | Русский |
| --- | --- | --- |
| Complete guide | [GUIDE.md](docs/en/GUIDE.md) | [GUIDE.md](docs/ru/GUIDE.md) |
| SSH, Vault and secrets in the container | [CONTAINER_ENV.md](docs/en/CONTAINER_ENV.md) | [CONTAINER_ENV.md](docs/ru/CONTAINER_ENV.md) |
| API reference | `http://localhost:8000/docs` when running locally | |

## Security

Lens handles infrastructure code, Git tokens, SSH keys and Vault passwords. Please report vulnerabilities privately as described in [SECURITY.md](SECURITY.md); the same file contains a hardening checklist for production deployments.

## Contributing

Bug reports, ideas and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) to get started.

## License

Ansible Lens is licensed under the [Apache License 2.0](LICENSE).

Ansible is a registered trademark of Red Hat, Inc. This project is not affiliated with or endorsed by Red Hat.
