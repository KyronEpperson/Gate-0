#!/bin/sh
# L01 check: the regression test (all four nights reach S5 within 3 s under real input, pressed state shown).
set -e
cd "$(dirname "$0")/../.."
node --check src/screens/s4.js
python3 test/entrance/s4_choice.py
