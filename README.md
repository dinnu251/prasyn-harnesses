# prasyn-harnesses

A personal Claude plugin marketplace. Registry for Prasyn agent-orchestration harnesses.

## Plugins
- **gloop** — self-verifying goal loops (`/gloop`, `/gloop-clear`, `/gloop-status`) + fan-out-and-synthesize (`/gloop-fanout`), with `gloop-reviewer` and `gloop-synthesizer` subagents.

## Install

### Claude Code (all projects — full support incl. Stop hook)
```
/plugin marketplace add <your-github-user>/prasyn-harnesses
/plugin install gloop@prasyn-harnesses      # choose User scope
/reload-plugins
```

### Cowork (personal)
Customize → Plugins → Personal plugins → **+** → Add marketplace → paste the GitHub repo → install **gloop**.
Subagents and commands work; confirm the Stop hook fires before relying on the loop here.

### Team / Enterprise org distribution
Org settings → Plugins → connect this GitHub repo (or upload the ZIP) → set install preference. Auto-syncs on PR merge.
