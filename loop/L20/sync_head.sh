#!/usr/bin/env bash
# Copy the edited test/ tree (minus shots/logs/results, core/ and records/) next to the HEAD src copy, so
# area runners (which load ../../src from their own folder) run against HEAD, not in-progress src edits.
set -e
L20="$(cd "$(dirname "$0")" && pwd)"; APP="$(cd "$L20/../.." && pwd)"
rm -rf "$L20/head/test"; mkdir -p "$L20/head/test"
cd "$APP/test"
tar -c --exclude=shots --exclude=logs --exclude=results --exclude=full_flow_shots --exclude=__pycache__ \
  --exclude=./core --exclude=./records . | tar -x -C "$L20/head/test"
echo "synced test/ -> $L20/head/test"
