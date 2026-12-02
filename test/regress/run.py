#!/usr/bin/env python3
"""Gate 0 regress runner: the loop's per-iteration checks, run against one built page, each compared with the
pass/fail count it recorded when its iteration was accepted (test/regress/manifest.json).

  python3 test/regress/run.py --page PAGE [--all] [--jobs 2] [--only L12,L16] [--logs DIR] [--keep] [--list]

Tiers: every manifest unit has "tier": "gate" or "deep". No flag runs the gate tier only (what test/run_all.sh
calls); --all runs gate and deep; --only X runs X whatever its tier. The last line says which tier ran and how
many deep units were skipped.

PAGE is a build.py fragment (python3 build.py --out PAGE; not --min). Harness checks (L09, L11, L13, L17) and
L24's source grep do not read src/: test/regress/pagetree.py cuts the page back into a src tree in a temp folder
and the harness pages are served from there, so every check tests the same page. Each check writes only to its
own temp folder (G0_OUT); nothing in the app folder is written. Each check starts its own browser, so up to
--jobs run at once (default 2; checks marked serial run alone at the end).
A check FAILS when it exits non-zero, times out, prints no count line, or its passed/failed counts differ from
the manifest (a crash that skips checks shows as fewer passed). Exit 0 only if every check matches.
Refresh: after an accepted change that alters a count on purpose, edit that entry's "expect" in manifest.json
and say why in its "note".
Do not wrap in flock when run from test/run_all.sh (it holds the lock); by hand: flock /tmp/gate0.lock ...
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pagetree  # noqa: E402


def counts(unit, text):
    m = None
    for m in re.finditer(unit["count"], text, re.M):
        pass
    if not m:
        return None
    g = {k: int(v) for k, v in m.groupdict().items() if v is not None}
    if "total" in g:
        if "passed" in g:
            g["failed"] = g["total"] - g["passed"]
        else:
            g["passed"] = g["total"] - g["failed"]
    return {"passed": g["passed"], "failed": g["failed"]}


def run_unit(unit, ctx, lock):
    name = unit["id"] + (f":{unit['part']}" if unit.get("part") else "")
    out = Path(ctx["tmp"]) / "out" / name.replace(":", "-")
    out.mkdir(parents=True, exist_ok=True)
    sub = {"page": ctx["page"], "root": ctx["root"], "out": str(out), "py": sys.executable}
    cmd = [a.format(**sub) for a in unit["command"]]
    env = dict(os.environ, G0_ROOT=ctx["root"], G0_OUT=str(out), PYTHONDONTWRITEBYTECODE="1",
               PYTHONUNBUFFERED="1", GATE0_LOCK_HELD="1")
    log = Path(ctx["logs"]) / (name.replace(":", "-") + ".log")
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as f:
        f.write("$ " + " ".join(cmd) + "\n")
        f.flush()
        try:
            p = subprocess.run(cmd, cwd=str(HERE), env=env, stdout=f, stderr=subprocess.STDOUT,
                               timeout=unit.get("timeout", 900))
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
    secs = time.time() - t0
    text = log.read_text(encoding="utf-8", errors="replace")
    got = counts(unit, text)
    exp = unit["expect"]
    problems = []
    if code != 0 and not (code == 1 and exp["failed"] > 0):
        problems.append(f"exit {code}")
    if got is None:
        problems.append("no count line")
    elif got != exp:
        problems.append(f"counts {got['passed']}/{got['failed']} != expected {exp['passed']}/{exp['failed']}")
    r = {"name": name, "id": unit["id"], "what": unit.get("what", ""), "expect": exp, "got": got, "exit": code,
         "seconds": round(secs, 1), "ok": not problems, "problems": problems, "log": str(log)}
    with lock:
        print(f"  {name:<14} {'ok  ' if r['ok'] else 'FAIL'} {secs:6.1f}s  "
              f"{(str(got['passed']) + '/' + str(got['failed'])) if got else '-':>10}  "
              f"(expected {exp['passed']}/{exp['failed']}) {'; '.join(problems)}", flush=True)
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--page", help="built fragment (build.py --out)")
    ap.add_argument("--all", action="store_true", help="run the deep tier too (default: gate units only)")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--only", default="", help="comma-separated ids (L12) or id:part (L23:hide-plain)")
    ap.add_argument("--manifest", default=str(HERE / "manifest.json"))
    ap.add_argument("--logs", default="", help="folder for one log per check (default: inside the temp folder)")
    ap.add_argument("--keep", action="store_true", help="keep the temp folder (tree and check outputs)")
    ap.add_argument("--list", action="store_true", help="print the checks and exit")
    a = ap.parse_args()
    man = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
    units = man["checks"]
    for u in units:
        if u.get("tier") not in ("gate", "deep"):
            ap.error(f"manifest unit {u['id']} {u.get('part', '')} has no tier (gate or deep)")
    skipped = 0
    if a.only:
        want = set(a.only.split(","))
        units = [u for u in units if u["id"] in want or f"{u['id']}:{u.get('part', '')}" in want]
        tier_name = "only"
    elif a.all:
        tier_name = "all"
    else:
        skipped = sum(1 for u in units if u["tier"] == "deep")
        units = [u for u in units if u["tier"] == "gate"]
        tier_name = "gate"
    if a.list:
        for u in (units if a.only else man["checks"]):
            print(f"{u['id']:<4} {u.get('part', ''):<16} expect {u['expect']['passed']}/{u['expect']['failed']}"
                  f"  [{u['tier']}] {u.get('what', '')}{'  (serial)' if u.get('serial') else ''}")
        print(f"left out: {', '.join(x['id'] + ' (' + x['why'] + ')' for x in man.get('left_out', [])) or 'none'}")
        return 0
    if not a.page:
        ap.error("--page is required")
    page = str(Path(a.page).resolve())
    tmp = tempfile.mkdtemp(prefix="g0_regress_")
    logs = Path(a.logs).resolve() if a.logs else Path(tmp) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    root = Path(tmp) / "root"
    try:
        files = pagetree.make_tree(page, root)
    except pagetree.PageError as e:
        print(f"regress: cannot use {page}: {e}")
        return 2
    print(f"regress: {len(units)} checks on {page} ({len(files)} files cut from the page), jobs {a.jobs}")
    print(f"regress: logs in {logs}")
    ctx = {"page": page, "root": str(root), "tmp": tmp, "logs": str(logs)}
    lock = threading.Lock()
    t0 = time.time()
    par = sorted([u for u in units if not u.get("serial")], key=lambda u: -u.get("est", 60))
    ser = [u for u in units if u.get("serial")]
    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        res = list(ex.map(lambda u: run_unit(u, ctx, lock), par))
    res += [run_unit(u, ctx, lock) for u in ser]
    wall = time.time() - t0
    order = {(u["id"], u.get("part")): i for i, u in enumerate(man["checks"])}
    res.sort(key=lambda r: order.get((r["id"], r["name"].partition(":")[2] or None), 0))
    print()
    print(f"{'check':<14} {'what':<22} {'expected':>10} {'got':>10} {'secs':>7}  status")
    print(f"{'-' * 14} {'-' * 22} {'-' * 10} {'-' * 10} {'-' * 7}  {'-' * 6}")
    for r in res:
        g = r["got"]
        print(f"{r['name']:<14} {r['what'][:22]:<22} {r['expect']['passed']:>5}/{r['expect']['failed']:<4} "
              f"{(str(g['passed']) + '/' + str(g['failed'])) if g else '-':>10} {r['seconds']:>7.1f}  "
              f"{'PASS' if r['ok'] else 'FAIL ' + '; '.join(r['problems'])}")
    bad = [r for r in res if not r["ok"]]
    tp = sum(r["got"]["passed"] for r in res if r["got"])
    print(f"\nregress: {len(res) - len(bad)}/{len(res)} checks match the manifest, {tp} assertions passed, "
          f"wall {wall:.0f} s (jobs {a.jobs})")
    for r in bad:
        print(f"FAIL {r['name']}: {'; '.join(r['problems'])} (log {r['log']})")
    tail = f" ({skipped} deep skipped, use --all)" if tier_name == "gate" else ""
    print(f"regress {tier_name}: {len(res) - len(bad)}/{len(res)} units match{tail}")
    (logs / "regress.json").write_text(json.dumps({"page": page, "wall": round(wall, 1), "results": res},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    if not a.keep:
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(Path(tmp) / "out", ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
