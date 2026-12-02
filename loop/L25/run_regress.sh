#!/bin/bash
# L25 regression runs, each under the shared lock (short locked commands).
cd /home/claude/gate0_app
L=loop/L25
flock /tmp/gate0.lock python3 test/core/run_core.py > $L/run_core.log 2>&1; echo "run_core exit $?" >> $L/run_core.log
flock /tmp/gate0.lock python3 test/core/hold_test.py --page $L/index.html > $L/hold.log 2>&1; echo "hold exit $?" >> $L/hold.log
flock /tmp/gate0.lock python3 $L/l12/check.py --page $L/index.html > $L/l12.log 2>&1; echo "l12 exit $?" >> $L/l12.log
for c in plain-normal plain-reduced heavy-normal heavy-reduced; do
  flock /tmp/gate0.lock python3 $L/l23/check.py --page $L/index.html --group hide --only $c > $L/l23_hide_$c.log 2>&1; echo "exit $?" >> $L/l23_hide_$c.log
done
flock /tmp/gate0.lock python3 $L/l23/check.py --page $L/index.html --group a11y,fail,layout > $L/l23_afl.log 2>&1; echo "exit $?" >> $L/l23_afl.log
flock /tmp/gate0.lock python3 loop/L24/check.py --page $L/index.html > $L/l24.log 2>&1; echo "l24 exit $?" >> $L/l24.log
flock /tmp/gate0.lock python3 $L/l17/check.py > $L/l17.log 2>&1; echo "l17 exit $?" >> $L/l17.log
echo ALLDONE > $L/regress.done
