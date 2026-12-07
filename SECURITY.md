# Security Policy

Ansible Lens has access to infrastructure code, Git tokens, and SSH keys. We take vulnerabilities seriously and appreciate responsible disclosure.

## Supported versions

Security fixes are released for the latest minor version only. Please upgrade before reporting.

## Reporting a vulnerability

**Do not open a public issue.** Report privately through [GitHub Security Advisories](https://github.com/andreysavich1/ansible-lens/security/advisories/new).

Please include:

- the affected version or commit;
- a description of the issue and its impact;
- steps to reproduce or a proof of concept;
- any suggested fix, if you have one.

We aim to acknowledge reports within 3 business days and to ship a fix or mitigation within 30 days, depending on severity. We will credit you in the release notes unless you prefer to stay anonymous.

## Hardening checklist for operators

- Lens forces a password change on the first sign-in with the default `admin` password. Do not expose a fresh instance to a network before that first sign-in.
- Keep `AUTH_REQUIRED=true` in any shared or networked deployment.
- Set a stable `REPO_TOKEN_KEY` so stored Git tokens are encrypted with a key you control.
- Serve Lens over HTTPS behind a reverse proxy and set `AUTH_PUBLIC_URL` to the HTTPS address.
- Give users the lowest role they need. Only *Admin* can apply to production hosts. Vault-encrypted values stay `[ SECRET ]` for every role.
- Mount SSH keys read-only and keep them out of the image. Lens does not take a vault password and does not pass one to `ansible-playbook`.
