#!/usr/bin/env python3
"""L24 check: entrance (s1, s2, s3) and home hold while hidden, act once, keyboard / screen-reader basics,
returning visitor, home with 0 / 1 / 40 journal entries. Headless Chrome; Three.js, fonts, Mailchimp blocked.

Clock: page.clock is installed and paused before the page loads, so the core's timers move only when the
check steps them; CSS animations run on the real document timeline, so "held" is judged over 30 s of clock
plus 400 ms of real time through Animation.currentTime (as test/core/hold_test.py does).
Hide signals: (a) dispatched visibilitychange with document.hidden overridden (30 s clock cases; headless
Chrome does not change visibility for tab switches or window minimise); (b) a REAL back/forward-cache round
trip (Chrome launched without --disable-back-forward-cache): the browser itself sends pagehide(persisted),
visibilitychange hidden, freeze, resume, visibilitychange visible, pageshow(persisted).

Usage: python3 loop/L24/check.py [--page loop/L24/index.html] [-v]    exit 1 on any failure
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
sys.path.insert(0, str(APP / "test"))
from full_flow import serve, page_for  # noqa: E402  (read only)
from playwright.sync_api import sync_playwright  # noqa: E402

FROZEN = "2026-11-16T22:00:00"
NEXT_NIGHT = "2026-11-17T22:30:00"
SIZES = ["320x568", "360x740", "390x844", "414x896", "844x390"]
GREETINGS = ["좋은 밤이에요. 오늘 밤도 여행할 준비 되셨나요?", "어서 오세요. 오늘 밤도 문이 열렸어요.",
             "여행자님, 오늘 밤도 무사히 도착하셨네요."]
STEP = 50  # clock grid (ms)

INIT = r"""
(() => {
  const L = window.__l24 = { shown: [], mount: {}, s3: {}, frame0: null, bf: [], hide: [] };
  const T = () => performance.now();
  const skipState = () => {
    const s = document.querySelector('section[data-screen=s1]:not(.g0-leaving) .s1-skip');
    if (!s) return { present: false, t: T() };
    const r = s.getBoundingClientRect();
    let op = 1;
    for (let e = s; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e); op *= parseFloat(cs.opacity);
      if (cs.visibility === 'hidden' || cs.display === 'none') op = 0;
    }
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return { present: true, text: s.textContent, op: Math.round(op * 100) / 100, w: r.width, h: r.height,
      inView: r.top >= 0 && r.bottom <= innerHeight + 0.5 && r.left >= 0 && r.right <= innerWidth + 0.5,
      hit: !!hit && (hit === s || s.contains(hit)), t: T() };
  };
  const lineAnim = () => {
    const ls = Array.from(document.querySelectorAll('section[data-screen=s1] .g0-line.g0-shown'));
    const l = ls[ls.length - 1];
    return l ? l.getAnimations().map(a => ({ t: a.currentTime, s: a.playState })) : [];
  };
  L.skipState = skipState; L.lineAnim = lineAnim;
  new MutationObserver(recs => {
    for (const r of recs) {
      if (r.type === 'childList') {
        r.addedNodes.forEach(n => {
          if (n.nodeType === 1 && n.matches && n.matches('section[data-screen]')) {
            const id = n.getAttribute('data-screen');
            (L.mount[id] = L.mount[id] || []).push(T());
            if (id === 's1' && !L.frame0) { L.sync0 = skipState(); requestAnimationFrame(() => { L.frame0 = skipState(); }); }
          }
        });
      } else {
        const n = r.target;
        if (r.attributeName === 'class' && n.classList.contains('g0-line') && n.classList.contains('g0-shown') && !n.__l24) {
          n.__l24 = 1; L.shown.push({ t: T(), text: n.textContent });
        }
        if (r.attributeName === 'data-s3') L.s3[n.getAttribute('data-s3')] = T();
      }
    }
  }).observe(document, { subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'data-s3'] });
  addEventListener('pagehide', e => { if (e.persisted) L.hide.push({ anim: lineAnim(), skip: skipState() }); }, true);
  addEventListener('pageshow', e => {
    if (!e.persisted) return;
    const rec = { sync: skipState(), anim: lineAnim() };   // before the core's own pageshow listener
    L.bf.push(rec);
    requestAnimationFrame(() => { rec.raf = skipState(); rec.rafAnim = lineAnim(); });
  }, true);
})();
"""

HIDE = "() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); document.dispatchEvent(new Event('visibilitychange')); }"
SHOW = "() => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); }"
NAVWRAP = """() => { if (!Gate0.__wrapped) { const g = Gate0.go; Gate0.go = function (id) { Gate0.__navs.push(id); return g.apply(this, arguments); }; Gate0.__wrapped = true; } Gate0.__navs = []; }"""
ANIMS = """(sel) => { const out = []; document.querySelectorAll(sel).forEach(e => e.getAnimations().forEach(a => out.push({
  n: a.animationName || a.transitionProperty || '?', t: a.currentTime, s: a.playState }))); return out; }"""
DESC = """(e) => { if (!e || e === document.body) return 'body'; const sec = e.closest('section[data-screen]');
  return (sec ? sec.getAttribute('data-screen') + ':' : '') + e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\\s+/).join('.') : '') + (e.textContent && e.textContent.trim().length < 30 ? '[' + e.textContent.trim() + ']' : ''); }"""

fails, oks = [], []


def check(c, msg):
    (oks if c else fails).append(msg)
    if not c or "-v" in sys.argv:
        print(("  ok   " if c else "  FAIL ") + msg, flush=True)
    return c


class Run:
    def __init__(self, p, url, size="390x844", clock=True, time=FROZEN, storage=None):
        w, h = map(int, size.split("x"))
        self.br = p.chromium.launch(executable_path="/usr/bin/google-chrome",
                                    ignore_default_args=["--disable-back-forward-cache"])
        kw = {"viewport": {"width": w, "height": h}, "locale": "ko-KR"}
        if storage:
            kw["storage_state"] = storage
        self.ctx = self.br.new_context(**kw)
        self.pg = self.ctx.new_page()
        self.errors = []
        self.pg.on("pageerror", lambda e: self.errors.append(str(e)))
        self.pg.route("https://**", lambda r: r.abort())
        self.url, self.clock = url, clock
        if clock:
            self.pg.clock.install(time=time)
            self.pg.clock.pause_at(time)
        self.pg.add_init_script(INIT)

    def load(self):
        self.pg.goto(self.url)
        self.pg.wait_for_function("window.Gate0 && Gate0.current && Gate0.current() === 's1'")
        self.pg.evaluate(NAVWRAP)

    def tick(self, ms):
        if self.clock:
            left = ms
            while left > 0:
                self.pg.clock.run_for(min(STEP, left))
                left -= STEP
        else:
            self.pg.wait_for_timeout(ms)

    def ev(self, js, arg=None):
        return self.pg.evaluate(js, arg) if arg is not None else self.pg.evaluate(js)

    def cur(self):
        return self.ev("Gate0.current()")

    def close(self):
        self.br.close()

    # arrival helpers ------------------------------------------------------
    def to_s2(self):
        self.tick(300)
        self.pg.click("section[data-screen=s1] .s1-skip")
        self.tick(STEP)

    def to_s3(self, settle=True):
        self.to_s2()
        self.tick(1000)
        self.pg.click("section[data-screen=s2]:not(.g0-leaving) .s2-enter")
        self.tick(600)
        if settle:
            self.wait_s3_ready()

    def wait_s3_ready(self, limit=15000):
        t = 0
        while t < limit and self.ev("(() => { const s = document.querySelector('section[data-screen=s3]:not(.g0-leaving)'); return s ? s.getAttribute('data-s3') : null; })()") != "ready":
            self.tick(100)
            t += 100
        self.tick(1300)  # the door's 1.2 s fade

    def to_home(self):
        self.tick(300)
        self.ev("Gate0.go('home')")
        self.tick(600)


# ---------------------------------------------------------------- 1. hold while hidden
def s1_timeline(p, url, hide_at=None, css_probe=False):
    """Run S1 to S2 on the paused clock; hide for 30 s at hide_at (ms after mount). Returns line times
    relative to mount, the s2 mount time, and (css_probe) the newest line's transition before / after."""
    r = Run(p, url)
    r.load()
    m0 = r.ev("__l24.mount.s1[0]")
    info = {}
    total = 0
    hidden = False
    while r.cur() == "s1" and total < 80000:
        if hide_at is not None and not hidden and total >= hide_at:
            r.pg.wait_for_timeout(120)  # let the newest line's transition get under way (real time)
            r.ev(HIDE)
            r.pg.wait_for_timeout(30)
            info["a"] = r.ev("__l24.lineAnim()")
            info["skipA"] = r.ev("__l24.skipState()")
            r.tick(30000)
            r.pg.wait_for_timeout(400)
            info["b"] = r.ev("__l24.lineAnim()")
            info["away"] = r.ev("Gate0.ui.away()")
            r.ev(SHOW)
            info["c"] = r.ev("__l24.lineAnim()")
            r.pg.wait_for_timeout(300)
            info["d"] = r.ev("__l24.lineAnim()")
            info["skipD"] = r.ev("__l24.skipState()")
            hidden = True
        r.tick(STEP)
        total += STEP
    left_at = total
    r.tick(1500)  # the core mounts s2 once s1 has faded out
    info["left"] = left_at
    info["lines"] = [round(x["t"] - m0) for x in r.ev("__l24.shown")]
    s2 = r.ev("__l24.mount.s2")
    info["s2"] = round(s2[0] - m0) if s2 else None
    info["errors"] = r.errors
    r.close()
    return info


def held(a, b, c, d, label, slack=25, short=False):
    """a: just after hide, b: after 30 s clock + 400 ms real, c: right after return, d: 300 ms real later."""
    if not a:
        check(False, f"{label}: an animation/transition was running when the page was hidden (none found)")
        return
    check(True, f"{label}: {len(a)} animation(s)/transition(s) running when hidden")
    ok_b = len(b) == len(a) and all(x["s"] == "paused" and abs((x["t"] or 0) - (y["t"] or 0)) <= slack for x, y in zip(b, a))
    check(ok_b, f"{label}: paused at the same progress through 30 s clock + 400 ms real ({a} -> {b})")
    ok_d = len(d) > 0 and all(x["s"] in ("running", "finished") for x in d) and \
        any((x["t"] or 0) - (y["t"] or 0) >= (20 if short else 150) for x, y in zip(d, c)) and \
        all(abs((x["t"] or 0) - (y["t"] or 0)) <= slack for x, y in zip(c, b))
    check(ok_d, f"{label}: plays on from the held point after the return ({c} -> {d})")


def test_s1_hold(p, url):
    print("[1] s1: hidden 30 s at three moments", flush=True)
    base = s1_timeline(p, url)
    n = len(base["lines"])
    check(n == 10, f"s1 baseline: 10 lines shown ({n}), s2 at {base['s2']} ms; lines at {base['lines']}")
    t = 1200
    exp = []
    for i, k in enumerate([3, 3, 2, 2]):
        for j in range(k):
            if i > 0 and j == 0:
                t += 1500
            exp.append(t)
            t += 2300
    check(all(abs(a - b) <= STEP for a, b in zip(base["lines"], exp)), f"s1 baseline matches FIRST_DELAY/LINE_GAP/STANZA_GAP ({exp})")
    moments = [("before line 1", 600), ("mid-fade of line 4", base["lines"][3] + STEP), ("final hold", base["lines"][-1] + 4000)]
    for name, at in moments:
        info = s1_timeline(p, url, hide_at=at, css_probe=True)
        lab = f"s1 hidden at {at} ms ({name})"
        shift = [(x - b) for x, b in zip(info["lines"], base["lines"])]
        want = [0 if b < at else 30000 for b in base["lines"]]
        check(len(info["lines"]) == n and all(abs(s - w) <= STEP for s, w in zip(shift, want)),
              f"{lab}: line offsets = baseline (+30000 after the hide) shift={shift}")
        check(info["s2"] is not None and abs(info["s2"] - base["s2"] - 30000) <= STEP,
              f"{lab}: hand-off to s2 at baseline+30000 ({info['s2']} vs {base['s2']})")
        check(info.get("away") is True, f"{lab}: core away() true while hidden")
        sk = info.get("skipA") or {}
        check(sk.get("present") and sk.get("op", 0) > 0.3 and sk.get("hit"), f"{lab}: 건너뛰기 present and tappable while hidden/after ({sk})")
        if name.startswith("mid-fade"):
            held(info["a"], info["b"], info["c"], info["d"], f"{lab}: line 4 fade")
        check(not info["errors"], f"{lab}: no page errors {info['errors'][:2]}")


def test_entrance_holds(p, url):
    print("[1] s2, s3, home hidden mid-entrance", flush=True)

    def cycle(r, sel, label, wait=150, pre_hidden=False):
        if wait:
            r.pg.wait_for_timeout(wait)
        if not pre_hidden:
            r.ev(HIDE)
        r.pg.wait_for_timeout(20)
        a = r.ev(ANIMS, sel)
        keep = [i for i, x in enumerate(a) if x["s"] in ("running", "paused")]  # finished ones say nothing
        r.tick(30000)
        r.pg.wait_for_timeout(400)
        b = r.ev(ANIMS, sel)
        check(r.ev("Gate0.ui.away()") is True, f"{label}: away() true")
        r.ev(SHOW)
        c = r.ev(ANIMS, sel)
        r.pg.wait_for_timeout(300 if wait else 60)
        d = r.ev(ANIMS, sel)
        pick = lambda xs: [xs[i] for i in keep if i < len(xs)]
        held(pick(a), pick(b), pick(c), pick(d), label, short=not wait)

    # s2: the section's entrance fade (greeting + button) after a skip
    r = Run(p, url)
    r.load()
    r.tick(300)
    r.pg.click("section[data-screen=s1] .s1-skip")
    r.tick(2 * STEP)  # double rAF -> g0-entering removed -> fade runs
    cycle(r, "section[data-screen=s2]", "s2 entrance fade")
    check(not r.errors, f"s2 hold: no page errors {r.errors[:2]}")
    r.close()

    # s3: baseline readiness, then hidden during "마지막 출발 안내입니다." fade-in, and after ready (lights/door)
    r = Run(p, url)
    r.load()
    r.to_s3(settle=False)
    m = r.ev("__l24.mount.s3[0]")
    r.wait_s3_ready()
    base_ready = round(r.ev("__l24.s3.ready") - m)
    base_sign = round(r.ev("__l24.s3.sign") - m)
    r.close()
    r = Run(p, url)
    r.load()
    r.to_s3(settle=False)
    m = r.ev("__l24.mount.s3[0]")
    r.tick(900)  # mid flap: step the clock until a 160 ms flap is caught running, then hide in the same task
    caught = False
    for _ in range(60):
        r.pg.clock.run_for(10)
        caught = r.ev("""() => { const run = Array.from(document.querySelectorAll('section[data-screen=s3] .s3-flap')).some(f =>
            f.getAnimations().some(a => a.playState === 'running' && a.currentTime < 110));
          if (run) { %s }
          return run; }""" % HIDE[6:].strip("{} "))
        if caught:
            break
    check(caught, "s3 sign flaps: a flap caught running before the hide")
    cycle(r, "section[data-screen=s3] .s3-flap", "s3 sign flaps (160 ms each)", wait=0, pre_hidden=True)
    while r.ev("__l24.s3.sign") is None:
        r.tick(STEP)
    r.tick(700 + STEP)
    cycle(r, "section[data-screen=s3] .s3-say", "s3 '마지막 출발 안내입니다.' fade")
    r.wait_s3_ready()
    ready = round(r.ev("__l24.s3.ready") - m)
    sign = round(r.ev("__l24.s3.sign") - m)
    check(abs(sign - base_sign - 30000) <= 2 * STEP and abs(ready - base_ready - 60000) <= 2 * STEP,
          f"s3 timeline: sign {sign} (base {base_sign} +30000), door ready {ready} (base {base_ready} +60000)")
    cycle(r, "section[data-screen=s3] .s3-lights i, section[data-screen=s3] .s3-door", "s3 lights + door glow")
    check(not r.errors, f"s3 hold: no page errors {r.errors[:2]}")
    r.close()

    # home: its entrance fade
    r = Run(p, url)
    r.load()
    r.tick(300)
    r.ev("Gate0.go('home')")
    t = 0
    while not r.ev("!!document.querySelector('section[data-screen=home]')") and t < 2000:
        r.tick(STEP)
        t += STEP
    r.tick(2 * STEP)
    cycle(r, "section[data-screen=home]", "home entrance fade")
    check(not r.errors, f"home hold: no page errors {r.errors[:2]}")
    r.close()


def test_bfcache(p, url):
    print("[1/2] s1 first frame and a real back/forward-cache restore", flush=True)
    for size in ("390x844", "320x568", "844x390"):
        r = Run(p, url, size=size, clock=False)
        r.load()
        r.pg.wait_for_function("__l24.frame0")
        f0, s0 = r.ev("__l24.frame0"), r.ev("__l24.sync0")
        check(s0.get("present") and f0.get("present") and f0["op"] > 0.3 and f0["hit"] and f0["inView"] and f0["text"] == "건너뛰기",
              f"{size}: 건너뛰기 present at mount and visible + tappable on the first frame ({f0})")
        if size != "390x844":
            r.close()
            continue
        r.pg.wait_for_function("document.querySelectorAll('section[data-screen=s1] .g0-line.g0-shown').length >= 1", timeout=5000)
        r.pg.wait_for_timeout(250)
        r.pg.goto(url.rsplit("/", 1)[0] + "/result.md")
        r.pg.wait_for_timeout(2000)
        r.pg.go_back(wait_until="commit")
        r.pg.wait_for_function("__l24.bf.length >= 1 && __l24.bf[0].raf", timeout=5000)
        bf, hide = r.ev("__l24.bf[0]"), r.ev("__l24.hide[0]")
        check(r.cur() == "s1", f"bfcache: restored on s1 (pageshow persisted: {len(r.ev('__l24.bf'))})")
        check(bf["sync"]["present"] and bf["raf"]["present"] and bf["raf"]["op"] > 0.3 and bf["raf"]["hit"],
              f"bfcache: 건너뛰기 visible + tappable at pageshow and on the first frame after ({bf['raf']})")
        a, b = (hide or {}).get("anim") or [], bf["anim"]
        ok = a and len(a) == len(b) and all(abs((x["t"] or 0) - (y["t"] or 0)) <= 60 for x, y in zip(a, b))
        check(bool(ok), f"bfcache: line fade did not move during 2 s in the cache (pagehide {a} -> pageshow {b})")
        r.pg.wait_for_timeout(300)
        r.pg.click("section[data-screen=s1] .s1-skip")
        r.pg.wait_for_timeout(200)
        check(r.cur() == "s2", f"bfcache: tap on 건너뛰기 after restore goes to s2 ({r.cur()})")
        check(not r.errors, f"bfcache: no page errors {r.errors[:2]}")
        r.close()


# ---------------------------------------------------------------- 2. single action
CONTROLS = [
    ("s1", "건너뛰기", "section[data-screen=s1] .s1-skip", ["s2"], "s2", lambda r: r.tick(300)),
    ("s2", "입장하기", "section[data-screen=s2]:not(.g0-leaving) .s2-enter", ["s3"], "s3", lambda r: (r.to_s2(), r.tick(1000))),
    ("s3", "문 열기", "section[data-screen=s3]:not(.g0-leaving) .s3-door", ["s4"], "s4", lambda r: r.to_s3()),
    ("home", "오늘 밤의 여행", "section[data-screen=home]:not(.g0-leaving) .home__trip", ["s4"], "s4", lambda r: r.to_home()),
    ("home", "나의 여정 기록", "section[data-screen=home]:not(.g0-leaving) .home__more .g0-btn >> nth=0", ["universe"], "universe", lambda r: r.to_home()),
    ("home", "미래의 나", "section[data-screen=home]:not(.g0-leaving) .home__more .g0-btn >> nth=1", ["profile"], "profile", lambda r: r.to_home()),
]


def focus_by_tab(r, sel, limit=8):
    for _ in range(limit):
        r.pg.keyboard.press("Tab")
        r.tick(STEP)
        if r.pg.locator(sel).evaluate("e => e === document.activeElement"):
            return True
    return False


def test_single_action(p, url):
    print("[2] single action: double tap, tap during the transition, held Enter / Space, two clicks in one task", flush=True)
    for scr, name, sel, want, dest, arrive in CONTROLS:
        for mode in ("dblclick", "tap+300ms", "held Enter", "held Space", "2 clicks 1 task"):
            r = Run(p, url)
            r.load()
            arrive(r)
            if scr == "home" and name == "오늘 밤의 여행":
                r.ev("Gate0.session.night = 'heavy'")
            r.ev(NAVWRAP)
            loc = r.pg.locator(sel)
            if mode == "dblclick":
                loc.dblclick()
            elif mode == "tap+300ms":
                box = loc.bounding_box()
                x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                r.pg.mouse.click(x, y)
                r.tick(300)
                r.pg.wait_for_timeout(20)
                r.pg.mouse.click(x, y)
            elif mode.startswith("held"):
                k = mode.split()[1]
                k = " " if k == "Space" else k
                if not focus_by_tab(r, sel):
                    check(False, f"{scr} {name} {mode}: reached by Tab")
                    r.close()
                    continue
                r.pg.keyboard.down(k)
                for _ in range(6):
                    r.tick(40)
                    r.pg.keyboard.down(k)  # Playwright sends repeat=true for a key already down
                r.pg.keyboard.up(k)
            else:
                loc.evaluate("b => { b.click(); b.click(); }")
            r.tick(3000)
            navs = r.ev("Gate0.__navs")
            cur = r.cur()
            extra = ""
            if name == "오늘 밤의 여행":
                extra_ok = r.ev("Gate0.session.night") is None
                extra = f", session reset {extra_ok}"
            else:
                extra_ok = True
            check(navs == want and cur == dest and extra_ok and not r.errors,
                  f"{scr} {name} {mode}: one navigation {navs} -> now {cur}{extra}{' errors ' + str(r.errors[:1]) if r.errors else ''}")
            r.close()


def test_skip_vs_enter(p, url):
    print("[2] 건너뛰기 never sits over 입장하기 (s2 mounts at once after a skip)", flush=True)
    for size in SIZES:
        r = Run(p, url, size=size)
        r.load()
        r.tick(300)
        a = r.pg.locator("section[data-screen=s1] .s1-skip").bounding_box()
        r.pg.click("section[data-screen=s1] .s1-skip")
        r.tick(1500)
        b = r.pg.locator("section[data-screen=s2] .s2-enter").bounding_box()
        over = not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])
        check(not over, f"{size}: skip {tuple(round(v) for v in a.values())} vs 입장하기 {tuple(round(v) for v in b.values())} no overlap")
        r.close()


# ---------------------------------------------------------------- 3. keyboard and screen readers
RING = "(e) => { const cs = getComputedStyle(e); return cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0; }"


def tab_walk(r, scr, expect):
    stops, rings, inside = [], [], True
    first = None
    for _ in range(len(expect) * 2 + 3):
        r.pg.keyboard.press("Tab")
        r.tick(STEP)
        d = r.ev(f"({DESC})(document.activeElement)")
        if d == "body":
            if stops:
                break
            continue
        if d == first:
            break
        if first is None:
            first = d
        stops.append(d)
        rings.append(r.ev(f"({RING})(document.activeElement)"))
        inside = inside and d.startswith(scr + ":")
    names = [re.sub(r".*\[(.*)\]$", r"\1", s) for s in stops]
    check(names == expect, f"{scr}: Tab order {names} (expected {expect})")
    check(inside, f"{scr}: every Tab stop inside the current screen")
    check(all(rings) and len(rings) == len(expect), f"{scr}: focus ring after Tab on every stop {rings}")
    if expect:
        tops = r.ev("""(scr) => Array.from(document.querySelectorAll('section[data-screen=' + scr + ']:not(.g0-leaving) button')).filter(b => !b.closest('[aria-hidden=true]') && b.tabIndex >= 0).map(b => { const q = b.getBoundingClientRect(); return [q.top, q.left]; })""", scr)
        vis = all((tops[i][0] < tops[i + 1][0] - 1) or (abs(tops[i][0] - tops[i + 1][0]) <= 1 and tops[i][1] < tops[i + 1][1]) for i in range(len(tops) - 1))
        check(vis, f"{scr}: Tab order follows the visual order (top, left: {[[round(v) for v in t] for t in tops]})")


def pointer_quiet(r, sel, label):
    box = r.pg.locator(sel).bounding_box()
    r.pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    r.pg.mouse.down()
    r.pg.mouse.move(2, 2)
    r.pg.mouse.up()  # released elsewhere: no click, but the button took focus
    r.tick(STEP)
    focused = r.pg.locator(sel).evaluate("e => e === document.activeElement")
    ring = r.pg.locator(sel).evaluate(RING)
    check(focused and not ring, f"{label}: focused by a press with no key -> no ring (focused {focused}, ring {ring})")
    r.pg.keyboard.press("Shift+Tab")
    r.tick(STEP)
    r.pg.keyboard.press("Tab")
    r.tick(STEP)
    back = r.pg.locator(sel).evaluate("e => e === document.activeElement")
    ring2 = r.pg.locator(sel).evaluate(RING)
    check(back and ring2, f"{label}: after Shift+Tab, Tab -> ring shows (focused {back}, ring {ring2})")


def said(r, scr):
    return [x for x in r.ev("Gate0._a11y.log") if x["screen"] == scr and x["text"]]


def test_keyboard_sr(p, url):
    print("[3] Tab walks, focus rings, announcements, names, decoration", flush=True)
    r = Run(p, url)
    r.load()
    r.tick(300)
    tab_walk(r, "s1", ["건너뛰기"])
    pointer_quiet(r, "section[data-screen=s1] .s1-skip", "s1 건너뛰기")
    check(r.ev("document.querySelectorAll('section[data-screen=s1] [aria-live]').length") == 0, "s1: no screen-owned aria-live")
    # s2 by keyboard
    r.pg.locator("section[data-screen=s1] .s1-skip").focus()
    r.pg.keyboard.press("Enter")
    r.tick(1000)
    check(r.cur() == "s2", "s1 -> s2 by Enter")
    s2said = said(r, "s2")
    greet = r.ev("document.querySelector('section[data-screen=s2] .s2-greet').textContent")
    check(greet in GREETINGS, f"s2: greeting is one of her three ({greet})")
    check(len(s2said) == 1 and s2said[0]["text"] == greet, f"s2: greeting announced once ({s2said})")
    check(r.ev("document.querySelectorAll('section[data-screen=s2] [aria-live]').length") == 0, "s2: no screen-owned aria-live")
    tab_walk(r, "s2", ["입장하기"])
    pointer_quiet(r, "section[data-screen=s2] .s2-enter", "s2 입장하기")
    r.pg.locator("section[data-screen=s2] .s2-enter").focus()
    r.pg.keyboard.press("Enter")
    r.tick(600)
    check(r.cur() == "s3", "s2 -> s3 by Enter")
    r.tick(1000)
    hid = r.ev("""() => Array.from(document.querySelectorAll('section[data-screen=s3] .s3-say')).map(p => ({ op: getComputedStyle(p).opacity, hidden: !!p.closest('[aria-hidden=true]') }))""")
    check(all(h["hidden"] for h in hid if float(h["op"]) < 0.05), f"s3: lines not yet shown are hidden from screen readers {hid}")
    check(r.ev("""() => { const s = document.querySelector('section[data-screen=s3]'); return ['.s3-row', '.s3-lights'].every(q => Array.from(s.querySelectorAll(q)).every(e => e.getAttribute('aria-hidden') === 'true')) && Array.from(s.querySelectorAll('.s3-flap')).every(f => !!f.closest('[aria-hidden=true]')); }"""),
          "s3: board rows, flaps and runway lights are aria-hidden")
    check(r.ev("document.querySelector('section[data-screen=s3] .s3-sign').getAttribute('aria-label')") == "GATE 0 TERMINAL", "s3: sign labelled GATE 0 TERMINAL")
    tab_walk(r, "s3", [])  # before the door is there
    r.wait_s3_ready()
    hid = r.ev("""() => Array.from(document.querySelectorAll('section[data-screen=s3] .s3-say')).map(p => !!p.closest('[aria-hidden=true]'))""")
    check(hid == [False, False], f"s3: both lines readable once shown {hid}")
    s3said = said(r, "s3")
    check(len(s3said) == 1 and s3said[0]["text"] == "GATE 0 TERMINAL", f"s3: sign announced once ({s3said})")
    check(r.ev("document.querySelectorAll('section[data-screen=s3] [aria-live]').length") == 0, "s3: no screen-owned aria-live")
    tab_walk(r, "s3", ["문 열기"])
    pointer_quiet(r, "section[data-screen=s3] .s3-door", "s3 문 열기")
    check(not r.errors, f"keyboard s1-s3: no page errors {r.errors[:2]}")
    r.close()
    # home
    r = Run(p, url)
    r.load()
    r.to_home()
    r.tick(400)
    hs = said(r, "home")
    check(len(hs) == 1 and hs[0]["text"] == "Gate 0", f"home: announced once ({hs})")
    tab_walk(r, "home", ["오늘 밤의 여행", "나의 여정 기록", "미래의 나"])
    pointer_quiet(r, "section[data-screen=home] .home__trip", "home 오늘 밤의 여행")
    snap = r.pg.locator("section[data-screen=home]").aria_snapshot()
    check(all(f'button "{n}"' in snap for n in ("오늘 밤의 여행", "나의 여정 기록", "미래의 나")) and "·" not in snap,
          f"home: buttons named, dot hidden ({snap.strip().splitlines()})")
    check(r.ev("document.querySelectorAll('section[data-screen=home] [aria-live]').length") == 0, "home: no screen-owned aria-live")
    check(not r.errors, f"keyboard home: no page errors {r.errors[:2]}")
    r.close()


# ---------------------------------------------------------------- 4. returning visitor, home with journals
def entry(i, day):
    return {"date": day, "night": ["plain", "hopeful", "heavy", "wish"][i % 4], "wishCategory": None,
            "ride": ["train", "ferry", "comet", "liner", "mist", "elevator"][i % 6], "summary": "오늘 회의에서 했던 말이",
            "action": "물 한 잔 마시기", "actionDone": False, "affirmation": "괜찮아요."}


def test_returning(p, url):
    print("[4] returning visitor (same night, next night) and home with 0 / 1 / 40 entries", flush=True)
    r = Run(p, url)
    r.load()
    r.ev("""() => { Gate0.store.set('journal', [%s]); Gate0.store.set('profile', {name: '하나', year: '2030', identity: 'x', answers: ['a','b','c','d','e'], createdAt: 1}); }""" % json.dumps(entry(0, "2026-11-16"), ensure_ascii=False))
    r.ev("() => { Gate0.go('s5'); Gate0.session.night = 'heavy'; Gate0.session.text = 'abc'; Gate0.session.ride = 'comet'; }")
    r.tick(1500)
    blank = None
    for label in ("reload, same night", "reload again"):
        r.pg.reload()
        r.pg.wait_for_function("window.Gate0 && Gate0.current && Gate0.current() === 's1'")
        st = r.ev("""() => ({ cur: Gate0.current(), screens: Array.from(document.querySelectorAll('[data-g0-screens] > section')).map(s => s.getAttribute('data-screen')),
            session: Gate0.session, ss: sessionStorage.length, journal: Gate0.store.get('journal', []).length, skip: !!document.querySelector('section[data-screen=s1] .s1-skip') })""")
        blank = blank or {"night": None, "wishCategory": None, "text": "", "ride": None, "affirmation": None, "futureNote": None,
                          "action": None, "actionAccepted": False, "email": None}
        check(st["cur"] == "s1" and st["screens"] == ["s1"] and st["session"] == blank and st["ss"] == 0 and st["journal"] == 1 and st["skip"],
              f"{label}: opens on s1 only, blank session, no sessionStorage, journal kept ({st})")
    storage = r.ctx.storage_state()
    r.close()
    r = Run(p, url, time=NEXT_NIGHT, storage=storage)
    r.load()
    st = r.ev("() => ({ cur: Gate0.current(), session: Gate0.session, journal: Gate0.store.get('journal', []).length, date: new Date().toISOString() })")
    check(st["cur"] == "s1" and st["session"] == blank and st["journal"] == 1, f"next night: opens on s1 with a blank session ({st})")
    r.tick(300)
    r.pg.click("section[data-screen=s1] .s1-skip")
    r.tick(1000)
    check(r.cur() == "s2" and r.ev("document.querySelector('section[data-screen=s2] .s2-greet').textContent") in GREETINGS, "next night: s2 greets with one of her three")
    check(not r.errors, f"returning: no page errors {r.errors[:2]}")
    r.close()

    for n in (0, 1, 40):
        for size in ("320x568", "390x844", "844x390"):
            r = Run(p, url, size=size)
            r.load()
            js = json.dumps([entry(i, "2026-%02d-%02d" % (10 + i // 28, 1 + i % 28)) for i in range(n)], ensure_ascii=False)
            r.ev(f"() => Gate0.store.set('journal', {js})")
            r.pg.reload()
            r.pg.wait_for_function("window.Gate0 && Gate0.current && Gate0.current() === 's1'")
            r.ev(NAVWRAP)
            r.to_home()
            r.tick(800)
            st = r.ev("""() => { const s = document.querySelector('section[data-screen=home]:not(.g0-leaving)');
                const bs = Array.from(s.querySelectorAll('button')).map(b => { const q = b.getBoundingClientRect();
                  return { t: b.textContent, ok: q.width >= 44 && q.height >= 44 && q.left >= 0 && q.right <= innerWidth && q.top >= 0 && q.bottom <= innerHeight }; });
                return { bs, sx: document.documentElement.scrollWidth <= innerWidth, secx: s.scrollWidth <= s.clientWidth, j: Gate0.store.get('journal', []).length }; }""")
            okb = [b["t"] for b in st["bs"]] == ["오늘 밤의 여행", "나의 여정 기록", "미래의 나"] and all(b["ok"] for b in st["bs"])
            check(okb and st["sx"] and st["secx"] and st["j"] == n, f"home with {n} entries at {size}: three ways on, on screen, >=44px, no sideways scroll ({st})")
            if size == "390x844":
                r.pg.locator("section[data-screen=home] .home__more .g0-btn").first.click()
                r.tick(2000)
                check(r.cur() == "universe" and r.ev("Gate0.__navs") == ["home", "universe"], f"home with {n} entries: 나의 여정 기록 opens My Universe once ({r.ev('Gate0.__navs')})")
            check(not r.errors, f"home {n} {size}: no page errors {r.errors[:2]}")
            r.close()


SRC = {"dir": APP / "src" / "screens", "suffix": ".js"}


REPEAT = """(b) => { const out = {}; for (const [k, rep] of [['Enter', true], [' ', true], ['Enter', false], [' ', false]]) {
  const e = new KeyboardEvent('keydown', { key: k, repeat: rep, bubbles: true, cancelable: true }); b.dispatchEvent(e);
  out[(k === ' ' ? 'Space' : k) + (rep ? '-repeat' : '')] = e.defaultPrevented; } return out; }"""


def test_repeat_keys(p, url):
    print("[2] a key-repeat keydown on each control is cancelled (a held key cannot press again)", flush=True)
    def one(r, sel, label):
        got = r.pg.locator(sel).evaluate(REPEAT)
        check(got == {"Enter-repeat": True, "Space-repeat": True, "Enter": False, "Space": False},
              f"{label}: repeat keydown cancelled, first press left alone ({got})")
    r = Run(p, url)
    r.load()
    r.tick(300)
    one(r, CONTROLS[0][2], "s1 건너뛰기")
    r.pg.click(CONTROLS[0][2])
    r.tick(1000)
    one(r, CONTROLS[1][2], "s2 입장하기")
    r.pg.click(CONTROLS[1][2])
    r.tick(600)
    r.wait_s3_ready()
    one(r, CONTROLS[2][2], "s3 문 열기")
    r.ev("Gate0.go('home')")
    r.tick(1500)
    for c in CONTROLS[3:]:
        one(r, c[2], "home " + c[1])
    check(r.cur() == "home" and not r.errors, f"repeat probes: no navigation, no errors ({r.cur()}, {r.errors[:1]})")
    r.close()


def test_leave_hide(p, url):
    print("[1] hidden during the leave fade: the next screen mounts only after the return, once", flush=True)
    note = "(the faked clock also fires rAF while 'hidden', which a real hidden tab would not)"
    # baseline: s3 mount -> sign
    r = Run(p, url)
    r.load()
    r.to_s3(settle=False)
    m = r.ev("__l24.mount.s3[0]")
    while r.ev("__l24.s3.sign") is None:
        r.tick(STEP)
    base_sign = round(r.ev("__l24.s3.sign") - m)
    r.close()
    for label, arrive, sel, nxt in (
            ("입장하기 -> s3", lambda r: (r.to_s2(), r.tick(1000)), CONTROLS[1][2], "s3"),
            ("Gate0.go('home') -> home", lambda r: r.tick(300), None, "home"),
            ("문 열기 -> s4 (s4 not in scope: measured only)", lambda r: r.to_s3(), CONTROLS[2][2], "s4"),
            ("오늘 밤의 여행 -> s4 (measured only)", lambda r: r.to_home(), CONTROLS[3][2], "s4")):
        r = Run(p, url)
        r.load()
        arrive(r)
        if sel:
            r.pg.click(sel)
        else:
            r.ev("Gate0.go('home')")
        r.tick(200)
        r.ev(HIDE)
        r.tick(30000)
        r.pg.wait_for_timeout(400)
        q = "section[data-screen=%s]:not(.g0-leaving)" % nxt
        a = r.ev(ANIMS, q)
        st = r.ev("(q) => { const s = document.querySelector(q); return s ? { s3: s.getAttribute('data-s3'), flaps: s.querySelectorAll('.s3-flap').length, op: getComputedStyle(s).opacity } : null; }", q)
        r.ev(SHOW)
        back_at = r.ev("performance.now()")
        r.pg.wait_for_timeout(300)
        b = r.ev(ANIMS, q)
        if nxt == "s4":
            print(f"  info {label}: while hidden 30 s: {a} {st}; 300 ms after return: {b} {note}", flush=True)
            r.close()
            continue
        # L29: since L25 the core holds the leave fade while away, so the next screen mounts only after the
        # return, once (was: "mounts while away, its fade paused near 0").
        check(st is None and not a, f"{label}: not mounted while away through 30 s + 400 ms ({a}, {st}) {note}")
        t = 0
        while not r.ev("(q) => !!document.querySelector(q)", q) and t < 3000:
            r.tick(STEP)
            t += STEP
        mount_at = r.ev(f"(__l24.mount['{nxt}'] || [null])[0]")
        r.tick(STEP)
        a0 = [x for x in r.ev(ANIMS, q) if x["n"] == "opacity"]
        r.pg.wait_for_timeout(300)
        b = r.ev(ANIMS, q)
        sb = [x for x in b if x["n"] == "opacity"]
        check(r.ev(f"(__l24.mount['{nxt}'] || []).length") == 1 and mount_at is not None and mount_at >= back_at
              and a0 and all(x["s"] == "running" and (x["t"] or 0) <= 40 for x in a0)
              and all(x["s"] in ("running", "finished") and (x["t"] or 0) >= 150 for x in sb),
              f"{label}: mounts only after the return, once ({t} ms of clock after it), its fade then plays from the start ({a0} -> {b})")
        if nxt == "s3":
            check(st is None, f"{label}: no sign step and no flap while away (s3 not mounted: {st})")
            while r.ev("__l24.s3.sign") is None:
                r.tick(STEP)
            got = round(r.ev("__l24.s3.sign") - mount_at)  # L29: from its (post-return) mount, as the baseline
            check(abs(got - base_sign) <= 2 * STEP, f"{label}: sign lights {got} ms after its mount (baseline mount->sign {base_sign})")
        check(not r.errors, f"{label}: no page errors {r.errors[:2]}")
        r.close()


def test_no_private_listeners():
    print("[1] no private lifecycle listeners in the four screens", flush=True)
    pat = re.compile(r"visibilitychange|pagehide|pageshow|\"freeze\"|\"resume\"|addEventListener\(\"focus\"|document\.hidden")
    for f in ("s1", "s2", "s3", "home"):
        src = (SRC["dir"] / f"{f}{SRC['suffix']}").read_text(encoding="utf-8")
        hits = pat.findall(src)
        check(not hits, f"{f}.js: no lifecycle listeners ({hits})")
        check("ui.hold(root)" in src, f"{f}.js: ui.hold(root) in mount")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default=str(HERE / "index.html"))
    ap.add_argument("--only", default="")
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--src", default="", help="screen sources to grep (loop/L24/before for the .before copies)")
    a = ap.parse_args()
    if a.src:
        SRC["dir"] = Path(a.src).resolve()
        SRC["suffix"] = ".js.before" if list(SRC["dir"].glob("*.js.before")) else ".js"
    root, url, data, _ = page_for(a.page)
    httpd = serve(root, (url, data))
    full = f"http://127.0.0.1:{httpd.server_address[1]}{url}"
    only = set(a.only.split(",")) if a.only else None
    tests = [("listeners", lambda p: test_no_private_listeners()), ("s1hold", lambda p: test_s1_hold(p, full)),
             ("holds", lambda p: test_entrance_holds(p, full)), ("bfcache", lambda p: test_bfcache(p, full)),
             ("leavehide", lambda p: test_leave_hide(p, full)),
             ("single", lambda p: test_single_action(p, full)), ("repeat", lambda p: test_repeat_keys(p, full)), ("skipenter", lambda p: test_skip_vs_enter(p, full)),
             ("keys", lambda p: test_keyboard_sr(p, full)), ("returning", lambda p: test_returning(p, full))]
    with sync_playwright() as p:
        for name, fn in tests:
            if only and name not in only:
                continue
            before = len(fails)
            try:
                fn(p)
            except Exception as e:  # a crash is a failure, not a pass
                check(False, f"{name}: crashed: {type(e).__name__}: {str(e)[:300]}")
            print(f"  -> {name}: {len(fails) - before} failed", flush=True)
    httpd.shutdown()
    print(f"L24 check ({Path(a.page).name}): {len(oks)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
