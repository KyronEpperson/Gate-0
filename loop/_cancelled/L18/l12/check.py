#!/usr/bin/env python3
"""L12 check: screen-change focus, announcements and tab order, keyboard only, in headless Chrome.

Builds loop/L12/index.html (build.py --out), wraps it in a temporary shell, serves the app folder on its own
port. The page clock is frozen and advanced (as in test/full_flow.py), so the 33 s monologue and the
22-34 s wormhole cost no real time. Three.js, fonts and Mailchimp are blocked.

Keyboard pass (one browser context, storage kept): four nights, each from a fresh load of the page:
  s1 -> s2 -> s3 -> s4 -> s5 -> [s6] -> s7 -> s8 -> s9 -> home, driven ONLY by real key presses
  (Tab, Shift+Tab, Enter, Space, typing). Night 1 lets S1's monologue play to the end (every line must be
  said once, in order, nothing else); nights 2-4 leave S1 with 건너뛰기 (Enter / Space / Enter).
  Night 1 skips S6 with the keyboard, night 4 (wish, still no profile) fills S6 with the keyboard.
Per screen it records: what has focus after the screen appears, the forward tab order (Tab until a
repeat), one Shift+Tab, and what the live region said. It checks:
  - the screens container has no aria-live; one announcer exists (polite, atomic) outside it
  - on a screen change focus is on the new screen's heading (if any) or the section, unless the screen
    focused its own control (s5 categories, s6 fields); on boot (s1) focus is not moved
  - a programmatically focused heading/section shows no outline (computed outline-style none)
  - the page and the section are not scrolled by the focus move
  - each screen change is spoken once: focus on a heading, or exactly one live-region "enter" line
  - every announcement is text present on the screen at that moment (her words, nothing new)
  - no Tab stop is ever outside the current screen; leaving screens are inert + aria-hidden
  - lines pending in a screen's reveal are aria-hidden; S1's lines are said once each
Pointer pass (fresh context): night 1 with mouse clicks only; no element that gets focus without a key
press shows an outline. Plus a no-steal check: a text field being typed in during a screen change keeps
focus.
Exit 1 on any failure. Writes loop/L12/walk.json and screenshots to loop/L12/shots/.
Usage: python3 loop/L12/check.py [--page built_fragment.html]
"""
import functools
import http.server
import json
import subprocess
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent.parent  # L18 copy
SHOTS = HERE / "shots"
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
FROZEN = "2026-11-12T22:00:00"
SHELL = ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
         '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
         '{frag}\n</head><body></body></html>\n')
HEAVY_TEXT = "오늘 회의에서 했던 말이 계속 마음에 걸려요."
WISH_TEXT = "그 사람과 다시 편하게 웃으며 이야기하고 싶어요."
NAV_SKIP = {"카드 저장·공유", "배경화면 받기", "받기", "닫기", "파일로 저장", "이전"}

fails, passes = [], 0


def check(cond, msg):
    global passes
    if cond:
        passes += 1
    else:
        fails.append(msg)
        print("  FAIL " + msg, flush=True)


INIT = r"""(() => {
  window.__said = []; window.__focus = []; window.__keyDown = false;
  const desc = e => {
    if (!e || e === document.body || e === document.documentElement) return 'BODY';
    const scr = e.closest && e.closest('[data-screen]');
    const where = scr ? scr.getAttribute('data-screen') : 'outside';
    let d = e.tagName.toLowerCase();
    if (e.matches('section[data-screen]')) d = 'section';
    if (e.id) d += '#' + e.id;
    if (e.getAttribute('role')) d += '[role=' + e.getAttribute('role') + ']';
    if (e.dataset && e.dataset.night) d += '[' + e.dataset.night + ']';
    if (e.type === 'checkbox') d += '[checkbox]';
    const t = (e.matches('section[data-screen]') ? '' : (e.getAttribute('aria-label') || e.textContent || '')).trim().replace(/\s+/g, ' ').slice(0, 18);
    return where + ':' + d + (t ? ' "' + t + '"' : '');
  };
  window.__desc = desc;
  addEventListener('keydown', () => { window.__keyDown = true; }, true);
  window.addEventListener('focusin', ev => {   // bubble phase on window: after the app's own listeners
    const e = ev.target, cs = getComputedStyle(e);
    window.__focus.push({ d: desc(e), byKey: window.__keyNav === true, fv: e.matches(':focus-visible'),
      outline: cs.outlineStyle === 'none' || parseFloat(cs.outlineWidth) === 0 ? 'none' : cs.outlineStyle + ' ' + cs.outlineWidth,
      core: e.hasAttribute('data-g0-focus'), screen: window.Gate0 && Gate0.current() });
  }, false);
  const hook = () => {
    const n = document.querySelector('[data-g0-announce]');
    if (!n) { setTimeout(hook, 0); return; }
    new MutationObserver(() => {
      const t = n.textContent.trim();
      if (!t) return;
      const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
      const onScreen = !!sec && (sec.textContent.replace(/\s+/g, ' ').includes(t) ||
        Array.from(sec.querySelectorAll('[aria-label]')).some(x => x.getAttribute('aria-label') === t));
      window.__said.push({ screen: window.Gate0 && Gate0.current(), text: t, onScreen });
    }).observe(n, { childList: true, characterData: true, subtree: true });
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', hook); else hook();
})()"""

STATE = r"""() => {
  const secs = Array.from(document.querySelectorAll('[data-g0-screens] > section'));
  const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  const a = document.activeElement;
  const cont = document.querySelector('[data-g0-screens]');
  const ann = document.querySelector('[data-g0-announce]');
  const pend = sec ? Array.from(sec.querySelectorAll('.g0-line.g0-pending')) : [];
  const ownLive = n => { for (; n && n !== sec; n = n.parentElement) { const l = n.getAttribute('aria-live'); if (l && l !== 'off') return true; } return false; };
  return {
    cur: Gate0.current(), mounted: !!sec && sec.getAttribute('data-screen') === Gate0.current(),
    active: __desc(a), activeIsSection: a === sec, activeIsHeading: !!a && a.matches && a.matches('h1,h2,h3,[role=heading]') && !!sec && sec.contains(a),
    activeCore: !!a && a.hasAttribute && a.hasAttribute('data-g0-focus'),
    activeOutline: a && a !== document.body ? getComputedStyle(a).outlineStyle : 'n/a',
    activeFV: a && a.matches ? a.matches(':focus-visible') : false,
    heading: sec ? (Array.from(sec.querySelectorAll('h1,h2,h3,[role=heading]')).map(h => h.textContent.trim())[0] || null) : null,
    containerLive: cont.getAttribute('aria-live'),
    ann: ann ? { live: ann.getAttribute('aria-live'), atomic: ann.getAttribute('aria-atomic'), inScreens: cont.contains(ann),
                 hidden: !!ann.closest('[aria-hidden=true]') } : null,
    secHidden: sec ? sec.getAttribute('aria-hidden') : null, secInert: sec ? !!sec.inert : null,
    leaving: secs.filter(s => s !== sec).map(s => ({ id: s.dataset.screen, inert: !!s.inert, hidden: s.getAttribute('aria-hidden') })),
    pendingVisibleToAT: pend.filter(l => !ownLive(l) && l.getAttribute('aria-hidden') !== 'true').length,
    pending: pend.length,
    scroll: [scrollY, sec ? sec.scrollTop : 0],
    s3: sec ? sec.getAttribute('data-s3') : null,
  };
}"""

VIS_BUTTONS = r"""() => {
  const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  if (!sec) return [];
  const vis = e => { if (e.disabled) return false; const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    for (let n = e; n && n !== sec.parentNode; n = n.parentElement) { const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05 || cs.pointerEvents === 'none') return false; }
    return true; };
  return Array.from(sec.querySelectorAll('button, [role=button], input, textarea')).filter(vis).map(__desc);
}"""


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


class Walk:
    def __init__(self, p, url, label, pointer=False):
        self.label, self.url, self.pointer = label, url, pointer
        self.browser = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        self.ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
        self.page = self.ctx.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append("pageerror: " + str(e)))
        self.page.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and self.errors.append(m.text))
        for pat in (CDN, "https://fonts.googleapis.com/**", "https://fonts.gstatic.com/**", "https://**.list-manage.com/**"):
            self.page.route(pat, lambda r: r.abort())
        self.page.clock.install(time=FROZEN)
        self.page.add_init_script(INIT)
        self.report = []
        self.shot_n = 0

    # ---- helpers
    def tick(self, ms=200):
        self.page.clock.run_for(ms)
        self.page.wait_for_timeout(15)

    def st(self):
        return self.page.evaluate(STATE)

    def key(self, k):
        self.marks = self.page.evaluate("[window.__said.length, window.__focus.length]")
        self.page.evaluate(f"window.__keyNav = {'true' if 'Tab' in k else 'false'}")  # Tab moves focus by key; Enter/Space do not
        self.page.keyboard.press(k)
        self.page.evaluate("window.__keyNav = false")
        self.tick(30)

    def active(self):
        return self.page.evaluate("__desc(document.activeElement)")

    def shot(self, name):
        self.shot_n += 1
        self.page.screenshot(path=str(SHOTS / f"{self.label}_{self.shot_n:02d}_{name}.png"))

    def wait_screen(self, sid, limit_ms=60000):
        t = 0
        while t < limit_ms:
            s = self.st()
            if s["cur"] == sid and s["mounted"]:
                return True
            self.tick(100)
            t += 100
        return False

    def tab_order(self, max_n=12):
        """Forward Tab from the current focus until a stop repeats; then one Shift+Tab."""
        order = []
        for _ in range(max_n):
            self.key("Tab")
            d = self.active()
            if d in order:
                order.append(d)
                break
            order.append(d)
        self.key("Shift+Tab")
        back = self.active()
        return order, back

    def tab_to(self, pred, max_n=14, reverse=False):
        for _ in range(max_n):
            if pred(self.active()):
                return True
            self.key("Shift+Tab" if reverse else "Tab")
        return pred(self.active())

    def said_since(self, n0):
        return self.page.evaluate("window.__said").__getitem__(slice(n0, None))

    # ---- one screen: arrival record
    def arrive(self, sid, night, boot=False):
        # Marks from just before the last key press: a screen that leaves at once (S1 skipped) has its
        # successor mounted inside that key press.
        n0, f0 = getattr(self, "marks", None) or self.page.evaluate("[window.__said.length, window.__focus.length]")
        self.marks = None
        ok = self.wait_screen(sid)
        check(ok, f"{self.label} {night}: reached {sid}")
        if not ok:
            raise RuntimeError(f"stuck before {sid}: on {self.st()['cur']}")
        s0 = self.st()  # immediately after mount (same task as the core focus move)
        self.tick(400)  # past the screen's own focus (50-60 ms) and the core settle (250 ms) + 60 ms
        s = self.st()
        said = self.said_since(n0)
        log = [x for x in self.page.evaluate("Gate0._a11y.log") if x["screen"] == sid]
        rec = {"night": night, "screen": sid, "focusAtMount": s0["active"], "focusAfter": s["active"],
               "heading": s["heading"], "said": [x["text"] for x in said], "s0": s0}
        # contract checks
        check(s["containerLive"] is None, f"{sid}: screens container has no aria-live")
        check(s["ann"] and s["ann"]["live"] == "polite" and s["ann"]["atomic"] == "true" and not s["ann"]["inScreens"]
              and not s["ann"]["hidden"], f"{sid}: one polite atomic announcer outside the screens container")
        check(s["secHidden"] is None and not s["secInert"], f"{sid}: current screen is not aria-hidden or inert")
        check(all(l["inert"] and l["hidden"] == "true" for l in s["leaving"]), f"{sid}: leaving screens inert + aria-hidden {s['leaving']}")
        check(s0["scroll"] == [0, 0] and s["scroll"][0] == 0, f"{sid}: focus move did not scroll {s0['scroll']} {s['scroll']}")
        check(s["pendingVisibleToAT"] == 0, f"{sid}: pending lines hidden from screen readers ({s['pendingVisibleToAT']} of {s['pending']})")
        check(all(x["onScreen"] for x in said), f"{sid}: every announcement is on-screen text {said}")
        if boot:
            check(s0["active"] == "BODY", f"{sid}: boot does not move focus (got {s0['active']})")
            check(not [x for x in log if x["why"] == "enter"], f"{sid}: nothing announced on boot before a line shows {log}")
        else:
            # the core's move at mount: heading if any, else the section; a screen's own focus may follow
            fev = [f for f in self.page.evaluate("window.__focus")[f0:] if not f["byKey"]]
            core = [f for f in fev if f["core"]]
            own = [f for f in fev if not f["core"] and f["d"] != "BODY"]
            rec["coreFocus"] = core[0]["d"] if core else None
            rec["screenOwnFocus"] = [f["d"] for f in own]
            want = (sid + ":h") if s0["heading"] else (sid + ":section")
            check(len(core) == 1 and core[0]["d"].startswith(want), f"{sid}: core focus move to {want} once (got {[f['d'] for f in core]})")
            check(all(f["outline"] == "none" for f in core), f"{sid}: no outline on the core's focus move ({[(f['d'], f['outline'], f['fv']) for f in core if f['outline'] != 'none']})")
            rec["screenOwnFocusRing"] = [f["d"] + " " + f["outline"] for f in own]
            if not own:
                check(s["activeIsHeading"] if s0["heading"] else s["activeIsSection"], f"{sid}: focus stays on the core target ({s['active']})")
            enters = [x for x in log if x["why"] in ("enter", "focus-heading", "enter-none")]
            check(len(enters) == 1, f"{sid}: spoken once on entry (log {enters})")
            if enters and enters[0]["why"] == "focus-heading":
                check(s["activeIsHeading"], f"{sid}: heading spoke (still focused) {s['active']}")
        rec["entryLog"] = [x["why"] + ":" + x["text"] for x in log]
        self.report.append(rec)
        return rec

    def finish_rec(self, rec, order, back, extra=None):
        rec["tabOrder"], rec["shiftTab"] = order, back
        bad = [d for d in order + [back] if d != "BODY" and not d.startswith(rec["screen"] + ":")]
        check(not bad, f"{rec['night']} {rec['screen']}: every tab stop is on the current screen (bad {bad})")
        if extra:
            rec.update(extra)

    # ---- the night
    def night(self, night, n, fill_s6=False, watch_mono=False):
        self.page.goto(self.url)
        self.marks = None
        self.page.wait_for_function("window.Gate0 && Gate0.current()")
        # S1
        rec = self.arrive("s1", night, boot=True)
        if watch_mono:
            mono = self.page.evaluate("Gate0.copy.s1.monologue.flat()")
            n0 = len(self.page.evaluate("window.__said"))
            self.shot("s1")
            t = 0
            while self.st()["cur"] == "s1" and t < 60000:
                self.tick(250)
                t += 250
            said = [x["text"] for x in self.said_since(n0) if x["screen"] == "s1"]
            check(said == mono, f"s1 monologue said once each, in order ({len(said)} said / {len(mono)} lines)")
            rec["said"] = said
            rec["tabOrder"], rec["shiftTab"] = ["(not pressed: monologue left to play)"], None
            rec["monologueSaidOnceEach"] = said == mono
        else:
            order, back = self.tab_order()
            self.finish_rec(rec, order, back)
            check(order and order[0].startswith('s1:button "건너뛰기"'), f"s1: first Tab is 건너뛰기 ({order})")
            self.tab_to(lambda d: "건너뛰기" in d)
            self.key("Space" if n == 3 else "Enter")
        # S2
        rec = self.arrive("s2", night)
        order, back = self.tab_order()
        self.finish_rec(rec, order, back)
        self.tab_to(lambda d: "입장하기" in d)
        self.key("Space" if n % 2 == 0 else "Enter")
        # S3: wait for the door
        rec = self.arrive("s3", night)
        early, _ = self.tab_order(4)
        rec["tabOrderBeforeDoor"] = early
        t = 0
        while self.st()["s3"] != "ready" and t < 20000:
            self.tick(250)
            t += 250
        order, back = self.tab_order()
        self.finish_rec(rec, order, back)
        check(any("문 열기" in d for d in order), f"s3: door reachable by Tab once ready ({order})")
        self.tab_to(lambda d: "문 열기" in d)
        self.key("Enter" if n % 2 else "Space")
        # S4
        rec = self.arrive("s4", night)
        if n == 1:
            self.shot("s4_focus")
        order, back = self.tab_order()
        self.finish_rec(rec, order, back)
        check(sum(1 for d in order if "s4:button" in d) >= 4, f"s4: four nights in the tab order ({order})")
        self.tab_to(lambda d: f"[{night}]" in d)
        self.key("Space" if n % 2 else "Enter")
        # S5
        rec = self.arrive("s5", night)
        if night in ("plain", "hopeful"):
            order, back = self.tab_order(4)
            self.finish_rec(rec, order, back, {"note": "short beat, goes on by itself"})
        elif night == "heavy":
            order, back = self.tab_order()
            self.finish_rec(rec, order, back)
            self.tab_to(lambda d: d.startswith("s5:textarea"))
            self.page.keyboard.type(HEAVY_TEXT)
            self.tab_to(lambda d: "s5:button" in d and "s5-chip" not in d)
            self.key("Enter")
        else:  # wish: s5 focuses its first category itself
            check(rec["focusAfter"].startswith("s5:button[role=listitem]"), f"s5 wish: the screen's own focus wins ({rec['focusAfter']})")
            order, back = self.tab_order()
            self.finish_rec(rec, order, back)
            self.tab_to(lambda d: "[role=listitem]" in d)
            first_cat = self.active()
            self.key("Space")
            rec["afterCategory"] = self.active()
            self.tab_to(lambda d: d.startswith("s5:textarea"))
            rec["writeTabOrder"] = self.tab_order()[0]
            self.tab_to(lambda d: d.startswith("s5:textarea"))
            self.page.keyboard.type(WISH_TEXT)
            self.tab_to(lambda d: d.startswith("s5:button") and "s5:button[" not in d and '"' in d and first_cat.split('"')[1] not in d)
            self.key("Enter")
        # S6 or S7
        t = 0
        while self.st()["cur"] == "s5" and t < 40000:
            self.tick(250)
            t += 250
        if self.st()["cur"] == "s6":
            rec = self.arrive("s6", night)
            check(rec["focusAfter"].startswith("s6:textarea"), f"s6: the screen's own field focus wins ({rec['focusAfter']})")
            order, back = self.tab_order()
            self.finish_rec(rec, order, back)
            if not fill_s6:
                self.tab_to(lambda d: "건너뛰기" in d)
                self.key("Enter")
            else:
                for i in range(5):
                    self.tab_to(lambda d: d.startswith("s6:textarea"))
                    self.page.keyboard.type(f"미래의 답 {i + 1}")
                    self.tab_to(lambda d: '"다음"' in d)
                    self.key("Enter")
                    self.tick(200)
                self.tick(200)
                rec["fieldsFocus"] = self.active()
                self.page.keyboard.type("별")
                self.key("Enter")
                self.page.keyboard.type("2031")
                self.key("Enter")
                self.page.keyboard.type("빛나는 사람")
                self.key("Enter")
                self.tick(300)
                rec["cardStepFocus"] = self.active()
                rec["cardTabOrder"] = self.tab_order()[0]
                self.tab_to(lambda d: '"계속"' in d)
                self.key("Enter")
        # S7
        rec = self.arrive("s7", night)
        self.tick(600)
        order, back = self.tab_order()
        self.finish_rec(rec, order, back)
        self.tab_to(lambda d: "[role=button]" in d)
        self.key("Enter")
        rec["afterFlip"] = self.active()
        t = 0
        while t < 15000:
            btns = self.page.evaluate(VIS_BUTTONS)
            if any(d.startswith("s7:button") for d in btns):
                break
            self.tick(250)
            t += 250
        rec["boardTabOrder"] = self.tab_order()[0]
        self.tab_to(lambda d: d.startswith("s7:button"))
        self.key("Enter")
        # S8
        rec = self.arrive("s8", night)
        order, back = self.tab_order(4)
        self.finish_rec(rec, order, back, {"note": "no controls; goes on by itself"})
        # S9: six steps
        rec = self.arrive("s9", night)
        steps = []
        t = 0
        while self.st()["cur"] == "s9" and t < 120000:
            self.tick(400)
            t += 400
            btns = self.page.evaluate(VIS_BUTTONS)
            step = self.page.evaluate("(document.querySelector('.s9-step:last-child')||{}).getAttribute ? document.querySelector('.s9-step:last-child').getAttribute('data-step') : null")
            if not btns:
                continue
            boxes = [d for d in btns if "[checkbox]" in d]
            targets = [d for d in btns if ("button" in d) and not any(x in d for x in NAV_SKIP)]
            if any("건너뛰기" in d for d in btns):
                targets = [d for d in btns if "건너뛰기" in d]
            if not targets:
                continue
            done = {x["step"] for x in steps}
            if step in done:
                continue
            order = self.tab_order(8)[0]
            steps.append({"step": step, "focusBefore": None, "tabOrder": order})
            if boxes:
                self.tab_to(lambda d: "[checkbox]" in d)
                self.key("Space")
            want = targets[-1]
            self.tab_to(lambda d: d == want)
            self.key("Enter")
        rec["steps"] = steps
        bad = [d for s_ in steps for d in s_["tabOrder"] if d != "BODY" and not d.startswith("s9:")]
        check(not bad, f"{night} s9: tab stops stay on s9 ({bad})")
        rec["tabOrder"] = "per step (see steps)"
        # home
        rec = self.arrive("home", night)
        if n == 1:
            self.shot("home")
        order, back = self.tab_order()
        self.finish_rec(rec, order, back)

    def no_steal(self):
        """A text field being typed in during a screen change keeps focus (home -> universe)."""
        self.page.evaluate("""() => { const i = document.createElement('input'); i.id = 'l12-typing';
          i.style.cssText = 'position:fixed;left:0;top:0;width:120px;height:30px;z-index:99';
          document.body.appendChild(i); }""")
        self.tab_to(lambda d: d.startswith("home:button") and "오늘 밤" not in d)
        self.key("Enter")  # navigate (home -> universe or profile), then start typing at once
        self.page.focus("#l12-typing")
        self.page.keyboard.type("abc")
        self.tick(1500)
        a = self.active()
        check(a.startswith("outside:input#l12-typing"), f"no-steal: typing field keeps focus across a screen change (got {a})")
        self.page.evaluate("document.getElementById('l12-typing').remove()")
        return a

    def close(self):
        self.browser.close()


def pointer_pass(p, url):
    w = Walk(p, url, "pointer", pointer=True)
    pg = w.page
    pg.goto(url)
    pg.wait_for_function("window.Gate0 && Gate0.current()")
    w.tick(500)

    def click(sel):
        pg.locator("[data-g0-screens] > section:not(.g0-leaving):last-child " + sel).first.click(timeout=3000)
        w.tick(50)
    click(".s1-skip")
    w.wait_screen("s2"); w.tick(300); click(".s2-enter")
    w.wait_screen("s3")
    t = 0
    while w.st()["s3"] != "ready" and t < 20000:
        w.tick(250); t += 250
    click(".s3-door")
    w.wait_screen("s4"); w.tick(300); click("[data-night=plain]")
    w.wait_screen("s5"); w.tick(3500)
    if w.st()["cur"] == "s6":
        w.tick(300); click(".g0r-skip")
    w.wait_screen("s7"); w.tick(1000)
    focus = pg.evaluate("window.__focus")
    # second load: wish night to the categories (S5 focuses its first category itself)
    pg.goto(url)
    pg.wait_for_function("window.Gate0 && Gate0.current()")
    w.tick(500)
    click(".s1-skip")
    w.wait_screen("s2"); w.tick(300); click(".s2-enter")
    w.wait_screen("s3")
    t = 0
    while w.st()["s3"] != "ready" and t < 20000:
        w.tick(250); t += 250
    click(".s3-door")
    w.wait_screen("s4"); w.tick(300); click("[data-night=wish]")
    w.wait_screen("s5"); w.tick(500)
    a = w.active()
    check(a.startswith("s5:button[role=listitem]"), f"pointer wish: s5's own focus on its first category ({a})")
    w.shot("s5_wish_after_tap")
    focus += pg.evaluate("window.__focus")
    bad = [f for f in focus if f["outline"] != "none"]
    check(not bad, f"pointer: no outline on any focus without a key press ({bad})")
    check(not pg.evaluate("window.__keyDown"), "pointer: no key was pressed in the pointer pass")
    w.shot("s4_after_tap")
    out = {"focusEvents": focus}
    w.close()
    return out


def main():
    SHOTS.mkdir(exist_ok=True)
    for f in SHOTS.glob("*.png"):
        f.unlink()
    if len(sys.argv) > 2 and sys.argv[1] == "--page":   # drive an already-built fragment (e.g. the pre-L12 core)
        frag = Path(sys.argv[2]).read_text(encoding="utf-8")
    else:
        r = subprocess.run([sys.executable, str(APP / "build.py"), "--out", str(HERE / "index.html")], capture_output=True, text=True)
        if r.returncode:
            print(r.stdout, r.stderr)
            sys.exit(1)
        frag = (HERE / "index.html").read_text(encoding="utf-8")
    (HERE / "page.html").write_text(SHELL.format(frag=frag), encoding="utf-8")
    httpd = serve(APP)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/loop/L18/l12/page.html"
    out = {}
    with sync_playwright() as p:
        w = Walk(p, url, "keys")
        try:
            w.night("plain", 1, watch_mono=True)
            w.night("hopeful", 2)
            w.night("heavy", 3)
            w.night("wish", 4, fill_s6=True)
            out["noSteal"] = w.no_steal()
        except Exception as e:  # report what was reached
            check(False, f"keyboard walk aborted: {e}")
        foc = w.page.evaluate("window.__focus")
        prog = [f for f in foc if not f["byKey"] and f["core"]]
        check(prog and all(f["outline"] == "none" for f in prog),
              f"keys: every core focus move shows no outline ({[f for f in prog if f['outline'] != 'none']})")
        out["coreFocusMoves"] = len(prog)
        out["coreFocusMovesWithFocusVisibleTrue"] = sum(1 for f in prog if f["fv"])
        out["keyTabStopsWithRing"] = sum(1 for f in foc if f["byKey"] and f["outline"] != "none")
        out["screenOwnFocus"] = [f for f in foc if not f["byKey"] and not f["core"] and f["d"] != "BODY"]
        check(not w.errors, f"keys: no script errors {w.errors[:3]}")
        out["walk"] = w.report
        w.close()
        out["pointer"] = pointer_pass(p, url)
    httpd.shutdown()
    (HERE / "walk.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"L12 check: {passes} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
