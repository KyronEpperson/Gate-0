#!/bin/bash
cd /home/claude/gate0_app
export PYTHONDONTWRITEBYTECODE=1
: > loop/L29/q3.txt
touch loop/L29/stamp_before_full
s=$(date +%s); flock /tmp/gate0.lock python3 test/regress/run.py --page loop/L29/index.html --logs loop/L29/rlogs/full1 > loop/L29/q3_full1.log 2>&1; echo "full1 exit $? $(( $(date +%s)-s ))s" >> loop/L29/q3.txt
s=$(date +%s); python3 test/art/run_art.py --page loop/L29/index.html --out loop/L29/art1 --write-baseline > loop/L29/q2_art1.log 2>&1; echo "art1 (baseline) exit $? $(( $(date +%s)-s ))s" >> loop/L29/q3.txt
s=$(date +%s); python3 test/art/run_art.py --page loop/L29/index.html --out loop/L29/art2 > loop/L29/q2_art2.log 2>&1; echo "art2 (HEAD vs baseline) exit $? $(( $(date +%s)-s ))s" >> loop/L29/q3.txt
s=$(date +%s); python3 test/art/run_art.py --page loop/L29/seed/art_fault.html --out loop/L29/art_fault > loop/L29/q2_artfault.log 2>&1; echo "art fault exit $? $(( $(date +%s)-s ))s" >> loop/L29/q3.txt
echo done >> loop/L29/q3.txt
