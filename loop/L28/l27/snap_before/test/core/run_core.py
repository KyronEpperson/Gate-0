#!/usr/bin/env python3
"""Core harness: placeholder flow s1 -> home in headless Chrome at 390x844.

Builds a core-only fragment (only the home screen registered), wraps it in a temporary shell, serves it
on localhost and clicks through. Runs: (a) Three.js blocked, normal motion; (b) Three.js blocked,
reduced motion; (c) desktop 1280x900 framed view. With --three PATH it also serves a local three.min.js
at the cdnjs URL to render the 3D starfield.
Usage: python3 test/core/run_core.py [--three /path/to/three.min.js]
Screenshots land in test/core/shots/.
"""
import argparse
import functools
import http.server
import subprocess
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
SHOTS = HERE / "shots"
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"

SHELL = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
{frag}
</head><body></body></html>
"""
# Note: the fragment's shell markup lands in <head>; browsers move it into <body> as they parse,
# exactly as they will when the publisher wraps the fragment.

EXPECTED = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "home"]


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=str(root))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def run(p, base, label, reduced, three_path, viewport=(390, 844)):
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--use-gl=swiftshader",
                                "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]},
                              device_scale_factor=2, reduced_motion="reduce" if reduced else "no-preference")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    blocked = []

    def on_console(m):
        if m.type != "error":
            return
        # Requests this harness aborts on purpose (Three.js, Google Fonts) are not script errors.
        (blocked if "Failed to load resource" in m.text else errors).append("console.error: " + m.text)
    page.on("console", on_console)

    def route_three(route):
        if three_path:
            route.fulfill(path=str(three_path), content_type="application/javascript")
        else:
            route.abort()
    page.route(CDN, route_three)
    # Fonts: blocked so the run is deterministic offline (fallback faces render).
    page.route("https://fonts.googleapis.com/**", lambda r: r.abort())
    page.route("https://fonts.gstatic.com/**", lambda r: r.abort())

    page.goto(base + "/test/core/preview.html")
    page.wait_for_selector("[data-screen='s1']")
    page.wait_for_timeout(1200)
    tag = label
    page.screenshot(path=str(SHOTS / f"{tag}_s1.png"))
    seen = [page.evaluate("Gate0.current()")]
    for _ in range(12):
        if seen[-1] == "home":
            break
        page.locator(f".g0-screen[data-screen='{seen[-1]}']:not(.g0-leaving) button").last.click()
        page.wait_for_timeout(900)
        seen.append(page.evaluate("Gate0.current()"))
        if seen[-1] == "s5":
            page.screenshot(path=str(SHOTS / f"{tag}_placeholder_s5.png"))
    page.wait_for_timeout(1500)
    page.screenshot(path=str(SHOTS / f"{tag}_home.png"))
    info = page.evaluate("""() => ({
      mode: Gate0.fx.mode(),
      starsAttr: document.querySelector('[data-g0-frame]').getAttribute('data-stars'),
      sections: document.querySelectorAll('[data-g0-screens] > section').length,
      reduced: Gate0.ui.reduced(),
      hscroll: document.documentElement.scrollWidth > document.documentElement.clientWidth
    })""")
    # Home -> new night goes to s4; universe/profile placeholders return home.
    page.locator(".home__trip").click()
    page.wait_for_timeout(900)
    after_trip = page.evaluate("Gate0.current()")
    page.evaluate("Gate0.go('home')")
    page.wait_for_timeout(900)
    page.locator(".home__more button").first.click()
    page.wait_for_timeout(900)
    after_uni = page.evaluate("Gate0.current()")
    # Timers created with ui.later are cleared on unmount.
    timer_ok = page.evaluate("""() => new Promise(res => {
      let fired = false;
      Gate0.ui.later(() => { fired = true; }, 300);
      Gate0.go('home');
      setTimeout(() => res(!fired), 600);
    })""")
    lease = None
    if three_path:
        # Direct lease of the shared renderer (fx.canvas("gl", {direct:true})) and its hand-back on unmount.
        lease = page.evaluate("""() => new Promise(res => {
          Gate0.fx.three().then(T => {
            const out = { three: !!T, modeBefore: Gate0.fx.mode() };
            Gate0.screen('lease-test', { mount(root) {
              const cv = Gate0.fx.canvas('gl', { direct: true });
              const scene = new T.Scene(), cam = new T.PerspectiveCamera(60, 1, 0.1, 10);
              out.direct = !!cv.direct; out.gl = cv.gl; out.inScreen = root.contains(cv);
              out.render = cv.render(scene, cam);
              out.lent = Gate0.fx.lent();
              out.starsWhileLent = document.querySelector('[data-g0-frame]').dataset.stars;
              const second = Gate0.fx.canvas('gl', { direct: true });
              out.secondIsCopy = !second.direct && second.render(scene, cam) === false;
              out.cssW = cv.cssWidth; out.dpr = cv.dpr;
              window.__leased = cv;
            }, unmount() {} });
            Gate0.go('lease-test');
            setTimeout(() => {
              Gate0.go('home');
              setTimeout(() => {
                const cv = window.__leased;
                out.lentAfter = Gate0.fx.lent();
                out.backInStars = !!cv.parentNode && cv.parentNode.matches('[data-g0-starsgl]');
                out.renderAfter = cv.render(null, null);
                out.starsAfter = document.querySelector('[data-g0-frame]').dataset.stars;
                res(out);
              }, 1500);
            }, 1500);
          });
        })""")
    # ui.later(fn, ms, {pausable:true}) stops while the page is hidden; ui.cancel cancels it.
    pause = page.evaluate("""() => new Promise(res => {
      const setHidden = h => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => h});
        document.dispatchEvent(new Event('visibilitychange')); };
      let a = 0, b = 0, c = 0;
      Gate0.ui.later(() => { a = performance.now(); }, 300, {pausable: true});
      const hc = Gate0.ui.later(() => { c = 1; }, 300, {pausable: true});
      Gate0.ui.cancel(hc);
      Gate0.ui.later(() => { b = 1; }, 300);
      const t0 = performance.now();
      setTimeout(() => setHidden(true), 100);
      setTimeout(() => setHidden(false), 700);
      setTimeout(() => { delete document.hidden; res({pausedFor: Math.round(a - t0), plainFired: b, cancelled: !c}); }, 1300);
    })""")
    pause_ok = pause["pausedFor"] >= 850 and pause["plainFired"] == 1 and pause["cancelled"]
    mail = page.evaluate("Gate0.mail.subscribe('a@b.co', {STATE:'plain'})")
    safety = page.evaluate("Gate0.safety.check('x')")
    browser.close()
    ok = seen == EXPECTED and not errors and info["sections"] == 1 and timer_ok \
        and after_trip == "s4" and after_uni == "universe" and mail["status"] == "pending" and safety["ok"] \
        and pause_ok
    print(f"    pausable later {'PASS' if pause_ok else 'FAIL'}: {pause}")
    if lease is not None:
        lease_ok = (lease["three"] and lease["direct"] and lease["gl"] and lease["inScreen"] and lease["render"]
                    and lease["lent"] and lease["starsWhileLent"] == "2d" and lease["secondIsCopy"]
                    and not lease["lentAfter"] and lease["backInStars"] and lease["renderAfter"] is False
                    and lease["starsAfter"] == "gl")
        print(f"    direct lease {'PASS' if lease_ok else 'FAIL'}: {lease}")
        ok = ok and lease_ok
    print(f"[{label}] {'PASS' if ok else 'FAIL'}  flow={' > '.join(seen)}")
    print(f"    stars={info['mode']} ({info['starsAttr']}) reduced={info['reduced']} "
          f"hscroll={info['hscroll']} home->trip={after_trip} home->universe={after_uni} "
          f"timers-cleared={timer_ok} mail={mail} safety={safety}")
    for e in errors:
        print("    " + e)
    if blocked:
        print(f"    ({len(blocked)} deliberately blocked request(s): Three.js / Google Fonts)")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--three", default=None)
    args = ap.parse_args()
    SHOTS.mkdir(parents=True, exist_ok=True)
    frag = HERE / "fragment.html"
    r = subprocess.run([sys.executable, str(APP / "build.py"), "--screens", "home", "--out", str(frag)],
                       capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode:
        print(r.stderr)
        sys.exit(1)
    (HERE / "preview.html").write_text(SHELL.format(frag=frag.read_text(encoding="utf-8")), encoding="utf-8")
    httpd = serve(APP)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    results = []
    with sync_playwright() as p:
        results.append(run(p, base, "blocked", False, None))
        results.append(run(p, base, "blocked_reduced", True, None))
        results.append(run(p, base, "desktop", False, None, viewport=(1280, 900)))
        # The ride worker's API-surface mock stands in for three.js: it exercises the GL code paths
        # (upgrade, direct lease, hand-back) but draws nothing.
        results.append(run(p, base, "three_mock", False, APP / "test" / "ride" / "three_mock.js"))
        if args.three:
            results.append(run(p, base, "three", False, Path(args.three)))
        # L18: ui.away / ui.hold / ui.onAway / return by trusted input, on a paused clock (hold_test.py).
        sys.path.insert(0, str(HERE))
        from hold_test import run_hold
        results.append(run_hold(p, base + "/test/core/preview.html", label="hold"))
        # L25: navigation fades and the watchdog on shown time, imageSlot load/404/slow (l25_browser.py).
        from l25_browser import run_l25
        results.append(run_l25(p, base + "/test/core/preview.html", label="l25"))
    # L25: audio pause/resume, kind-aware slots, pausable transitions, imageSlot (node, fake clock).
    for js in ("timers_test.js", "l25_test.js"):
        r = subprocess.run(["node", str(HERE / js)], capture_output=True, text=True)
        tail = (r.stdout.strip().splitlines() or [""])[-1]
        print(f"[{js}] {'PASS' if r.returncode == 0 else 'FAIL'}  {tail}")
        if r.returncode:
            print(r.stdout[-2000:])
        results.append(r.returncode == 0)
    httpd.shutdown()
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
