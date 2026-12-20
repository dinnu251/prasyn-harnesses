#!/usr/bin/env bash
# Finds a Python that really runs (on Windows, python3 can be a stub that only prints an error).
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for py in python3 python "py -3"; do
  if $py -c 'import sys; sys.exit(sys.version_info < (3, 7))' >/dev/null 2>&1; then exec $py "$here/proof_setup.py" "$@"; fi
done
echo "proof-setup needs Python 3.7 or later, and none was found. Nothing was checked."; exit 3
