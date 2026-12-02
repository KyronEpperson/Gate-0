#!/usr/bin/env python3
"""L28: run test/art/audit.py (imported, not edited) against an L28 snapshot, as loop/L26/art_audit.py and
loop/L27/audit27.py do. Snapshots: loop/L28/snap_before = git archive HEAD (src, assets, build.py);
loop/L28/snap_after = the same plus the nine L28 screen files from src/screens (copied at start).
Output: loop/L28/audit_<tag>/ (report.txt, summary.json). The audit takes /tmp/gate0.lock per unit itself.
Usage: python3 loop/L28/audit28.py before|after [--variants ..] [--sizes ..] [--only s3,s7,s8,s9,home] [--resume]
"""
import argparse, importlib.util, json, shutil, subprocess, sys, time
from pathlib import Path

L28 = Path(__file__).resolve().parent
APP = L28.parent.parent
FILES = ["s3.js", "s3.css", "s4.js", "s7.js", "s8.js", "s9.js", "s9.css", "home.js", "home.css"]


def snapshot(tag):
    snap = L28 / f"snap_{tag}"
    if not snap.is_dir():
        snap.mkdir()
        tar = subprocess.run(["git", "archive", "HEAD", "src", "assets", "build.py"], cwd=APP, capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", str(snap)], input=tar, check=True)
    if tag == "after":
        for f in FILES:
            shutil.copy(APP / "src/screens" / f, snap / "src/screens" / f)
    return snap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tag", choices=["before", "after"])
    ap.add_argument("--variants", default="none,bright,dark,white,black,missing,slow,embed,cors,nocors,wide,tall")
    ap.add_argument("--sizes", default="320x568,390x844")
    ap.add_argument("--only", default="s3,s7,s8,s9,home")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--analyze", action="store_true")
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location("art_audit", APP / "test" / "art" / "audit.py")
    A = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(A)
    out = L28 / f"audit_{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    A.L22, A.HEAD, A.WWW = out, snapshot(a.tag), out / "www"
    A.SHOTS = out / "shots"; A.CROPS = A.SHOTS / "crops"; A.PX, A.RAW = out / "_px", out / "raw"
    variants = [v for v in a.variants.split(",") if v]
    sizes = [s for s in a.sizes.split(",") if s]
    only = A.parse_only(a.only)
    t0 = time.time()
    psz = stamps = timing = None
    if not a.analyze:
        psz, stamps, failures, timing = A.serve_and_run(variants, sizes, 250, 20261112, only, a.resume, a.jobs)
        (out / "stamps.json").write_text(json.dumps(stamps)); (out / "page_sizes.json").write_text(json.dumps(psz))
    else:
        stamps = json.loads((out / "stamps.json").read_text()) if (out / "stamps.json").is_file() else None
    groups, recs, failures = A.analyse(out_dir=out, variants=variants, sizes=sizes, page_sizes=psz, stamps=stamps,
                                       timing=(timing or {}) | {"wallS": round(time.time() - t0)})
    rows = [{"check": g["check"], "screen": g["screen"], "sel": g.get("sel"), "worst": g["worst"]["numbers"]} for g in groups]
    (out / "summary.json").write_text(json.dumps({"groups": rows, "failures": failures}, ensure_ascii=False, indent=1))
    for g in rows:
        print(f"  [{g['check']}] {g['screen']} {g['sel']}: {json.dumps(g['worst'], ensure_ascii=False)[:200]}")
    print(f"findings: {len(rows)}; not driven: {len(failures)}")
    return 2 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
