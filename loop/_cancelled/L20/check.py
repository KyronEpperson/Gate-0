#!/usr/bin/env python3
"""L20 check (reads the evidence files under loop/L20; exits non-zero on failure).
1. Harness shells: test/make_harness.py --check passes; each harness page has [data-g0-announce] and no
   aria-live on [data-g0-screens]; its shell part equals src/core/shell.html.
2. full_flow seeds: each ff_seed*.txt has 2 PASS passes, 0 failures, 0 script errors, 4 draw lines per pass;
   the default seed's 4 nights are distinct; runs a and b of the default seed print identical draw/journal lines.
3. Layout runner: the fault run exits 1 with NEW findings on .s2-greet and .s2-enter; the clean run exits 0.
4. run_all full summary (loop/L20/summary_full.json) lists the layout runner with its counts.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
fails = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


r = subprocess.run([sys.executable, str(APP / "test/make_harness.py"), "--check"], capture_output=True, text=True)
check(r.returncode == 0, "make_harness --check: " + r.stdout.strip())
shell = (APP / "src/core/shell.html").read_text().strip("\n")
for rel in ["test/ride/harness.html", "test/mind/index.html", "test/arrival/index.html", "test/core/s8direct/harness.html"]:
    t = (APP / rel).read_text()
    check(t.count("data-g0-announce") == 1 and not re.search(r"data-g0-screens[^>]*aria-live", t) and shell in t,
          f"{rel}: shell part equals src/core/shell.html (one announcer, no aria-live on screens)")


def draws(path):
    t = path.read_text()
    rows = re.findall(r"^\[(\w+)\] (PASS|FAIL): (\d+) failure\(s\), (\d+) script error\(s\)", t, re.M)
    d = re.findall(r"^    draw: .*$", t, re.M)
    j = re.findall(r"^    journal: .*$", t, re.M)
    return rows, d, j, t


for f in sorted(HERE.glob("ff_seed*_*.txt")):
    rows, d, j, t = draws(f)
    check(len(rows) == 2 and all(x[1] == "PASS" and x[2] == "0" and x[3] == "0" for x in rows) and len(d) == 8,
          f"{f.name}: passes {rows}, draw lines {len(d)}")
    check("seeded streams restored after reload: 0" not in t and "seeded streams restored" in t,
          f"{f.name}: streams restored after the reload")
    if "20261112" in f.name:
        for m in re.findall(r"draws distinct: (\d+) of (\d+)", t):
            check(m == ("4", "4"), f"{f.name}: default seed draws distinct {m[0]} of {m[1]}")
a, b = HERE / "ff_seed20261112_a.txt", HERE / "ff_seed20261112_b.txt"
if a.is_file() and b.is_file():
    _, da, ja, _ = draws(a)
    _, db, jb, _ = draws(b)
    check(da == db and ja == jb and da, f"default seed runs a and b: identical draw and journal lines ({len(da)} + {len(ja)})")
else:
    check(False, "default seed runs a and b present")

for label, want in (("fault", 1), ("clean", 0)):
    p = HERE / f"layout_{label}.txt"
    if not p.is_file():
        check(False, f"{p.name} present")
        continue
    t = p.read_text()
    m = re.search(r"^exit (\d+)$", t, re.M)
    code = int(m.group(1)) if m else None
    new = re.findall(r"^NEW .*$", t, re.M)
    if want:
        check(code == 1 and any("s2-greet" in n for n in new) and any("s2-enter" in n and "[target]" in n for n in new),
              f"layout runner on the seeded fault page: exit {code}, {len(new)} NEW")
    else:
        check(code == 0 and not new, f"layout runner on the clean page: exit {code}, {len(new)} NEW")

sp = HERE / "summary_full.json"
if sp.is_file():
    s = json.loads(sp.read_text())
    lay = [x for x in s["runners"] if x["name"] == "layout"]
    check(s["mode"] == "full" and lay and lay[0]["counts"].get("states"),
          f"run_all full summary lists layout: {lay[0]['status'] if lay else None} {lay[0]['counts'] if lay else ''}")
else:
    check(False, "summary_full.json present")

print(f"\n{len(fails)} failed")
sys.exit(1 if fails else 0)
