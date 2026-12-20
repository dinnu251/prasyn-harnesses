---
name: status
description: Show this session's goal, review state and how many stops were blocked
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/gloop.sh" status *)
---
!`"${CLAUDE_PLUGIN_ROOT}/scripts/gloop.sh" status "${CLAUDE_SESSION_ID}" "${CLAUDE_PROJECT_DIR}"`

Tell the person the state above in one or two sentences.
