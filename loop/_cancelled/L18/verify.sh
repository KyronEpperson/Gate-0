#!/bin/bash
# Run under: flock /tmp/gate0.lock bash loop/L18/verify.sh
cd /home/claude/gate0_app
O=loop/L18
python3 build.py --out $O/index.html > $O/build.log 2>&1; echo "build exit $?"
node --check src/core/core.js && echo "node --check ok"
node test/core/timers_test.js > $O/timers_test.log 2>&1; echo "timers exit $? $(tail -1 $O/timers_test.log)"
node test/core/timers_test.js $O/core.js.before > $O/timers_test_before.log 2>&1; echo "timers(before core) exit $? $(tail -1 $O/timers_test_before.log)"
node test/records/mail_test.js > $O/mail_test.log 2>&1; echo "mail exit $? $(tail -1 $O/mail_test.log)"
python3 test/copy_check.py > $O/copy_check.log 2>&1; echo "copy exit $?"
python3 $O/debug_check.py > $O/debug_check.log 2>&1; echo "debug_check exit $? $(tail -1 $O/debug_check.log)"
python3 test/core/run_core.py > $O/run_core.log 2>&1; echo "run_core exit $?"; grep -E "^\[|FAIL" $O/run_core.log
python3 test/core/run_core.py --away-only --core $O/core.js.before > $O/run_core_before.log 2>&1; echo "run_core away (before core) exit $? $(grep '^\[away' $O/run_core_before.log)"
python3 $O/l12/check.py --page $O/index.html > $O/l12_check.log 2>&1; echo "L12 exit $? $(tail -2 $O/l12_check.log | tr '\n' ' ')"
python3 $O/l09/check.py > $O/l09_check.log 2>&1; echo "L09 exit $? $(tail -1 $O/l09_check.log)"
python3 $O/l13/check.py > $O/l13_check.log 2>&1; echo "L13 exit $? $(tail -1 $O/l13_check.log)"
python3 $O/l17/check.py > $O/l17_check.log 2>&1; echo "L17 exit $? $(tail -1 $O/l17_check.log)"
python3 test/layout/audit.py --page $O/index.html --out $O/audit --only debug,s4 > $O/audit_run.log 2>&1; echo "audit exit $? $(tail -1 $O/audit_run.log)"
