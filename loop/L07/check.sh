#!/bin/sh
# L07 check: s4.js parses, and test/entrance/s4_choice.py passes (L01 input cases + L07 lifecycle cases:
# hidden / locked / bfcache / frozen during the hold, all four nights). Exits non-zero on failure.
set -e
cd "$(dirname "$0")/../.."
node --check src/screens/s4.js
python3 test/entrance/s4_choice.py
