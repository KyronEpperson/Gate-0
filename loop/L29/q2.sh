#!/bin/bash
# L29 queue 2: entrance (lock held for its run), art runs (the audit takes the lock per wave itself)
cd /home/claude/gate0_app
export PYTHONDONTWRITEBYTECODE=1
: > loop/L29/q2.txt
st() { stat -c '%Y %s' dist/index.html; sha256sum dist/index.html | cut -c1-16; }
echo "dist before: $(st | tr '\n' ' ')" >> loop/L29/q2.txt
s=$(date +%s); flock /tmp/gate0.lock python3 test/entrance/run_all.py > loop/L29/q2_entrance.log 2>&1; echo "entrance exit $? $(( $(date +%s)-s ))s" >> loop/L29/q2.txt
echo "dist after: $(st | tr '\n' ' ')" >> loop/L29/q2.txt
cp test/entrance/results/summary.json loop/L29/q2_entrance_summary.json
s=$(date +%s); python3 test/art/run_art.py --page loop/L29/index.html --out loop/L29/art1 --write-baseline > loop/L29/q2_art1.log 2>&1; echo "art1 (baseline) exit $? $(( $(date +%s)-s ))s" >> loop/L29/q2.txt
s=$(date +%s); python3 test/art/run_art.py --page loop/L29/index.html --out loop/L29/art2 > loop/L29/q2_art2.log 2>&1; echo "art2 (HEAD vs baseline) exit $? $(( $(date +%s)-s ))s" >> loop/L29/q2.txt
s=$(date +%s); python3 test/art/run_art.py --page loop/L29/seed/art_fault.html --out loop/L29/art_fault > loop/L29/q2_artfault.log 2>&1; echo "art fault exit $? $(( $(date +%s)-s ))s" >> loop/L29/q2.txt
echo done >> loop/L29/q2.txt
