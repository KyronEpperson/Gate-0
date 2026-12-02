#!/bin/bash
# loop/L28 copy of loop/L27/check_all.sh: runs loop/L28/l27/check.py item by item, each under its own short lock
cd /home/claude/gate0_app
rc=0
for it in ${@:-merged 3 4 5 edge shots}; do
  flock /tmp/gate0.lock python3 loop/L28/l27/check.py --only $it > loop/L28/l27/check_$it.log 2>&1 || rc=1
  echo "$it: $(tail -1 loop/L28/l27/check_$it.log)"
done
exit $rc
