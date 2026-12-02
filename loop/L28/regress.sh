#!/bin/bash
# L28 regressions. Each locked command is short and takes the lock itself; logs in loop/L28/logs/.
cd /home/claude/gate0_app
L=loop/L28; G=$L/logs; mkdir -p $G
P=$L/index.html
run() { local name=$1; shift; flock /tmp/gate0.lock "$@" > $G/$name.log 2>&1; echo "exit $?" >> $G/$name.log; echo "$name: $(tail -2 $G/$name.log | head -1) [$(tail -1 $G/$name.log)]"; }
# with our own http.server 8765 (started and stopped inside the locked command)
srv() { local name=$1; shift; flock /tmp/gate0.lock bash -c 'python3 -m http.server 8765 >/dev/null 2>&1 & S=$!; sleep 1; "$@"; r=$?; kill $S; wait $S 2>/dev/null; exit $r' _ "$@" > $G/$name.log 2>&1; echo "exit $?" >> $G/$name.log; echo "$name: $(tail -2 $G/$name.log | head -1) [$(tail -1 $G/$name.log)]"; }
for it in ${STEPS:-copy s4 l17 l23 l24 arrival l11 entrance ride s8direct l26}; do
  case $it in
    copy) run copy python3 test/copy_check.py ;;
    s4) run s4_choice python3 test/entrance/s4_choice.py --frag $P ;;
    l17) run l17 python3 $L/l17/check.py ;;
    l23) for c in plain-normal plain-reduced heavy-normal heavy-reduced; do run l23_hide_$c python3 $L/l23/check.py --page $P --group hide --only $c; done
         run l23_afl python3 $L/l23/check.py --page $P --group a11y,fail,layout ;;
    l24) run l24 python3 loop/L24/check.py --page $P ;;
    arrival) srv arrival python3 test/arrival/run.py ;;
    l11) srv l11 python3 $L/l11/check.py ;;
    entrance) run entrance python3 test/entrance/run_all.py ;;
    ride) run ride python3 test/ride/run_ride.py ;;
    s8direct) run s8direct python3 test/core/s8direct/run.py ;;
    l26) python3 $L/l26/check.py > $G/l26.log 2>&1; echo "exit $?" >> $G/l26.log; echo "l26: $(tail -2 $G/l26.log | head -1)" ;;  # takes the lock itself, per page
  esac
done
