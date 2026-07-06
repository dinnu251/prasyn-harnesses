---
description: Arm a self-verifying goal loop for THIS session (per-agent state)
argument-hint: [goal + how to verify it]
allowed-tools: Bash
---
!`bash ${CLAUDE_PLUGIN_ROOT}/commands/scripts/gloop-init.sh`

Goal for this session: **$ARGUMENTS**

First, save the goal text above verbatim to `.goal-loop/goal-<SESSION_ID>.txt`, using the SESSION_ID printed above. Then work toward it and do not stop until it is verifiably met:
- Run the actual code/app, not just tests. UI → Playwright MCP + screenshots. Backend → real API calls + DB/log checks.
- After each fix, re-run end-to-end verification from scratch.
- Before releasing, hand the work to the **gloop-reviewer** subagent (point it at `.goal-loop/goal-<SESSION_ID>.txt`) and iterate until it returns APPROVED.
- When approved, run `/gloop-clear`, then report exactly how to test it.

Start now.
