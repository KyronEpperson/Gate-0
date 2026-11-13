#!/usr/bin/env bash
# full_flow on the HEAD build: default seed again (reproducibility), then seeds 7 and 4242. Lock per run.
cd "$(dirname "$0")/../.."
for spec in "default_2 20261112" "seed7 7" "seed4242 4242"; do
  set -- $spec
  flock /tmp/gate0.lock python3 test/full_flow.py --page loop/L20/index.html --seed "$2" --shots "loop/L20/ff_shots_$1" > "loop/L20/ff_$1.txt" 2>&1
  echo "exit $?" >> "loop/L20/ff_$1.txt"
done
