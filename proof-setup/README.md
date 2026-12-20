# proof-setup

Checks how a repo is set up for Claude Code, proposes what's missing, and tests that each part works.

```
/plugin marketplace add dinnu251/prasyn-harnesses
/plugin install proof-setup@prasyn-harnesses
/proof-setup:run
```

The ten steps:

1. A short CLAUDE.md
2. One-folder rules kept apart
3. Repeated jobs saved as skills
4. The check command written down
5. A Stop hook that enforces the check
6. Someone else reviews the change
7. Secrets off limits
8. A question before pushing code
9. Limits on unattended runs
10. Only useful servers connected

Nothing is written until you agree. A step counts as proven only after its test passes, such as planting an error and watching the Stop hook catch it.

To get the list without Claude: `python3 proof-setup/scripts/proof_setup.py .`

The steps follow Anthropic's [best practices for Claude Code](https://code.claude.com/docs/en/best-practices). This plugin is independent and isn't affiliated with Anthropic.
