#!/bin/sh
# L10 check: core timer unit tests (fake clock, every hide x return signal, reveal gaps) + bare-window load.
set -e
cd "$(dirname "$0")/../.."
node --check src/core/core.js
node --check test/core/timers_test.js
node test/core/timers_test.js | tee loop/L10/timers_test.log
node test/records/mail_test.js > loop/L10/mail_test.log 2>&1
tail -1 loop/L10/mail_test.log
grep -q "ALL PASSED" loop/L10/mail_test.log
