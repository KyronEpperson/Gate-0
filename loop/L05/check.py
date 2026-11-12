#!/usr/bin/env python3
"""L05 check: test/summary.json (written by test/run_all.sh) lists every runner with the required fields.

Exits non-zero when a runner is missing, a field is missing, or a status is not pass/fail. It does NOT
require every runner to pass: failures caused by other workers' live src/ edits are findings, not L05's.
Usage: python3 loop/L05/check.py [--quick]
"""
import json
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
QUICK = ["copy_check", "node_check", "full_flow"]
FULL = QUICK + ["probe_built", "core", "entrance", "mind", "ride", "ride_copy", "records", "records_mail",
                "arrival", "s8direct", "layout_probe"]
want = QUICK if "--quick" in sys.argv else FULL
s = json.loads((APP / "test" / "summary.json").read_text(encoding="utf-8"))
bad = []
if s.get("mode") != ("quick" if want is QUICK else "full"):
    bad.append(f"mode is {s.get('mode')}")
names = [r["name"] for r in s["runners"]]
bad += [f"missing runner {n}" for n in want if n not in names]
for r in s["runners"]:
    for k in ("name", "command", "status", "counts", "seconds"):
        if k not in r:
            bad.append(f"{r.get('name')}: no {k}")
    if r.get("status") not in ("pass", "fail"):
        bad.append(f"{r.get('name')}: status {r.get('status')}")
    if r.get("status") == "fail" and not r.get("first_error_lines"):
        bad.append(f"{r['name']}: failed without first_error_lines")
if s.get("ok") != all(r["status"] == "pass" for r in s["runners"]):
    bad.append("ok flag disagrees with statuses")
for r in s["runners"]:
    print(f"  {r['name']:<14} {r['status']:<5} {r['seconds']:>6}s  {r['counts']}")
print(f"L05 check: {len(names)} runners listed, {len(bad)} problem(s)")
for b in bad:
    print("  PROBLEM", b)
sys.exit(1 if bad else 0)
