#!/usr/bin/env python3
"""Offline check of run_layout.compare() on the real HEAD report (loop/L20/layout_head/report.json):
same report vs baseline -> 0 new/worse/gone; a baseline issue removed from the report -> gone 1;
an offscreen finding 2px further out -> tolerated; 40px further -> WORSE; a duplicate -> NEW. Exit 1 on failure."""
import copy, json, sys
from pathlib import Path
APP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP / "test" / "layout"))
import run_layout as R
rep = json.loads((APP / "loop/L20/layout_head/report.json").read_text())
base = json.loads((APP / "test/layout/known_issues.json").read_text())["issues"]
cur = R.findings(rep); measured = {(s["state"], s["size"]) for s in rep["states"]}
fails = []
def expect(name, got, want):
    print(f"{name}: new {len(got[0])} worse {len(got[1])} gone {len(got[2])} (want {want})")
    if (len(got[0]), len(got[1]), len(got[2])) != want: fails.append(name)
expect("identical", R.compare(cur, base, measured), (0, 0, 0))
expect("one fixed", R.compare(cur[1:], base, measured), (0, 0, 1))
i = next(k for k, r in enumerate(cur) if r["kind"] == "offscreen")
small = copy.deepcopy(cur); small[i]["numbers"]["pastBy"] = small[i]["numbers"]["pastBy"] * 1.0 + 2
# compare against the baseline's worst value for that key (several states share a key? no: key includes state)
expect("offscreen +2px", R.compare(small, base, measured), (0, 0, 0))
big = copy.deepcopy(cur); big[i]["numbers"]["pastBy"] = big[i]["numbers"]["pastBy"] * 1.6 + 40
expect("offscreen x1.6+40px", R.compare(big, base, measured), (0, 1, 0))
expect("duplicate", R.compare(cur + [cur[0]], base, measured), (1, 0, 0))
print(f"check_layout_compare: {len(fails)} failure(s)"); sys.exit(1 if fails else 0)
