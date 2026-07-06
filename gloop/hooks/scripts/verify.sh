#!/usr/bin/env bash
# goal-loop Stop hook.
# Per-session state: each agent (Claude Code session) keys its own goal under
# .goal-loop/state-<session_id>.json, so multiple agents in the SAME working
# directory never collide. Falls back to the single existing state file when no
# session-keyed match is found (covers the simple one-agent case).
# Requires: python3 (or python).
set -euo pipefail

input="$(cat)"
PY="$(command -v python3 2>/dev/null || command -v python)"

read_json() {  # $1=key  $2=default  (reads from the hook payload on stdin)
  printf '%s' "$input" | "$PY" -c 'import sys,json
try: d=json.load(sys.stdin)
except Exception: d={}
print(d.get(sys.argv[1], sys.argv[2]))' "$1" "$2" 2>/dev/null || echo "$2"
}

proj="$(read_json cwd "")";        [ -z "$proj" ] && proj="${CLAUDE_PROJECT_DIR:-$PWD}"
sid="$(read_json session_id "")";  [ -z "$sid" ]  && sid="${CLAUDE_SESSION_ID:-}"

dir="$proj/.goal-loop"
[ -d "$dir" ] || exit 0

# Locate this session's state file; fall back to the lone state file if unique.
state=""
if [ -n "$sid" ] && [ -f "$dir/state-$sid.json" ]; then
  state="$dir/state-$sid.json"
else
  shopt -s nullglob
  files=( "$dir"/state-*.json )
  [ "${#files[@]}" -eq 1 ] && state="${files[0]}"
fi
[ -n "$state" ] && [ -f "$state" ] || exit 0

get() {  # $1=key $2=default  (reads from the state file)
  "$PY" -c 'import json,sys
try: d=json.load(open(sys.argv[1]))
except Exception: d={}
print(d.get(sys.argv[2], sys.argv[3]))' "$state" "$1" "$2" 2>/dev/null || echo "$2"
}

status="$(get status "")"
iter="$(get iteration 0)"
maxiter="$(get max_iterations 8)"
goalfile="$(get goal_file "")"

# Read the goal text from its file if present (written by the /goal command's agent).
goal=""
[ -n "$goalfile" ] && [ -f "$proj/$goalfile" ] && goal="$(cat "$proj/$goalfile" 2>/dev/null || true)"

# Released -> clear state + goal file and allow stop.
case "$status" in
  approved|done)
    rm -f "$state"
    [ -n "$goalfile" ] && rm -f "$proj/$goalfile"
    exit 0;;
esac

# Hard cap so the loop always terminates.
if [ "$iter" -ge "$maxiter" ]; then
  rm -f "$state"
  "$PY" -c 'import json;print(json.dumps({"decision":"block","reason":"goal-loop hit max_iterations without reviewer approval. Stop now: summarize what works, what is still broken, and why it could not be verified."}))'
  exit 0
fi

# Bump iteration.
newiter=$((iter + 1))
"$PY" -c 'import json,sys
p=sys.argv[1]; d=json.load(open(p)); d["iteration"]=int(sys.argv[2]); json.dump(d,open(p,"w"))' "$state" "$newiter"

# Block the stop and re-inject the protocol.
"$PY" -c '
import json,sys
i,m,g,gf = sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4]
reason = (
 "GOAL LOOP ACTIVE (iteration %s/%s).\n"
 "GOAL: %s\n\n"
 "Do NOT stop yet. Before stopping you MUST:\n"
 "1. Run the code end-to-end on the real system. UI: drive the browser via the Playwright MCP and screenshot. "
 "Backend: make real API calls and check DB/logs. Passing unit/integration tests alone is NOT acceptable.\n"
 "2. Fix whatever fails, then re-run the end-to-end check from scratch.\n"
 "3. Invoke the gloop-reviewer subagent for an independent review. Tell it the goal is in %s. "
 "Address every comment, then re-review until it returns APPROVED.\n"
 "4. When APPROVED, run /gloop-clear to release THIS session'"'"'s loop, then tell me exactly which servers/endpoints to test and the steps to reproduce.\n"
 "If the goal is genuinely unattainable, run /gloop-clear and explain why."
) % (i, m, g, gf or ".goal-loop/")
print(json.dumps({"decision":"block","reason":reason}))
' "$newiter" "$maxiter" "$goal" "$goalfile"
