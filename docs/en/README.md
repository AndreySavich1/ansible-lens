<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="120" height="120" />
</p>

<h1 align="center">Ansible Lens Documentation</h1>

<p align="center">
  <strong>Visual control plane for Ansible</strong><br/>
  A map and control panel over your Ansible Git repository
</p>

<p align="center">
  <a href="GUIDE.md">Complete guide</a> ·
  <a href="CONTAINER_ENV.md">Variables into the container</a> ·
  <a href="../ru/README.md">Документация (RU)</a> ·
  <a href="../../README.md">README</a>
</p>

---

## Navigation

| Document | Audience | Contents |
| --- | --- | --- |
| **[GUIDE.md](GUIDE.md)** | Users, admins, DevOps, leadership | Complete guide: why, install, UI, architecture, offline image, security, FAQ |
| **[CONTAINER_ENV.md](CONTAINER_ENV.md)** | Admins / DevOps | How to pass SSH, Vault, Git token, OAuth, and other variables into the container |
| **[../ru/README.md](../ru/README.md)** | Russian readers | Russian documentation index |
| **[../../README.md](../../README.md)** | Developers | Quick start, local development, CI |

---

## Who should read what

| Role | Document |
| --- | --- |
| Manager / team lead | [GUIDE.md §1](GUIDE.md#1-for-leadership-why-this-matters) |
| Ansible user | [GUIDE.md §2, §6, §7](GUIDE.md#2-for-users) |
| Admin / DevOps (install) | [GUIDE.md §3–5, §9–14](GUIDE.md#3-installation-and-startup) |
| Admin (SSH / Vault / env) | **[CONTAINER_ENV.md](CONTAINER_ENV.md)** |
| Lens developer | [README.md](../../README.md) + [GUIDE.md §8](GUIDE.md#8-technical-architecture) |

---

## Configuration files in the repository root

| File | Purpose |
| --- | --- |
| [`.env.example`](../../.env.example) | Template for all environment variables |
| [`docker-compose.yml`](../../docker-compose.yml) | Base service + volume |
| [`docker-compose.override.example.yml`](../../docker-compose.override.example.yml) | SSH + Vault mount example |
| [`docker-compose.prod.example.yml`](../../docker-compose.prod.example.yml) | Offline deploy of a prebuilt image |
| [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) | CI: tests, typecheck, docker build |

> **Important:** do not commit `.env` or `docker-compose.override.yml` with secrets — they are in `.gitignore`.

---

<p align="center">
  <img src="../../public/logo.png" alt="Ansible Lens" width="48" height="48" /><br/>
  <sub>Ansible Lens · Visual control plane for Ansible</sub>
</p>
