#!/usr/bin/env python3
"""Regression test (L01): every night chosen on S4 reaches S5 within 3 seconds, under real input.

Builds the app into a temporary folder (never dist/ or site/), serves it, and in headless Chrome
(Three.js and Google Fonts aborted: no network here) drives S3 -> S4 through the real flow, then for each
of the four nights and each input (touch tap in a mobile context, mouse click, keyboard Enter, programmatic
element.click(), a dispatched click event, a mouse click after re-entering S4 with newNight + go('s4'), and a
mouse click with the page frozen for 0.8 s during the hold) at
390x844 and 360x740:
  - every card is the top element at its own centre (document.elementFromPoint),
  - the tap lands during the S4 fade-in (0 ms after the S4 section is attached) or after it (700 ms),
  - the chosen card shows its pressed state (gold border, screen still fully shown) within 200 ms (rendering frames under load included),
  - Gate0.session.night is that night, S5 is attached exactly once and fully shown within 3000 ms.
Exits 1 if any case fails.
  python3 test/entrance/s4_choice.py
"""
import functools
import http.server
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parents[2]
NIGHTS = ["plain", "hopeful", "heavy", "wish"]
LIMIT_MS = 3000
SHELL = ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
         '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
         '</head><body>\n{frag}\n</body></html>\n')

INIT = r"""
window.__t = { mounts: [] };
['pointerdown', 'click', 'keydown'].forEach(function (t) {
  document.addEventListener(t, function () {
    if (window.__t.input == null && window.Gate0 && Gate0.current() === 's4') window.__t.input = performance.now();
  }, true);
});
new MutationObserver(function (ms) { ms.forEach(function (m) { m.addedNodes.forEach(function (n) {
  if (n.nodeType === 1 && n.matches && n.matches('section.g0-screen'))
    window.__t.mounts.push([n.getAttribute('data-screen'), performance.now()]);
}); }); }).observe(document, { subtree: true, childList: true });
(function watch() {
  var t = window.__t;
  var s5 = document.querySelector("section.g0-screen[data-screen='s5']");
  if (s5 && t.s5full == null && parseFloat(getComputedStyle(s5).opacity) >= 0.99) t.s5full = performance.now();
  var b = document.querySelector("section.g0-screen[data-screen='s4'] .s4-choice[aria-pressed='true']");
  if (b && t.lit == null) {
    var c = getComputedStyle(b).borderTopColor.match(/[\d.]+/g).map(Number);
    var gold = (c.length > 3 ? c[3] : 1) >= 0.9 && c[0] > 200 && c[2] < 150;
    if (gold && parseFloat(getComputedStyle(b.closest('section')).opacity) >= 0.9) t.lit = performance.now();
  }
  requestAnimationFrame(watch);
})();
"""

HIT = r"""(night) => {
  var s = document.querySelector("section.g0-screen[data-screen='s4']:not(.g0-leaving)");
  var out = { blocked: [], target: null };
  s.querySelectorAll('.s4-choice').forEach(function (b) {
    var r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    if (y < 0 || y >= innerHeight) return;
    var top = document.elementFromPoint(x, y);
    if (!top || !b.contains(top)) out.blocked.push([b.getAttribute('data-night'), top ? top.tagName + '.' + top.className : null]);
    if (b.getAttribute('data-night') === night) out.target = { x: x, y: y, inView: true };
  });
  return out;
}"""


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def case(browser, url, vp, inp, night, delay):
    w, h = map(int, vp.split("x"))
    touch = inp == "touch"
    ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch,
                              device_scale_factor=2 if touch else 1)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(INIT)
    page.route("**/cdnjs.cloudflare.com/**", lambda r: r.abort())
    page.route("**/fonts.g*/**", lambda r: r.abort())
    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_function("() => window.Gate0 && Gate0.current() === 's1'")
    page.evaluate("() => Gate0.go('s3')")
    page.wait_for_timeout(300)
    page.evaluate("() => Gate0.next()")
    page.wait_for_function("() => window.__t.mounts.some(m => m[0] === 's4')", timeout=5000)
    t4 = page.evaluate("() => window.__t.mounts.filter(m => m[0] === 's4')[0][1]")
    page.wait_for_function(f"() => performance.now() - {t4} >= {delay}", polling=5)
    if inp == "reentry":       # a new night straight back to S4 (as from home, or the entrance runner)
        page.evaluate("() => { window.__t.re = window.__t.mounts.length; Gate0.newNight(); Gate0.go('s4'); }")
        page.wait_for_function("() => window.__t.mounts.length > window.__t.re", timeout=5000)
        page.wait_for_timeout(delay)
    sel = f"section.g0-screen[data-screen='s4']:not(.g0-leaving) .s4-choice[data-night='{night}']"
    hit = page.evaluate(HIT, night)
    if hit["target"] is None:                       # below the fold: scroll it in like a person would
        page.locator(sel).scroll_into_view_if_needed()
        hit = page.evaluate(HIT, night)
    if inp == "touch":
        page.touchscreen.tap(hit["target"]["x"], hit["target"]["y"])
    elif inp in ("mouse", "reentry", "frozen"):
        page.mouse.click(hit["target"]["x"], hit["target"]["y"])
        if inp == "frozen":    # asks CDP to freeze the page for 0.8 s during the hold (headless Chrome did not
            # actually delay timers in L01b, so this only proves the request does not cancel the choice)
            page.wait_for_timeout(100)   # let the lit card paint first
            cdp = ctx.new_cdp_session(page)
            cdp.send("Page.setWebLifecycleState", {"state": "frozen"})
            time.sleep(0.8)
            cdp.send("Page.setWebLifecycleState", {"state": "active"})
    elif inp == "jsclick":     # programmatic activation (assistive technology, element.click())
        page.evaluate(f"() => document.querySelector(\"{sel}\").click()")
    elif inp == "dispatch":    # a synthetic click event dispatched on the card's inner text
        page.evaluate(f"() => document.querySelector(\"{sel} .s4-name\").dispatchEvent("
                      "new MouseEvent('click', { bubbles: true, cancelable: true }))")
    else:
        page.evaluate(f"() => document.querySelector(\"{sel}\").focus()")
        page.keyboard.press("Enter")
    try:
        page.wait_for_function("() => window.__t.s5full != null", timeout=LIMIT_MS + 500, polling=10)
    except Exception:
        pass
    t = page.evaluate("() => ({ t: window.__t, night: Gate0.session.night, cur: Gate0.current() })")
    ctx.close()
    tt, t0 = t["t"], t["t"].get("input")
    rel = lambda v: None if (v is None or t0 is None) else round(v - t0)
    s5 = [m for m in tt["mounts"] if m[0] == "s5"]
    r = {"vp": vp, "input": inp, "night": night, "delay": delay, "blocked": hit["blocked"],
         "litMs": rel(tt.get("lit")), "s5FullMs": rel(tt.get("s5full")), "s5Mounts": len(s5),
         "sessionNight": t["night"], "errors": errors}
    r["ok"] = (not r["blocked"] and r["litMs"] is not None and r["litMs"] <= 200 and r["sessionNight"] == night
               and r["s5Mounts"] == 1 and r["s5FullMs"] is not None and r["s5FullMs"] <= LIMIT_MS and not errors)
    return r


def main():
    tmp = Path(tempfile.mkdtemp(prefix="g0_s4_"))
    try:
        b = subprocess.run([sys.executable, str(APP / "build.py"), "--out", str(tmp / "frag.html")],
                           capture_output=True, text=True)
        if b.returncode:
            print(b.stdout, b.stderr)
            return 1
        (tmp / "index.html").write_text(SHELL.format(frag=(tmp / "frag.html").read_text(encoding="utf-8")),
                                        encoding="utf-8")
        httpd = serve(tmp)
        url = f"http://127.0.0.1:{httpd.server_address[1]}/index.html"
        res = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for vp in ("390x844", "360x740"):
                for inp in ("touch", "mouse", "enter", "jsclick", "dispatch", "reentry", "frozen"):
                    for i, night in enumerate(NIGHTS):
                        r = case(browser, url, vp, inp, night, 0 if i % 2 == 0 else 700)
                        res.append(r)
                        print(("ok  " if r["ok"] else "FAIL"), json.dumps(r, ensure_ascii=False), flush=True)
            browser.close()
        httpd.shutdown()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [r for r in res if not r["ok"]]
    print(f"s4_choice: {len(res) - len(bad)}/{len(res)} passed "
          f"(max lit {max((r['litMs'] or 9999) for r in res)} ms, "
          f"max S5 shown {max((r['s5FullMs'] or 9999) for r in res)} ms, limit {LIMIT_MS} ms)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
