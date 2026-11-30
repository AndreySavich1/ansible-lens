# Ansible Lens API

## Run

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

Or from repo root:

```bash
chmod +x scripts/dev.sh
./scripts/dev.sh
```

## Data source

Production / Docker: starts **empty** until you connect a repository (Settings or `LENS_REPO_*` env).

Local dev: `scripts/dev.sh` sets `ANSIBLE_INFRA_PATH` to the test fixture automatically.

```bash
export ANSIBLE_INFRA_PATH=/path/to/ansible-infra   # optional local checkout
export LENS_REPO_URL=https://gitlab.com/org/ansible.git   # auto-connect on startup
```

Optional GitLab for role tags:

```bash
export GITLAB_BASE_URL=https://gitlab.example.com
export GITLAB_TOKEN=...
```

## Auth

With `AUTH_REQUIRED=false` (local development only), an admin session may act as another user via the `X-User-Id` header.

GitLab / GitHub / Google / OIDC: configure in **Settings → Sign-in**, or env:

```bash
export AUTH_PUBLIC_URL=http://localhost:4242
export AUTH_DEFAULT_ROLE=viewer
export GITLAB_OAUTH_CLIENT_ID=...
export GITLAB_OAUTH_CLIENT_SECRET=...
export GITLAB_OAUTH_BASE_URL=https://gitlab.example.com   # optional; defaults to GITLAB_BASE_URL or gitlab.com
export GITHUB_OAUTH_CLIENT_ID=...
export GITHUB_OAUTH_CLIENT_SECRET=...
export GOOGLE_OAUTH_CLIENT_ID=...
export GOOGLE_OAUTH_CLIENT_SECRET=...
export OIDC_ISSUER=https://sso.example.com
export OIDC_CLIENT_ID=...
export OIDC_CLIENT_SECRET=...
export OIDC_LABEL="Company SSO"
```

Register this callback in the IdP:

`{AUTH_PUBLIC_URL}/api/auth/callback/<gitlab|github|google|oidc>`

New users are provisioned with `AUTH_DEFAULT_ROLE` (default `viewer`). Admins assign roles in Profile.

Before any run that can change hosts, Lens resolves the hosts the playbook targets. If any of them belong to a production environment (see `.ansible-lens/environments.yml` or the built-in heuristics), the run requires the `deploy_production` permission (Admin by default).

## Tests

```bash
cd backend && .venv/bin/pytest -q
```
