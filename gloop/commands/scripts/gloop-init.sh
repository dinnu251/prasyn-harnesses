#!/usr/bin/env bash
set -euo pipefail
SID="${CLAUDE_SESSION_ID:-${GOAL_LOOP_SID:-single}}"
PY="$(command -v python3 2>/dev/null || command -v python)"
mkdir -p .goal-loop
"$PY" -c "import json,sys
sid=sys.argv[1]
json.dump({'goal_file':'.goal-loop/goal-'+sid+'.txt','status':'active','iteration':0,'max_iterations':8}, open('.goal-loop/state-'+sid+'.json','w'))
print('SESSION_ID='+sid)" "$SID"
