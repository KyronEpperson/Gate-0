#!/usr/bin/env python3
"""L27: run test/art/audit.py (unchanged) against an L27 snapshot instead of loop/L22/head.

The audit has no flag for its source tree, so this wrapper imports it and rebinds its path globals
(L22, HEAD, WWW, SHOTS, CROPS, PX, RAW) to loop/L27/audit_<tag>/ and loop/L27/snap_<tag>/, then calls
serve_and_run and analyse(out_dir=...) itself (analyse's default out_dir is bound to loop/L22 at import).
Nothing under test/art or loop/L22 is written.

Usage: python3 loop/L27/audit27.py before|after [--variants ..] [--sizes ..] [--only ..] [--resume] [--analyze]
After the run it checks every bright/dark/white/black record really had the slot on screen (the fake clock
could otherwise measure a screen whose picture had not arrived, which would skip every label).
"""
import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
L27 = APP / "loop" / "L27"
spec = importlib.util.spec_from_file_location("art_audit", APP / "test" / "art" / "audit.py")
A = importlib.util.module_from_spec(spec)
sys.argv_saved = sys.argv
spec.loader.exec_module(A)

STATE_SLOT = {"s3 ready": "terminal", "s9 step-1-arrival": "arrival", "home": "home"}


def measure_all(recs):
    """Same arithmetic as audit.analyse_text, but every text box over a picture is listed (passing ones too):
    layer (median), and 2nd-percentile contrast over the bright and the dark card."""
    import numpy as np
    idx = {(r["variant"], r["size"], r["state"]): r for r in recs}
    rows = []
    for (v, size, state), rb in sorted(idx.items()):
        if v != "bright" or state not in STATE_SLOT:
            continue
        rw, rk, rd = idx.get(("white", size, state)), idx.get(("black", size, state)), idx.get(("dark", size, state))
        if not (rw and rk):
            continue
        T = (A.img(rw["hid"]) - A.img(rk["hid"])).mean(axis=2) / 255.0
        wsel = {t["sel"] + "|" + t["text"]: t for t in rw["texts"]}
        for t in rb["texts"]:
            tp = A.pixels(T, t["rects"])
            if tp is None:
                continue
            over = tp > 0.03
            if over.mean() < 0.2:
                continue
            row = {"state": state, "size": size, "sel": t["sel"], "text": t["text"][:20], "fontPx": t["fontPx"],
                   "layer": round(1 - float(np.median(tp[over])), 3)}
            for which, r in (("bright", rb), ("dark", rd)):
                if not r:
                    continue
                beh = A.pixels(A.img(r["hid"]), t["rects"])[over]
                c, a = np.array(t["color"][:3], dtype=np.float32), float(min(1.0, t["alpha"]))
                cr = A.ratio(A.lum(a * c + (1 - a) * beh), A.lum(beh))
                row[which] = round(float(np.percentile(cr, 2)), 2)
            rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tag", choices=["before", "after"])
    ap.add_argument("--variants", default="none,bright,dark,white,black,missing,slow,embed,cors,nocors")
    ap.add_argument("--sizes", default="320x568,390x844")
    ap.add_argument("--only", default="terminal,arrival,home")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--analyze", action="store_true")
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    out = L27 / f"audit_{a.tag}"
    out.mkdir(parents=True, exist_ok=True)
    A.L22, A.HEAD, A.WWW = out, L27 / f"snap_{a.tag}", out / "www"
    A.SHOTS = out / "shots"
    A.CROPS = A.SHOTS / "crops"
    A.PX, A.RAW = out / "_px", out / "raw"
    variants = [v for v in a.variants.split(",") if v]
    sizes = [s for s in a.sizes.split(",") if s]
    only = A.parse_only(a.only)
    t0 = time.time()
    psz = stamps = timing = None
    if not a.analyze:
        psz, stamps, failures, timing = A.serve_and_run(variants, sizes, 250, 20261112, only, a.resume, a.jobs)
        (out / "stamps.json").write_text(json.dumps(stamps))
        (out / "page_sizes.json").write_text(json.dumps(psz))
    else:
        stamps = json.loads((out / "stamps.json").read_text()) if (out / "stamps.json").is_file() else None
    groups, recs, failures = A.analyse(out_dir=out, variants=variants, sizes=sizes, page_sizes=psz, stamps=stamps,
                                       timing=(timing or {}) | {"wallS": round(time.time() - t0)})
    # slot presence guard
    missing = []
    for r in recs:
        if A.base(r["variant"]) in ("bright", "dark", "white", "black") and r["state"] in STATE_SLOT:
            want = STATE_SLOT[r["state"]]
            if not any(s.get("slot") == want for s in r["slots"]):
                missing.append(f"{r['variant']} {r['size']} {r['state']}")
    table = measure_all(recs)
    (out / "measure.json").write_text(json.dumps(table, ensure_ascii=False, indent=1))
    for row in table:
        print("  measure", json.dumps(row, ensure_ascii=False))
    mine = [g for g in groups if g["screen"] in ("s3", "s9", "home")]
    summary = {"groups": [{"check": g["check"], "screen": g["screen"], "sel": g.get("sel"), "owner": g.get("owner"),
                           "worst": g["worst"]["numbers"]} for g in mine],
               "slotMissing": missing, "failures": failures}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    for g in summary["groups"]:
        print(f"  [{g['check']}] {g['screen']} {g['sel']}: {json.dumps(g['worst'])[:200]}")
    print(f"slot missing in measured records: {missing or 'none'}; failures {failures}")
    return 2 if (failures or missing) else 0


if __name__ == "__main__":
    sys.exit(main())
