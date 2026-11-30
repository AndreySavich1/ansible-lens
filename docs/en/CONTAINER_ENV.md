<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="120" height="120" />
</p>

<h1 align="center">Passing variables into the container</h1>

<p align="center">
  SSH · Vault · Git · OAuth · ports · offline image<br/>
  <em>Ansible Lens · admin guide</em>
</p>

<p align="center">
  <a href="README.md">← Docs index</a> ·
  <a href="GUIDE.md">Complete guide</a> ·
  <a href="../../.env.example">.env.example</a>
</p>

---

## Why this is needed

Ansible Lens runs **inside Docker**. For Preview/Apply, private-repo clone, and Vault decryption to work, the container needs:

- paths to **files** on the host (SSH key, vault password) — via **volume mount**;
- **string settings** (URL, tokens, port) — via **`.env` / `environment`**.

Recommended model for secrets: **file on the host disk → mount read-only**, not plaintext in compose.

---

## Quick checklist

| What | How to pass | Required? |
| --- | --- | --- |
| UI port | `LENS_PORT` in `.env` | No (default `4242`) |
| Public URL | `AUTH_PUBLIC_URL` | Yes for OAuth / prod |
| Ansible Git (auto) | `LENS_REPO_URL` + `TOKEN` + … | No (can use UI) |
| Deploy SSH key | `LENS_SSH_KEY` + volume | Yes for real runs |
| Vault password | `LENS_VAULT_PASSWORD_FILE` + volume | If the repo has vault |
| Remote user | `ANSIBLE_REMOTE_USER` | If not in inventory |
| DB encryption | `REPO_TOKEN_KEY` | Recommended in prod |
| OAuth | `*_OAUTH_*` | Optional |

---

## 1. Prepare files on the host

```bash
# Example paths — substitute your own
ls -la /home/deploy/.ssh/id_ed25519          # private deploy key
ls -la /home/deploy/secrets/ansible_vault_pass   # one line — vault password
chmod 600 /home/deploy/.ssh/id_ed25519
chmod 600 /home/deploy/secrets/ansible_vault_pass
```

The vault password file is a plain text file with **one line** (the Ansible Vault password), without quotes.

---

## 2. The `.env` file

```bash
cd ansible-lens
cp .env.example .env
```

Minimal working example:

```bash
# --- UI / auth ---
AUTH_PUBLIC_URL=http://lens.example.com:4242
AUTH_REQUIRED=true
LENS_PORT=4242

# --- Encrypt secrets in SQLite (set once; do not change without migration) ---
REPO_TOKEN_KEY=replace-with-a-long-random-string

# --- Paths to files ON THE HOST (for docker-compose.override) ---
LENS_SSH_KEY=/home/deploy/.ssh/id_ed25519
LENS_VAULT_PASSWORD_FILE=/home/deploy/secrets/ansible_vault_pass

# --- Optional: fallback SSH user ---
ANSIBLE_REMOTE_USER=deploy

# --- Optional: auto-connect ansible repo on first start ---
# LENS_REPO_URL=https://gitlab.example.com/org/ansible-infra.git
# LENS_REPO_BRANCH=main
# LENS_REPO_TOKEN=glpat-xxxxxxxx
# LENS_REPO_NAME=ansible-infra
```

Full list — in [`.env.example`](../../.env.example).

---

## 3. Override: mount SSH and Vault

```bash
cp docker-compose.override.example.yml docker-compose.override.yml
```

Contents (already in the example):

```yaml
services:
  ansible-lens:
    environment:
      ANSIBLE_REMOTE_USER: ${ANSIBLE_REMOTE_USER:-}
      ANSIBLE_VAULT_PASSWORD_FILE: /run/lens_vault_pass
    volumes:
      - ${LENS_SSH_KEY}:/run/lens_host_key:ro
      - ${LENS_VAULT_PASSWORD_FILE}:/run/lens_vault_pass:ro
```

What happens inside:

| On the host | In the container | Who uses it |
| --- | --- | --- |
| `$LENS_SSH_KEY` | `/run/lens_host_key` → copied to `/tmp/lens_ssh_key` (600) | `ANSIBLE_PRIVATE_KEY_FILE` for playbook |
| `$LENS_VAULT_PASSWORD_FILE` | `/run/lens_vault_pass` | `ANSIBLE_VAULT_PASSWORD_FILE` for playbook / vault view |

Start:

```bash
docker compose up -d
# or after changing env:
docker compose up -d --force-recreate
```

---

## 4. How to verify it arrived

```bash
# Container is up
docker compose ps

# SSH key inside
docker exec ansible-lens-ansible-lens-1 ls -la /run/lens_host_key /tmp/lens_ssh_key

# Vault password file
docker exec ansible-lens-ansible-lens-1 ls -la /run/lens_vault_pass
docker exec ansible-lens-ansible-lens-1 wc -c /run/lens_vault_pass

# Env (without printing full secrets)
docker exec ansible-lens-ansible-lens-1 printenv | grep -E 'ANSIBLE_|AUTH_|LENS_|REPO_' | sed 's/=.*/=***/'
```

In the UI:

- **Settings → health** — SSH / Vault = ok  
- **Settings → Ansible Vault** — chip “mounted” or “stored” + “decryption enabled”  
- **Repository** → open `**/vault.yml` — should decrypt (if the password is correct)

---

## 5. Alternatives: not only mount

### SSH

| Method | When |
| --- | --- |
| **Mount** (`LENS_SSH_KEY`) | Recommended for prod |
| **Settings → SSH** | Quick test; key in SQLite (encrypted) |

### Vault

| Method | When |
| --- | --- |
| **Mount** (`LENS_VAULT_PASSWORD_FILE`) | Recommended |
| **Settings → Ansible Vault** | Once in UI; encrypted in DB |
| **Env** `LENS_VAULT_PASSWORD=...` | Works, but password in env is worse |

Vault password priority: **Settings (stored)** → **env** → **mount**.

### Git token

| Method | When |
| --- | --- |
| **Settings → Repository** | Usual |
| **`LENS_REPO_TOKEN`** in `.env` | Auto-connect on first start |

The token in the DB is encrypted; for stability set `REPO_TOKEN_KEY`.

---

## 6. Inventory: what to write for SSH

On hosts in the ansible repo:

```yaml
ansible_user: deploy
# explicitly if needed:
# ansible_ssh_private_key_file: /tmp/lens_ssh_key
```

Do **not** point at `~/.ssh/id_ed25519` from a developer laptop — that path does not exist inside the container. Lens sets `ANSIBLE_PRIVATE_KEY_FILE` itself on mount/Settings.

---

## 7. OAuth (optional)

In `.env` (see `.env.example`):

```bash
AUTH_PUBLIC_URL=https://lens.example.com
GITLAB_OAUTH_CLIENT_ID=...
GITLAB_OAUTH_CLIENT_SECRET=...
GITLAB_OAUTH_BASE_URL=https://gitlab.example.com
```

Without a correct `AUTH_PUBLIC_URL`, OAuth redirects break.

---

## 8. Offline image + the same variables

On the build machine:

```bash
docker build -t ansible-lens:1.0.0 .
docker save ansible-lens:1.0.0 | gzip > ansible-lens-1.0.0.tar.gz
```

On the host:

```bash
gunzip -c ansible-lens-1.0.0.tar.gz | docker load
# .env: LENS_IMAGE_TAG=1.0.0
# + LENS_SSH_KEY, LENS_VAULT_PASSWORD_FILE, ...
cp docker-compose.prod.example.yml docker-compose.prod.yml

docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.override.yml up -d --no-build --force-recreate
```

SSH/Vault mounts are **the same** as with a normal `up --build`.

---

## 9. Common errors

| Symptom | Cause | What to do |
| --- | --- | --- |
| `Permission denied` / unreachable | No key in the container | Check `LENS_SSH_KEY`, override, `ls` inside |
| Vault decrypt failed | Wrong file / password | Compare vault file contents; chip in Settings |
| Compose complains about volume | Variable empty | Set `LENS_SSH_KEY` and `LENS_VAULT_PASSWORD_FILE` in `.env` |
| Settings gone after recreate | Ran `down -v` | Volume deleted — reconnect the repo |
| Old override without Vault | Stale file | Copy a fresh `override.example` |

If you need **SSH only** without Vault, you can temporarily remove the vault volume line from override — otherwise compose will require `LENS_VAULT_PASSWORD_FILE`. Or set both paths even if you are not using vault yet (an empty stub will not decrypt — you need a real password when vault exists in the repo).

Practical “SSH only” variant: leave only the SSH volume in override:

```yaml
services:
  ansible-lens:
    environment:
      ANSIBLE_REMOTE_USER: ${ANSIBLE_REMOTE_USER:-}
    volumes:
      - ${LENS_SSH_KEY}:/run/lens_host_key:ro
```

Add Vault later via mount or Settings.

---

## 10. Path summary inside the container

| Purpose | Path in container |
| --- | --- |
| Mounted SSH key | `/run/lens_host_key` |
| Runtime SSH key (600) | `/tmp/lens_ssh_key` |
| Mounted vault password | `/run/lens_vault_pass` |
| Runtime vault password (from Settings) | `/tmp/lens_vault_pass` |
| SQLite + secrets | `/data/` |
| Ansible repo clone | `/data/repos/<LENS_REPO_NAME>/` |

---

<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="48" height="48" /><br/>
  <sub>Ansible Lens · see also <a href="GUIDE.md">complete guide</a></sub>
</p>
