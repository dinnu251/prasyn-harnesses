#!/usr/bin/env bash
set -euo pipefail
SID="${CLAUDE_SESSION_ID:-${GOAL_LOOP_SID:-single}}"
PY="$(command -v python3 2>/dev/null || command -v python)"
"$PY" -c "import json,os,sys
sid=sys.argv[1]
p='.goal-loop/state-'+sid+'.json'
d=json.load(open(p)) if os.path.exists(p) else None
print('session:',sid)
print('status:',d['status'],'| iteration:',d['iteration'],'/',d['max_iterations']) if d else print('no active goal loop')" "$SID"
