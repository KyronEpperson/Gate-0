"""L13 check: S7 (ride card) holds while the page is hidden, ignores extra taps/keys during the flip, and works by keyboard.
Run: flock /tmp/gate0.lock python3 loop/L13/check.py [--before] (exit 1 on any failure).

Page: test/ride/harness.html (s7 alone, real core). --before uses loop/L13/harness_before.html (s7.before.js/.css).
Paths: "css" = Three.js blocked (CSS 3D flip + 2D sparkles); "gl" = test/ride/three_mock.js stand-in, so the WebGL
code path runs but renders nothing (real Three.js cannot load here). "reduced" = prefers-reduced-motion cross-fade.
TIMERS TRULY PAUSED: Playwright page.clock is installed before load and paused; setTimeout, requestAnimationFrame
and performance.now move only when the test steps the clock. Hidden time = 30 s stepped on that clock.
CSS animations: in this Chromium their currentTime follows the installed clock too, so the test both waits 400 ms of
real time and steps 30 s of clock while hidden, and checks every animation is paused and moved at most one frame
(Animation.pause() settles on the next frame).
SIGNALS (as L07/L09): document.hidden overridden; visibilitychange, pagehide/pageshow (persisted), focus,
freeze/resume dispatched; touch-only = hidden flips back with no event, then a real tap on an empty spot.

Cases: for css and gl, all six rides x five moments (before the tap, mid-flip, after the flip before the words,
words before the line, line before the button), mechanism rotated; every third case is driven by keyboard
(Tab + Enter or Space). Extra taps / double taps / repeated Enter and Space during the flip. Plus no-hide
baselines per ride and path, reduced-motion cases, and a keyboard-only run per path (focus, AX order, board).
"""
import os as _os  # regress: page/tree/output come from test/regress/run.py
G0_ROOT = _os.environ.get('G0_ROOT', '')
G0_OUT = _os.environ.get('G0_OUT') or __import__('tempfile').mkdtemp(prefix='g0_regress_')
import functools, http.server, json, os, sys, threading
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
APP = G0_ROOT  # regress: the page's own tree (test/regress/pagetree.py)
BEFORE = False
HARNESS = "test/ride/harness.html"
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
RIDES = ["train", "ferry", "comet", "liner", "mist", "elevator"]
AWAY = 30000
TOL = 5
GL_TOL = 40           # GL swap happens on the first frame at/after 1800 ms of shown time (16 ms frames)
NORMAL = {"cardIn": ("mount", 60), "leadOn": ("mount", 1100), "leadOff": ("tap", 1600), "flipped": ("tap", 1800),
          "words": ("tap", 2200), "announce": ("tap", 3000), "board": ("tap", 4300)}
REDUCED = {"cardIn": ("mount", 60), "leadOn": ("mount", 500), "leadOff": ("tap", 100), "flipped": ("tap", 0),
           "words": ("tap", 700), "announce": ("tap", 1500), "board": ("tap", 2600)}
MOMENTS = [("mount", 700, "before tap"), ("tap", 900, "mid-flip"), ("tap", 2000, "flipped, before words"),
           ("tap", 2600, "words, before line"), ("tap", 3600, "line, before button")]
R_MOMENTS = [("mount", 300, "before tap"), ("tap", 50, "fading"), ("tap", 400, "before words"),
             ("tap", 1000, "words"), ("tap", 2000, "line")]

INIT = r"""
window.__hid = false; window.__ev = []; window.__spans = []; window.__next = 0;
Object.defineProperty(Document.prototype, 'hidden', { configurable: true, get: function () { return window.__hid; } });
Object.defineProperty(Document.prototype, 'visibilityState', { configurable: true,
  get: function () { return window.__hid ? 'hidden' : 'visible'; } });
(function () {
  function log(n) { window.__ev.push([n, performance.now()]); }
  new MutationObserver(function (ms) { ms.forEach(function (m, i) {
    var n = m.target;
    if (m.type === 'childList') {
      m.addedNodes.forEach(function (a) { if (a.classList && a.classList.contains('s7')) log('mount'); });
      return;
    }
    if (!n.classList) return;
    // State right after this mutation: the next mutation's old value of the same attribute, else the live value.
    var after = null;
    for (var j = i + 1; j < ms.length; j++) if (ms[j].target === n && ms[j].attributeName === m.attributeName) { after = ms[j].oldValue || ''; break; }
    if (after === null) after = m.attributeName === 'class' ? n.className : (n.disabled ? 'x' : null);
    var now = (after || '').split(/\s+/);
    var had = (m.oldValue || '').split(/\s+/), has = function (c) { return now.indexOf(c) >= 0; };
    var add = function (c) { return has(c) && had.indexOf(c) < 0; }, rem = function (c) { return !has(c) && had.indexOf(c) >= 0; };
    if (m.attributeName === 'class') {
      if (n.classList.contains('s7-card')) {
        if (add('is-in')) log('cardIn'); if (add('is-flipped')) log('flipped');
        if (add('is-flipping')) log('flipping'); if (add('is-gl')) log('gl');
      }
      if (n.classList.contains('s7-lead')) { if (add('is-on-text')) log('leadOn'); if (rem('is-on-text')) log('leadOff'); }
      if (n.classList.contains('s7-front') && add('show-words')) log('words');
      if (n.classList.contains('s7-announce') && add('is-on-text')) log('announce');
    }
    if (m.attributeName === 'disabled' && n.classList.contains('g0-btn') && m.oldValue !== null && after === null) log('board');
  }); }).observe(document, { subtree: true, childList: true, attributes: true, attributeOldValue: true,
                             attributeFilter: ['class', 'disabled'] });
  document.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('.s7-card')) log('tapEvt');
  }, true);
})();
window.__sig = function (kind) {
  var vis = function (h) { window.__hid = h; document.dispatchEvent(new Event('visibilitychange')); };
  var pt = function (t) { window.dispatchEvent(new PageTransitionEvent(t, { persisted: true })); };
  ({ hideVis: function () { vis(true); }, showVis: function () { vis(false); },
     hideBf: function () { vis(true); pt('pagehide'); },
     showBf: function () { window.__hid = false; pt('pageshow'); vis(false); },
     showPageshowOnly: function () { window.__hid = false; pt('pageshow'); },
     showFocusOnly: function () { window.__hid = false; window.dispatchEvent(new Event('focus')); },
     showSilent: function () { window.__hid = false; },
     freeze: function () { document.dispatchEvent(new Event('freeze')); },
     resume: function () { document.dispatchEvent(new Event('resume')); } })[kind]();
};
"""
MECHS = {"vis": ("hideVis", "showVis"), "bfcache": ("hideBf", "showBf"),
         "pageshow-only": ("hideBf", "showPageshowOnly"), "focus-only": ("hideVis", "showFocusOnly"),
         "touch-only": ("hideVis", "showSilent"), "freeze": ("freeze", "resume")}
ROT = list(MECHS)
SNAP = """() => {
  const scr = document.querySelector('.g0-screen.s7'), st = scr && scr.__s7;
  const anims = scr && scr.getAnimations ? scr.getAnimations({subtree: true}).map(a => ({
    n: (a.animationName || a.transitionProperty || '?') + '@' + ((a.effect && a.effect.target && a.effect.target.className && a.effect.target.className.baseVal == null) ? String(a.effect.target.className).split(' ')[0] : 'svg'),
    s: a.playState, t: a.currentTime == null ? null : +a.currentTime,
    e: a.effect ? +a.effect.getComputedTiming().endTime : null })) : [];
  const b = document.querySelector('.s7-after .g0-btn'), a = document.activeElement;
  return { ev: __ev.length, tl: st && st.tl ? st.tl.t : null, anims,
    ride: Gate0.session.ride, dataRide: scr ? scr.getAttribute('data-ride') : null,
    en: (document.querySelector('.s7-en') || {}).textContent, cur: Gate0.current(),
    focus: a === b ? 'board' : (a && a.classList && a.classList.contains('s7-card')) ? 'card' : (a ? a.tagName : null),
    cardCls: (document.querySelector('.s7-card') || {}).className };
}"""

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


def serve():
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    h = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=APP))
    threading.Thread(target=h.serve_forever, daemon=True).start()
    return h


class Env:
    def __init__(self, p, base):
        self.base = base
        self.b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=[
            "--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])

    def page(self, path, ride):
        ctx = self.b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1, locale="ko-KR",
                                 reduced_motion="reduce" if path == "reduced" else "no-preference")
        ctx.route(CDN, lambda r: r.abort())
        ctx.route("https://fonts.googleapis.com/**", lambda r: r.abort())
        ctx.route("https://fonts.gstatic.com/**", lambda r: r.abort())
        p = ctx.new_page()
        errs = []
        p.on("pageerror", lambda e: errs.append(str(e)))
        p.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load" not in m.text else None)
        p.add_init_script(INIT)
        p.clock.install()
        q = f"screen=s7&ride={ride}" + ("&three=mock" if path == "gl" else "")
        p.goto(f"{self.base}/{HARNESS}?{q}", wait_until="load")
        p.clock.pause_at((p.evaluate("Date.now()") + 250) / 1000)
        p.evaluate("() => { const n = Gate0.next; Gate0.next = function () { __next++; }; }")
        p.errs = errs
        return ctx, p


def evs(p):
    return p.evaluate("() => __ev.slice()")


def first(ev, name):
    for n, t in ev:
        if n == name:
            return t
    return None


def now(p):
    return p.evaluate("performance.now()")


def run_to(p, t_abs):
    d = t_abs - now(p)
    if d > 0:
        p.clock.run_for(int(round(d)))


def card_center(p):
    b = p.evaluate("() => { const r = document.querySelector('.s7-card').getBoundingClientRect(); return [r.left + r.width/2, r.top + r.height/2]; }")
    return b


def do_tap(p, how):
    if how == "mouse":
        x, y = card_center(p)
        p.mouse.click(x, y)
    elif how == "dbl":
        x, y = card_center(p)
        p.mouse.dblclick(x, y)
    else:                                  # keyboard: Tab to the card, then Enter or Space
        p.keyboard.press("Tab")
        p.keyboard.press(how)


def extra_inputs(p, keyboard):
    """Second tap, double tap, repeated Enter/Space on the card while it turns."""
    x, y = card_center(p)
    p.mouse.click(x, y)
    p.clock.run_for(40)
    p.mouse.dblclick(x, y)
    p.clock.run_for(40)
    p.evaluate("document.querySelector('.s7-card').focus()")
    p.keyboard.down("Enter"); p.keyboard.down("Enter"); p.keyboard.up("Enter")
    p.keyboard.press(" "); p.keyboard.press(" ")
    if not keyboard:                       # leave the input mode as the case set it (a touch user)
        p.mouse.click(5, 5)


def anims_held(a, b):
    """Every animation running at hide time is still at the same currentTime after 400 ms of real time."""
    bad = []
    left = list(b["anims"])
    pairs = []
    for x in a["anims"]:
        m = next((y for y in left if y["n"] == x["n"]), None)
        if m is None:
            # gone: only allowed for one that was within a frame of its end when the hide came (pending pause)
            if not (x["t"] is not None and x["e"] is not None and x["t"] >= x["e"] - 17):
                bad.append(f"{x['n']} vanished at {x['t']}/{x['e']}")
            continue
        left.remove(m)
        pairs.append((x, m))
    if left:
        bad.append("new animations while hidden: " + ", ".join(y["n"] for y in left))
    for x, y in pairs:
        if x["s"] == "running" or y["s"] == "running":
            bad.append(f"{x['n']} still running ({x['s']}/{y['s']})")
        # Animation.pause() takes effect on the next animation frame (a "pending" pause), so one frame
        # (<= 17 ms) of movement after the hide signal is allowed; 30 s of clock and 400 ms real must add nothing.
        elif x["t"] is not None and y["t"] is not None and abs(y["t"] - x["t"]) > 17:
            bad.append(f"{x['n']} {x['t']:.0f}->{y['t']:.0f}")
    return bad


def check_offsets(label, path, ev, spans, gl):
    exp = REDUCED if path == "reduced" else NORMAL
    anchors = {"mount": first(ev, "mount"), "tap": first(ev, "tapEvt")}
    got = {}
    for name, (anc, want) in exp.items():
        t, a = first(ev, name), anchors[anc]
        if t is None or a is None:
            ok(f"{label}: {name} happened", False, f"t={t} anchor={a}")
            continue
        s = shown(a, t, spans)
        got[name] = round(s)
        hi = want + (GL_TOL if (gl and name == "flipped") else TOL)
        if name == "cardIn":
            # 60 ms fires while the page is still loading, before the test pauses the clock: page load can
            # delay it in real time, so only "not early, and before the lead" is checked.
            hi = exp["leadOn"][1]
        # "mount" is logged by a MutationObserver microtask after mount() returns, while the clock still runs
        # in real time during page load, so it can be a few ms late: mount-anchored beats get 10 ms low side.
        lo = want - ((20 if (gl and name == "leadOn") else 10) if anc == "mount" else TOL)
        ok(f"{label}: {name} at {want} ms shown", lo <= s <= hi, f"{s:.0f}")
    return got


def run_case(env, path, ride, mi, mech, inp, label_extra=""):
    gl = path == "gl"
    moments = R_MOMENTS if path == "reduced" else MOMENTS
    anc, off, mname = moments[mi] if mi is not None else (None, None, "no hide")
    keyboard = inp in ("Enter", " ")
    label = f"{path}/{ride} hide@{anc}+{off} ({mname}) via {mech} input={inp!r}{label_extra}" if mi is not None \
        else f"{path}/{ride} visible throughout input={inp!r}"
    ctx, p = env.page(path, ride)
    try:
        p.clock.run_for(10)
        mount = first(evs(p), "mount")
        spans = []
        hidden_ok = True
        kbd = [False]                        # last input mode the test used (keyboard or pointer)

        def hide_here():
            nonlocal hidden_ok
            h, s = MECHS[mech]
            a = p.evaluate(SNAP)
            t0 = now(p)
            p.evaluate(f"__sig('{h}')")
            a = p.evaluate(SNAP)                 # held from here on
            p.wait_for_timeout(400)          # real time: CSS animations would move here if not held
            p.clock.run_for(AWAY)
            b = p.evaluate(SNAP)
            if s == "showSilent":
                p.evaluate(f"__sig('{s}')")
                p.clock.run_for(500)         # no return signal yet: still held
                c = p.evaluate(SNAP)
                hidden_ok = hidden_ok and c["ev"] == a["ev"]
                t1 = now(p)
                p.mouse.click(5, 5)          # a real tap on an empty spot is the return
                kbd[0] = False
            else:
                t1 = now(p)
                p.evaluate(f"__sig('{s}')")
            spans.append((t0, t1))
            new = evs(p)[a["ev"]:b["ev"]] if b["ev"] > a["ev"] else []
            ok(f"{label}: nothing new while hidden", b["ev"] == a["ev"] and hidden_ok, f"new={new}")
            if a["tl"] is not None:
                ok(f"{label}: flip timeline held", b["tl"] == a["tl"], f"{a['tl']} -> {b['tl']}")
            bad = anims_held(a, b)
            ok(f"{label}: CSS animations held", not bad, ", ".join(bad))

        if anc == "mount":
            run_to(p, mount + off)
            hide_here()
        run_to(p, mount + 1700 + (sum(e - s for s, e in spans)))
        do_tap(p, inp)
        kbd[0] = keyboard
        if keyboard:
            # keyboard reveal has no click event: log the tap at the first flip sign
            p.evaluate("() => { const e = __ev.find(x => x[0] === 'flipping' || x[0] === 'gl' || x[0] === 'flipped');"
                       " __ev.push(['tapEvt', e ? e[1] : performance.now()]); }")
        tap = first(evs(p), "tapEvt")
        ok(f"{label}: tap took", tap is not None, "")
        if tap is None:
            return
        if inp != "dbl":
            p.clock.run_for(60)
            extra_inputs(p, keyboard)
            kbd[0] = keyboard
        if anc == "tap":
            run_to(p, tap + off)
            hide_here()
            if mi == 1:                          # mid-flip, again after return: extra taps/keys change nothing
                extra_inputs(p, keyboard)
                kbd[0] = keyboard
        p.clock.run_for(6000)
        ev = evs(p)
        snap = p.evaluate(SNAP)
        check_offsets(label, path, ev, spans, gl)
        counts = {n: sum(1 for e in ev if e[0] == n) for n in ("flipping", "gl", "flipped", "words", "board", "mount")}
        one_flip = counts["flipped"] == 1 and counts["words"] == 1 and counts["board"] == 1 and counts["mount"] == 1 \
            and (counts["gl"] if gl else counts["flipping"]) == (1 if path != "reduced" else 0)
        ok(f"{label}: one flip, one ride", one_flip and snap["ride"] == ride and snap["dataRide"] == ride, f"{counts} ride={snap['ride']}")
        if gl:
            ok(f"{label}: GL path taken", counts["gl"] == 1 and counts["flipping"] == 0, f"{counts}")
        want_focus = kbd[0]
        ok(f"{label}: board focus {'yes' if want_focus else 'no'}", (snap["focus"] == "board") == want_focus, f"focus={snap['focus']}")
        ok(f"{label}: no page errors", not p.errs, "; ".join(p.errs[:3]))
        results[-1]["case"] = {"path": path, "ride": ride, "moment": mname, "mech": mech, "input": inp}
    finally:
        ctx.close()


def keyboard_only(env, path, ride):
    label = f"{path}/{ride} keyboard only"
    ctx, p = env.page(path, ride)
    try:
        p.clock.run_for(1800)
        p.keyboard.press("Tab")
        info = p.evaluate("""() => { const c = document.querySelector('.s7-card'); const a = document.activeElement;
          return { focused: a === c, role: c.getAttribute('role'), tab: c.tabIndex,
                   name: document.getElementById(c.getAttribute('aria-labelledby') || 'x') ? document.getElementById(c.getAttribute('aria-labelledby')).textContent : null }; }""")
        ok(f"{label}: Tab reaches the card as a button named by her line",
           info["focused"] and info["role"] == "button" and info["tab"] == 0 and info["name"] == "오늘 당신을 데리러 올 것은...", json.dumps(info, ensure_ascii=False))
        p.screenshot(path=os.path.join(G0_OUT, f"s7_{path}_kbd_focus_390.png"))
        p.keyboard.press(" ")
        p.clock.run_for(50)
        p.keyboard.down("Enter"); p.keyboard.down("Enter"); p.keyboard.down("Enter"); p.keyboard.up("Enter")
        p.keyboard.press(" ")
        p.clock.run_for(2400)
        ax = p.locator(".s7-card").aria_snapshot()
        texts = [l.strip().replace('\\"', '"') for l in ax.splitlines()]
        exp = p.evaluate(f"() => {{ const r = Gate0.copy.ride('{ride}'); return [r.en, r.ko, r.desc, r.quote, r.tag]; }}")
        norm = lambda x: x.replace('"', '').replace("\\", "").strip()
        pos = [next((i for i, l in enumerate(texts) if norm(e) in norm(l)), -1) for e in exp]
        ok(f"{label}: revealed card read as text in order en, ko, desc, quote, tag",
           all(x >= 0 for x in pos) and pos == sorted(pos), f"positions={pos} ax={ax!r}")
        f = p.evaluate("() => document.activeElement && document.activeElement.classList.contains('s7-card')")
        ok(f"{label}: focus stays on the card after the flip", f, "")
        p.clock.run_for(2100)
        f = p.evaluate("() => document.activeElement === document.querySelector('.s7-after .g0-btn')")
        ok(f"{label}: board button takes focus when it appears", f, "")
        p.screenshot(path=os.path.join(G0_OUT, f"s7_{path}_kbd_board_390.png"))
        p.keyboard.down("Enter")              # repeat from a held key must not press it
        p.evaluate("() => document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', repeat: true, bubbles: true, cancelable: true}))")
        n0 = p.evaluate("__next")
        p.keyboard.up("Enter")
        p.keyboard.press("Enter")
        p.keyboard.press("Enter")
        n1 = p.evaluate("__next")
        ok(f"{label}: Enter on the board goes on exactly once", n1 == 1, f"next calls={n1} (after first press {n0})")
        ev = evs(p)
        ok(f"{label}: one flip", sum(1 for e in ev if e[0] == "flipped") == 1, "")
        ok(f"{label}: no page errors", not p.errs, "; ".join(p.errs[:3]))
    finally:
        ctx.close()


def main():
    httpd = serve()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    with sync_playwright() as pw:
        env = Env(pw, base)
        only = os.environ.get("L13_ONLY")
        k = 0
        for path in ("css", "gl"):
            for ri, ride in enumerate(RIDES):
                run_case(env, path, ride, None, None, "mouse" if ri % 2 else "Enter")
                for mi in range(5):
                    mech = ROT[(ri + mi) % len(ROT)]
                    inp = ["mouse", "Enter", "dbl", "mouse", " ", "mouse"][(ri + 2 * mi) % 6]
                    k += 1
                    if only and str(k) not in only.split(","):
                        continue
                    run_case(env, path, ride, mi, mech, inp)
            keyboard_only(env, path, "comet" if path == "css" else "liner")
        for mi in range(5):
            run_case(env, "reduced", RIDES[mi], mi, ROT[mi], ["mouse", "Enter", "mouse", " ", "dbl"][mi])
        keyboard_only(env, "reduced", "mist")
        # Screenshot: a case hidden mid-flip, 30 s away, just after return (CSS path).
        ctx, p = env.page("css", "ferry")
        p.clock.run_for(1800)
        x, y = card_center(p)
        p.mouse.click(x, y)
        p.wait_for_timeout(700)
        p.evaluate("__sig('hideVis')")
        p.wait_for_timeout(600)
        p.clock.run_for(AWAY)
        p.screenshot(path=os.path.join(G0_OUT, "s7_css_held_midflip_390.png"))
        p.evaluate("__sig('showVis')")
        p.wait_for_timeout(2500)
        p.clock.run_for(6000)
        p.wait_for_timeout(1300)
        p.screenshot(path=os.path.join(G0_OUT, "s7_css_after_return_390.png"))
        ctx.close()
        env.b.close()
    httpd.shutdown()
    name = "check_results_before.json" if BEFORE else "check_results.json"
    with open(os.path.join(G0_OUT, name), "w") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print(f"\n{len(results)} checks, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
