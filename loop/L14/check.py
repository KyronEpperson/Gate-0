#!/usr/bin/env python3
"""L14 check. Exits non-zero on failure.
1. Coverage: loop/L14/audit/report.json has every required state at all five sizes, each with a screenshot
   on disk, and no scenario that could not be driven.
2. Seeded fault: a copy of loop/L14/index.html with one overflow (.s2-greet pushed past the right edge) and
   one 30px button (.s2-enter) injected; the audit must report both on every s2 state, and must report
   neither on the clean copy.
Usage: python3 loop/L14/check.py [--skip-coverage]
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
SIZES = ["320x568", "360x740", "390x844", "414x896", "844x390"]
REQUIRED = (["s1 first-frame", "s1 mid-monologue", "s1 all-lines"] + [f"s2 greeting-{k}" for k in (1, 2, 3)] +
            ["s3 sign-mid-flap", "s3 ready", "s4 unchosen", "s4 chosen", "debug overlay-on-s4", "s5 plain-beat",
             "s5 heavy-empty", "s5 heavy-long-entry+long", "s5 heavy-nudge", "s5 heavy-after-lines",
             "s5 wish-categories"] + [f"s5 wish-write-{c}" for c in ("love", "career", "self", "other")] +
            ["s5 wish-after-line"] + [f"s6 question-{i}" for i in range(1, 6)] + ["s6 three-fields", "s6 saved-card",
             "s7 face-down"] + [f"s7 revealed-{r}" for r in ("train", "ferry", "comet", "liner", "mist", "elevator")] +
            [f"s8 loading-line-{i}" for i in range(1, 5)] +
            ["s9 step-1-arrival", "s9 step-2-affirmation", "s9 step-3-future-self", "s9 step-4-small-move",
             "s9 step-5-email", "s9 step-6-closing", "s9 preview-share", "s9 preview-wallpaper"] +
            [f"s9 email-note-{n}" for n in ("invalid", "sent", "pending", "error")] +
            ["home", "universe empty", "universe one-entry", "universe month", "universe abandoned-partial",
             "profile empty", "profile saved", "profile editing",
             # long user content
             "s6 question-1+long", "s6 three-fields+long", "s6 saved-card+long", "s6 saved-card-stored-60+long",
             "s5 wish-write-love+long", "s9 step-3-future-self+long", "s9 step-5-email+long",
             "s9 email-note-sent+long", "profile saved+long", "profile editing+long", "universe month+long"])
FAULT_CSS = ("<style>/* L14 seeded fault */ .s2-greet{white-space:nowrap!important;max-width:none!important;"
             "width:auto!important;text-align:left!important;padding-left:300px!important}"
             ".s2-enter{min-height:30px!important;height:30px!important;padding:0 10px!important}</style>\n")

fails = []


def coverage():
    rep = json.loads((HERE / "audit" / "report.json").read_text())
    have = {(s["state"], s["size"]): s for s in rep["states"]}
    missing = [(st, z) for st in REQUIRED for z in SIZES if (st, z) not in have]
    noshot = [k for k, s in have.items() if not (HERE / "audit" / s["shot"]).is_file()]
    print(f"coverage: {len(REQUIRED)} required states x {len(SIZES)} sizes; measured {len(have)}; "
          f"missing {len(missing)}; without screenshot {len(noshot)}; not driven {len(rep['failures'])}")
    if missing:
        fails.append(f"missing {missing[:8]}")
    if noshot:
        fails.append(f"no screenshot {noshot[:5]}")
    if rep["failures"]:
        fails.append(f"not driven: {rep['failures'][:3]}")
    crops = sum(1 for g in rep["issues"] for c in g["crops"] if (HERE / "audit" / c).is_file())
    print(f"issues {len(rep['issues'])}, crops on disk {crops}")


def audit(page, out):
    r = subprocess.run([sys.executable, str(APP / "test/layout/audit.py"), "--page", str(page), "--out", str(out),
                        "--sizes", "390x844", "--only", "s2"], capture_output=True, text=True)
    print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-500:])
    return json.loads((out / "report.json").read_text())


def seeded():
    src = (HERE / "index.html").read_text(encoding="utf-8")
    fdir = HERE / "fault"
    fdir.mkdir(exist_ok=True)
    (fdir / "index.html").write_text(src + FAULT_CSS, encoding="utf-8")
    for label, page, want in (("fault", fdir / "index.html", True), ("clean", HERE / "index.html", False)):
        rep = audit(page, HERE / f"seeded_{label}")
        for st in rep["states"]:
            fs = st["findings"]
            over = [f for f in fs if "s2-greet" in f["selector"] and f["check"] in ("offscreen", "clipped", "hscroll")]
            small = [f for f in fs if "s2-enter" in f["selector"] and f["check"] == "target"]
            print(f"  {label:5} {st['state']}: overflow findings {[(f['check'], f['numbers'].get('pastBy', f['numbers'].get('axis'))) for f in over]}; "
                  f"small-target findings {[(f['numbers']['width'], f['numbers']['height']) for f in small]}")
            if want and not (over and small and any(abs(f["numbers"]["height"] - 30) < 0.6 for f in small)):
                fails.append(f"fault not caught on {st['state']}")
            if not want and (over or small):
                fails.append(f"clean page reports the seeded fault on {st['state']}")
        if len(rep["states"]) != 3:
            fails.append(f"{label}: {len(rep['states'])} s2 states measured, want 3")


if __name__ == "__main__":
    if "--skip-coverage" not in sys.argv:
        coverage()
    seeded()
    print("FAIL: " + "; ".join(fails) if fails else "PASS")
    sys.exit(1 if fails else 0)
