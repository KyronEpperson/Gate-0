#!/usr/bin/env python3
"""L25 check: node --check core.js, the node unit tests (test/core/l25_test.js, timers_test.js) and the real
Chromium checks (test/core/l25_browser.py) against a built page. Run under flock /tmp/gate0.lock.
Usage: python3 loop/L25/check.py [--page loop/L25/index.html] [--core src/core/core.js]   exit 1 on failure."""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--page", default=str(HERE / "index.html"))
ap.add_argument("--core", default=str(APP / "src/core/core.js"))
a = ap.parse_args()
ok = True
for cmd in (["node", "--check", a.core],
            ["node", str(APP / "test/core/l25_test.js"), a.core],
            ["node", str(APP / "test/core/timers_test.js"), a.core],
            [sys.executable, str(APP / "test/core/l25_browser.py"), "--page", a.page, "--shots", str(HERE / "shots")]):
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    print(f"{'PASS' if r.returncode == 0 else 'FAIL'}  {' '.join(Path(c).name for c in cmd)}")
    for ln in out.splitlines()[-12:]:
        print("    " + ln)
    ok = ok and r.returncode == 0
print("L25 check:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
