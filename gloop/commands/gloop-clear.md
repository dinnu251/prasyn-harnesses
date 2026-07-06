---
description: Release THIS session's goal loop (marks it done so Claude may stop)
---
!`SID="${CLAUDE_SESSION_ID:-${GOAL_LOOP_SID:-single}}"; python3 -c "import json,os,sys; p='.goal-loop/state-'+sys.argv[1]+'.json'; d=json.load(open(p)) if os.path.exists(p) else None; (json.dump({**d,'status':'done'},open(p,'w')), print('released',sys.argv[1])) if d else print('no active goal loop for',sys.argv[1])" "$SID"`

This session's goal loop is released. You may stop. Give the final test instructions: which servers/endpoints to use and the exact steps to reproduce.
