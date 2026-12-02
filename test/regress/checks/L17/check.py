"""L17 check: S9 (arrival) holds while the page is hidden, is announced once in reading order, and acts once on
repeated input. Run: flock /tmp/gate0.lock python3 loop/L17/check.py [--before]   (exit 1 on any failure)

Page: test/arrival/index.html (s9 alone, real core, current shell markup with the core announcer). --before uses
loop/L17/harness_before.html (same harness, s9.before.js/.css = s9 before L17). Serves the app folder itself.
TIMERS TRULY PAUSED: Playwright page.clock installed before load and paused; setTimeout, requestAnimationFrame
and performance.now move only when the test steps the clock. Hidden time = 30 s on that clock + 400 ms real
(CSS transitions in this Chromium follow the installed clock, so both are covered).
SIGNALS: document.hidden overridden. Mechanisms, rotated: vis (visibilitychange only), page (pagehide /
pageshow only), blur (window blur + hidden / window focus only), freeze (freeze / resume only), and touch
(hidden flips back with no event, then a real tap on an empty spot).

A. Hold: for each of the 6 steps, 2-3 moments before its 계속 appears (incl. mid step-transition), hide 30 s.
   Nothing new appears or is announced while hidden; every running CSS transition is paused and does not move;
   the shown-time offsets of every beat in that step equal the no-hide baseline. Normal and reduced motion.
   The journal update and the card pre-render keep the wall clock while hidden.
B. Mail: no reply at all (8 s timeout counts shown time only); a reply that arrives while hidden is honoured
   (its words, not the timeout's) and shown on return, 계속 900 ms of shown time later.
C. Announcements: what lands in any live region (aria-live / role=status / the core announcer) per step:
   each text once, in reading order (label, then text); controls never; closing lines one by one.
D. Repeat input: double click / double Enter on 계속 (each step), on 받기, on 건너뛰기, on 홈으로: one action each.
"""
import os as _os  # regress: page/tree/output come from test/regress/run.py
G0_ROOT = _os.environ.get('G0_ROOT', '')
G0_OUT = _os.environ.get('G0_OUT') or __import__('tempfile').mkdtemp(prefix='g0_regress_')
import functools, http.server, json, os, sys, threading
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
APP = G0_ROOT  # regress: the page's own tree
BEFORE = False
HARNESS = "test/arrival/index.html"
AWAY = 30000
TOL = 3          # timer beats
TOL_FRAME = 40   # beats tied to a frame (is-in comes two frames after the build; speech starts at is-in)
VISUAL = {"build", "in", "cont", "tools", "line", "note", "whole", "live"}

INIT = r"""
window.__hid = false; window.__ev = []; window.__step = 0; window.__goes = [];
Object.defineProperty(Document.prototype, 'hidden', { configurable: true, get: function () { return window.__hid; } });
Object.defineProperty(Document.prototype, 'visibilityState', { configurable: true,
  get: function () { return window.__hid ? 'hidden' : 'visible'; } });
(function () {
  function log(n, step, x) { window.__ev.push([n, performance.now(), step == null ? window.__step : step, x == null ? null : x]); }
  function stepOf(n) { var b = n.closest && n.closest('.s9-step'); return b ? +b.getAttribute('data-step') : window.__step; }
  function liveOf(n) {
    var e = n.nodeType === 1 ? n : n.parentElement;
    return e && e.closest ? e.closest('[aria-live]:not([aria-live="off"]), [role="status"], [role="log"], [role="alert"]') : null;
  }
  function regionName(r) {
    if (r.hasAttribute('data-g0-announce')) return 'core';
    if (r.classList.contains('s9-sr')) return 's9';
    if (r.classList.contains('s9-note')) return 'status';
    return (r.className || r.tagName).toString().split(' ')[0];
  }
  new MutationObserver(function (ms) { ms.forEach(function (m) {
    var n = m.target;
    if (m.type === 'childList') {
      m.addedNodes.forEach(function (a) {
        if (a.nodeType === 1 && a.classList.contains('s9-step')) { window.__step = +a.getAttribute('data-step'); log('build', window.__step); }
        var r = liveOf(a.nodeType === 1 ? a : n);
        if (r) {
          var t = (a.textContent || '').replace(/\s+/g, ' ').trim();
          if (t) log('live', stepOf(r === a ? n : a.nodeType === 1 ? a : n), [regionName(r), t]);
        }
      });
      return;
    }
    if (m.attributeName === 'aria-hidden' && n.classList && n.classList.contains('s9-arrival') && !n.hasAttribute('aria-hidden')) log('whole', 1);
    if (m.attributeName !== 'class' || !n.classList) return;
    var had = (m.oldValue || '').split(/\s+/);
    var add = function (c) { return n.classList.contains(c) && had.indexOf(c) < 0; };
    if (n.classList.contains('s9-step') && add('is-in')) log('in', stepOf(n));
    if (n.classList.contains('s9-next') && add('is-in')) log('cont', stepOf(n));
    if (n.classList.contains('s9-tools') && add('is-in')) log('tools', stepOf(n));
    if (n.classList.contains('s9-note') && add('is-in')) log('note', stepOf(n), n.textContent);
    if (n.classList.contains('g0-line') && add('g0-shown')) log('line', stepOf(n), n.textContent);
  }); }).observe(document, { subtree: true, childList: true, attributes: true, attributeOldValue: true,
                             attributeFilter: ['class', 'aria-hidden'] });
})();
window.__sig = function (kind) {
  var vis = function (h) { window.__hid = h; document.dispatchEvent(new Event('visibilitychange')); };
  var pt = function (t) { window.dispatchEvent(new PageTransitionEvent(t, { persisted: true })); };
  ({ hide_vis: function () { vis(true); }, show_vis: function () { vis(false); },
     hide_page: function () { window.__hid = true; pt('pagehide'); },
     show_page: function () { window.__hid = false; pt('pageshow'); },
     hide_blur: function () { window.dispatchEvent(new Event('blur')); vis(true); },
     show_blur: function () { window.__hid = false; window.dispatchEvent(new Event('focus')); },
     hide_freeze: function () { window.__hid = true; document.dispatchEvent(new Event('freeze')); },
     show_freeze: function () { window.__hid = false; document.dispatchEvent(new Event('resume')); },
     hide_touch: function () { vis(true); }, show_touch: function () { window.__hid = false; } })[kind]();
};
"""
MECHS = ["vis", "page", "blur", "freeze", "touch"]
ANIMS = """() => { const r = document.querySelector('[data-screen=s9]'); if (!r || !r.getAnimations) return [];
  return r.getAnimations({subtree: true}).map(a => ({ s: a.playState, t: a.currentTime == null ? null : +a.currentTime,
    n: (a.transitionProperty || a.animationName || '?') + '@' + String(a.effect && a.effect.target && a.effect.target.className).split(' ')[0] })); }"""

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


class Run:
    """One page walking s9 from the arrival line to home, with optional hides."""

    def __init__(self, b, base, reduced=False, mail="pending", query=""):
        self.ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1, locale="ko-KR",
                                 reduced_motion="reduce" if reduced else "no-preference")
        self.ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        p = self.p = self.ctx.new_page()
        self.errs = []
        p.on("pageerror", lambda e: self.errs.append(str(e)))
        p.add_init_script("try { delete Navigator.prototype.share; delete Navigator.prototype.canShare; } catch (e) {}")
        p.add_init_script(INIT)
        p.clock.install()
        p.goto(f"{base}/{HARNESS}?clear=1&night=plain&ride=ferry&mail={mail}{query}", wait_until="load")
        p.clock.pause_at((p.evaluate("Date.now()") + 250) / 1000)
        p.evaluate("() => { const g = Gate0.go; Gate0.go = function (id) { __goes.push(id); return g.apply(this, arguments); }; }")
        self.spans = []
        self.anchor = {1: self.first("build", 1)}
        self.hidden_checks = []

    def close(self):
        self.ctx.close()

    def now(self):
        return self.p.evaluate("performance.now()")

    def ev(self):
        return self.p.evaluate("() => __ev.slice()")

    def first(self, name, step, after=None):
        for n, t, s, x in self.ev():
            if n == name and s == step and (after is None or t >= after):
                return t
        return None

    def run_shown(self, step, off):
        """Advance the clock until `off` ms of shown time have passed since the step's anchor."""
        a = self.anchor[step]
        hid = sum(s - h for h, s in self.spans if h >= a)
        d = a + off + hid - self.now()
        if d > 0:
            self.p.clock.run_for(int(round(d)))

    def until(self, name, step, limit=25000):
        waited = 0
        while self.first(name, step) is None and waited < limit:
            self.p.clock.run_for(50)
            waited += 50
        return self.first(name, step)

    def center(self, sel):
        return self.p.evaluate("""(s) => { const e = document.querySelector(s); if (!e) return null;
            const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }""", sel)

    def tap(self, sel, how="click"):
        xy = self.center(sel)
        if xy is None:                      # not there (old code that went on while hidden): the checks say so
            self.errs.append("missing " + sel)
            return False
        if how == "dbl":
            self.p.mouse.dblclick(*xy)
        else:
            self.p.mouse.click(*xy)

    def hide(self, mech, during=None):
        p = self.p
        before_ev = len(self.ev())
        p.evaluate(f"__sig('hide_{mech}')")
        h = self.now()
        p.wait_for_timeout(40)
        a0 = p.evaluate(ANIMS)
        p.wait_for_timeout(400)              # real time: CSS transitions would move here if not held
        if during:
            during(self)
        p.clock.run_for(AWAY)
        p.wait_for_timeout(100)
        a1 = p.evaluate(ANIMS)
        new = [e for e in self.ev()[before_ev:] if e[0] in VISUAL]
        p.evaluate(f"__sig('show_{mech}')")
        if mech == "touch":
            p.mouse.click(8, 300)            # a real tap on an empty spot proves the page is shown
        s = self.now()
        self.spans.append((h, s))
        self.hidden_checks.append({"mech": mech, "new": new, "a0": a0, "a1": a1})
        return new, a0, a1

    def set_email(self, value="traveler@example.com"):
        self.p.evaluate("(v) => { const i = document.querySelector('.s9-step--5 input.s9-email'); if (i) i.value = v; }", value)


def anims_held(a0, a1):
    """Every transition running just after the hide is paused and has not moved after 400 ms real + 30 s clock."""
    bad = []
    run1 = [x for x in a1 if x["s"] == "running"]
    if run1:
        bad.append("running after hide: " + ",".join(x["n"] for x in run1))
    # same-named transitions (two closing lines, two arrival parts) are matched in order
    for name in sorted({x["n"] for x in a0}):
        xs = [x for x in a0 if x["n"] == name]
        ys = [y for y in a1 if y["n"] == name]
        if len(ys) < len([x for x in xs if x["s"] in ("running", "paused")]):
            bad.append(f"gone: {name} {len(xs)}->{len(ys)}")
            continue
        for x, y in zip(xs, ys):
            if x["t"] is not None and y["t"] is not None and abs(y["t"] - x["t"]) > 20:
                bad.append(f"{name} moved {x['t']:.0f}->{y['t']:.0f}")
    return bad


# ---------- walking s9 ----------
# Shown-time moments (ms after the step's anchor: mount for step 1, the tap on the previous 계속 for 2-6).
# Each is before that step's 계속 appears. Step 5 submits the email at 1500.
MOMENTS = {1: [800, 2000, 3300], 2: [300, 1700, 2950], 3: [300, 1900], 4: [300, 1600],
           5: [300, 1000, 1700], 6: [300, 1700, 4600]}
R_MOMENTS = {1: [600, 1500], 2: [200, 1300], 3: [200, 1000], 4: [200, 800], 5: [200, 1600], 6: [200, 2700]}
SUBMIT_AT = 1500


def walk(run, plan=None, step5="submit", mail_hook=None):
    """Walk all six steps. plan: {step: (offset, mech, during)}. Returns per-step anchor dict."""
    plan = plan or {}
    for k in range(1, 7):
        hid = plan.get(k)
        if k == 5:
            # the submit happens at SUBMIT_AT of shown time; a hide may come before or after it
            if hid and hid[0] < SUBMIT_AT:
                run.run_shown(5, hid[0]); run.hide(hid[1], hid[2] if len(hid) > 2 else None)
            run.until("in", 5)
            run.run_shown(5, SUBMIT_AT)
            if step5 == "skip":
                run.tap(".s9-step--5 .s9-form-row .g0-btn--text")
            else:
                run.set_email()
                run.anchor["submit"] = run.now()
                run.tap(".s9-step--5 .g0-btn--primary")
                if mail_hook:
                    mail_hook(run)
                if hid and hid[0] >= SUBMIT_AT:
                    run.run_shown(5, hid[0]); run.hide(hid[1], hid[2] if len(hid) > 2 else None)
                t = run.until("cont", 5)
                run.p.clock.run_for(200)
            if step5 == "skip":
                run.anchor[6] = run.now() - 0  # tap just happened
                continue
        else:
            if hid:
                run.run_shown(k, hid[0]); run.hide(hid[1], hid[2] if len(hid) > 2 else None)
            run.until("cont", k)
            run.p.clock.run_for(200)
        if k < 6:
            run.anchor[k + 1] = run.now()
            run.tap(f".s9-step--{k} .s9-next button")
        else:
            run.tap(".s9-step--6 .s9-next button")
            run.p.clock.run_for(300)
    return run.anchor


def offsets(run):
    """{step: [(name, shown offset, extra)]} relative to each step's anchor, hidden spans removed."""
    out = {}
    for n, t, s, x in run.ev():
        if n not in VISUAL or s not in run.anchor:
            continue
        if n == "build" and s == 1:
            continue
        a = run.anchor[s]
        if s == 1 and n in ("in", "live", "whole"):
            # step 1 is built during page load, before the clock is paused, so build -> is-in (two frames) is
            # load noise; the arrival parts are timed from is-in (like their CSS delay), so measure from there
            a = run.first("in", 1)
        out.setdefault(s, []).append((n, round(shown(a, t, run.spans), 1), json.dumps(x, ensure_ascii=False) if x else ""))
    return out


def compare(label, got, base, steps=None):
    ok_all = True
    for k in (steps or sorted(base)):
        g, b = got.get(k, []), base.get(k, [])
        # content is picked at random per night: compare the beat and, for speech, its region and slot only
        def key(n, x):
            if n == "live":
                return (n, json.loads(x)[0])
            return (n, "")
        gn = [key(n, x) for n, _, x in g]
        bn = [key(n, x) for n, _, x in b]
        if gn != bn:
            ok(f"{label}: step {k} same beats as baseline", False, f"got {gn} want {bn}")
            ok_all = False
            continue
        diffs = [(n, tg, tb) for (n, tg, _), (_, tb, _) in zip(g, b)
                 if abs(tg - tb) > (TOL_FRAME if n in ("in", "live", "whole") else TOL)]
        ok_all = ok_all and not diffs
        ok(f"{label}: step {k} shown-time offsets = baseline", not diffs,
           "off: " + str(diffs) if diffs else f"{len(g)} beats, e.g. " + ", ".join(f"{n}@{tg:.0f}" for n, tg, _ in g[:6]))
    return ok_all


def main():
    try:
        body()
    except Exception as e:             # a case that cannot go on is a failure, with the checks so far kept
        import traceback; traceback.print_exc()
        ok("check ran to the end", False, repr(e)[:300])
    out = os.path.join(G0_OUT, "check_results.json")
    json.dump({"results": results, "summary": SUMMARY}, open(out, "w"), ensure_ascii=False, indent=1)
    print(f"\n{len(results)} checks, {len(fails)} failed; hide cases {SUMMARY.get('hide_cases')}")
    sys.exit(1 if fails else 0)


SUMMARY = {}


def body():
    srv = serve()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    summary = SUMMARY
    summary.update({"hide_cases": 0, "baseline": {}})
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])

        # ---------- baselines ----------
        bases = {}
        for reduced in (False, True):
            r = Run(b, base, reduced=reduced)
            walk(r)
            bases[reduced] = offsets(r)
            tag = "reduced" if reduced else "normal"
            summary["baseline"][tag] = {k: [(n, t) for n, t, _ in v] for k, v in bases[reduced].items()}
            ok(f"baseline {tag}: reached home", r.p.evaluate("Gate0.current()") == "home")
            ok(f"baseline {tag}: no page errors", not r.errs, "; ".join(r.errs))
            # C. announcements (from the normal and reduced baselines)
            if True:
                lives = [(s, x[0], x[1]) for n, t, s, x in r.ev() if n == "live"]
                sess = r.p.evaluate("Gate0.session")
                copy = r.p.evaluate("Gate0.copy.s9")
                arrival = copy["arrival"].replace(". ", ".\u0000").split("\u0000")
                want = {1: arrival, 2: [copy["affirmationLabel"], sess["affirmation"]],
                        3: [copy["futureLabel"], sess["futureNote"]], 4: [copy["actionLabel"], sess["action"]],
                        6: [copy["closing"], copy["foreshadow"]]}
                for k in (1, 2, 3, 4, 6):
                    said = [t for s, reg, t in lives if s == k]
                    ok(f"announce {tag}: step {k} each text once, in reading order", said == want[k],
                       f"said {said} want {want[k]}")
                said5 = [t for s, reg, t in lives if s == 5 and reg != "status"]
                ok(f"announce {tag}: step 5 label then notice, once", len(said5) == 2 and said5[0] == copy["emailLabel"]
                   and said5[1].startswith("이메일과"), str(said5))
                st5 = [t for s, reg, t in lives if s == 5 and reg == "status"]
                ok(f"announce {tag}: step 5 mail note said by its status region once", st5 == [copy["mailPending"], "이메일은 이 기기에 기억해 둘게요."], str(st5))
                allt = [t for s, reg, t in lives]
                ctrl = [t for t in allt if t in ("계속", "홈으로", "카드 저장·공유", "배경화면 받기", "받기", "건너뛰기") or "계속" == t[-2:]]
                ok(f"announce {tag}: no control ever announced", not ctrl, str(ctrl))
                dup = sorted({t for t in allt if allt.count(t) > 1})
                ok(f"announce {tag}: no text announced twice", not dup, str(dup))
                a11y = r.p.evaluate("Gate0._a11y ? Gate0._a11y.log.map(x => x.why + ':' + x.text) : []")
                ok(f"announce {tag}: core says no whole-screen first line on entry (s9 speaks for itself)",
                   not any(x.startswith("enter:") for x in a11y), str(a11y))
                summary.setdefault("announce", {})[tag] = lives
            r.close()

        # aria state of not-yet-shown parts (normal)
        r = Run(b, base)
        r.p.clock.run_for(100)
        st1 = r.p.evaluate("""() => { const s = document.querySelector('.s9-stage'), row = document.querySelector('.s9-step--1 .s9-next');
            return { live: s.getAttribute('aria-live'), rowHidden: row.getAttribute('aria-hidden'), rowInert: row.inert,
                     arrHidden: document.querySelector('.s9-arrival').getAttribute('aria-hidden') }; }""")
        ok("aria: stage is not a live region; 계속 row hidden + inert before it appears; arrival line hidden until whole",
           st1 == {"live": None, "rowHidden": "true", "rowInert": True, "arrHidden": "true"}, str(st1))
        r.until("cont", 1)
        st2 = r.p.evaluate("""() => { const row = document.querySelector('.s9-step--1 .s9-next');
            return { rowHidden: row.getAttribute('aria-hidden'), rowInert: row.inert,
                     arrHidden: document.querySelector('.s9-arrival').getAttribute('aria-hidden') }; }""")
        ok("aria: 계속 row and arrival line in the reading order once shown",
           st2 == {"rowHidden": None, "rowInert": False, "arrHidden": None}, str(st2))
        r.close()

        # ---------- A. hide at every step ----------
        mi = 0
        for reduced, moments in ((False, MOMENTS), (True, R_MOMENTS)):
            tag = "reduced" if reduced else "normal"
            for k, offs in moments.items():
                for off in offs:
                    mech = MECHS[mi % len(MECHS)]; mi += 1
                    label = f"{tag} step {k} hide@{off} via {mech}"
                    r = Run(b, base, reduced=reduced)
                    extra = {}

                    def during(run, k=k, extra=extra):
                        # wall-clock work while hidden: journal update (wall 700 after the tap) and card pre-render
                        extra["journal"] = run.p.evaluate("Gate0.store.get('journal', []).slice(-1)[0] || null")
                        run.p.clock.run_for(1000)
                        extra["journal2"] = run.p.evaluate("Gate0.store.get('journal', []).slice(-1)[0] || null")
                        extra["cards"] = run.p.evaluate("() => { const s = document.querySelector('[data-screen=s9]').__s9; return s ? Object.keys(s.cards) : null; }")
                        extra["sess"] = run.p.evaluate("Gate0.session")
                    walk(r, {k: (off, mech, during)})
                    summary["hide_cases"] += 1
                    hc = r.hidden_checks[0]
                    ok(f"{label}: nothing new appears or is announced while hidden", not hc["new"], str(hc["new"]))
                    bad = anims_held(hc["a0"], hc["a1"])
                    ok(f"{label}: CSS transitions paused and still ({len(hc['a0'])} running at hide)", not bad, "; ".join(bad))
                    compare(label, offsets(r), bases[reduced], steps=[k] + ([k + 1] if k < 6 else []))
                    ok(f"{label}: reached home once", r.p.evaluate("__goes") == ["home"], str(r.p.evaluate("__goes")))
                    ok(f"{label}: no page errors", not r.errs, "; ".join(r.errs))
                    # wall-clock work not held: a hide mid-transition into step 2 / 4 still updates the journal
                    if not BEFORE and off < 700 * (0.5 if reduced else 1) and k in (2, 4) and extra:
                        fld = "affirmation" if k == 2 else "action"
                        ok(f"{label}: journal updated on the wall clock while hidden ({fld})",
                           extra["journal2"] and extra["journal2"][fld] == extra["sess"][fld] and extra["sess"][fld], str(extra.get("journal2")))
                    r.close()
            # card pre-render while hidden: hide 100 ms after step 2 is built
            if not reduced:
                r = Run(b, base)
                extra = {}

                def during2(run, extra=extra):
                    run.p.clock.run_for(600)
                    extra["cards"] = run.p.evaluate("() => { const s = document.querySelector('[data-screen=s9]').__s9; return s ? Object.keys(s.cards) : null; }")
                walk(r, {2: (800, "vis", during2)})
                cards = extra.get("cards")
                ok("normal step 2 hide@800: card pre-render (400 ms) not held by hiding",
                   cards is not None and "share" in cards and "wallpaper" in cards, str(cards))
                r.close()

        # ---------- B. mail timeout ----------
        # B1 baseline with a reply at 1000 ms of shown time
        def reply_at(ms, status):
            def hook(run):
                run.p.clock.run_for(ms)
                run.p.evaluate(f"Gate0.mailReply({{status: '{status}'}})")
            return hook
        r = Run(b, base, mail="manual")
        walk(r, mail_hook=reply_at(1000, "sent"))
        T = r.anchor["submit"]
        note = [(round(shown(T, t, r.spans)), x) for n, t, s, x in r.ev() if n == "note"]
        cont5 = r.first("cont", 5)
        ok("mail reply at 1000 (no hide): note at 1000 says sent, 계속 900 later",
           len(note) == 1 and abs(note[0][0] - 1000) <= TOL and note[0][1] == "내일 아침, 이메일로 찾아갈게요."
           and abs(shown(T, cont5, r.spans) - 1900) <= TOL, f"{note} cont {shown(T, cont5, r.spans) if cont5 else None}")
        r.close()
        # B2 no reply at all: hide 3000 after submit, 30 s; the 8 s timeout counts shown time
        for i, mech in enumerate(["vis", "freeze", "blur"]):
            r = Run(b, base, mail="manual")

            def hook(run, mech=mech):
                run.p.clock.run_for(3000)
                run.hide(mech)
            walk(r, mail_hook=hook)
            T = r.anchor["submit"]
            note = [(round(shown(T, t, r.spans)), x) for n, t, s, x in r.ev() if n == "note"]
            cont5 = r.first("cont", 5)
            hc = r.hidden_checks[0]
            ok(f"mail no reply via {mech}: nothing while hidden", not hc["new"], str(hc["new"]))
            ok(f"mail no reply via {mech}: timeout note at 8000 shown ms (준비 중), 계속 at 8900",
               len(note) == 1 and abs(note[0][0] - 8000) <= TOL and note[0][1].startswith("준비 중")
               and cont5 is not None and abs(shown(T, cont5, r.spans) - 8900) <= TOL,
               f"{note} cont {round(shown(T, cont5, r.spans)) if cont5 else None}")
            ok(f"mail no reply via {mech}: no page errors", not r.errs, "; ".join(r.errs))
            r.close()
        # B3 reply arrives while hidden (10 s into a 30 s hide that started 2 s after submit)
        for i, (mech, status, words) in enumerate([("vis", "sent", "내일 아침, 이메일로 찾아갈게요."),
                                                   ("page", "error", "지금은 연결이 어려워요. 그대로 계속해도 괜찮아요."),
                                                   ("touch", "sent", "내일 아침, 이메일로 찾아갈게요.")]):
            r = Run(b, base, mail="manual")

            def hook(run, mech=mech, status=status):
                run.p.clock.run_for(2000)

                def mid(run2):
                    run2.p.clock.run_for(10000)
                    run2.p.evaluate(f"Gate0.mailReply({{status: '{status}'}})")
                run.hide(mech, mid)
            walk(r, mail_hook=hook)
            T = r.anchor["submit"]
            h, s = r.spans[0]
            note = [(round(shown(T, t, r.spans)), round(t - s), x) for n, t, s_, x in r.ev() if n == "note"]
            cont5 = r.first("cont", 5)
            hc = r.hidden_checks[0]
            ok(f"mail reply while hidden ({status}) via {mech}: nothing shown while hidden", not hc["new"], str(hc["new"]))
            ok(f"mail reply while hidden ({status}) via {mech}: honoured on return (its words, not the timeout's)",
               len(note) == 1 and note[0][2] == words and 0 <= note[0][1] <= 20, str(note))
            ok(f"mail reply while hidden ({status}) via {mech}: 계속 900 shown ms after return",
               cont5 is not None and abs((cont5 - s) - 900) <= TOL + 20, f"{round(cont5 - s) if cont5 else None}")
            r.close()

        # ---------- D. repeat input ----------
        r = Run(b, base)
        for k in range(1, 5):
            r.until("cont", k)
            r.p.clock.run_for(200)
            r.anchor[k + 1] = r.now()
            r.tap(f".s9-step--{k} .s9-next button", "dbl")
            r.p.clock.run_for(60)
            r.tap(f".s9-step--{k} .s9-next button") if r.center(f".s9-step--{k} .s9-next button") else None
            r.until("build", k + 1)
            r.p.clock.run_for(3000)
        builds = [s for n, t, s, x in r.ev() if n == "build"]
        ok("repeat: double click on 계속 (steps 1-4) moves one step each", builds == [1, 2, 3, 4, 5], str(builds))
        r.until("in", 5)
        r.set_email()
        r.tap(".s9-step--5 .g0-btn--primary", "dbl")
        r.p.evaluate("() => { const f = document.querySelector('.s9-form'); f.requestSubmit(); f.requestSubmit(); }")
        r.p.clock.run_for(50)
        calls = r.p.evaluate("Gate0.mailCalls.length")
        ok("repeat: double click on 받기 + two more submits send one mail", calls == 1, str(calls))
        r.until("cont", 5)
        r.p.clock.run_for(200)
        r.tap(".s9-step--5 .s9-next button", "dbl")
        r.p.clock.run_for(800)
        builds = [s for n, t, s, x in r.ev() if n == "build"]
        ok("repeat: double click on step 5 계속 moves one step", builds == [1, 2, 3, 4, 5, 6], str(builds))
        r.until("cont", 6)
        r.p.clock.run_for(200)
        r.tap(".s9-step--6 .s9-next button", "dbl")
        r.p.clock.run_for(800)
        ok("repeat: double click on 홈으로 goes home once", r.p.evaluate("__goes") == ["home"], str(r.p.evaluate("__goes")))
        ok("repeat: journal has one entry", len(r.p.evaluate("Gate0.store.get('journal', [])")) == 1)
        ok("repeat: no page errors", not r.errs, "; ".join(r.errs))
        r.close()
        # keyboard: Enter twice on a focused 계속, skip double click
        r = Run(b, base)
        for k in range(1, 5):
            r.until("cont", k)
            r.p.clock.run_for(200)
            r.p.evaluate(f"document.querySelector('.s9-step--{k} .s9-next button').focus()")
            r.p.keyboard.press("Enter")
            r.p.keyboard.press("Enter")
            r.p.keyboard.press(" ")
            r.until("build", k + 1)
            r.p.clock.run_for(1000)
        r.until("in", 5)
        r.tap(".s9-step--5 .s9-form-row .g0-btn--text", "dbl")
        r.p.clock.run_for(1500)
        builds = [s for n, t, s, x in r.ev() if n == "build"]
        ok("repeat: Enter, Enter, Space on 계속 / double click on 건너뛰기: one step each, no mail",
           builds == [1, 2, 3, 4, 5, 6] and r.p.evaluate("Gate0.mailCalls.length") == 0, str(builds))
        r.until("cont", 6)
        r.p.clock.run_for(200)
        r.p.evaluate("document.querySelector('.s9-step--6 .s9-next button').focus()")
        r.p.keyboard.press("Enter")
        r.p.keyboard.press("Enter")
        r.p.clock.run_for(500)
        ok("repeat: Enter twice on 홈으로 goes home once", r.p.evaluate("__goes") == ["home"], str(r.p.evaluate("__goes")))
        ok("repeat (keyboard): no page errors", not r.errs, "; ".join(r.errs))
        r.close()

        # skip pressed while a mail reply is still out, then the reply comes: s9 does not go on twice
        r = Run(b, base, mail="manual")
        for k in range(1, 5):
            r.until("cont", k); r.p.clock.run_for(200)
            r.tap(f".s9-step--{k} .s9-next button")
        r.until("in", 5); r.set_email()
        r.tap(".s9-step--5 .g0-btn--primary")
        r.p.clock.run_for(300)
        r.tap(".s9-step--5 .s9-form-row .g0-btn--text")
        r.p.clock.run_for(200)
        r.p.evaluate("Gate0.mailReply({status: 'sent'})")
        r.p.clock.run_for(9000)
        builds = [s for n, t, s, x in r.ev() if n == "build"]
        ok("repeat: skip during a pending mail reply, then the reply: one step 6, no extra 계속",
           builds == [1, 2, 3, 4, 5, 6] and r.p.evaluate("document.querySelectorAll('.s9-step').length") == 1, str(builds))
        r.close()
        b.close()
    srv.shutdown()


if __name__ == "__main__":
    main()
