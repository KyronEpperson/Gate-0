#!/usr/bin/env python3
"""L28b step 1: is the arrival picture shown in the nocors state at s9 step-1-arrival, 390x844?
Drives the audit's own s9 scenario (variants nocors and none) and probes the DOM at the arrival checkpoint."""
import json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "test" / "art"))
import audit
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

audit.set_work(HERE / "work")
audit.PAGE = str(HERE / "index.html")
PROBE = """() => { const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  const root = document.querySelector('.s9') || sec;
  const l = document.querySelector('[data-g0-screens] .g0-slot[data-slot="arrival"]');
  const img = l && l.querySelector('.g0-slot__img'), sc = l && l.querySelector('.g0-slot__scrim');
  return {layerInDom: !!l, dataG0Slot: l && l.getAttribute('data-g0-slot'),
    layerOpacity: l && getComputedStyle(l).opacity, imgOpacity: img && getComputedStyle(img).opacity,
    scrimOpacity: sc && getComputedStyle(sc).opacity, bg: img && getComputedStyle(img).backgroundImage.slice(0,90),
    rootClass: root && root.className, rootHasOnpic: !!document.querySelector('.g0-onpic') } }"""
out = {}
def main():
    info = audit.prepare(["none", "nocors"])
    s1, s2 = audit.start_servers()
    base = f"http://127.0.0.1:{s1.server_address[1]}"
    try:
        audit.build_pages(["none", "nocors"], info, s2.server_address[1])
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
            for v in ("none", "nocors"):
                net = []
                r = audit.ArtRun(b, base, f"/{v}.html", "390x844", v, 250, 20261112, net)
                orig = r.cp
                def cp(state, _r=r, _o=orig, _v=v, **kw):
                    if state == "s9 step-1-arrival":
                        _r.page.wait_for_timeout(2000)
                        out[_v] = _r.js(PROBE)
                        out[_v]["net"] = [[u, s] for u, s, t in net if "arrival" in u]
                    return _o(state, **kw)
                r.cp = cp
                audit.sc_s9(r)
                r.close()
            b.close()
    finally:
        for s in (s1, s2):
            s.shutdown(); s.server_close()
    sh = audit.SHOTS
    a = np.asarray(Image.open(sh / "nocors" / "s9_step-1-arrival__390x844.png").convert("RGB")).astype(int)
    n = np.asarray(Image.open(sh / "none" / "s9_step-1-arrival__390x844.png").convert("RGB")).astype(int)
    d = np.abs(a - n).max(axis=2)
    out["pixels"] = {"shape": list(a.shape), "mean_abs_diff": float(np.abs(a - n).mean()),
                     "frac_pixels_diff_gt16": float((d > 16).mean()), "mean_lum_nocors": float(a.mean()), "mean_lum_none": float(n.mean())}
    import shutil
    shutil.copy(sh / "nocors" / "s9_step-1-arrival__390x844.png", HERE / "shot_nocors.png")
    shutil.copy(sh / "none" / "s9_step-1-arrival__390x844.png", HERE / "shot_none.png")
    (HERE / "evidence.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
main()
