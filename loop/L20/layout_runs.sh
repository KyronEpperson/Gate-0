#!/usr/bin/env bash
# Layout runner: HEAD page vs baseline (full), then the two seeded-fault pages (s2 only). Lock per run.
cd "$(dirname "$0")/../.."
r() { n=$1; shift; flock /tmp/gate0.lock python3 test/layout/run_layout.py "$@" > "loop/L20/layout_$n.txt" 2>&1; echo "exit $?" >> "loop/L20/layout_$n.txt"; }
r head     --page loop/L20/index.html       --out loop/L20/layout_head
r l14fault --page loop/L14/fault/index.html --out loop/L20/layout_l14fault --only s2
r l20fault --page loop/L20/fault/index.html --out loop/L20/layout_l20fault --only s2
r headS2   --page loop/L20/index.html       --out loop/L20/layout_headS2 --only s2
