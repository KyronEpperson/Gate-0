#!/usr/bin/env python3
"""L30 check: the endurance runner catches two seeded leaks and does not report them on the clean page.
Reads the pass JSONs written by test/endurance/run.py (run the passes first, each under flock); exits 1 on
any failure. Also: py_compile test/endurance/*.py, node --check on its JS, report.txt has the tables."""
import json
import py_compile
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
OUT = APP / "loop" / "L30"
sys.path.insert(0, str(APP / "test" / "endurance"))
import run as endurance  # noqa: E402

fails = []


def ok(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        fails.append(msg)


def load(name):
    p = OUT / f"pass_{name}.json"
    if not p.exists():
        ok(False, f"{p.name} exists")
        return None
    r = json.loads(p.read_text())
    ok(r.get("complete"), f"pass {name} complete ({len(r.get('nights', []))} nights)")
    return r


def fnd(res):
    return endurance.findings(res["nights"]) if res and res.get("nights") else []


def is_seed_listener(f):
    return f["metric"].startswith("listeners on window: orientationchange | screens/s4.js")


def is_seed_canvas_dom(f):
    return f["metric"] in ("canvas in DOM: .l30-seed-left",)


def is_seed_canvas_kept(f):
    return f["metric"].startswith("canvas context: 2d detached | screens/s9.js")


def is_canvas_s9(f):
    return f["metric"].startswith("canvas") and ("s9.js" in f["metric"] or "l30-seed" in f["metric"])


print("[seed-listener]")
sl = load("seed-listener")
fs = fnd(sl)
hit = [f for f in fs if is_seed_listener(f)]
ok(bool(hit), "seeded window listener reported as a finding: " + (hit[0]["metric"] + f" {hit[0]['values']}" if hit else "none"))
ok(bool(hit) and hit[0]["owner"] == "src/screens/s4.js", "finding names src/screens/s4.js")
tot = [f for f in fs if f["metric"] == "listeners on window (total)"]
ok(bool(tot), "window listener total grows on the seeded page")

print("[seed-canvas]")
sc = load("seed-canvas")
fs = fnd(sc)
dom = [f for f in fs if is_seed_canvas_dom(f)]
kept = [f for f in fs if is_seed_canvas_kept(f)]
ok(bool(dom), "canvas left in the DOM reported: " + (f"{dom[0]['metric']} {dom[0]['values']}" if dom else "none"))
ok(any(f["metric"] == "canvas elements in DOM (total)" for f in fs), "live <canvas> total grows")
ok(bool(kept), "detached canvas kept alive (context after GC) reported: " + (f"{kept[0]['metric']} {kept[0]['values']}" if kept else "none"))
ok(bool(kept) and kept[0]["owner"] == "src/screens/s9.js", "finding names src/screens/s9.js")

for name in ("A", "B"):
    print(f"[clean {name}]")
    cl = load(name)
    fs = fnd(cl)
    ok(not [f for f in fs if "orientationchange" in f["metric"]], "clean page: no orientationchange listener finding")
    ok(not [f for f in fs if is_canvas_s9(f)], "clean page: no canvas finding owned by s9.js")
    if cl:
        ok(len(cl["nights"]) == 12, f"clean {name}: 12 nights driven in one tab")
        ok(not endurance.expected_checks(cl["nights"]), f"clean {name}: journal +1 per night, session reset at S4 "
           + "; ".join(endurance.expected_checks(cl["nights"]))[:300])

print("[report]")
rep = OUT / "report.txt"
txt = rep.read_text() if rep.exists() else ""
ok("== pass A:" in txt and "== pass B:" in txt, "report.txt has passes A and B")
ok(txt.count("listeners on window (total)") >= 2 and "JS heap used after GC (MB)" in txt, "report.txt has per-night tables")
ok("findings (night" in txt, "report.txt has ranked findings")
ok("frame windows" in txt, "report.txt has frame windows (pass B)")

print("[compile]")
for p in sorted((APP / "test" / "endurance").glob("*.py")):
    try:
        py_compile.compile(str(p), doraise=True)
        ok(True, f"py_compile {p.name}")
    except py_compile.PyCompileError as e:
        ok(False, f"py_compile {p.name}: {e}")
for p in sorted((APP / "test" / "endurance").glob("*.js")):
    r = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
    ok(r.returncode == 0, f"node --check {p.name} {r.stderr.strip()[:200]}")

print("L30 check:", "PASS" if not fails else f"FAIL ({len(fails)})")
sys.exit(1 if fails else 0)
