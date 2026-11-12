#!/usr/bin/env python3
"""L01 probe: does choosing a night on S4 reach S5 under real input?

Builds the app to loop/L01/index.html, wraps it in a minimal shell (charset + viewport), serves it, and
in headless Chrome drives the real path S3 -> S4 (Gate0.go('s3') then Gate0.next(), so a real leaving S3
section is present) and then chooses a night with REAL input:
  touch  : page.touchscreen.tap in a mobile context (hasTouch, isMobile)
  mouse  : page.mouse.click at the card's centre
  enter  : focus the card, keyboard Enter
  space  : focus the card, keyboard Space
at 0 / 200 / 600 / 1500 ms after the S4 section is attached, at 390x844 and 360x740.
Before each input, document.elementFromPoint at every card's centre must be that card (or inside it).
Three.js: the cdnjs request is held and either aborted, fulfilled with a stand-in THREE before S4,
at the moment of the tap, or 100 ms after it. Also: double taps, and reduced motion.
Records: time to pressed state, time to Gate0.current()=='s5', time the S5 section is attached and
fully opaque, and the number of S5 mounts. Writes loop/L01/probe.json. Exits 1 on any failure.
  python3 loop/L01/probe.py [--quick]
"""
import functools
import http.server
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
NIGHTS = ["plain", "hopeful", "heavy", "wish"]

SHELL = ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
         '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
         '</head><body>\n{frag}\n</body></html>\n')

# A stand-in for THREE: every property is a callable/constructable stub; domElement is a real canvas.
STUB_THREE = r"""
(function () {
  function stub() {
    var store = {};
    var p = new Proxy(function () {}, {
      get: function (t, k) {
        if (k in store) return store[k];
        if (k === Symbol.toPrimitive) return function () { return 0; };
        if (k === "then") return undefined;
        if (k === "domElement") { store[k] = document.createElement("canvas"); return store[k]; }
        store[k] = stub(); return store[k];
      },
      set: function (t, k, v) { store[k] = v; return true; },
      apply: function () { return stub(); },
      construct: function () { return stub(); }
    });
    return p;
  }
  window.THREE = stub();
  window.__threeAt = performance.now();
})();
"""

INIT = r"""
window.__p = { mounts: [] };
// Input moment: pointerdown for touch and mouse (what the finger feels); for keys, the activation itself
// (a button activates on Enter keydown but on Space keyup, so keydown would charge Space's keyup to the app).
['pointerdown', 'click'].forEach(function (t) {
  document.addEventListener(t, function () { if (window.__p.input == null && Gate0.current && Gate0.current() === 's4') window.__p.input = performance.now(); }, true);
});
new MutationObserver(function (muts) {
  muts.forEach(function (m) { m.addedNodes.forEach(function (n) {
    if (n.nodeType === 1 && n.matches && n.matches('section.g0-screen'))
      window.__p.mounts.push([n.getAttribute('data-screen'), performance.now()]);
  }); });
}).observe(document, { subtree: true, childList: true });
// The pressed state itself, as soon as it is set (not frame-sampled).
new MutationObserver(function (muts) {
  muts.forEach(function (m) {
    if (window.__p.pressed == null && m.target.getAttribute('aria-pressed') === 'true') window.__p.pressed = performance.now();
  });
}).observe(document, { subtree: true, attributes: true, attributeFilter: ['aria-pressed'] });
(function watch() {
  var s = document.querySelector("section.g0-screen[data-screen='s5']");
  if (s && window.__p.s5full == null && parseFloat(getComputedStyle(s).opacity) >= 0.99) window.__p.s5full = performance.now();
  var b = document.querySelector("section.g0-screen[data-screen='s4'] .s4-choice[aria-pressed='true']");
  if (b) {
    // Visible feedback: the card's border is (nearly) gold while its screen is still (nearly) fully shown.
    var m = getComputedStyle(b).borderTopColor.match(/[\d.]+/g).map(Number);
    var a = m.length > 3 ? m[3] : 1, gold = a >= 0.9 && m[2] < 150 && m[0] > 200;
    var sec = b.closest('section'), op = parseFloat(getComputedStyle(sec).opacity);
    if (gold) window.__p.goldMaxOpacity = Math.max(window.__p.goldMaxOpacity || 0, op);
    if (gold && op >= 0.9 && window.__p.pressedVisible == null) window.__p.pressedVisible = performance.now();
    var others = sec.querySelectorAll(".s4-choice[aria-pressed='false']");
    if (others.length && window.__p.othersDim == null && op >= 0.9 &&
        parseFloat(getComputedStyle(others[0]).opacity) < 0.9) window.__p.othersDim = performance.now();
  }
  requestAnimationFrame(watch);
})();
"""

HIT = r"""() => {
  var s = document.querySelector("section.g0-screen[data-screen='s4']:not(.g0-leaving)");
  if (!s) return { error: 'no s4' };
  return Array.prototype.map.call(s.querySelectorAll('.s4-choice'), function (b) {
    var r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    var inView = y >= 0 && y < innerHeight && x >= 0 && x < innerWidth;
    var top = inView ? document.elementFromPoint(x, y) : null;
    var desc = top ? (top.tagName.toLowerCase() + (top.className && typeof top.className === 'string' ? '.' + top.className.split(' ').join('.') : '')) : null;
    return { night: b.getAttribute('data-night'), x: x, y: y, inView: inView, ok: !!top && b.contains(top), top: desc,
             pe: getComputedStyle(b).pointerEvents };
  });
}"""


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def run_case(browser, base, vp, inp, delay, night, three="abort", reduced=False, double=False):
    w, h = map(int, vp.split("x"))
    touch = inp == "touch"
    ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch,
                              device_scale_factor=2 if touch else 1,
                              reduced_motion="reduce" if reduced else "no-preference")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(INIT)
    held = []

    def on_three(route):
        if three == "abort":
            route.abort()
        elif three == "before":
            route.fulfill(status=200, content_type="application/javascript", body=STUB_THREE)
        else:
            held.append(route)          # released later, at the chosen moment
    page.route(CDN, on_three)
    page.route("**/fonts.googleapis.com/**", lambda r: r.abort())
    page.route("**/fonts.gstatic.com/**", lambda r: r.abort())

    def release():
        while held:
            held.pop().fulfill(status=200, content_type="application/javascript", body=STUB_THREE)

    page.goto(base + "/loop/L01/page.html", wait_until="domcontentloaded")
    page.wait_for_function("() => window.Gate0 && Gate0.current() === 's1'")
    if three == "before":
        page.wait_for_function("() => !!window.THREE", timeout=5000)
    page.evaluate("() => Gate0.go('s3')")
    page.wait_for_timeout(400)
    page.evaluate("() => Gate0.next()")
    page.wait_for_function("() => window.__p.mounts.some(m => m[0] === 's4')", timeout=5000)
    t4 = page.evaluate("() => window.__p.mounts.filter(m => m[0] === 's4')[0][1]")
    # wait until `delay` ms after the S4 section was attached
    page.wait_for_function(f"() => performance.now() - {t4} >= {delay}", polling=5)
    if three == "at_tap":
        release()
    hits = page.evaluate(HIT)
    sel = f"section.g0-screen[data-screen='s4']:not(.g0-leaving) .s4-choice[data-night='{night}']"
    target = next(x for x in hits if x["night"] == night)
    scrolled = False
    if not target["inView"]:
        page.locator(sel).scroll_into_view_if_needed()
        scrolled = True
        hits2 = page.evaluate(HIT)
        target = next(x for x in hits2 if x["night"] == night)
    tin = page.evaluate("() => performance.now()")
    if inp == "touch":
        page.touchscreen.tap(target["x"], target["y"])
        if double:
            page.wait_for_timeout(90)
            page.touchscreen.tap(target["x"], target["y"])
    elif inp == "mouse":
        page.mouse.click(target["x"], target["y"])
        if double:
            page.mouse.click(target["x"], target["y"])
    else:
        page.evaluate(f"() => document.querySelector(\"{sel}\").focus()")
        page.keyboard.press("Enter" if inp == "enter" else " ")
        if double:
            page.keyboard.press("Enter" if inp == "enter" else " ")
    if three == "after_tap":
        page.wait_for_timeout(100)
        release()
    reached = True
    try:
        page.wait_for_function("() => window.__p.s5full != null", timeout=3000, polling=10)
    except Exception:
        reached = False
    page.wait_for_timeout(300)
    st = page.evaluate("() => ({ cur: Gate0.current(), night: Gate0.session.night, p: window.__p, three: window.__threeAt || null,"
                       " starsMode: document.querySelector('[data-g0-frame]').getAttribute('data-stars') })")
    ctx.close()
    p = st["p"]
    s5m = [m for m in p["mounts"] if m[0] == "s5"]
    rel = lambda t: None if t is None else round(t - tin)
    tev = p.get("input")
    relev = lambda t: None if (t is None or tev is None) else round(t - tev)
    res = {
        "vp": vp, "input": inp, "delay": delay, "night": night, "three": three, "reduced": reduced, "double": double,
        "allCardsTop": all(x["ok"] for x in hits if x["inView"]), "offscreen": [x["night"] for x in hits if not x["inView"]],
        "blockers": [x["top"] for x in hits if x["inView"] and not x["ok"]], "scrolled": scrolled,
        "inputLagMs": rel(tev), "pressedMs": relev(p.get("pressed")), "pressedVisibleMs": relev(p.get("pressedVisible")),
        "othersDimMs": relev(p.get("othersDim")),
        "goldMaxOpacity": round(p.get("goldMaxOpacity") or 0, 2),
        "s5AttachMs": relev(s5m[0][1]) if s5m else None, "s5FullMs": relev(p.get("s5full")),
        "s5Mounts": len(s5m), "cur": st["cur"], "sessionNight": st["night"],
        "threeLoaded": st["three"] is not None, "stars": st["starsMode"], "errors": errors,
    }
    res["ok"] = (reached and res["s5Mounts"] == 1 and res["sessionNight"] == night and res["allCardsTop"]
                 and res["pressedMs"] is not None and res["pressedMs"] <= 100 and not errors
                 and res["pressedVisibleMs"] is not None and res["pressedVisibleMs"] <= 200
                 and res["s5FullMs"] is not None and res["s5FullMs"] <= 3000)
    return res


def main():
    quick = "--quick" in sys.argv
    r = subprocess.run([sys.executable, str(APP / "build.py"), "--out", str(HERE / "index.html")],
                       capture_output=True, text=True)
    if r.returncode:
        print(r.stdout, r.stderr)
        sys.exit(1)
    (HERE / "page.html").write_text(SHELL.format(frag=(HERE / "index.html").read_text(encoding="utf-8")), encoding="utf-8")
    httpd = serve(APP)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    cases = []
    vps = ["390x844", "360x740"]
    delays = [0, 200, 600, 1500]
    i = 0
    for vp in vps:
        for inp in ["touch", "mouse", "enter", "space"]:
            for d in delays:
                cases.append(dict(vp=vp, inp=inp, delay=d, night=NIGHTS[i % 4])); i += 1
        if quick:
            continue
        for three in ["before", "at_tap", "after_tap"]:
            for d in delays:
                cases.append(dict(vp=vp, inp="touch", delay=d, night=NIGHTS[i % 4], three=three)); i += 1
        for n in NIGHTS:
            cases.append(dict(vp=vp, inp="touch", delay=200, night=n, double=True))
            cases.append(dict(vp=vp, inp="mouse", delay=0, night=n, double=True))
            cases.append(dict(vp=vp, inp="touch", delay=200, night=n, reduced=True))
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for c in cases:
            res = run_case(browser, base, **c)
            results.append(res)
            print(("ok  " if res["ok"] else "FAIL"), json.dumps({k: res[k] for k in (
                "vp", "input", "delay", "night", "three", "reduced", "double", "inputLagMs", "pressedMs", "pressedVisibleMs", "goldMaxOpacity",
                "s5AttachMs", "s5FullMs", "s5Mounts", "allCardsTop", "offscreen", "scrolled", "errors")}, ensure_ascii=False),
                flush=True)
        browser.close()
    httpd.shutdown()
    tag = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--tag=")), "")
    (HERE / (("probe_quick" if quick else "probe") + (("_" + tag) if tag else "") + ".json")).write_text(json.dumps(results, indent=1, ensure_ascii=False))
    bad = [x for x in results if not x["ok"]]
    print(f"\n{len(results) - len(bad)}/{len(results)} cases reached S5 within 3 s with pressed state set <= 100 ms and visible <= 200 ms")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
