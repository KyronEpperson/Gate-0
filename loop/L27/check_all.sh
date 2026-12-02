#!/bin/bash
# runs loop/L27/check.py item by item, each under its own short lock hold; logs loop/L27/check_<item>.log
cd /home/claude/gate0_app
rc=0
for it in merged 3 4 5 edge shots; do
  flock /tmp/gate0.lock python3 loop/L27/check.py --only $it > loop/L27/check_$it.log 2>&1 || rc=1
  echo "$it: $(tail -1 loop/L27/check_$it.log)"
done
exit $rc
