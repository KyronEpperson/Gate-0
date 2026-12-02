#!/bin/sh
# L21 verification: each check under its own short flock; logs in loop/L21/*.log.
cd "$(dirname "$0")/../.."
L=loop/L21
run() { name=$1; shift; flock /tmp/gate0.lock "$@" > $L/$name.log 2>&1; echo "$name exit=$?" >> $L/summary.txt; }
: > $L/summary.txt
run l13 python3 $L/l13/check.py
run l16 python3 $L/l16/check.py
run l17 python3 $L/l17/check.py
run ride python3 test/ride/run_ride.py
run entrance python3 test/entrance/run_all.py
# arrival runner and L11 need an http server on 8765 (started and stopped here, under the lock)
flock /tmp/gate0.lock sh -c '
  python3 -m http.server 8765 >/dev/null 2>&1 & S=$!; sleep 1
  python3 test/arrival/run.py > loop/L21/arrival.log 2>&1; echo "arrival exit=$?" >> loop/L21/summary.txt
  python3 loop/L21/l11/check.py > loop/L21/l11.log 2>&1; echo "l11 exit=$?" >> loop/L21/summary.txt
  kill $S'
echo DONE >> $L/summary.txt
