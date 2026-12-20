---
name: clear
description: Release this session's goal loop without waiting for approval
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/gloop.sh" clear *)
---
!`"${CLAUDE_PLUGIN_ROOT}/scripts/gloop.sh" clear "${CLAUDE_SESSION_ID}" "${CLAUDE_PROJECT_DIR}"`

Tell the person the loop is released. If the reviewer had not approved the work, say so and say what is still unchecked.
