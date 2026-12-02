#!/bin/bash
# L29: originals that take a page, against the HEAD page, each under its own short lock hold.
cd /home/claude/gate0_app
P=loop/L29/index.html
export PYTHONDONTWRITEBYTECODE=1
t() { local n=$1; shift; local s=$(date +%s); flock /tmp/gate0.lock "$@" > loop/L29/orig/$n.log 2>&1; echo "$n exit $? $(( $(date +%s)-s ))s :: $(grep -E 'passed|checks|failed' loop/L29/orig/$n.log | tail -1)" >> loop/L29/orig/summary.txt; }
: > loop/L29/orig/summary.txt
t L24 python3 loop/L24/check.py --page $P --src loop/L29/head/src/screens
t L07 python3 test/entrance/s4_choice.py --frag $P
t L15 python3 loop/L15/check.py --page $P
t L19 python3 loop/L19/check.py $P
echo done >> loop/L29/orig/summary.txt
