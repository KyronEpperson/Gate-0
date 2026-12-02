#!/usr/bin/env python3
"""L23 check: s8 (the wormhole) holds while hidden, survives 3D failure, speaks each line once, lays out.

Real Chromium, page.clock paused (it moves only when the check steps it), real lifecycle signals
(visibilitychange with document.hidden true, pagehide/pageshow, freeze/resume), as in test/core/hold_test.py.

Groups (--group, default all):
  hide    for plain and heavy nights, normal and reduced motion: a no-hide baseline, then a 30 s hide at five
          moments (before line 1, between each pair of lines, just before the end), the signal rotating.
          While hidden: no line, no advance, journey clock (root.__s8.t / data-u), tunnel sim time, sound
          currentTime and every line opacity unchanged. After: shown-time offsets of each line and of the
          advance equal the baseline (tolerance TOL ms); Gate0.next() once; a fake audio element is paused
          on hide and played on return from the same currentTime, made once, never rewound.
          Announcements (Gate0._a11y.log): each line once, in order, in every run.
  fail    test/ride/three_mock.js stands in for Three.js r128 (it covers every class s8 uses; test/mind's and
          L06's stand-ins have no LineSegments/Sprite, so s8's 3D renderer could not even be built on them).
          At render N after the upgrade to gl: cv.render returns false / the renderer throws / the context is
          lost. The journey goes on in 2D from the same point (u and sim time continue, no reset), line and
          advance times equal the baseline, next() once. Also: no canvas at all (fx.canvas returns null and
          throws) -> lines and timing unchanged, shared stars on, screen background transparent.
  a11y    canvases aria-hidden, nothing focusable on s8 (no control, no skip), lines pending are hidden,
          faded lines are hidden again.
  layout  320x568 360x740 390x844 414x896 844x390, with and without a "wormhole" picture: every line is
          >= 12px, within 85% of the width and inside the screen, and over the slot's scrim (40-60% black).
Usage: python3 loop/L23/check.py [--page loop/L23/index.html] [--group hide|fail|a11y|layout|all]
       [--only plain-normal,...]   exit 1 on any failure."""
import os as _os  # regress: page/tree/output come from test/regress/run.py
G0_ROOT = _os.environ.get('G0_ROOT', '')
G0_OUT = _os.environ.get('G0_OUT') or __import__('tempfile').mkdtemp(prefix='g0_regress_')
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[3]
sys.path.insert(0, str(APP / "test"))
from full_flow import serve, page_for  # read only

TOL = 34  # ms: two animation frames
MOCK = (APP / "test" / "ride" / "three_mock.js").read_text(encoding="utf-8")

HIDE = {
    "vis": "() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); document.dispatchEvent(new Event('visibilitychange')); }",
    "page": "() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true})); }",
    "freeze": "() => { document.dispatchEvent(new Event('freeze')); }",
}
SHOW = {
    "vis": "() => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); }",
    "page": "() => { window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true})); delete document.hidden; }",
    "freeze": "() => { document.dispatchEvent(new Event('resume')); }",
}
SIGNALS = ["vis", "page", "freeze"]

# Recorder + fake audio, installed before Gate0.go('s8').
SETUP = r"""(args) => {
  const R = window.__L23 = { lines: [], next: [], t0: 0, made: 0, errors: [] };
  class FakeAudio {
    constructor(u) { this.src = u; this.loop = false; this.volume = 1; this.paused = true; this._ct = 0; this._at = 0;
      this.plays = 0; this.pauses = 0; this.rewinds = 0; R.made++; R.audio = this; }
    get currentTime() { return this.paused ? this._ct : this._ct + (performance.now() - this._at) / 1000; }
    set currentTime(v) { if (v < this.currentTime) this.rewinds++; this._ct = v; this._at = performance.now(); }
    play() { if (this.paused) { this.paused = false; this._at = performance.now(); this.plays++; } return Promise.resolve(); }
    pause() { if (!this.paused) { this._ct = this.currentTime; this.paused = true; this.pauses++; } }
  }
  window.Audio = FakeAudio;
  Gate0.assets.manifest.audio = Object.assign({}, Gate0.assets.manifest.audio, { wormhole: "l23-fake.mp3" });
  if (args.slot) Gate0.assets.manifest.images = Object.assign({}, Gate0.assets.manifest.images, { wormhole: args.slot });
  if (args.nocanvas) {
    const orig = Gate0.fx.canvas; let n = 0;
    Gate0.fx.canvas = function (kind, o) { n++; if (n % 2) return null; throw new Error("no canvas (L23)"); };
  }
  const next = Gate0.next;
  Gate0.next = function () { R.next.push(performance.now()); return next.apply(this, arguments); };
  Gate0.session.night = args.night;
  const mo = new MutationObserver(recs => {
    recs.forEach(r => {
      const n = r.target;
      if (!n.classList || !n.classList.contains('s8-line') || n.__l23) return;
      if (parseFloat(n.style.opacity || '0') > 0) { n.__l23 = true; R.lines.push({ text: n.textContent, at: performance.now() }); }
    });
  });
  mo.observe(document.querySelector('[data-g0-screens]'), { subtree: true, attributes: true, attributeFilter: ['style'] });
  R.t0 = performance.now();
  Gate0.go('s8');
  return R.t0;
}"""

STATE = r"""() => {
  const sec = document.querySelector('[data-screen=s8]');
  const v = sec && sec.__s8;
  const a = window.__L23.audio;
  return { cur: Gate0.current ? Gate0.current() : null, away: Gate0.ui.away(), u: sec ? sec.getAttribute('data-u') : null,
    t: v ? v.t : null, sim: v ? v.simTime : null, renderer: sec ? sec.getAttribute('data-renderer') : null,
    ops: sec ? Array.from(sec.querySelectorAll('.s8-line')).map(n => n.style.opacity) : [],
    lines: window.__L23.lines.length, next: window.__L23.next.length,
    audio: a ? { ct: Math.round(a.currentTime * 1000), paused: a.paused, plays: a.plays, pauses: a.pauses, rewinds: a.rewinds } : null,
    made: window.__L23.made, now: performance.now() };
}"""

RESULT = r"""() => {
  const R = window.__L23;
  const said = (Gate0._a11y && Gate0._a11y.log || []).filter(x => x.screen === 's8' && x.why === 'line').map(x => x.text);
  const allS8 = (Gate0._a11y && Gate0._a11y.log || []).filter(x => x.screen === 's8' && x.text).map(x => x.text);
  return { t0: R.t0, lines: R.lines, next: R.next, said: said, allS8: allS8, lines_copy: Gate0.copy.s8.lines, made: R.made, cur: Gate0.current() };
}"""


class Checker:
    def __init__(self, verbose=False):
        self.n = 0
        self.fails = []
        self.verbose = verbose

    def __call__(self, cond, msg):
        self.n += 1
        if not cond:
            self.fails.append(msg)
            print("  FAIL", msg, flush=True)
        elif self.verbose:
            print("  ok  ", msg, flush=True)
        return cond


class Run:
    def __init__(self, br, base, reduced, w=390, h=844, three=False):
        self.ctx = br.new_context(viewport={"width": w, "height": h}, device_scale_factor=1,
                                  reduced_motion="reduce" if reduced else "no-preference", locale="ko-KR")
        self.pg = self.ctx.new_page()
        self.errors = []
        self.pg.on("pageerror", lambda e: self.errors.append(str(e)))

        def route(r):
            if three and "three" in r.request.url:
                r.fulfill(status=200, content_type="application/javascript", body=MOCK)
            else:
                r.abort()
        self.pg.route("https://**/*", route)
        self.pg.clock.install()
        self.pg.goto(base)
        self.pg.clock.pause_at(self.pg.evaluate("Date.now()") + 1000)
        self.pg.clock.run_for(3000)
        # A real key press: the audio gesture (before any hide: trusted input while away is a return).
        self.pg.keyboard.press("Shift")
        self.pg.clock.run_for(500)

    def js(self, s, arg=None):
        return self.pg.evaluate(s, arg) if arg is not None else self.pg.evaluate(s)

    def start(self, night, slot=None, nocanvas=False):
        t0 = self.js(SETUP, {"night": night, "slot": slot, "nocanvas": nocanvas})
        # The previous screen fades out first; offsets stay measured from the go() call.
        self.waited = 0
        while self.waited < 3000 and not self.js("() => !!document.querySelector('[data-screen=s8]')"):
            self.pg.clock.run_for(20)
            self.waited += 20
        return t0

    def close(self):
        self.ctx.close()


def offsets(res, hidden_before):
    """Shown-time offsets (ms since go) of lines and of next(); hidden_before(at) = hidden ms before at."""
    t0 = res["t0"]
    ls = [round(x["at"] - t0 - hidden_before(x["at"])) for x in res["lines"]]
    nx = [round(x - t0 - hidden_before(x)) for x in res["next"]]
    return ls, nx


def check_said(ok, tag, res):
    ok(res["said"] == res["lines_copy"], f"{tag}: lines announced once each, in order ({len(res['said'])} said)"
       + ("" if res["said"] == res["lines_copy"] else f" said={res['said']}"))
    ok(res["allS8"] == res["lines_copy"], f"{tag}: nothing else said on s8 ({len(res['allS8'])} entries)")


def group_hide(br, base, ok, only):
    configs = [(n, r) for n in ("plain", "heavy") for r in (False, True)]
    summary = []
    for ci, (night, reduced) in enumerate(configs):
        tag0 = f"{night}-{'reduced' if reduced else 'normal'}"
        if only and tag0 not in only:
            continue
        # Baseline: no hide.
        run = Run(br, base, reduced)
        run.start(night)
        D = run.js("() => +document.querySelector('[data-screen=s8]').getAttribute('data-duration')")
        run.pg.clock.run_for(D + 3000)
        res = run.js(RESULT)
        bl, bn = offsets(res, lambda at: 0)
        ok(len(bl) == 4 and len(bn) == 1, f"{tag0} baseline: 4 lines and next() once (lines {bl}, next {bn})")
        check_said(ok, f"{tag0} baseline", res)
        ok(not run.errors, f"{tag0} baseline: no page errors {run.errors[:2]}")
        run.close()
        if len(bl) != 4 or len(bn) != 1:
            continue
        print(f"{tag0}: D={D} baseline lines {bl} next {bn}", flush=True)
        # Five hide moments.
        moments = [max(50, bl[0] - 300)]
        for i in range(3):
            moments.append(round((bl[i] + bl[i + 1]) / 2))
        moments.append(bn[0] - 200)
        for mi, m in enumerate(moments):
            sig = SIGNALS[(mi + ci) % 3]
            tag = f"{tag0} hide@{m}ms/{sig}"
            run = Run(br, base, reduced)
            run.start(night)
            run.pg.clock.run_for(max(1, m - run.waited))
            a = run.js(STATE)
            run.js(HIDE[sig])
            h0 = run.js("performance.now()")
            mid = None
            for k in range(3):
                run.pg.clock.run_for(10000)
                if k == 0:
                    mid = run.js(STATE)
            b = run.js(STATE)
            ok(b["away"] is True, f"{tag}: core away while hidden")
            same = all(a[k] == b[k] for k in ("u", "t", "sim", "ops", "lines", "next", "cur"))
            ok(same, f"{tag}: nothing moves in 30 s hidden (u {a['u']}->{b['u']}, t {a['t']}->{b['t']}, "
                     f"sim {a['sim']}->{b['sim']}, lines {a['lines']}->{b['lines']}, next {a['next']}->{b['next']})")
            ok(mid["t"] == a["t"] and mid["sim"] == a["sim"], f"{tag}: tunnel clock still after 10 s hidden")
            au_a, au_b = a["audio"], b["audio"]
            ok(au_a is not None and au_b is not None and b["made"] == 1, f"{tag}: one sound element made ({b['made']})")
            if au_a and au_b:
                ok(au_a["paused"] is False and au_b["paused"] is True and au_b["ct"] == au_a["ct"],
                   f"{tag}: sound paused while hidden at the same currentTime ({au_a['ct']} -> {au_b['ct']} ms)")
            run.js(SHOW[sig])
            h1 = run.js("performance.now()")
            run.pg.clock.run_for(100)
            c = run.js(STATE)
            if au_b and c["audio"]:
                ok(c["audio"]["paused"] is False and abs(c["audio"]["ct"] - au_b["ct"] - 100) <= 2 and c["audio"]["rewinds"] == 0,
                   f"{tag}: sound plays on from the same point after return ({au_b['ct']} -> {c['audio']['ct']} ms after 100 ms, "
                   f"plays {c['audio']['plays']}, rewinds {c['audio']['rewinds']})")
            ok(c["away"] is False, f"{tag}: back after the return signal")
            run.pg.clock.run_for(D + 3000)
            res = run.js(RESULT)
            hid = h1 - h0
            ls, nx = offsets(res, lambda at: hid if at >= h1 else 0)
            dl = [abs(x - y) for x, y in zip(ls, bl)] if len(ls) == 4 else [None]
            dn = abs(nx[0] - bn[0]) if len(nx) == 1 else None
            ok(len(ls) == 4 and max(dl) <= TOL, f"{tag}: line shown-time offsets equal baseline ({ls} vs {bl}, max diff {max(dl) if None not in dl else '-'} ms)")
            ok(len(nx) == 1 and dn is not None and dn <= TOL, f"{tag}: advance at the baseline shown time, next() once ({nx} vs {bn})")
            ok(res["cur"] == "s9", f"{tag}: on s9 after ({res['cur']})")
            check_said(ok, tag, res)
            ok(not run.errors, f"{tag}: no page errors {run.errors[:2]}")
            summary.append((tag, max(dl) if None not in dl else None, dn))
            run.close()
    if summary:
        worst = max((x[1] or 0) for x in summary), max((x[2] or 0) for x in summary)
        print(f"hide: {len(summary)} runs, worst line diff {worst[0]} ms, worst advance diff {worst[1]} ms", flush=True)


FAIL_JS = r"""(a) => {
  const sec = document.querySelector('[data-screen=s8]');
  const cv = sec.querySelector('.s8-fx canvas.g0-fxcanvas--direct') || sec.querySelector('.s8-fx canvas');
  const P = THREE.WebGLRenderer.prototype;
  let n = 0;
  window.__L23.failAt = null;
  const mark = () => { if (window.__L23.failAt == null) window.__L23.failAt = { t: sec.__s8.t, sim: sec.__s8.simTime, u: sec.__s8.u }; };
  if (a.mode === 'false') {
    const r0 = cv.render;
    cv.render = function () { if (++n >= a.n) { mark(); return false; } return r0.apply(this, arguments); };
  } else if (a.mode === 'throw') {
    const r0 = P.render;
    P.render = function () { if (++n >= a.n) { mark(); throw new Error('L23 render throws'); } return r0.apply(this, arguments); };
  } else if (a.mode === 'lost') {
    const r0 = P.render;
    P.render = function () { const x = r0.apply(this, arguments); if (++n >= a.n) { mark(); this.getContext = () => ({ isContextLost: () => true }); } return x; };
  }
  return !!cv;
}"""


def group_fail(br, base, ok):
    # Baseline timing for plain/normal (renderer does not change timing).
    run = Run(br, base, False)
    run.start("plain")
    run.pg.clock.run_for(25000)
    bl, bn = offsets(run.js(RESULT), lambda at: 0)
    run.close()
    print(f"fail baseline lines {bl} next {bn}", flush=True)
    for mode, n in (("false", 30), ("throw", 200), ("lost", 500)):
        tag = f"3D fails ({mode}) at render {n}"
        run = Run(br, base, False, three=True)
        run.start("plain")
        run.pg.clock.run_for(800)
        r0 = run.js(STATE)
        ok(r0["renderer"] == "gl", f"{tag}: on the gl path before the failure ({r0['renderer']})")
        run.js(FAIL_JS, {"mode": mode, "n": n})
        run.pg.clock.run_for(n * 16 + 600)
        r1 = run.js(STATE)
        fa = run.js("window.__L23.failAt")
        ok(fa is not None and r1["renderer"] == "2d", f"{tag}: switched to 2D ({r1['renderer']}, failure at t={fa and round(fa['t'])} ms)")
        ok(fa is not None and r1["t"] > fa["t"] and r1["sim"] > fa["sim"] and r1["t"] - fa["t"] <= (n and 600 + 50),
           f"{tag}: journey goes on from the same point (t {fa and round(fa['t'])} -> {round(r1['t'])}, sim {fa and round(fa['sim'], 2)} -> {round(r1['sim'], 2)})")
        ok(run.js("() => document.querySelectorAll('[data-screen=s8] .s8-fx canvas').length") == 1,
           f"{tag}: one effect canvas after the switch")
        run.pg.clock.run_for(25000)
        res = run.js(RESULT)
        ls, nx = offsets(res, lambda at: 0)
        ok(len(ls) == 4 and max(abs(x - y) for x, y in zip(ls, bl)) <= TOL and len(nx) == 1 and abs(nx[0] - bn[0]) <= TOL,
           f"{tag}: lines and advance unaffected ({ls} / {nx} vs {bl} / {bn})")
        check_said(ok, tag, res)
        ok(res["cur"] == "s9", f"{tag}: reached s9")
        ok(not run.errors, f"{tag}: no page errors {run.errors[:2]}")
        run.close()
    # No canvas at all.
    tag = "no canvas"
    run = Run(br, base, False)
    run.start("plain", nocanvas=True)
    run.pg.clock.run_for(2000)
    st = run.js("""() => { const s = document.querySelector('[data-screen=s8]');
      return { r: s.getAttribute('data-renderer'), bg: getComputedStyle(s).backgroundColor,
               stars: document.querySelector('[data-g0-frame]').dataset.stars, status: JSON.stringify(Gate0.fx.status ? Gate0.fx.status() : null) }; }""")
    ok(st["r"] == "none", f"{tag}: renderer none ({st['r']})")
    ok(st["bg"] in ("rgba(0, 0, 0, 0)", "transparent"), f"{tag}: screen background transparent, star background shows ({st['bg']})")
    ok('"stars":false' not in st["status"].replace(" ", "") and st["stars"] not in ("off", "none"),
       f"{tag}: shared stars left on (frame data-stars={st['stars']})")
    run.pg.clock.run_for(25000)
    res = run.js(RESULT)
    ls, nx = offsets(res, lambda at: 0)
    ok(len(ls) == 4 and max(abs(x - y) for x, y in zip(ls, bl)) <= TOL and len(nx) == 1 and abs(nx[0] - bn[0]) <= TOL,
       f"{tag}: lines and advance unchanged ({ls} / {nx} vs {bl} / {bn})")
    check_said(ok, tag, res)
    ok(not run.errors, f"{tag}: no page errors {run.errors[:2]}")
    run.close()


A11Y_JS = r"""() => {
  const s = document.querySelector('[data-screen=s8]');
  const canv = Array.from(s.querySelectorAll('canvas'));
  const focusables = Array.from(s.querySelectorAll('a[href], button, input, select, textarea, [tabindex], [contenteditable]'))
    .filter(n => !n.hasAttribute('data-g0-focus'));
  const lines = Array.from(s.querySelectorAll('.s8-line')).map(n => {
    let hid = false; for (let x = n; x && x !== s; x = x.parentNode) if (x.getAttribute('aria-hidden') === 'true') hid = true;
    return { hid, cls: n.className, live: !!n.closest('[aria-live]:not([aria-live=off])') };
  });
  return { canvases: canv.length, canvHidden: canv.every(c => !!c.closest('[aria-hidden=true]')),
           focusables: focusables.map(n => n.outerHTML.slice(0, 60)), buttons: s.querySelectorAll('button, [role=button]').length,
           lines, active: document.activeElement === s || (document.activeElement && document.activeElement.hasAttribute('data-g0-focus')) || document.activeElement === document.body };
}"""


def group_a11y(br, base, ok):
    for three, red in ((False, False), (True, False), (False, True)):
        tag = "a11y " + ("gl" if three else "2d") + (" reduced" if red else "")
        run = Run(br, base, red, three=three)
        run.start("plain")
        run.pg.clock.run_for(300)
        a = run.js(A11Y_JS)
        ok((a["canvases"] >= 1 or red) and a["canvHidden"], f"{tag}: {a['canvases']} canvas(es), all aria-hidden")
        ok(not a["focusables"] and a["buttons"] == 0, f"{tag}: nothing focusable on s8, no skip control ({a['focusables']})")
        ok(all(l["hid"] for l in a["lines"]) and not any(l["live"] for l in a["lines"]), f"{tag}: pending lines hidden, outside any screen live region")
        run.pg.clock.run_for(round((18000 if red else 22000) * 0.41))   # u ~ 0.43: lines 1 and 2 done, line 3 on
        a = run.js(A11Y_JS)
        cs = run.js("""() => { const n = document.querySelector('[data-screen=s8] .s8-line.g0-shown:not([aria-hidden=true])'); const c = n && getComputedStyle(n);
          return c ? { td: c.transitionDuration, tf: c.transform } : null; }""")
        ok(cs is not None and cs["td"] == "0s" and cs["tf"] == "none", f"{tag}: shown line has no core transition or lift ({cs})")
        ok(run.js("() => !document.querySelector('[data-screen=s8] .g0-slot')"), f"{tag}: no image slot when only the sound file is set")
        hid = [l["hid"] for l in a["lines"]]
        ok(hid == [True, True, False, True], f"{tag}: mid-journey only the current line is readable ({hid})")
        for k in range(6):
            run.pg.keyboard.press("Tab")
        f = run.js("() => { const s = document.querySelector('[data-screen=s8]'); const a = document.activeElement; return !a || a === document.body || a === s || !s.contains(a) || a.hasAttribute('data-g0-focus'); }")
        ok(f, f"{tag}: Tab finds nothing to focus inside s8")
        ok(not run.errors, f"{tag}: no page errors {run.errors[:2]}")
        run.close()


SLOT_IMG = "data:image/svg+xml," + "%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='10'%3E%3Crect width='10' height='10' fill='%23ffffff'/%3E%3C/svg%3E"
LAYOUT_JS = r"""(i) => {
  const s = document.querySelector('[data-screen=s8]');
  const fr = document.querySelector('[data-g0-frame]').getBoundingClientRect();
  const n = s.querySelectorAll('.s8-line')[i];
  const r = n.getBoundingClientRect(), cs = getComputedStyle(n);
  // Glyph box (a Range) rather than the block box.
  const rg = document.createRange(); rg.selectNodeContents(n); const g = rg.getBoundingClientRect();
  const cx = g.left + g.width / 2, cy = g.top + g.height / 2;
  // The scrim has pointer-events: none (hit testing skips it), so it is checked by geometry: it must cover
  // the line's glyph box, be shown, and sit under the line in the screen's own stacking order.
  const scrim = s.querySelector('.g0-slot__scrim');
  let covers = false;
  if (scrim) { const sr = scrim.getBoundingClientRect(), sc = getComputedStyle(scrim), sl = getComputedStyle(scrim.parentNode);
    covers = sr.left <= g.left && sr.right >= g.right && sr.top <= g.top && sr.bottom >= g.bottom &&
      sc.display !== 'none' && sc.visibility !== 'hidden' && parseFloat(sc.opacity) === 1 && parseFloat(sl.opacity) === 1 &&
      scrim.parentNode.parentNode === s && parseInt(sl.zIndex, 10) < parseInt(getComputedStyle(n.parentNode).zIndex, 10); }
  let alpha = null;
  if (scrim) { const sr = scrim.getBoundingClientRect(); const f = (cy - sr.top) / sr.height; alpha = 0.4 + 0.2 * Math.max(0, Math.min(1, f)); }
  return { fs: parseFloat(cs.fontSize), op: parseFloat(n.style.opacity || '0'), w: g.width, left: g.left - fr.left, right: fr.right - g.right,
           top: g.top - fr.top, bottom: fr.bottom - g.bottom, fw: fr.width, scrim: covers, alpha,
           visible: cs.visibility !== 'hidden' && cs.display !== 'none' };
}"""


def group_layout(br, base, ok):
    sizes = [(320, 568), (360, 740), (390, 844), (414, 896), (844, 390)]
    fr = [0.04, 0.23, 0.42, 0.61]
    for (w, h) in sizes:
        for slot in (False, True):
            tag = f"layout {w}x{h}{' slot' if slot else ''}"
            run = Run(br, base, False, w=w, h=h)
            run.start("plain", slot=SLOT_IMG if slot else None)
            t = run.waited
            bad = []
            for i, f in enumerate(fr):
                target = round((f + 0.085) * 22000)
                run.pg.clock.run_for(target - t)
                t = target
                m = run.js(LAYOUT_JS, i)
                inside = m["left"] >= 0 and m["right"] >= 0 and m["top"] >= 0 and m["bottom"] >= 0
                good = m["op"] > 0.9 and m["fs"] >= 12 and m["w"] <= 0.85 * m["fw"] + 0.5 and inside and m["visible"]
                if slot:
                    good = good and m["scrim"] and 0.4 <= m["alpha"] <= 0.6
                if not good:
                    bad.append((i, m))
                if i == 2 and (w, h) in ((320, 568), (844, 390)):
                    run.pg.screenshot(path=str(Path(G0_OUT) / f"shot_{w}x{h}{'_slot' if slot else ''}_line3.png"))
            ok(not bad, f"{tag}: 4 lines >= 12px, within 85% width, inside the screen{', over the 40-60% scrim' if slot else ''}"
               + (f" BAD {bad}" if bad else ""))
            ok(not run.errors, f"{tag}: no page errors {run.errors[:2]}")
            run.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", required=True)
    ap.add_argument("--group", default="all")
    ap.add_argument("--only", default="")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    root, url, data, _ = page_for(a.page)
    httpd = serve(root, (url, data))
    base = f"http://127.0.0.1:{httpd.server_address[1]}{url}"
    ok = Checker(a.v)
    groups = ["hide", "fail", "a11y", "layout"] if a.group == "all" else a.group.split(",")
    only = [x for x in a.only.split(",") if x]
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for g in groups:
            print(f"== {g}", flush=True)
            try:
                {"hide": lambda: group_hide(br, base, ok, only), "fail": lambda: group_fail(br, base, ok),
                 "a11y": lambda: group_a11y(br, base, ok), "layout": lambda: group_layout(br, base, ok)}[g]()
            except Exception as e:  # a crash is a failure, not a pass
                ok(False, f"{g}: crashed: {type(e).__name__}: {str(e)[:300]}")
        br.close()
    httpd.shutdown()
    print(f"L23 check ({Path(a.page).name}, {','.join(groups)}): {ok.n} checks, {len(ok.fails)} failed")
    sys.exit(1 if ok.fails else 0)


if __name__ == "__main__":
    main()
