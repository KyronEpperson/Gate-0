#!/usr/bin/env python3
"""L02 check: navigation safety net + #debug overlay. Exits non-zero on any failure.

Builds the full app to loop/L02/index.html, serves it, and in headless Chrome (390x844, dpr 2, Three.js
CDN blocked, page clock installed so timers can be advanced) injects failures and asserts the user
always reaches home:
  A  sync throw in mount            -> placeholder with continue -> home
  B  throw in unmount               -> next screen still mounts -> home
  C  async mount rejects, no UI     -> way-on control added -> home
  D  next screen never mounts (old screen's fade made 60 s long) -> watchdog mounts it by ~3 s -> home
  E  3D path: fake THREE whose WebGLRenderer throws, fired as the CDN load; a screen whose mount awaits
     fx.three() and throws; fx.canvas("gl"); real s8 then advances to s9 -> home
  F  window error + unhandled rejection are recorded, no dialog
  G  #debug overlay: absent without hash; present with it; fields; copy selects text; never overlaps a
     visible button on s1, s4, home, universe, profile; removed on hash change. Screenshots.
Usage: python3 loop/L02/check.py
"""
import functools
import http.server
import subprocess
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
FAILS = []
PASSES = []


def ok(cond, msg):
    (PASSES if cond else FAILS).append(msg)
    print(("  ok   " if cond else "  FAIL ") + msg, flush=True)
    return cond


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


CUR = r"""() => {
  const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  return { cur: Gate0.current(), placeholder: !!(sec && sec.classList.contains('g0-placeholder')),
    text: sec ? sec.textContent.trim().slice(0, 60) : '', sections: document.querySelectorAll('[data-g0-screens] > section').length,
    wayout: !!(sec && sec.querySelector('.g0-wayout, .g0-placeholder__box button')) };
}"""


class P:
    def __init__(self, browser, base, hash_="", reduced=False):
        self.ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       reduced_motion="reduce" if reduced else "no-preference")
        self.page = self.ctx.new_page()
        self.errors, self.dialogs = [], []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("dialog", lambda d: (self.dialogs.append(d.message), d.dismiss()))
        self.page.route(CDN, lambda r: r.abort())
        self.page.route("https://fonts.googleapis.com/**", lambda r: r.abort())
        self.page.route("https://fonts.gstatic.com/**", lambda r: r.abort())
        self.page.clock.install(time="2026-11-12T22:00:00")
        self.page.goto(base + "/loop/L02/page.html" + hash_)
        self.tick(300)

    def tick(self, ms):
        self.page.clock.run_for(ms)
        self.page.wait_for_timeout(30)

    def ev(self, js, arg=None):
        return self.page.evaluate(js, arg)

    def cur(self):
        return self.ev(CUR)

    def tap_continue(self):
        loc = self.page.locator('[data-g0-screens] > section:not(.g0-leaving):last-child .g0-placeholder__box button')
        loc.first.click(timeout=2000)
        self.tick(1500)

    def at_home(self, label):
        self.tick(1500)
        c = self.cur()
        return ok(c["cur"] == "home" and not c["placeholder"] and c["text"] != "",
                  f"{label}: reached home with real content (cur={c['cur']}, placeholder={c['placeholder']})")

    def errs(self):
        return self.ev("() => Gate0.debug.snapshot().errors")

    def close(self):
        self.ctx.close()


def main():
    r = subprocess.run([sys.executable, str(APP / "build.py"), "--out", str(HERE / "index.html")],
                       capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode:
        print(r.stderr)
        sys.exit(1)
    frag = (HERE / "index.html").read_text(encoding="utf-8")
    (HERE / "page.html").write_text('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
                                    '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
                                    + frag + "</head><body></body></html>\n", encoding="utf-8")
    httpd = serve(APP)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")

        print("A  sync throw in mount")
        p = P(browser, base)
        p.ev("""() => { Gate0.screen('s9', { mount(root) { root.appendChild(document.createElement('p')).textContent = 'half';
                 throw new Error('inject-mount'); }, unmount() {} }); Gate0.go('s9'); }""")
        p.tick(1500)
        c = p.cur()
        ok(c["cur"] == "s9" and c["placeholder"] and c["wayout"], f"A: placeholder with continue shown ({c})")
        e = p.errs()
        ok(any(x["message"] == "inject-mount" and x["screen"] == "s9" for x in e), f"A: error recorded with screen ({e})")
        p.tap_continue()
        p.at_home("A")
        p.close()

        print("B  throw in unmount")
        p = P(browser, base)
        p.ev("""() => { Gate0.screen('s9', { mount(root, ctx) { const b = Gate0.ui.button('go', () => ctx.next(), 'primary');
                 b.id = 'b-next'; root.appendChild(b); }, unmount() { throw new Error('inject-unmount'); } }); Gate0.go('s9'); }""")
        p.tick(1500)
        p.page.click("#b-next")
        p.at_home("B")
        ok(any(x["message"] == "inject-unmount" for x in p.errs()), "B: unmount error recorded")
        ok(p.cur()["sections"] == 1, f"B: only one screen left in the container ({p.cur()['sections']})")
        p.close()

        print("C  async mount rejects with nothing shown")
        p = P(browser, base)
        p.ev("""() => { Gate0.screen('s9', { mount(root) { return new Promise((res, rej) => setTimeout(() => rej(new Error('inject-async')), 200)); },
                 unmount() {} }); Gate0.go('s9'); }""")
        p.tick(1500)
        c = p.cur()
        ok(c["cur"] == "s9" and c["wayout"], f"C: way-on control added ({c})")
        ok(any(x["message"] == "inject-async" for x in p.errs()), "C: rejection recorded")
        p.tap_continue()
        p.at_home("C")
        p.close()

        print("D  next screen not mounted (old screen fades for 60 s)")
        p = P(browser, base)
        p.ev("""() => { Gate0.screen('s9', { mount(root, ctx) { root.style.transition = 'opacity 60s linear';
                 const b = Gate0.ui.button('go', () => ctx.next(), 'primary'); b.id = 'b-next'; root.appendChild(b); }, unmount() {} });
                 Gate0.go('s9'); }""")
        p.tick(1500)
        p.page.click("#b-next")
        p.tick(1000)
        ok(p.cur()["cur"] == "home" and p.ev("() => !document.querySelector('[data-screen=home]')"),
           "D: home not mounted yet at 1 s (fade blocks it, as injected)")
        p.tick(2300)
        c = p.cur()
        ok(c["cur"] == "home" and c["text"] != "" and c["sections"] == 1,
           f"D: watchdog mounted home by ~3.3 s and removed the stuck old screen ({c})")
        ok(any("not mounted" in x["message"] for x in p.errs()), "D: watchdog event recorded")
        p.close()

        print("E  3D path failures")
        p = P(browser, base)
        p.ev("""() => {
          window.THREE = { WebGLRenderer: function () { throw new Error('inject-webgl'); }, REVISION: '128' };
          const s = document.getElementById('g0-three'); if (s) s.dispatchEvent(new Event('load'));
        }""")
        p.tick(1500)
        mode = p.ev("() => Gate0.fx.mode()")
        p.ev("""() => { Gate0.screen('s9', { mount(root) { return Gate0.fx.three().then(T => { const r = new T.WebGLRenderer(); root.appendChild(r.domElement); }); },
                 unmount() {} }); Gate0.go('s9'); }""")
        p.tick(1500)
        c = p.cur()
        ok(c["wayout"], f"E: screen whose 3D mount threw got a way on ({c}); starfield mode after bad THREE = {mode}")
        gl = p.ev("""() => { try { const cv = Gate0.fx.canvas('gl'); return {ok: true, gl: !!(cv && cv.gl)}; }
                     catch (e) { return {ok: false, msg: String(e)}; } }""")
        ok(gl.get("ok"), f"E: fx.canvas('gl') with broken THREE does not throw ({gl})")
        p.tap_continue()
        p.at_home("E")
        # Real s8 with the broken THREE still runs its course to s9.
        p.ev("""() => { Gate0.session.night = 'plain'; Gate0.session.ride = 'train'; Gate0.go('s8'); }""")
        seen = []
        for _ in range(100):
            p.tick(500)
            cid = p.cur()["cur"]
            if not seen or seen[-1] != cid:
                seen.append(cid)
            if cid == "s9":
                break
        ok(seen[-1] == "s9", f"E: real s8 with failing WebGL advanced to s9 (path {seen})")
        ok(not p.errors or all("inject" in x for x in p.errors), f"E: no unexpected page errors ({p.errors[:3]})")
        p.close()

        print("F  window error and unhandled rejection")
        p = P(browser, base)
        p.ev("""() => { const s = document.createElement('script'); s.textContent = "throw new Error('inject-window')";
                 document.body.appendChild(s); Promise.reject(new Error('inject-reject')); }""")
        p.tick(200)
        e = p.errs()
        msgs = [x["message"] for x in e]
        ok("inject-window" in msgs and "inject-reject" in msgs, f"F: both recorded ({msgs})")
        ok(not p.dialogs, f"F: no dialogs ({p.dialogs})")
        p.close()

        print("G  #debug overlay")
        p = P(browser, base)
        ok(p.ev("() => !document.querySelector('[data-g0-debug]')"), "G: no overlay without #debug")
        snap = p.ev("() => Gate0.debug.snapshot()")
        keys = {"screen", "sinceMountMs", "starfield", "three", "viewport", "dpr", "reducedMotion", "errors"}
        ok(set(snap) == keys, f"G: snapshot keys {sorted(snap)}")
        ok(snap["screen"] == "s1" and snap["starfield"] == "2d" and snap["three"] is False and
           snap["viewport"] == {"width": 390, "height": 844} and snap["dpr"] == 2 and snap["reducedMotion"] is False,
           f"G: snapshot values {snap}")
        p.ev("() => { location.hash = '#debug'; }")
        p.tick(600)
        ok(p.ev("() => !!document.querySelector('[data-g0-debug]')"), "G: overlay appears on hashchange to #debug")
        p.ev("() => { location.hash = ''; }")
        p.tick(600)
        ok(p.ev("() => !document.querySelector('[data-g0-debug]')"), "G: overlay removed when hash cleared")
        p.close()

        p = P(browser, base, "#debug")
        p.tick(1200)
        ov = p.ev("() => { const d = document.querySelector('[data-g0-debug]'); return d ? d.textContent : null; }")
        ok(bool(ov) and "screen s1" in ov and "stars 2d" in ov and "THREE no" in ov and "390×844 @2" in ov
           and "reduced off" in ov and "errors none" in ov, f"G: overlay text {ov!r}")
        p.page.screenshot(path=str(HERE / "debug_s1.png"))
        overlap = r"""() => {
          const d = document.querySelector('[data-g0-debug]').getBoundingClientRect();
          const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
          const hit = [];
          sec.querySelectorAll('button, [role=button], a[href], input, textarea').forEach(b => {
            const r = b.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return;
            if (r.left < d.right && r.right > d.left && r.top < d.bottom && r.bottom > d.top)
              hit.push(b.textContent.trim().slice(0, 20) + (b.classList.contains('g0-btn--primary') ? ' [primary]' : ''));
          });
          return { rect: [Math.round(d.left), Math.round(d.top), Math.round(d.width), Math.round(d.height)], hit,
                   pe: getComputedStyle(document.querySelector('[data-g0-debug]')).pointerEvents };
        }"""
        for sid, prep in (("s1", None), ("s4", None), ("home", None), ("universe", None), ("profile", None),
                          ("s5", "Gate0.session.night='plain';")):
            if sid != "s1":
                p.ev("() => { %s Gate0.go('%s'); }" % (prep or "", sid))
                p.tick(6000)
            o = p.ev(overlap)
            ok(not o["hit"], f"G: overlay {o['rect']} overlaps no control on {sid} (hits: {o['hit']})")
        ok(o["pe"] == "none", "G: overlay box lets taps through (pointer-events none)")
        # Record an error and check it shows with its screen.
        p.ev("() => { Gate0.go('s4'); }")
        p.tick(1500)
        p.ev("""() => { const s = document.createElement('script'); s.textContent = "throw new Error('inject-visible')";
                 document.body.appendChild(s); }""")
        p.tick(700)
        ov = p.ev("() => document.querySelector('[data-g0-debug]').textContent")
        ok("inject-visible (s4)" in ov and "screen s4" in ov, f"G: last error shown with screen ({ov!r})")
        p.page.click(".g0-debug__copy")
        sel = p.ev("() => String(window.getSelection())")
        ok("screen s4" in sel and "inject-visible" in sel, f"G: copy selects the text ({len(sel)} chars)")
        tok = p.ev(r"""() => { const all = []; const d = document.querySelector('[data-g0-debug]');
          [d, ...d.querySelectorAll('*')].forEach(n => { const cs = getComputedStyle(n);
            ['color', 'backgroundColor', 'borderTopColor'].forEach(k => all.push(cs[k])); }); return [...new Set(all)]; }""")
        allowed = {"rgb(201, 182, 228)", "rgb(244, 201, 93)", "rgba(0, 0, 0, 0)", "rgba(0, 0, 0, 0.55)",
                   "rgba(251, 249, 246, 0.14)"}
        ok(set(tok) <= allowed, f"G: overlay colours are tokens or black/white alpha ({tok})")
        p.page.screenshot(path=str(HERE / "debug_s4_error.png"))
        p.close()

        p = P(browser, base, "#debug", reduced=True)
        p.tick(800)
        ov = p.ev("() => document.querySelector('[data-g0-debug]').textContent")
        ok("reduced on" in ov and p.ev("() => Gate0.debug.snapshot().reducedMotion") is True, "G: reduced motion reported on")
        p.close()
        browser.close()
    httpd.shutdown()
    print(f"\n{len(PASSES)} passed, {len(FAILS)} failed")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
