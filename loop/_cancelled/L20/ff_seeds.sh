#!/usr/bin/env bash
# L20: full_flow on loop/L20/index.html for the default seed (twice) and two other seeds.
cd /home/claude/gate0_app
PAGE=${PAGE:-loop/L20/index.html}
for run in "20261112 a" "20261112 b" "7 a" "424242 a"; do
  set -- $run
  out=loop/L20/ff_seed$1_$2.txt
  python3 test/full_flow.py --page "$PAGE" --seed "$1" --shots "loop/L20/ff_shots_$1_$2" > "$out" 2>&1
  echo "seed $1 run $2 exit $?" >> loop/L20/ff_seeds_status.txt
done
