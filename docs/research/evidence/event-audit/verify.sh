#!/bin/sh
# Run at the repository root. All new measurements go to a temporary directory.
set -eu
A=docs/research/evidence/event-audit
D=$(mktemp -d)
echo "Results in $D"
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
PYTHON=${PYTHON:-python3}
"$PYTHON" "$A/probe.py" > "$D/probe.json"
"$PYTHON" "$A/controls.py" "$D/probe.json" > "$D/controls.json"
"$PYTHON" "$A/pivot_edit.py" > "$D/pivot_edit.json"
for file in probe controls pivot_edit; do
    cmp "$A/$file.json" "$D/$file.json"
    echo "$file matches"
done
