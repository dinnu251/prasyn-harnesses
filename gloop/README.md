# gloop

A Claude Code plugin that turns any project into a self-verifying agent loop. You state a goal; Claude can't stop until the goal is verified end-to-end and approved by an independent reviewer (or the loop hits its iteration cap).

Works across **all** your projects once installed as a personal plugin — no per-repo copying.

## What's inside

| Component | What it does |
|---|---|
| `/gloop:start <goal + how to verify>` | Arms the loop for the current project. Writes `.goal-loop/state-<session>.json`. |
| Stop hook | Fires on every stop. Blocks it and re-injects the verification protocol until the goal is released or capped. |
| `gloop-reviewer` subagent | Independent reviewer with fresh context. Returns APPROVED / CHANGES REQUESTED. |
| `/gloop-clear` | Releases the loop (call after the reviewer approves, or to abort). |
| `/gloop-status` | Prints the current goal, status, and iteration count. |
| `/gloop-fanout <task>` | Fan-out-and-synthesize: splits a task into parallel clean-context subagents, then merges. |
| `gloop-synthesizer` subagent | Barrier-merge step: dedupes, reconciles conflicts, preserves every contribution. |

## Requirements

- `python3` (or `python`) on PATH (used by the hook for safe JSON read/write).
- For UI verification: the Playwright MCP connected. For backend: whatever lets you hit your own API/DB.

## Install (across all projects)

**Recommended — via git, reproducible on every machine:**
1. Push this `goal-loop/` folder to a git repo.
2. In Claude Code: `/plugin marketplace add <you>/gloop`
3. `/plugin install gloop@<marketplace-name>`

**Local test first:**
```
claude --plugin-dir /path/to/goal-loop
/reload-plugins
```

After install the commands and the hook are available in any project you open.

## Usage

```
/gloop:start Implement the assembleContext() token-budget trimming. Verify by running
the harness against a fixture conversation, confirming the injected context
stays under budget in the logs, then have the gloop-reviewer approve it.
```

Claude works, self-verifies, loops on the reviewer, and only stops once you (or it) run `/gloop-clear` after approval. Spin up several agents in parallel — each one holds its own loop and won't interrupt you for babysitting.

## Per-agent state (parallel agents, same directory)

State is keyed per Claude Code **session**: `.goal-loop/state-<session_id>.json` and `.goal-loop/goal-<session_id>.txt`. Each top-level agent holds its own loop, so you can run several in one working directory without them stepping on each other. The Stop hook reads its own `session_id`; the `/gloop` commands read `CLAUDE_SESSION_ID` (a SessionStart hook exports `GOAL_LOOP_SID` as a fallback).

- **Worktrees** (your usual setup) are already isolated by path — this adds same-dir isolation on top.
- **Fallback:** if no session id is resolvable and exactly one state file exists, the hook uses it. With multiple concurrent agents the session id must resolve (it does on current Claude Code); otherwise stick to worktrees.
- Files self-clean on `/gloop-clear`.

## Fan-out-and-synthesize (`/gloop-fanout`)

A second harness (Anthropic pattern #2), independent of the goal loop. Splits a task into parallel subagents and merges the results.

```
/gloop-fanout Audit these 4 modules for the BaseException/finally revoke-on-kill hole,
one subagent per module, then merge into a single ranked findings list.
```

This is a prompt-shaped harness: the parallelism comes from Claude Code dispatching the subagents concurrently — the command just enforces the decompose → fan-out → barrier → synthesize shape. Notes:
- Only worth it when subtasks are genuinely independent. Tightly coupled work → the command will tell you to skip it.
- The orchestrator must dispatch all workers in one turn; sequential dispatch gives no speedup.
- Composes with the goal loop: run it while a `/gloop` loop is active and the Stop hook still gates the final stop on reviewer approval.

## Tuning

- **Iteration cap:** edit `max_iterations` default in `commands/scripts/gloop-init.sh` (currently 8). The cap is the only thing guaranteeing the loop terminates — keep it sane.
- **Always-on instead of opt-in:** the loop only engages when a goal is armed, so the Stop hook is effectively dormant otherwise. Leave it installed everywhere.

## Make the reviewer truly independent (Codex)

The `gloop-reviewer` subagent is the same model reviewing the same family's work — it catches a lot, but same-model review has a known blind spot. For real cross-model review, edit `agents/gloop-reviewer.md` to shell out to Codex instead of reviewing inline, e.g. have it run:

```
codex exec "Review the staged diff against .goal-loop/goal-<session>.txt. Find bugs,
security issues, and missing requirements. Output APPROVED or a numbered
defect list. Do not approve unless you verified it runs."
```

Then it gates approval on Codex's verdict. This is the setup that catches the most bugs in practice.

## Limits / honesty

- The hook can't *judge* correctness — it forces Claude to run the verification + reviewer steps and only releases on an explicit `/gloop-clear`. Garbage verification criteria → garbage gate. Write criteria that can actually be checked by running something.
- A loop that re-runs full end-to-end every iteration across many parallel agents burns tokens fast. Worth it for real feature work; overkill for one-line edits.
