#!/usr/bin/env python3
"""L26: run test/art/audit.py (imported, not edited) against loop/L26/head instead of loop/L22/head.

The audit keeps its paths in module globals (L22, HEAD, WWW, SHOTS, CROPS, PX, RAW). This wrapper points them at
loop/L26/<out>/ and loop/L26/head, so loop/L22 is never written. All other flags pass through to the audit.
Usage: python3 loop/L26/art_audit.py --out audit_after [--s7-from src|before] [audit flags: --only, --variants ...]
  --s7-from src     copy src/screens/s7.js/.css into loop/L26/head first (the "after" snapshot)
  --s7-from before  copy loop/L26/s7.before.* into it (the "before" snapshot)
"""
import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path

L26 = Path(__file__).resolve().parent
APP = L26.parent.parent


def main():
    argv = sys.argv[1:]
    out, s7 = "audit", None
    if "--out" in argv:
        i = argv.index("--out"); out = argv[i + 1]; del argv[i:i + 2]
    if "--s7-from" in argv:
        i = argv.index("--s7-from"); s7 = argv[i + 1]; del argv[i:i + 2]
    head = L26 / "head"
    if s7 == "src":
        for e in ("js", "css"):
            shutil.copy(APP / "src/screens" / f"s7.{e}", head / "src/screens" / f"s7.{e}")
    elif s7 == "before":
        for e in ("js", "css"):
            shutil.copy(L26 / f"s7.before.{e}", head / "src/screens" / f"s7.{e}")
    spec = importlib.util.spec_from_file_location("art_audit", APP / "test/art/audit.py")
    A = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(A)
    base = L26 / out
    base.mkdir(parents=True, exist_ok=True)
    A.L22, A.HEAD, A.WWW = base, head, base / "www"
    A.SHOTS = base / "shots"
    A.CROPS = A.SHOTS / "crops"
    A.PX, A.RAW = base / "_px", base / "raw"

    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default=",".join(A.SIZES))
    ap.add_argument("--variants", default="none,bright,dark,white,black,wide,tall,nocors")
    ap.add_argument("--only", default="s7")
    ap.add_argument("--settle", type=int, default=250)
    ap.add_argument("--seed", type=int, default=20261112)
    ap.add_argument("--analyze", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args(argv)
    t0 = time.time()
    sizes = [s for s in a.sizes.split(",") if s]
    variants = [v for v in a.variants.split(",") if v]
    only = A.parse_only(a.only)
    timing, psz, stamps = None, None, None
    if not a.analyze:
        psz, stamps, failures, timing = A.serve_and_run(variants, sizes, a.settle, a.seed, only, a.resume, a.jobs)
        old = json.loads((base / "stamps.json").read_text()) if (base / "stamps.json").is_file() else {}
        (base / "stamps.json").write_text(json.dumps(old | stamps))
        (base / "page_sizes.json").write_text(json.dumps(psz))
    else:
        stamps = json.loads((base / "stamps.json").read_text()) if (base / "stamps.json").is_file() else None
    timing = (timing or {}) | {"wallS": round(time.time() - t0)}
    groups, recs, failures = A.analyse(out_dir=base, variants=variants, sizes=sizes, page_sizes=psz, stamps=stamps, timing=timing)
    s7 = [g for g in groups if g["screen"] == "s7"]
    print(f"s7 issues: {len(s7)}; not driven: {len(failures)}")
    for g in s7:
        print(f"  [{g['check']}] {g['sel']}: {json.dumps(g['worst']['numbers'], ensure_ascii=False)[:200]}")
    return 2 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
