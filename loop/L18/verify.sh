#!/bin/bash
# L18 verification: each step under its own short flock; logs in loop/L18/.
cd /home/claude/gate0_app
L=loop/L18
step() { local name=$1; shift; flock /tmp/gate0.lock "$@" > $L/$name.log 2>&1; echo "$name exit $?" | tee -a $L/verify_summary.txt; }
: > $L/verify_summary.txt
node --check src/core/core.js && echo "node --check core.js OK" | tee -a $L/verify_summary.txt
step build python3 build.py --out $L/index.html
# old-core page: same build with core.js and core.css swapped for the .before copies
python3 - <<'PY'
from pathlib import Path
L = Path("loop/L18"); s = (L / "index.html").read_text(encoding="utf-8")
for cur, old in (("src/core/core.js", "core.js.before"), ("src/core/core.css", "core.css.before")):
    a = Path(cur).read_text(encoding="utf-8"); b = (L / old).read_text(encoding="utf-8")
    assert s.count(a) == 1, cur
    s = s.replace(a, b)
(L / "index_before.html").write_text(s, encoding="utf-8")
print("index_before.html written")
PY
step timers node test/core/timers_test.js
step timers_before node test/core/timers_test.js $L/core.js.before
step hold python3 test/core/hold_test.py --page $L/index.html -v
step hold_before python3 test/core/hold_test.py --page $L/index_before.html
step debug_probe python3 $L/debug_probe.py
step debug_probe_before python3 $L/debug_probe.py --page $L/index_before.html
step run_core python3 test/core/run_core.py
step mail node test/records/mail_test.js
step copy python3 test/copy_check.py
step l12 python3 loop/L12/check.py --page $L/index.html
step l09 python3 loop/L09/check.py
step l13 python3 loop/L18/l13/check.py
step l17 python3 loop/L17/check.py
echo DONE | tee -a $L/verify_summary.txt
