#!/bin/bash
# L27 regression runs, each under its own short lock hold. Logs in loop/L27/reg_*.log
cd /home/claude/gate0_app
flock /tmp/gate0.lock python3 loop/L17/check.py > loop/L27/reg_L17.log 2>&1; echo "L17 exit $?"
flock /tmp/gate0.lock python3 loop/L24/check.py --page loop/L27/index.html > loop/L27/reg_L24.log 2>&1; echo "L24 exit $?"
python3 -m http.server 8765 --bind 127.0.0.1 > /dev/null 2>&1 &
SRV=$!
sleep 1
flock /tmp/gate0.lock python3 loop/L11/check.py > loop/L27/reg_L11.log 2>&1; echo "L11 exit $?"
flock /tmp/gate0.lock python3 test/arrival/run.py > loop/L27/reg_arrival.log 2>&1; echo "arrival exit $?"
kill $SRV
flock /tmp/gate0.lock python3 test/entrance/run_all.py > loop/L27/reg_entrance.log 2>&1; echo "entrance exit $?"
flock /tmp/gate0.lock python3 test/layout/run_layout.py --page loop/L27/index.html --out loop/L27/layout --only s3,s9,home > loop/L27/reg_layout.log 2>&1; echo "layout exit $?"
python3 test/copy_check.py > loop/L27/reg_copy.log 2>&1; echo "copy exit $?"
