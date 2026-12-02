#!/usr/bin/env python3
"""L29 (shared by port.py and port2.py): the edits that turn each loop check copy (test/regress/checks/<ID>/) into a regress check.
Only paths (page, src tree, output folder), the lock and fixed ports change. Run once after copying;
loop/L29/diffs/<ID>.diff shows each copy against its loop original."""
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
C = APP / "test" / "regress" / "checks"
HDR = ("import os as _os  # regress: page/tree/output come from test/regress/run.py\n"
       "G0_ROOT = _os.environ.get('G0_ROOT', '')\n"
       "G0_OUT = _os.environ.get('G0_OUT') or __import__('tempfile').mkdtemp(prefix='g0_regress_')\n")


def edit(rel, pairs, header=True):
    p = C / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        n = s.count(a)
        if n != 1:
            sys.exit(f"{rel}: {n} matches for {a[:70]!r}")
        s = s.replace(a, b)
    if header and "G0_OUT = " not in s:
        # after the module docstring / first import block line
        i = s.index("\nimport ") + 1
        s = s[:i] + HDR + s[i:]
    p.write_text(s, encoding="utf-8")


