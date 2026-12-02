#!/usr/bin/env python3
"""Art runner: the picture-slot audit (test/art/audit.py) judged against a baseline of known findings.

Passes when every finding the audit reports is already in test/art/known_issues.json; fails on any new finding
or on a scenario the audit could not drive; prints how many baseline findings are gone (fixed since).
A finding matches on (variant, screen, state, size, check, owner, selector): the selector is normalised as in the
layout audit (per-render id numbers and nth indices removed). The text (the s9 affirmation and action are drawn
at random) and the measured numbers are never part of the match; they are kept only to print. Each key is
counted, so a second copy of a known finding in the same state is new.

Usage: python3 test/art/run_art.py [--page PAGE] [--out DIR] [--jobs 2] [--baseline FILE] [--write-baseline]
  (no --page)       build the working tree with build.py --out DIR/page.html (dist/ and site/ untouched)
  --page PAGE       audit an already-built fragment (or standalone page); every picture variant is cut from it
  --out DIR         work folder: pages, test cards, raw records, screenshots, report (default: a temp folder)
  --write-baseline  write the baseline from this run (full run, every scenario driven) and exit 0
The audit takes /tmp/gate0.lock per wave itself unless GATE0_LOCK_HELD is set (test/run_all.sh sets it).
Exit code: 0 pass, 1 new findings, 2 the audit did not run or a scenario was not driven.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
BASELINE = HERE / "known_issues.json"


def norm_sel(s):
    """As test/layout/audit.py norm_sel: a trailing number in an id -> N, a :nth-child(...) index -> (N)."""
    s = re.sub(r"(#[A-Za-z_][\w-]*?)-?\d+(?=[.\s>:#\[]|$)", r"\1N", s)
    return re.sub(r":nth-(child|of-type)\([^)]*\)", r":nth-\1(N)", s)

KEY_FIELDS = ("variant", "screen", "state", "size", "check", "owner", "selector")   # never "text" or "numbers"


def findings(report):
    return [{"variant": f["variant"], "screen": f["screen"], "state": f["state"], "size": f["size"], "check": f["check"],
             "owner": f["owner"], "selector": norm_sel(f["sel"] or ""), "text": (f.get("text") or "")[:60],
             "numbers": f.get("numbers") or {}} for f in report["findings"]]


def key(r):
    return tuple(r[f] for f in KEY_FIELDS)


def describe(r):
    return " | ".join(r[f] for f in KEY_FIELDS) + (f" | \"{r['text']}\"" if r["text"] else "") + \
        f" | {json.dumps(r['numbers'], ensure_ascii=False, default=str)[:160]}"


def main():
    ap = argparse.ArgumentParser(description="Gate 0 art runner (picture audit vs baseline)")
    ap.add_argument("--page", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--baseline", default=str(BASELINE))
    ap.add_argument("--write-baseline", action="store_true")
    ap.add_argument("--only", default="", help="restrict to these slots/screens (audit.py --only); not for the baseline; "
                    "baseline findings out of scope are not listed as gone")
    ap.add_argument("--variants", default="", help="restrict to these variants (audit.py --variants)")
    ap.add_argument("--sizes", default="", help="restrict to these sizes (audit.py --sizes)")
    a = ap.parse_args()
    out = Path(a.out).resolve() if a.out else Path(tempfile.mkdtemp(prefix="gate0_art_"))
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if a.page:
        page = Path(a.page).resolve()
    else:
        page = out / "page.html"
        b = subprocess.run([sys.executable, str(APP / "build.py"), "--out", str(page)], capture_output=True, text=True)
        print(b.stdout.strip().splitlines()[0] if b.stdout.strip() else "", flush=True)
        if b.returncode:
            print("art: BUILD FAILED\n" + b.stderr)
            sys.exit(2)
    work = out / "work"
    cmd = [sys.executable, str(HERE / "audit.py"), "--page", str(page), "--work", str(work), "--jobs", str(a.jobs)]
    for opt in ("only", "variants", "sizes"):
        if getattr(a, opt):
            cmd += [f"--{opt}", getattr(a, opt)]
    restricted = bool(a.only or a.variants or a.sizes)
    if restricted and a.write_baseline:
        sys.exit("--write-baseline needs the full run (no --only/--variants/--sizes)")
    print("audit:", " ".join(cmd[1:]), flush=True)
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (out / "audit.log").write_text(r.stdout, encoding="utf-8")
    for line in [x for x in r.stdout.splitlines() if x.strip()][-3:]:
        print("  " + line, flush=True)
    rp = work / "report.json"
    if not rp.is_file():
        print(f"art: FAIL: the audit wrote no report (exit {r.returncode}); see {out / 'audit.log'}")
        sys.exit(2)
    report = json.loads(rp.read_text(encoding="utf-8"))
    cur = findings(report)
    not_driven = report.get("failures", [])
    states = len(report.get("coverage", []))

    if a.write_baseline:
        if not_driven:
            sys.exit("--write-baseline needs a run with every scenario driven")
        data = {"meta": {"page": str(page), "states_measured": states, "written": time.strftime("%Y-%m-%d %H:%M"),
                         "match": ", ".join(KEY_FIELDS) + " (never text or numbers)"},
                "issues": sorted(cur, key=lambda x: (key(x), json.dumps(x["numbers"], sort_keys=True, default=str)))}
        Path(a.baseline).write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
        print(f"art: baseline written: {a.baseline} ({len(cur)} findings from {states} states)")
        sys.exit(0)

    base = json.loads(Path(a.baseline).read_text(encoding="utf-8"))["issues"]
    bc, cc = Counter(map(key, base)), Counter(map(key, cur))
    new, seen = [], Counter()
    for x in cur:
        k = key(x)
        seen[k] += 1
        if seen[k] > bc.get(k, 0):
            new.append(x)
    gone = [] if restricted else [k for k in bc for _ in range(max(0, bc[k] - cc.get(k, 0)))]
    matched = sum(min(cc[k], bc.get(k, 0)) for k in cc)
    print()
    for x in new:
        print("NEW   " + describe(x))
    infos = report.get("info", [])
    for i in infos:       # kind info: shown, never counted as new, never fails the run
        print("INFO  " + " | ".join(str(i[f]) for f in ("variant", "screen", "state", "size", "owner", "sel"))
              + " | " + json.dumps(i["numbers"], ensure_ascii=False, default=str)[:200])
    for f in not_driven:
        print("NOT DRIVEN " + json.dumps(f, ensure_ascii=False))
    if gone:
        print(f"gone (in the baseline, not seen now): {len(gone)}")
        for k in sorted(set(gone))[:30]:
            print("  gone  " + " | ".join(k))
    ok = not new and not not_driven
    print(f"\nart: {states} states, {len(cur)} findings; baseline {len(base)}, matched {matched}; new {len(new)}, "
          f"gone {len(gone)}, not driven {len(not_driven)}; info {len(infos)}; {time.time() - t0:.0f} s; report {work / 'report.txt'}")
    print(f"art: {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else (2 if not_driven else 1))


if __name__ == "__main__":
    main()
