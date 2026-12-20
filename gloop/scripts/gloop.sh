#!/usr/bin/env bash
# Finds a Python that really runs, then hands over to gloop.py.
# "command -v python3" is not enough: on Windows it can find the Microsoft Store stub, which exits with an error.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for py in python3 python "py -3"; do
  if $py -c 'import sys; sys.exit(sys.version_info < (3, 7))' >/dev/null 2>&1; then
    exec $py "$here/gloop.py" "$@"
  fi
done
# No Python: say so out loud, because a silent failure would look like a passing gate.
case "${1:-}" in
  on-stop) ls "${CLAUDE_PROJECT_DIR:-$PWD}"/.goal-loop/state-*.json >/dev/null 2>&1 &&
             echo '{"systemMessage":"gloop: Python 3.7+ was not found, so this goal loop is NOT being enforced."}' ;;
  on-review) ;;
  *) echo "gloop: Python 3.7+ was not found. The loop was NOT armed." ;;
esac
exit 0
