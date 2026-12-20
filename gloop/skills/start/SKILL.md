---
name: start
description: Hold this session to a goal until an independent reviewer approves the work
argument-hint: <goal and how to check it>
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/gloop.sh" start *)
---
!`"${CLAUDE_PLUGIN_ROOT}/scripts/gloop.sh" start "${CLAUDE_SESSION_ID}" "${CLAUDE_PROJECT_DIR}"`

The goal for this session:

$ARGUMENTS

If the output above doesn't say "Loop armed", tell the person the loop is not active and stop.

Otherwise save the goal above, word for word, to the goal file named in the output. Then work until it is met:

1. Run the real thing end to end, not only its tests: the page in a browser, the real API call, the real command.
2. After each fix, run that check again from the start.
3. Have the `gloop:gloop-reviewer` subagent review the work. Give it the path of the goal file. Fix what it finds and have it review again.
4. Once it approves, don't change any more files: a change cancels the approval. Finish by telling the person how to try the result.

If you need the person, or the goal can't be met, end your message with a line `GLOOP-BLOCKED: <reason>`.
