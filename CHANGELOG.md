# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.0] - 2026-12-07

### Added

- Repository and role README files render in the UI.
- Deploy suggestions are grouped and limited to the current project.

### Changed

- Redesigned the interface: new palette, app shell, infrastructure map and theme transition.
- Vault-encrypted values stay `[ SECRET ]`. Lens no longer decrypts them, has no Vault settings, and does not pass a vault password to `ansible-playbook`.
- Settings on/off controls use switches.

### Removed

- The run snapshot panel.

## [0.1.0] - 2026-11-30

First public release.

### Added

- Explorer for projects, hosts, groups, playbooks and roles, with full-text search and an interactive infrastructure map.
- Variable trace for any host across every layer, from role defaults to `host_vars`, in Ansible precedence order with links to the exact file and line.
- Ansible Vault support: encrypted values are decrypted for users with the `reveal_secrets` permission and masked for everyone else.
- `ansible-playbook --check --diff` previews from the browser with live output, followed by an apply of the same commit.
- Production guard that resolves the hosts a run will reach and requires `deploy_production` when any of them are production.
- Variable and host edits committed to a branch with a GitLab merge request opened on top of the latest main.
- Viewer, Operator and Admin roles, globally or per project, with local, GitLab, GitHub, Google and OIDC sign-in.
- Audit trail for syncs, edits, previews and applies.
- Manual and scheduled repository sync with `ansible-galaxy install`.
- Forced password change for the built-in admin account on first sign-in.
- Docker image and Docker Compose files for local and production deployments.

[Unreleased]: https://github.com/AndreySavich1/ansible-lens/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/AndreySavich1/ansible-lens/releases/tag/v0.2.0
[0.1.0]: https://github.com/AndreySavich1/ansible-lens/releases/tag/v0.1.0
