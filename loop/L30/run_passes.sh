#!/bin/bash
# L30: run each endurance pass under its own short flock (lock released between passes), then the report
# and the check outside the lock. Resumable: completed passes are skipped by run.py.
cd /home/claude/gate0_app
for p in A seed-listener seed-canvas B; do
  echo "=== $p $(date +%T) waiting for lock" 
  flock /tmp/gate0.lock timeout 420 python3 -u test/endurance/run.py --pass $p --out loop/L30 > loop/L30/log_$p.txt 2>&1
  echo "=== $p $(date +%T) exit $?"; tail -3 loop/L30/log_$p.txt
done
python3 test/endurance/run.py --pass report --out loop/L30
python3 loop/L30/check.py > loop/L30/check_output.txt 2>&1; echo "check exit $?"
tail -3 loop/L30/check_output.txt
echo ALLDONE
