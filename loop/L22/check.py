#!/usr/bin/env python3
"""L22 check: the art audit ran clean to the end on the current page build, covers every slot and variant at
both sizes, and the seeded fault is caught (and not reported by the clean run). Exits 1 on any failure.

Reads loop/L22/report.json (clean run: python3 test/art/audit.py --refresh-head) and
loop/L22/fault/report.json + fault/verdict.json (python3 test/art/audit.py --fault).
"""
import json
import sys
from pathlib import Path

L22 = Path(__file__).resolve().parent
sys.path.insert(0, str(L22.parent.parent / "test" / "art"))
import cards  # noqa: E402

bad = []
clean = json.loads((L22 / "report.json").read_text())
fault = json.loads((L22 / "fault" / "report.json").read_text())
verdict = json.loads((L22 / "fault" / "verdict.json").read_text())
SIZES = ("320x568", "390x844")
VARIANTS = ("none", "bright", "dark", "white", "black", "wide", "tall", "small", "large",
            "embed", "cors", "nocors", "missing", "slow")
GEO_ONLY = {"wide", "tall", "small", "large", "embed", "cors", "nocors"}
RIDES = ("train", "ferry", "comet", "liner", "mist", "elevator")

have = {(v, s, z): shot for v, s, z, shot in clean["coverage"]}

# 0. every raw record came from the current page build (no stale raw)
if clean.get("staleRaw"):
    bad.append(f"stale raw files used or present: {clean['staleRaw'][:3]}")

# 1. coverage: every slot's state, every variant, both sizes, with a screenshot on disk
need = {"terminal": "s3 ready", "card-back": "s7 face-down", "wormhole": "s8 loading-line-1",
        "arrival": "s9 step-1-arrival", "home": "home"}
need.update({f"ride-{r}": f"s7 revealed-{r}" for r in RIDES})
assert set(need) == set(cards.SLOTS)
for v in VARIANTS:
    for slot, state in need.items():
        for z in SIZES:
            shot = have.get((v, state, z))
            if not shot or not (L22 / shot).is_file():
                bad.append(f"no screenshot for {v} {slot} ({state}) at {z}")
for v in ("bright", "embed", "cors", "nocors", "slow", "missing"):
    for k in ("share", "wallpaper"):
        for z in SIZES:
            if (v, f"s9 preview-{k}", z) not in have:
                bad.append(f"no s9 {k} preview for {v} at {z}")
st = clean["stats"]
if st.get("cards", 0) < 2 * 2 * 7:
    bad.append(f"only {st.get('cards')} s9 canvas records (want >= 28)")
if st.get("fallback", 0) < 2 * 2 * 10:
    bad.append(f"only {st.get('fallback')} missing/slow fallback states compared (want >= 40)")
if clean["text"]["over"] < 50:
    bad.append(f"only {clean['text']['over']} text boxes measured over a picture")
if clean["failures"]:
    bad.append(f"{len(clean['failures'])} scenario(s) not driven: {clean['failures'][:2]}")

# 2. seeded fault caught, and the fault CSS really hit both elements
if not verdict.get("applied"):
    bad.append("seeded fault CSS did not apply (selectors .s3 .g0-slot__scrim / .home .g0-slot__img)")
fg = fault["groups"]
if not any(g["check"] == "layer" and g["screen"] == "s3" for g in fg):
    bad.append("seeded fault: missing s3 dark layer not reported")
if not any(g["check"] == "stretched" and g["screen"] == "home" for g in fg):
    bad.append("seeded fault: stretched home picture not reported")

# 3. the clean run does not report those two
cg = clean["groups"]
if any(g["check"] == "layer" and g["screen"] == "s3" for g in cg):
    bad.append("clean run reports an s3 dark-layer problem (seeded fault would be indistinguishable)")
if any(g["check"] == "stretched" and g["screen"] == "home" for g in cg):
    bad.append("clean run reports a stretched home picture")

print(f"coverage states {len(have)}, clean issues {len(cg)}, fault issues {len(fg)}, "
      f"s9 canvases {st.get('cards')}, fallback states {st.get('fallback')}, text over picture {clean['text']['over']}")
for b in bad:
    print("FAIL:", b)
print("L22 check", "FAIL" if bad else "PASS")
sys.exit(1 if bad else 0)
