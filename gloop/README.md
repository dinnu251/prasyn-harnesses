# gloop

Holds a Claude Code session to a goal. Claude can't end its turn until a separate reviewer subagent has approved the work. If any file changes after that, the approval no longer counts.

```
/plugin marketplace add dinnu251/prasyn-harnesses
/plugin install gloop@prasyn-harnesses
```

## Use it

```
/gloop:start Add CSV export to the orders page. Check it by downloading a file and opening it.
```

| Command | What it does |
|---|---|
| `/gloop:start <goal>` | Arms the loop for this session |
| `/gloop:status` | Shows the goal, the review state and how many stops were blocked |
| `/gloop:clear` | Releases the loop without approval. Only you can run it |
| `/gloop:fanout <task>` | Splits a task across parallel subagents, then merges. Works without a loop |

## How it decides

1. Claude tries to finish. A Stop hook blocks it and repeats the goal.
2. Claude hands the work to the `gloop:gloop-reviewer` subagent, which runs it and ends with a verdict line.
3. Claude Code passes that line to a hook. gloop records it with a fingerprint of the files. The main session writing "approved" does nothing.
4. At the next stop, an approval that matches the files releases the loop. Otherwise the stop is blocked again.

The loop also ends after 8 blocked stops and says plainly that the work was **not approved**. Change the limit with the `GLOOP_MAX_ITERATIONS` environment variable. If Claude needs you, it ends with `GLOOP-BLOCKED: <reason>`: the session pauses and the loop stays armed.

Each session has its own loop, so several can share one folder. State lives in `.goal-loop/`, which ignores itself in git.

## Limits

- The reviewer is the same kind of model as the author. It catches a lot and misses some. Read important changes yourself.
- A vague goal gets a vague review. Say how to check the result.
- gloop guards against finishing too early, not against a hostile agent: a session with shell access could edit the state file.
- Outside a git repo it can't notice changes made after approval, and says so.
- Each round uses tokens. Skip it for one-line edits.

## Changed in 0.2.0

Version 0.1.0 had faults that could let unchecked work through. Please update.

- `/gloop-clear` released the loop with no review. Approval now comes only from the reviewer.
- A session with no goal could be blocked by another session's goal in the same folder.
- The loop switched itself off without a word when two sessions shared an id, when Claude moved into a subfolder, when the state file was damaged, or when Windows supplied its stub instead of Python.
- It failed when the plugin's path contained a space.
- `/gloop:start` pre-approved every shell command for that turn. It now pre-approves only its own script.
- Loop files showed up in git.
- Commands are now `/gloop:status`, `/gloop:clear` and `/gloop:fanout`, without the second "gloop".
