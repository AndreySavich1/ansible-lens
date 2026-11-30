# Contributing to Ansible Lens

Thanks for taking the time to contribute. This document explains how to propose a change and what we expect from a pull request.

## Ways to contribute

- **Report a bug** — open an issue using the *Bug report* template. Include the Lens version, how you run it (Docker or local), and the smallest inventory or playbook that reproduces the problem.
- **Suggest a feature** — open an issue using the *Feature request* template and describe the problem before the solution.
- **Send a pull request** — for anything larger than a small fix, open an issue first so we can agree on the approach.

Security problems must not be reported in public issues. See [SECURITY.md](SECURITY.md).

## Development setup

Requirements: Python 3.12+, Node.js 22+, Git, and `ansible-core` (installed with the backend dev extras).

```bash
git clone https://github.com/andreysavich1/ansible-lens.git
cd ansible-lens
npm install
npm run api:install
npm run dev:all
```

`npm run dev:all` starts the API on `http://127.0.0.1:8000` and the UI on `http://localhost:4242`, indexing the sample repository in `backend/tests/fixtures/ansible-infra`. Set `ANSIBLE_INFRA_PATH` to point at your own Ansible repository instead.

## Before you open a pull request

Run the same checks as CI:

```bash
npm run test:api     # backend tests (pytest)
npm run typecheck    # TypeScript
npm run lint         # ESLint + Prettier
```

`npx prettier --write <files>` fixes formatting.

Please make sure that:

- New behaviour is covered by a test in `backend/tests/`.
- The change works for any Ansible repository layout. Do not hard-code project, group, host, or environment names.
- User-facing strings are added to both languages in `src/lib/i18n/messages.ts`.
- Secrets never reach logs, API responses, or the audit trail in plain text.
- The pull request description explains *why* the change is needed, not only what it does.

## Commit messages

Use short, imperative subjects (`Fix INI range expansion`, `Add OIDC logout`). Reference the issue in the body when there is one.

## License

By contributing, you agree that your contributions are licensed under the [Apache License 2.0](LICENSE).
