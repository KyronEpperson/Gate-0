#!/usr/bin/env python3
"""Layout runner: the layout audit (test/layout/audit.py) judged against a baseline of known issues.

Passes when every finding the audit reports is already in test/layout/known_issues.json; fails on any new
finding, on a known one that got clearly worse, on a scenario the audit could not drive, or on page errors.
Also prints how many baseline issues are now gone (fixed since the baseline was taken).

A finding matches a baseline issue on (screen, state, size, kind, selector): kind is the audit check plus its
sub-kind (overlap/text-text, debug/covers-text ...); the selector is normalised as in the audit's own ranking
(per-render id numbers and nth indices removed). The text (often a randomly drawn affirmation or action) is
never part of the match: it is kept only to print. The numbers are not part of the match either, so small changes are tolerated; a matched finding counts as WORSE only when its
measure grew past the baseline by more than max(an absolute step for its check, 50%), e.g. text 8px further
past the edge, or a touch target 4px smaller. Each key is counted, so a second copy of a known issue in
the same state is new.

Usage: python3 test/layout/run_layout.py [--page PAGE] [--out DIR] [--jobs N] [--sizes ...] [--only ...]
                                         [--baseline FILE] [--write-baseline]
  (no --page)       build the working tree with build.py --out DIR/page.html (dist/ and site/ untouched)
  --page PAGE       audit an already-built fragment or standalone page instead
  --out DIR         audit report folder (default: a fresh temporary folder)
  --jobs N          parallel audit processes, one size each (default 5: all sizes at once; the settle
                    waits overlap, about 300 s against 550 s with 2 jobs on 2 CPUs, same findings)
  --sizes, --only   audit a subset; only the baseline issues of the measured states and sizes are compared
  --write-baseline  write the baseline from this run (full sizes and screens only) and exit 0
Before the audit it runs test/layout/unit_audit.py (about 2 s): hidden screen-reader text skipped, visible
off-edge text still caught, #debug judged only by covering screen text or a control's centre. --no-unit skips it.
Exit code: 0 pass, 1 new or worse issues or page errors, 2 the audit did not run or a scenario was not driven.
"""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
BASELINE = HERE / "known_issues.json"
sys.path.insert(0, str(HERE))
from audit import SIZES, norm_sel  # noqa: E402  (same selector normalisation as the audit's ranking)

# How much worse a matched finding may get before it counts: (badness from its numbers, absolute step).
# Checks not listed (clipped, unreachable, cut, fold) are judged on presence only.
WORSE = {
    "offscreen": (lambda n: n.get("pastBy", 0), 8),
    "hscroll": (lambda n: n.get("scrollWidth", 0) - n.get("clientWidth", 0), 8),
    "overlap": (lambda n: (max(n.get("overlapW", 0), 0) * max(n.get("overlapH", 0), 0)) ** 0.5, 8),
    "target": (lambda n: n.get("min", 44) - min(n.get("width", 99), n.get("height", 99)), 4),
    "small": (lambda n: n.get("min", 12) - n.get("fontPx", 12), 1),
    "edge": (lambda n: n.get("min", 16) - min(n.get("leftGap", 99), n.get("rightGap", 99)), 4),
    "measure": (lambda n: n.get("pct", 0) - n.get("maxPct", 85), 5),
    "debug": (lambda n: (max(n.get("overlapW", 0), 0) * max(n.get("overlapH", 0), 0)) ** 0.5, 8),
}


def findings(report):
    """Flatten an audit report.json into comparable records."""
    out = []
    for res in report["states"]:
        for f in res["findings"]:
            n = f.get("numbers") if isinstance(f.get("numbers"), dict) else {}
            kind = f["check"] + ("/" + n["kind"] if n.get("kind") else "")
            out.append({"screen": res.get("screen") or res["state"].split()[0], "state": res["state"],
                        "size": res["size"], "kind": kind, "selector": norm_sel(f["selector"]),
                        "text": (f.get("text") or "")[:60], "numbers": n})
    return out


KEY_FIELDS = ("screen", "state", "size", "kind", "selector")   # never "text" or "numbers"


def key(r):
    return tuple(r[f] for f in KEY_FIELDS)


def badness(r):
    w = WORSE.get(r["kind"].split("/")[0])
    try:
        return (float(w[0](r["numbers"])), w[1]) if w else (None, None)
    except (TypeError, ValueError):
        return None, None


def compare(cur, base, measured):
    """-> (new, worse, gone, matched) with the baseline limited to the measured (state, size) pairs."""
    base = [b for b in base if (b["state"], b["size"]) in measured]
    bc, cc = Counter(map(key, base)), Counter(map(key, cur))
    new, seen = [], Counter()
    for r in cur:
        k = key(r)
        seen[k] += 1
        if seen[k] > bc.get(k, 0):
            new.append(r)
    gone = [k for k in bc if cc.get(k, 0) < bc[k] for _ in range(bc[k] - cc.get(k, 0))]
    worst_base = {}
    for b in base:
        v, _ = badness(b)
        if v is not None:
            worst_base[key(b)] = max(v, worst_base.get(key(b), v))
    worse = []
    for r in cur:
        v, step = badness(r)
        k = key(r)
        if v is None or k not in worst_base:
            continue
        b = worst_base[k]
        if v > b + max(step, 0.5 * abs(b)):
            worse.append((r, b, v))
    matched = sum(min(cc[k], bc.get(k, 0)) for k in cc)
    return new, worse, gone, matched


def run_audit(page, out, a):
    cmd = [sys.executable, str(HERE / "audit.py"), "--page", str(page), "--out", str(out), "--no-crops",
           "--jobs", str(a.jobs), "--sizes", a.sizes] + (["--only", a.only] if a.only else [])
    print("audit:", " ".join(cmd[1:]), flush=True)
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (out / "audit.log").write_text(r.stdout, encoding="utf-8")
    tail = [l for l in r.stdout.splitlines() if l.strip()][-3:]
    for l in tail:
        print("  " + l, flush=True)
    return r.returncode


def describe(r):
    return (f"{r['screen']} | {r['state']} | {r['size']} | {r['kind']} | {r['selector']}"
            + (f" | \"{r['text']}\"" if r["text"] else "") + f" | {json.dumps(r['numbers'], ensure_ascii=False)[:160]}")


def main():
    ap = argparse.ArgumentParser(description="Gate 0 layout runner (audit vs baseline)")
    ap.add_argument("--page", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--jobs", type=int, default=5)
    ap.add_argument("--sizes", default=",".join(SIZES))
    ap.add_argument("--only", default="")
    ap.add_argument("--baseline", default=str(BASELINE))
    ap.add_argument("--write-baseline", action="store_true")
    ap.add_argument("--no-unit", action="store_true")
    a = ap.parse_args()
    out = Path(a.out).resolve() if a.out else Path(tempfile.mkdtemp(prefix="gate0_layout_"))
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if not a.no_unit:
        u = subprocess.run([sys.executable, str(HERE / "unit_audit.py")], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
        print((u.stdout.strip().splitlines() or ["unit_audit: no output"])[-1], flush=True)
        if u.returncode:
            print(u.stdout + "\nlayout: FAIL: the audit's own unit cases failed")
            sys.exit(2)
    if a.page:
        page = Path(a.page).resolve()
    else:
        page = out / "page.html"
        b = subprocess.run([sys.executable, str(APP / "build.py"), "--out", str(page)], capture_output=True, text=True)
        print(b.stdout.strip().splitlines()[0] if b.stdout.strip() else "", flush=True)
        if b.returncode:
            print("layout: BUILD FAILED\n" + b.stderr)
            sys.exit(2)
    code = run_audit(page, out, a)
    rp = out / "report.json"
    if not rp.is_file():
        print(f"layout: FAIL: the audit wrote no report (exit {code}); see {out / 'audit.log'}")
        sys.exit(2)
    report = json.loads(rp.read_text(encoding="utf-8"))
    cur = findings(report)
    measured = {(r["state"], r["size"]) for r in report["states"]}
    errors = sorted({e for r in report["states"] for e in r.get("errors", [])})
    not_driven = report.get("failures", [])

    if a.write_baseline:
        if a.only or set(a.sizes.split(",")) != set(SIZES) or not_driven:
            sys.exit("--write-baseline needs a full run (all sizes, no --only) with every scenario driven")
        data = {"meta": {"page": str(page), "seed": report["meta"]["seed"], "sizes": report["meta"]["sizes"],
                         "states_measured": len(report["states"]), "written": time.strftime("%Y-%m-%d %H:%M"),
                         "match": "screen, state, size, kind, selector (never text; numbers kept for the WORSE check)"},
                "issues": sorted(cur, key=lambda r: (key(r), json.dumps(r["numbers"], sort_keys=True)))}
        Path(a.baseline).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"layout: baseline written: {a.baseline} ({len(cur)} issues from {len(report['states'])} measurements)")
        sys.exit(0)

    base = json.loads(Path(a.baseline).read_text(encoding="utf-8"))["issues"]
    in_scope = sum(1 for b in base if (b["state"], b["size"]) in measured)
    new, worse, gone, matched = compare(cur, base, measured)
    print()
    for r in new:
        print("NEW   " + describe(r))
    for r, b, v in worse:
        print(f"WORSE {describe(r)} (baseline badness {b:.1f}, now {v:.1f})")
    for e in errors[:10]:
        print("PAGE ERROR " + e[:200])
    for f in not_driven:
        print("NOT DRIVEN " + f)
    if gone:
        print(f"gone (in the baseline, not seen now): {len(gone)}")
        for k in sorted(set(gone))[:20]:
            print("  gone  " + " | ".join(k))
    ok = not new and not worse and not errors and not not_driven
    print(f"\nlayout: {len(report['states'])} measurements, {len(cur)} findings; baseline {in_scope} in scope "
          f"(of {len(base)}), matched {matched}; new {len(new)}, worse {len(worse)}, gone {len(gone)}, "
          f"page errors {len(errors)}, not driven {len(not_driven)}; {time.time() - t0:.0f} s; report {out}")
    print(f"layout: {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else (2 if not_driven else 1))


if __name__ == "__main__":
    main()
