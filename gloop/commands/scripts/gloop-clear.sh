#!/usr/bin/env bash
set -euo pipefail
SID="${CLAUDE_SESSION_ID:-${GOAL_LOOP_SID:-single}}"
PY="$(command -v python3 2>/dev/null || command -v python)"
"$PY" -c "import json,os,sys
p='.goal-loop/state-'+sys.argv[1]+'.json'
d=json.load(open(p)) if os.path.exists(p) else None
(json.dump({**d,'status':'done'},open(p,'w')), print('released',sys.argv[1])) if d else print('no active goal loop for',sys.argv[1])" "$SID"
