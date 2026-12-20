# leak-check

A read-only check for web apps built with AI tools. It finds places to look, reads each one in context, and tells you what to fix before you share the app.

```
/plugin marketplace add dinnu251/prasyn-harnesses
/plugin install leak-check@prasyn-harnesses
/leak-check:run
```

## What it looks at

| Area | The scanner finds | Claude then reads for |
|---|---|---|
| Secret keys | Keys in files, `.env` in git or its history, secrets in public variables | Whether a match is real |
| Who gets in | Supabase tables without row level security, policies open to everyone, webhooks with no signature check | Owner and admin checks on the server |
| Logins and tokens | Tokens in browser storage, web addresses or logs | What login returns, how customers' tokens are stored, logout |
| Inputs | Queries built by joining text, text shown as HTML | Prompt injection: what outside text could make the AI do |
| AI actions | Agent loops with no step limit | Approval before anything that can't be undone, workflow or agent |
| Bills and failures | No rate limit, output limit, timeout, retry or fallback in sight | Repeat charges, `Retry-After`, what people see when the provider is down |
| Live site | Open CORS, stack traces sent to visitors | Steps to test on the running app |

It never prints a whole secret. It edits nothing unless you say yes.

## Use it in CI

The scanner also runs alone, with Python 3.7 or later and no extra packages:

```
python3 leak-check/scripts/leak_check.py . --fail-on high
```

In a git repo it reads tracked files and new files that git doesn't ignore. If it finds nothing to read, it exits with code 3 instead of passing.

`--json` gives every result. Put `leak-check: ignore` in a comment to skip a line.

## Limits

It matches patterns in code. It can't see your live database, your provider's billing settings or your hosting, and a clean result doesn't mean an app is secure. Use it only on code you own or may check.

For deeper work, see the [Trail of Bits skills](https://github.com/trailofbits/skills), [vibe-security](https://github.com/raroque/vibe-security-skill) and the [OWASP cheat sheets](https://cheatsheetseries.owasp.org/).

## Changed in 0.1.1

- Fixed: files not yet added to git were skipped, so a new app with nothing committed got an all-clear without being read.
- Added: a warning when an `.env` file isn't in `.gitignore`.
