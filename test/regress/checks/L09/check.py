"""L09 check: S5's timed beats count only while the page is shown.
Run: flock /tmp/gate0.lock python3 loop/L09/check.py [--page PATH] (exit 1 on any failure).

Uses test/mind/index.html (s5 alone; Gate0.next is recorded, not followed). Three.js and fonts blocked.
TIMERS TRULY PAUSED: Playwright's page.clock is installed before load and paused, so setTimeout,
requestAnimationFrame and performance.now only move when the test steps the clock (run_for). Real time
spent by the test never counts. Hidden time is 30 s stepped on that clock.
SIGNALS: document.hidden / visibilityState are overridden; visibilitychange, pagehide/pageshow (persisted),
focus, freeze/resume are dispatched; touch-only returns with no event and a tap on the page.
DEBUGGER: one heavy case with the real clock: CDP Debugger.pause for 5 s during line 1, no signal.

For every case: events (night name in/out, each line shown, next()) are logged with page time. Each item's
on-screen time = page time until the following event minus hidden spans. Required: name >= 1700 then
>= 800 to next(); heavy line 1 >= 2600, line 2 >= 900+3200; wish line >= 900+4200. Nothing new appears
while hidden, the effect timeline (dust/star) holds its place while hidden and does not jump on return,
after return nothing moves on for >= 1000 ms (500 reduced) unless the effect drives it, next() == 1.
"""
import os as _os  # regress: page/tree/output come from test/regress/run.py
G0_ROOT = _os.environ.get('G0_ROOT', '')
G0_OUT = _os.environ.get('G0_OUT') or __import__('tempfile').mkdtemp(prefix='g0_regress_')
import json, os, sys, time, re
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PAGE = os.path.join(G0_ROOT, "test", "mind", "index.html")
if "--page" in sys.argv:
    PAGE = os.path.abspath(sys.argv[sys.argv.index("--page") + 1])
URL = "file://" + PAGE
OUT = G0_OUT
AWAY = 30000
TOL = 5
HEAVY_TEXT = "오늘 회의에서 했던 말이 계속 마음에 걸려요."
WISH_TEXT = "엄마랑 제주도 여행을 꼭 가고 싶어요."

INIT = r"""
window.__hid = false;
window.__ev = []; window.__hide = [];
Object.defineProperty(Document.prototype, 'hidden', { configurable: true, get: function () { return window.__hid; } });
Object.defineProperty(Document.prototype, 'visibilityState', { configurable: true,
  get: function () { return window.__hid ? 'hidden' : 'visible'; } });
(function () {
  new MutationObserver(function (ms) { ms.forEach(function (m) {
    var n = m.target, now = performance.now();
    if (!n.classList) return;
    if (n.classList.contains('g0-line') && n.classList.contains('g0-shown') && !n.__l) {
      n.__l = 1; var all = Array.from(document.querySelectorAll('.s5-after .g0-line'));
      window.__ev.push(['line' + all.indexOf(n), now]);
    }
    if (n.classList.contains('s5-beat__name')) {
      if (n.classList.contains('is-in') && !n.__in) { n.__in = 1; window.__ev.push(['nameIn', now]); }
      if (n.classList.contains('is-out') && !n.__out) { n.__out = 1; window.__ev.push(['nameOut', now]); }
    }
  }); }).observe(document, { subtree: true, attributes: true, attributeFilter: ['class'] });
})();
window.__sig = function (kind) {
  var vis = function (h) { window.__hid = h; document.dispatchEvent(new Event('visibilitychange')); };
  var pt = function (t) { window.dispatchEvent(new PageTransitionEvent(t, { persisted: true })); };
  ({ hideVis: function () { vis(true); },
     showVis: function () { vis(false); },
     hideBf: function () { vis(true); pt('pagehide'); },
     showBf: function () { window.__hid = false; pt('pageshow'); vis(false); },
     showPageshowOnly: function () { window.__hid = false; pt('pageshow'); },
     showFocusOnly: function () { window.__hid = false; window.dispatchEvent(new Event('focus')); },
     showSilent: function () { window.__hid = false; },
     freeze: function () { document.dispatchEvent(new Event('freeze')); },
     resume: function () { document.dispatchEvent(new Event('resume')); } })[kind]();
};
"""
WRAP_NEXT = """() => { const n = Gate0.next; Gate0.next = function () { __ev.push(['next', performance.now()]); n(); }; }"""
MECHS = {"vis": ("hideVis", "showVis"), "bfcache": ("hideBf", "showBf"),
         "pageshow-only": ("hideBf", "showPageshowOnly"), "focus-only": ("hideVis", "showFocusOnly"),
         "touch-only": ("hideVis", "showSilent"), "freeze": ("freeze", "resume")}
ROT = list(MECHS)

results, fails = [], []


def ok(name, cond, detail=""):
    results.append({"name": name, "ok": bool(cond), "detail": detail})
    if not cond:
        fails.append(name + " :: " + detail)
    print(("PASS " if cond else "FAIL ") + name + (" :: " + detail if detail else ""), flush=True)


def shown(a, b, spans):
    d = b - a
    for h, s in spans:
        lo, hi = max(a, h), min(b, s)
        if hi > lo:
            d -= hi - lo
    return d


def new_page(b, reduced=False, clocked=True):
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR",
                        reduced_motion="reduce" if reduced else "no-preference")
    ctx.route(re.compile(r"^https?://"), lambda r: r.abort())
    p = ctx.new_page()
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load" not in m.text else None)
    p.add_init_script(INIT)
    if clocked:
        p.clock.install()
    return ctx, p, errs


def step_until(p, js, step=50, limit=30000):
    t = 0
    while not p.evaluate(js):
        p.clock.run_for(step)
        t += step
        if t > limit:
            return False
    return True


def evs(p):
    return p.evaluate("() => __ev.slice()")


def has(name):
    return f"() => __ev.some(e => e[0] === '{name}')"


def efft(p):
    return p.evaluate("() => (Gate0.debug && Gate0.debug.s5dust) ? Gate0.debug.s5dust.t : null")


def run_case(b, night, anchor, offset, mech, reduced=False, shot=None):
    """anchor: event name to wait for ('mount' = right after load, 'click' = right after submit)."""
    label = f"{night}{' reduced' if reduced else ''} hide@{anchor}+{offset} via {mech}"
    ctx, p, errs = new_page(b, reduced)
    p.goto(URL + "?night=" + night + ("&cat=other" if night == "wish" else ""), wait_until="load")
    p.clock.pause_at((p.evaluate("Date.now()") + 250) / 1000)
    p.evaluate(WRAP_NEXT)
    typed = night in ("heavy", "wish")
    if typed:
        p.clock.run_for(1000)
        p.click(".s5-field")
        p.keyboard.insert_text(HEAVY_TEXT if night == "heavy" else WISH_TEXT)
        p.click(".s5-go")
    if anchor not in ("mount", "click"):
        if not step_until(p, has(anchor), 16):
            ok(label + ": anchor reached", False, anchor)
            ctx.close()
            return
    p.clock.run_for(offset)
    hide, show = MECHS[mech]
    before = evs(p)
    t_before = efft(p)
    p.evaluate(f"() => {{ __hide.push(performance.now()); __sig('{hide}'); }}")
    p.clock.run_for(AWAY)
    during = evs(p)
    t_away = efft(p)
    p.evaluate(f"() => __sig('{show}')")
    if mech == "touch-only":
        p.mouse.click(195, 30)
    ret = p.evaluate("() => { __hide.push(performance.now()); return performance.now(); }")
    p.clock.run_for(48)
    t_ret = efft(p)
    if shot:
        p.clock.run_for(400)
        p.screenshot(path=os.path.join(OUT, shot))
    step_until(p, has("next"), 50, 40000)
    p.clock.run_for(5000)                         # a second next() would show up here
    ev = evs(p)
    hs = p.evaluate("() => __hide.slice()")
    spans = [(hs[0], hs[1])]
    ctx.close()

    ok(label + ": nothing new while hidden", len(during) == len(before), f"{len(before)} -> {len(during)}")
    if t_before is not None:
        ok(label + ": effect held its place while hidden", t_away == t_before, f"t {t_before:.3f} -> {t_away:.3f}")
        ok(label + ": effect did not jump on return", t_ret is not None and 0 < t_ret - t_away <= 0.2,
           f"t {t_away:.3f} -> {t_ret if t_ret is None else round(t_ret, 3)} after 48 ms")
    nexts = [e for e in ev if e[0] == "next"]
    ok(label + ": next() ran once", len(nexts) == 1, str(len(nexts)))
    names = [e[0] for e in ev]
    if not nexts:
        return
    t_of = {e[0]: e[1] for e in ev}
    if night in ("plain", "hopeful"):
        need = [("nameIn", "nameOut", 1700), ("nameOut", "next", 800)]
    elif night == "heavy":
        need = [("line0", "line1", 2600), ("line1", "next", 900 + 3200)]
    else:
        need = [("line0", "next", 900 + 4200)]
    for a, z, req in need:
        if a not in t_of or z not in t_of:
            ok(f"{label}: {a} shown", False, f"events {names}")
            continue
        d = shown(t_of[a], t_of[z], spans)
        ok(f"{label}: {a} on screen {round(d)} ms (>= {req})", d >= req - TOL)
    # After return: the next clock beat is at least BACK away (effect-driven line0 excepted).
    back = 500 if reduced else 1000
    after = [e for e in ev if e[1] >= ret - 0.5]
    if after:
        first = after[0]
        effect_driven = first[0] == "line0" and not reduced
        gap = first[1] - ret
        if effect_driven:
            ok(f"{label}: first beat after return ({first[0]}) follows the held effect", gap >= (2.4 - t_away) * 1000 - 60,
               f"{round(gap)} ms, effect t {t_away:.3f}")
        else:
            ok(f"{label}: first beat after return ({first[0]}) >= {back} ms later", gap >= back - TOL, f"{round(gap)} ms")
    ok(label + ": no errors", not errs, "; ".join(errs))


def debugger_case(b):
    label = "heavy debugger 5 s during line 0 (no signal, real clock)"
    ctx, p, errs = new_page(b, clocked=False)
    p.goto(URL + "?night=heavy", wait_until="load")
    p.evaluate(WRAP_NEXT)
    p.wait_for_timeout(1000)
    p.click(".s5-field")
    p.keyboard.insert_text(HEAVY_TEXT)
    p.click(".s5-go")
    p.wait_for_function(has("line0"), timeout=10000, polling=10)
    p.wait_for_timeout(300)
    cdp = ctx.new_cdp_session(p)
    cdp.send("Debugger.enable")
    cdp.send("Debugger.pause")
    t0 = time.time()
    time.sleep(5)
    cdp.send("Debugger.resume")
    halt = (time.time() - t0) * 1000
    cdp.send("Debugger.disable")
    p.wait_for_function(has("next"), timeout=20000, polling=20)
    p.wait_for_timeout(2000)
    ev = evs(p)
    ctx.close()
    t_of = {e[0]: e[1] for e in ev}
    live = t_of["line1"] - t_of["line0"] - halt
    ok(f"{label}: line0 live on screen {round(live)} ms (>= 2600, halt {round(halt)} ms)", live >= 2600 - 60)
    ok(f"{label}: next() ran once", sum(1 for e in ev if e[0] == "next") == 1)
    ok(label + ": no errors", not errs, "; ".join(errs))


CASES = []
i = 0
for night in ("plain", "hopeful"):
    for off in (100, 1600, 2400):
        CASES.append((night, "mount", off, ROT[i % 6])); i += 1
for anchor, off in (("click", 1500), ("line0", 100), ("line0", 2500), ("line1", 2000), ("line1", 4000)):
    CASES.append(("heavy", anchor, off, ROT[i % 6])); i += 1
for anchor, off in (("click", 2000), ("click", 5500), ("line0", 100), ("line0", 2500), ("line0", 4800)):
    CASES.append(("wish", anchor, off, ROT[i % 6])); i += 1

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True,
                           args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-proxy-server"])
    for c in CASES:
        shot = None
        if c[0] == "heavy" and c[1] == "line0" and c[2] == 100:
            shot = "s5_heavy_returned_390.png"
        if c[0] == "wish" and c[1] == "line0" and c[2] == 2500:
            shot = "s5_wish_returned_390.png"
        run_case(b, *c, shot=None if "--page" in sys.argv else shot)
    # every mechanism on heavy line 0 (the line most at risk), and the two reduced-motion paths
    for m in ROT:
        run_case(b, "heavy", "line0", 1200, m)
    run_case(b, "heavy", "line0", 1200, "vis", reduced=True)
    run_case(b, "wish", "line0", 1200, "bfcache", reduced=True)
    debugger_case(b)
    b.close()

json.dump(results, open(os.path.join(OUT, "check_results.json"), "w"), ensure_ascii=False, indent=1)
print(f"\n{len(results)} checks, {len(fails)} failed")
sys.exit(1 if fails else 0)
