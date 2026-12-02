#!/usr/bin/env python3
"""Core away state in real Chromium (L18): Gate0.ui.away(), ui.hold(root), ui.onAway(fn), return by
trusted input.

A test screen holds a box with a running CSS animation (keyframes) and a running CSS transition, plus a
box outside the screen (also held, registered during mount) and an unheld control box. page.clock is
installed and paused, so the core's timers move only when the test steps them; CSS animations run on the
real document timeline, so "held" is checked over 30 s of clock plus 400 ms of real time, and progress is
compared through Animation.currentTime. Each hide mechanism (visibilitychange, pagehide/pageshow,
freeze/resume, hidden + focus, hidden + trusted pointerdown/keydown) is run; an untrusted pointerdown
must not return. Then the screen is left and the hold must be gone.
Usage: python3 test/core/hold_test.py --page <built fragment or page>   (exit 1 on failure)
run_core.py also calls run_hold() on its own preview."""
import argparse
import sys
from pathlib import Path

SETUP = r"""() => {
  window.__l18 = { calls: [] };
  const st = document.createElement('style');
  st.textContent = '@keyframes l18spin { from { transform: rotate(0deg) } to { transform: rotate(360deg) } }' +
    '.l18-anim { width: 40px; height: 40px; background: #888; animation: l18spin 10s linear infinite; }' +
    '.l18-tr { width: 40px; height: 40px; background: #555; opacity: 0.1; transition: opacity 20s linear; }' +
    '.l18-tr.on { opacity: 1; }';
  document.head.appendChild(st);
  const outside = document.createElement('div'); outside.className = 'l18-anim l18-outside';
  const control = document.createElement('div'); control.className = 'l18-anim l18-control';
  document.body.appendChild(outside); document.body.appendChild(control);
  Gate0.screen('l18hold', { mount(root) {
    const a = document.createElement('div'); a.className = 'l18-anim l18-in';
    const t = document.createElement('div'); t.className = 'l18-tr';
    root.appendChild(a); root.appendChild(t);
    t.getBoundingClientRect(); t.classList.add('on');
    window.__l18.has = typeof Gate0.ui.hold === 'function' && typeof Gate0.ui.away === 'function' && typeof Gate0.ui.onAway === 'function';
    if (window.__l18.has) {
      window.__l18.release = Gate0.ui.hold(root);
      Gate0.ui.hold(outside);
      Gate0.ui.onAway(v => window.__l18.calls.push(v));
    }
    root.__tr = t;
  }, unmount() {} });
  Gate0.go('l18hold');
}"""

STATE = r"""() => {
  const sec = document.querySelector('[data-screen=l18hold]');
  const anim = sel => { const e = document.querySelector(sel); const a = e && e.getAnimations()[0]; return a ? { t: a.currentTime, s: a.playState } : null; };
  const tr = sec && sec.__tr && sec.__tr.getAnimations()[0];
  return { away: Gate0.ui.away ? Gate0.ui.away() : null, inA: anim('.l18-in'), tr: tr ? { t: tr.currentTime, s: tr.playState } : null,
           out: anim('.l18-outside'), ctl: anim('.l18-control'), calls: window.__l18.calls.slice() };
}"""

HIDE = {
    "vis": "() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); document.dispatchEvent(new Event('visibilitychange')); }",
    "page": "() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true})); }",
    "freeze": "() => { document.dispatchEvent(new Event('freeze')); }",
}
UNHIDE = "() => { delete document.hidden; }"
SHOW = {
    "vis": "() => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); }",
    "page": "() => { window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true})); delete document.hidden; }",
    "freeze": "() => { document.dispatchEvent(new Event('resume')); }",
    "focus": "() => { window.dispatchEvent(new Event('focus')); delete document.hidden; }",
}
CASES = [("vis", "vis"), ("page", "page"), ("freeze", "freeze"), ("vis", "focus"), ("page", "pointer"), ("vis", "key")]


def run_hold(p, url, chrome="/usr/bin/google-chrome", label="hold"):
    br = p.chromium.launch(executable_path=chrome)
    ctx = br.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.route("https://cdnjs.cloudflare.com/**", lambda r: r.abort())
    pg.route("https://fonts.googleapis.com/**", lambda r: r.abort())
    pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    pg.clock.install()
    pg.goto(url)
    pg.clock.pause_at(pg.evaluate("Date.now()") + 1000)
    pg.clock.run_for(3000)
    pg.wait_for_function("window.Gate0 && Gate0.current()")
    pg.evaluate(SETUP)
    pg.clock.run_for(1500)
    pg.wait_for_timeout(300)
    fails, lines = [], []

    def check(c, m):
        lines.append(("  ok   " if c else "  FAIL ") + m)
        if not c:
            fails.append(m)

    has = pg.evaluate("window.__l18.has === true")
    check(has, "ui.hold / ui.away / ui.onAway exist")
    for hs, ss in CASES:
        tag = f"{hs} -> {ss}"
        pg.evaluate("() => { const t = document.querySelector('[data-screen=l18hold]').__tr.getAnimations()[0]; if (t) t.currentTime = 2000; }")
        pg.wait_for_timeout(150)
        pg.evaluate(HIDE[hs])
        a = pg.evaluate(STATE)
        pg.clock.run_for(30000)
        pg.wait_for_timeout(400)
        if ss == "pointer":
            pg.evaluate("() => document.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}))")  # untrusted
            pg.evaluate("() => document.dispatchEvent(new KeyboardEvent('keydown', {key: 'a', bubbles: true}))")
        b = pg.evaluate(STATE)
        check(a["away"] is True and b["away"] is True, f"{tag}: away() true while hidden ({a['away']}/{b['away']})")
        for k, name in (("inA", "CSS animation"), ("tr", "CSS transition"), ("out", "held box outside the screen")):
            held = a[k] and b[k] and b[k]["s"] == "paused" and abs(b[k]["t"] - a[k]["t"]) <= 20
            check(bool(held), f"{tag}: {name} paused 30 s + 400 ms real at the same progress ({a[k]} -> {b[k]})")
        check(b["ctl"] and b["ctl"]["s"] == "running" and b["ctl"]["t"] - a["ctl"]["t"] >= 350,
              f"{tag}: unheld control kept running ({a['ctl']} -> {b['ctl']})")
        if ss == "pointer":
            check(b["away"] is True, f"{tag}: untrusted pointerdown/keydown is not a return")
            pg.mouse.click(5, 5)            # trusted
        elif ss == "key":
            pg.keyboard.press("Shift")      # trusted keydown
        else:
            pg.evaluate(SHOW[ss])
        c = pg.evaluate(STATE)
        pg.evaluate(UNHIDE)
        pg.wait_for_timeout(300)
        d = pg.evaluate(STATE)
        check(c["away"] is False, f"{tag}: away() false after return")
        for k, name in (("inA", "CSS animation"), ("tr", "CSS transition"), ("out", "outside box")):
            ok = c[k] and d[k] and d[k]["s"] == "running" and abs(c[k]["t"] - b[k]["t"]) <= 20 and 250 <= d[k]["t"] - c[k]["t"] <= 700
            check(bool(ok), f"{tag}: {name} resumed from the held point ({b[k]} -> {c[k]} -> {d[k]})")
        check(d["calls"][-2:] == [True, False], f"{tag}: onAway called true then false ({d['calls']})")
    n_calls = len(pg.evaluate("window.__l18.calls"))
    check(n_calls == 2 * len(CASES), f"onAway called once per transition ({n_calls} for {len(CASES)} cycles)")
    # leave the screen: holds and onAway made during mount are released
    pg.evaluate("Gate0.go('home')")
    pg.clock.run_for(2000)
    pg.wait_for_timeout(100)
    pg.evaluate(HIDE["vis"])
    e1 = pg.evaluate(STATE)
    pg.clock.run_for(30000)
    pg.wait_for_timeout(400)
    e2 = pg.evaluate(STATE)
    check(e2["out"]["s"] == "running" and e2["out"]["t"] - e1["out"]["t"] >= 350,
          f"after unmount: the screen's hold is released, outside box runs while hidden ({e1['out']} -> {e2['out']})")
    check(e2["calls"] == e1["calls"] and len(e2["calls"]) == 2 * len(CASES), "after unmount: onAway no longer called")
    pg.evaluate(SHOW["vis"])
    check(not errors, f"no page errors ({errors[:2]})")
    br.close()
    ok = not fails
    print(f"[{label}] {'PASS' if ok else 'FAIL'}  {len(lines) - len(fails)}/{len(lines)} hold checks")
    for ln in lines:
        if "FAIL" in ln or "-v" in sys.argv:
            print("  " + ln)
    return ok


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from full_flow import serve, page_for  # read only
    from playwright.sync_api import sync_playwright
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", required=True)
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    root, url, data, _ = page_for(a.page)
    httpd = serve(root, (url, data))
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    with sync_playwright() as p:
        ok = run_hold(p, base + url)
    httpd.shutdown()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
