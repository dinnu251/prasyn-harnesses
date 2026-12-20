---
name: run
description: Check how this repo is set up for Claude Code, propose the missing files, and prove each one works. Use when someone asks to set up Claude Code for a project, improve CLAUDE.md, add hooks or permission rules, or stop Claude from saying it's done too early.
argument-hint: "[folder]"
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" *), Read, Grep, Glob
---
Work on the folder `$ARGUMENTS`, or the current project if that is empty.

## 1. Look

Run `"${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" <folder>`. **done** means the files show it, **open** means it's missing, **ask** means files can't settle it.

Ask about the **ask** steps only where the answer changes something, at most three questions in one message. Skip steps this project doesn't need and say why.

## 2. Propose

Show the exact change for each open step before writing anything:

- **CLAUDE.md:** only what can't be learned from the code: exact commands, decisions, traps, anything the person has had to correct twice. If it's over 200 lines, propose cuts and name each line you'd drop.
- **`.claude/settings.json`:** merge into what's there and keep every existing entry.

```json
{
  "permissions": {
    "ask": ["Bash(git push *)"],
    "deny": ["Read(./.env)", "Read(./.env.local)", "Read(./secrets/**)"]
  },
  "hooks": {
    "Stop": [{ "hooks": [{ "type": "command", "command": "(<check command>) 1>&2 || exit 2" }] }]
  }
}
```

Run the check command once first. If it fails today, or takes more than about a minute, say so: as a Stop hook it would block or slow every turn. Pick a faster check or fix the failures first.

Wait for a yes, then write only what was agreed.

## 3. Prove

A setting that was never tested is a guess. For each step you added, run its test and show what happened:

- **Stop hook:** run its command by hand on working code, then on a copy with a planted error. Expect exit code 0, then 2. Remove the planted error.
- **Deny rule:** hooks and rules may load only in a new session. If so, give the person the one-line test to run there.
- **CLAUDE.md:** have them run `/context all` in a new session.

## 4. Report

List what is proven, what is set but untested, and what you skipped. Don't call a step done unless you saw its test pass. Say that deny rules don't stop a script from opening a file, and that `/sandbox` gives a harder limit.
