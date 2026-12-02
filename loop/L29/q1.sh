#!/bin/bash
# L29 queue: each step under its own lock hold. Results appended to loop/L29/q1.txt
cd /home/claude/gate0_app
export PYTHONDONTWRITEBYTECODE=1
P=loop/L29/index.html
step() { local n=$1; shift; local s=$(date +%s); flock /tmp/gate0.lock "$@" > loop/L29/q1_$n.log 2>&1; echo "$n exit $? $(( $(date +%s)-s ))s" >> loop/L29/q1.txt; }
: > loop/L29/q1.txt
step s8direct python3 test/core/s8direct/run.py --src loop/L29/head/src
step r1 python3 test/regress/run.py --page $P --only L15,L19 --logs loop/L29/rlogs/r1
step r2 python3 test/regress/run.py --page $P --only L09,L11 --logs loop/L29/rlogs/r2
step r3 python3 test/regress/run.py --page $P --only L13,L17 --logs loop/L29/rlogs/r3
step r4 python3 test/regress/run.py --page $P --only L12,L16 --logs loop/L29/rlogs/r4
step r5 python3 test/regress/run.py --page $P --only L23,L24 --logs loop/L29/rlogs/r5
step r6 python3 test/regress/run.py --page $P --only L07,L26 --logs loop/L29/rlogs/r6
step r7 python3 test/regress/run.py --page $P --only L27 --logs loop/L29/rlogs/r7
echo done >> loop/L29/q1.txt
