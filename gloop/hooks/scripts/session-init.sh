#!/usr/bin/env bash
# Fallback so slash-command shells can always resolve the session id even if
# CLAUDE_SESSION_ID isn't exported in their environment. Writes GOAL_LOOP_SID
# into the session env file; the /goal commands read it as a backup.
set -euo pipefail
input="$(cat)"
PY="$(command -v python3 2>/dev/null || command -v python)"
sid="$(printf '%s' "$input" | "$PY" -c 'import sys,json
try: print(json.load(sys.stdin).get("session_id",""))
except Exception: print("")' 2>/dev/null || true)"
if [ -n "$sid" ] && [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  echo "export GOAL_LOOP_SID=$sid" >> "$CLAUDE_ENV_FILE"
fi
exit 0
