#!/bin/bash
# L29 final serial reruns on loop/L29/index.html (HEAD cce6e7d build) and seeded pages; one lock hold per check
cd /home/claude/gate0_app
export PYTHONDONTWRITEBYTECODE=1
: > loop/L29/q4.txt
r() { local tag=$1 page=$2 only=$3; local s=$(date +%s); flock /tmp/gate0.lock python3 test/regress/run.py --page $page --only $only --logs loop/L29/rlogs/$tag > loop/L29/q4_$tag.log 2>&1; echo "$tag exit $? $(( $(date +%s)-s ))s :: $(grep -E '^  L' loop/L29/q4_$tag.log | tr -s ' ')" >> loop/L29/q4.txt; }
r merged loop/L29/index.html L27:merged
r seed_s7tag9 loop/L29/seed/s7tag9.html L16
r L16 loop/L29/index.html L16
r seed_s9 loop/L29/seed/s9nopause.html L17
r L13 loop/L29/index.html L13
echo done >> loop/L29/q4.txt
