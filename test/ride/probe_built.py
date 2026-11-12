#!/usr/bin/env python3
"""Probe s7/s8 in the BUILT app (test/full_flow_page.html, written by test/full_flow.py from dist).

Frozen page clock. Mounts s7 and s8 through Gate0.go in the real built page, then:
- samples, along the journey, the section's scrollWidth and the elements that stick out past it
  (at 390x844 and 360x740);
- saves screenshots of S8 moments (tag argument names them, e.g. before/after);
- checks that the s8 timeline pauses while the page is hidden (document.hidden faked + visibilitychange).
Usage: python3 test/ride/probe_built.py TAG
"""
import functools, http.server, json, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parents[2]
SHOTS = Path(__file__).resolve().parent / "shots"
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
TAG = sys.argv[1] if len(sys.argv) > 1 else "probe"
FAIL = []

WIDE = r"""() => {
  const sec = document.querySelector('[data-g0-screens] > section:last-child');
  const W = sec.clientWidth, out = [];
  sec.querySelectorAll('*').forEach(e => {
    const r = e.getBoundingClientRect(), s = sec.getBoundingClientRect();
    if (r.right - s.left > W + 1 || r.left < s.left - 1)
      out.push((e.className && e.className.baseVal === undefined ? e.className : e.tagName) + ' w=' + Math.round(r.width) + ' l=' + Math.round(r.left - s.left));
  });
  return {id: sec.dataset.screen, sw: sec.scrollWidth, cw: W, u: sec.dataset.u, wide: [...new Set(out)].slice(0, 6)};
}"""


def serve():
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    h = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(APP)))
    threading.Thread(target=h.serve_forever, daemon=True).start()
    return h


def page_for(p, base, vp, reduced=False):
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    ctx = b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=2,
                        reduced_motion="reduce" if reduced else "no-preference")
    pg = ctx.new_page()
    pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.route(CDN, lambda r: r.abort())
    pg.route("https://fonts.googleapis.com/**", lambda r: r.abort())
    pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.clock.install(time="2026-11-12T22:00:00")
    pg.goto(base + "/test/full_flow_page.html")
    pg.clock.pause_at("2026-11-12T22:00:01")
    pg.clock.run_for(500)
    return b, pg


def go(pg, screen, night):
    pg.evaluate(f"() => {{ Gate0.newNight(); Gate0.session.night = '{night}'; Gate0.go('{screen}'); }}")
    pg.clock.run_for(1500)  # old screen fades fully out, new mounts


def main():
    h = serve()
    base = f"http://127.0.0.1:{h.server_address[1]}"
    with sync_playwright() as p:
        for vp in [(390, 844), (360, 740)]:
            b, pg = page_for(p, base, vp)
            go(pg, "s8", "plain")
            D = int(pg.get_attribute("[data-screen=s8]", "data-duration"))
            worst = 0
            t = 1500
            moments = {0.30: "stars_multiply", 0.66: "tunnel", 0.95: "light"}
            while t < D - 300:
                pg.clock.run_for(250); t += 250
                info = pg.evaluate(WIDE)
                if info["id"] != "s8":
                    break
                if info["sw"] > info["cw"] and info["sw"] > worst:
                    worst = info["sw"]
                    print(f"  {vp[0]}: u={info['u']} scrollWidth {info['sw']} > {info['cw']}: {info['wide']}")
                for m, name in list(moments.items()):
                    if float(info["u"] or 0) >= m:
                        pg.wait_for_timeout(100)
                        pg.screenshot(path=str(SHOTS / f"built_{TAG}_{vp[0]}_s8_{name}.png"))
                        del moments[m]
            if worst:
                FAIL.append(f"s8 overflow at {vp[0]}px: scrollWidth {worst}")
            go(pg, "s7", "plain")
            pg.click(".s7-card"); pg.clock.run_for(5000); pg.wait_for_timeout(300)
            info = pg.evaluate(WIDE)
            print(f"  {vp[0]}: s7 revealed scrollWidth {info['sw']} / {info['cw']} {info['wide']}")
            if info["sw"] > info["cw"]:
                FAIL.append(f"s7 overflow at {vp[0]}px")
            pg.screenshot(path=str(SHOTS / f"built_{TAG}_{vp[0]}_s7_reveal.png"))
            if pg.errs:
                FAIL.append(f"errors {pg.errs}")
            b.close()
        # Hidden-page pause, both motion modes.
        for reduced in (False, True):
            b, pg = page_for(p, base, (390, 844), reduced)
            go(pg, "s8", "plain")
            pg.clock.run_for(3000)
            u0 = float(pg.get_attribute("[data-screen=s8]", "data-u"))
            pg.evaluate("""() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});
              Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => 'hidden'});
              document.dispatchEvent(new Event('visibilitychange')); }""")
            pg.clock.run_for(30000)
            cur = pg.evaluate("Gate0.current()")
            u1 = float(pg.get_attribute("[data-screen=s8]", "data-u") or -1) if cur == "s8" else -1
            pg.evaluate("""() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => false});
              Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => 'visible'});
              document.dispatchEvent(new Event('visibilitychange')); }""")
            pg.clock.run_for(2000)
            u2 = float(pg.get_attribute("[data-screen=s8]", "data-u") or -1) if pg.evaluate("Gate0.current()") == "s8" else -1
            ok = cur == "s8" and abs(u1 - u0) < 0.002 and u2 > u1
            print(f"  hidden pause ({'reduced' if reduced else 'motion'}): u {u0:.3f} -> hidden 30 s -> {u1:.3f} -> visible 2 s -> {u2:.3f}  {'OK' if ok else 'FAIL'}")
            if not ok:
                FAIL.append(f"hidden pause failed (reduced={reduced})")
            b.close()
    h.shutdown()
    print(f"{len(FAIL)} failure(s): {FAIL}")
    sys.exit(1 if FAIL else 0)


main()
