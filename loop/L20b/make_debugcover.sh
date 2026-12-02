#!/bin/bash
# Variant of the HEAD page where the #debug strip sits mid-screen (over s4's/s7's screen text), for the FAIL check.
cd "$(dirname "$0")"
python3 - <<'PY'
from pathlib import Path
s = Path("index.html").read_text(encoding="utf-8")
css = "<style>/* L20b fault: debug strip over screen text */ .g0-debug{bottom:auto!important;top:calc(50% - 6px)!important}</style>\n"
Path("debugcover/index.html").write_text(s.replace("<style>", css + "<style>", 1), encoding="utf-8")
PY
grep -c "L20b fault" debugcover/index.html
