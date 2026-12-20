# Repository Protection

This repository includes layered protection controls to reduce tampering risk and make external changes easier to audit.

## Protection layers included

- `.github/CODEOWNERS` requires an owner review for every change.
- `.github/workflows/repo-protection.yml` enforces:
  - the marketplace manifest is rebuilt and committed before merges
  - commit authors are approved identities, checked on every commit in a pull request
- `.githooks/pre-commit` already rebuilds the marketplace manifest locally before each commit.

## Recommended GitHub branch protection settings

Enable branch protection for `main` with these settings:

- Require pull requests before merging
- Require review from code owners
- Require status checks to pass
  - `sync-marketplace`
  - `repo-protection`
- Require signed commits
- Restrict who can push to `main`
- Do not allow force pushes
- Do not allow branch deletion

## Local repository hardening

Enable local hook enforcement on your machine:

```bash
git config core.hooksPath .githooks
```

If you add or rename plugin definitions, keep `.claude-plugin/marketplace.json` in sync using `scripts/sync-marketplace.py`.
