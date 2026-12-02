#!/usr/bin/env python3
"""L16 check: S7 revealed-card text size and fit, landscape button, lead-line announcement, CSS border light.

Run: flock /tmp/gate0.lock python3 loop/L16/check.py [--before] [--no-shots]   (exit 1 on any failure)

Page: loop/L16/index.html (python3 build.py --out loop/L16/index.html), served the way test/full_flow.py serves
a fragment. --before makes loop/L16/index_before.html from that build with the s7 CSS and JS swapped for
loop/L16/s7.before.css / .js (everything else identical) and runs the same checks on it.
Three.js and Google Fonts are blocked (the CSS flip path runs; fallback fonts). Playwright page.clock is installed
before load, so the s7 beats run on a stepped clock.

Checks
 1. Text: for 6 rides x 320x568, 360x740, 390x844, 414x896 (+ 844x390, + her-picture variant at 320/390):
    every line box (Range.getClientRects) of tag, English name, Korean name, description and quote has a
    computed font size >= 12px; lies inside the card, at least 13px in from its edge (the drawn inner frame);
    no line box of one item overlaps a line box of another item (or the star mark); no item is clipped
    (scroll size > client size); Korean items use word-break: keep-all.
    Fit: the card, her line and the [탑승하기] button are all inside the view (portrait and landscape).
 2. Landscape 844x390: the button box is fully inside the view.
 3. Announcement: a MutationObserver keeps the readable text (not aria-hidden, not hidden, visibility visible)
    of every live region (aria-live polite/assertive, role=status/alert/log). Text that appears in a region
    that already existed counts as announced; text a region was created with does not (Chromium, like screen
    readers, only announces changes). Her lead line must be announced exactly once, politely, not before it is
    shown, and not again after the tap (reveal, words, her second line, button).
 4. Border light (CSS path): the running dash is still lit 2500 ms after the tap (the old CSS cut it at 1800),
    its animation ends 3300 ms after the tap (delay + duration; the GL trail runs 900 to 3300 ms), and it is
    off once finished. (CSS animation time does not follow the stepped clock exactly, so the end is read from
    the animation's timing and forced with Animation.finish().)
"""
import os as _os  # regress: page/tree/output come from test/regress/run.py
G0_ROOT = _os.environ.get('G0_ROOT', '')
G0_OUT = _os.environ.get('G0_OUT') or __import__('tempfile').mkdtemp(prefix='g0_regress_')
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[3]
sys.path.insert(0, str(APP / "test"))
from full_flow import serve, page_for, CDN  # noqa: E402  (read only)
from playwright.sync_api import sync_playwright  # noqa: E402

BEFORE = False
SHOTS = "--shots" in sys.argv
PAGE = Path(sys.argv[sys.argv.index("--page") + 1]).resolve()
APP = Path(G0_ROOT)
RIDES = ["train", "ferry", "comet", "liner", "mist", "elevator"]
PORTRAIT = [(320, 568), (360, 740), (390, 844), (414, 896)]
LAND = (844, 390)
MIN_FS = 12.0
INSET = 13.0
LEAD = "오늘 당신을 데리러 올 것은..."

FAILS, PASSES = [], 0
RESULTS = []


def ok(name, cond, detail=""):
    global PASSES
    if cond:
        PASSES += 1
    else:
        FAILS.append(f"{name}: {detail}")
        print("  FAIL", name, detail[:400])


def make_before():
    built = (HERE / "index.html").read_text(encoding="utf-8")
    cur_css = (APP / "src/screens/s7.css").read_text(encoding="utf-8")
    cur_js = (APP / "src/screens/s7.js").read_text(encoding="utf-8")
    assert built.count(cur_css.strip()) == 1 and built.count(cur_js.strip()) == 1, "build is not from current src s7"
    out = built.replace(cur_css.strip(), (HERE / "s7.before.css").read_text(encoding="utf-8").strip())
    out = out.replace(cur_js.strip(), (HERE / "s7.before.js").read_text(encoding="utf-8").strip())
    p = HERE / "index_before.html"
    p.write_text(out, encoding="utf-8")
    return p


INIT = r"""
(() => {
  window.__live = []; window.__regions = 0;
  const seen = new Map();
  const SEL = '[aria-live]:not([aria-live=off]), [role=status], [role=alert], [role=log]';
  function readable(region) {
    const groups = new Map();
    const w = document.createTreeWalker(region, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      const t = n.nodeValue.replace(/\s+/g, ' ');
      if (!t.trim()) continue;
      const el = n.parentElement;
      let hid = false;
      for (let e = el; e && e !== region.parentElement; e = e.parentElement) {
        if (e.getAttribute('aria-hidden') === 'true' || e.hidden) { hid = true; break; }
      }
      if (hid) continue;
      if (el.checkVisibility && !el.checkVisibility({ visibilityProperty: true })) continue;
      const block = el.closest('p, li, h1, h2, h3, button, label') || el;
      groups.set(block, (groups.get(block) || '') + t);
    }
    return Array.from(groups.values()).map(s => s.replace(/\s+/g, ' ').trim()).filter(Boolean);
  }
  function scan() {
    const sec = document.querySelector('.g0-screen.s7:not(.g0-leaving)');
    if (sec && !sec.__seen) { sec.__seen = true; window.__mount = performance.now(); }
    const l = sec && sec.querySelector('.s7-lead');
    if (l && l.classList.contains('is-on-text') && !l.__on) { l.__on = true; window.__leadOn = performance.now(); }
    const regs = Array.from(document.querySelectorAll(SEL));
    regs.forEach(r => {
      const now = readable(r);
      if (!seen.has(r)) { seen.set(r, now); window.__regions++; return; }
      const prev = seen.get(r);
      now.forEach(t => { if (prev.indexOf(t) < 0) window.__live.push({ t: performance.now(), text: t,
        live: r.getAttribute('aria-live') || r.getAttribute('role'), region: r.className || r.tagName,
        screen: window.Gate0 && Gate0.current ? Gate0.current() : null }); });
      seen.set(r, now);
    });
  }
  function start() {
    scan();
    new MutationObserver(scan).observe(document.documentElement,
      { subtree: true, childList: true, characterData: true, attributes: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
"""

MEASURE = r"""() => {
  const R = b => ({ l: +b.left.toFixed(1), t: +b.top.toFixed(1), r: +b.right.toFixed(1), b: +b.bottom.toFixed(1) });
  const q = s => document.querySelector(s);
  const front = q('.s7-front'), card = front.getBoundingClientRect();
  const items = ['tag', 'en', 'ko', 'desc', 'quote'].map(k => {
    const e = q('.s7-' + k), cs = getComputedStyle(e), rg = document.createRange();
    rg.selectNodeContents(e);
    const rects = Array.from(rg.getClientRects()).filter(r => r.width > 0.5 && r.height > 0.5).map(R);
    return { k, fs: parseFloat(cs.fontSize), wb: cs.wordBreak, rects, text: e.textContent,
             clipped: e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1,
             lines: new Set(rects.map(r => Math.round(r.t))).size };
  });
  const mark = q('.s7-mark');
  const btn = Array.from(document.querySelectorAll('.s7 button')).find(b => b.textContent.trim() === '탑승하기');
  return { vw: innerWidth, vh: innerHeight, card: R(card), items, mark: mark ? R(mark.getBoundingClientRect()) : null,
           board: btn ? R(btn.getBoundingClientRect()) : null, boardOn: btn ? !btn.disabled : false,
           announce: R(q('.s7-announce').getBoundingClientRect()),
           frame: R(q('[data-g0-frame]').getBoundingClientRect()),
           cw: getComputedStyle(q('.s7-card')).getPropertyValue('--cw').trim(),
           wide: q('.g0-screen.s7').classList.contains('s7--wide') };
}"""


def inter(a, b):
    w = min(a["r"], b["r"]) - max(a["l"], b["l"])
    h = min(a["b"], b["b"]) - max(a["t"], b["t"])
    return w > 0.5 and h > 0.5


def check_layout(label, m, landscape=False):
    c = m["card"]
    for it in m["items"]:
        n = f"{label} {it['k']}"
        ok(f"{n} font >= {MIN_FS}px", it["fs"] >= MIN_FS - 0.05, f"{it['fs']}px")
        ok(f"{n} has line boxes", len(it["rects"]) > 0, "no rendered text")
        bad = [r for r in it["rects"] if r["l"] < c["l"] + INSET - 0.5 or r["r"] > c["r"] - INSET + 0.5
               or r["t"] < c["t"] + INSET - 0.5 or r["b"] > c["b"] - INSET + 0.5]
        ok(f"{n} inside the card (>= {INSET}px in)", not bad, f"card={c} out={bad}")
        ok(f"{n} not clipped", not it["clipped"], "")
        if it["k"] in ("ko", "desc", "quote"):
            ok(f"{n} word-break keep-all", it["wb"] == "keep-all", it["wb"])
    its = m["items"] + ([{"k": "mark", "rects": [m["mark"]]}] if m["mark"] else [])
    for i in range(len(its)):
        for j in range(i + 1, len(its)):
            hit = [(a, b) for a in its[i]["rects"] for b in its[j]["rects"] if inter(a, b)]
            ok(f"{label} {its[i]['k']} x {its[j]['k']} no overlap", not hit, str(hit[:2]))
    vh, vw = m["vh"], m["vw"]
    inview = lambda r: r["t"] >= -0.5 and r["b"] <= vh + 0.5 and r["l"] >= -0.5 and r["r"] <= vw + 0.5
    ok(f"{label} card in view", inview(c), f"{c} view {vw}x{vh}")
    ok(f"{label} her line in view", inview(m["announce"]), f"{m['announce']}")
    ok(f"{label} board button present and on", m["board"] is not None and m["boardOn"], "")
    if m["board"]:
        ok(f"{label} board button fully in view", inview(m["board"]), f"{m['board']} view {vw}x{vh}")
        ok(f"{label} her line above the button", m["announce"]["b"] <= m["board"]["t"] + 0.5, "")
        ok(f"{label} card clear of her line and button",
           not inter(c, m["announce"]) and not inter(c, m["board"]), "")


def lead_checks(label, live, t_mount, t_tap, t_lead_on):
    lead_hits = [e for e in live if e["text"] == LEAD and e["t"] >= t_mount - 1]
    ok(f"{label} lead announced exactly once", len(lead_hits) == 1, json.dumps(lead_hits, ensure_ascii=False))
    if lead_hits:
        e = lead_hits[0]
        ok(f"{label} lead announced politely", e["live"] in ("polite", "status"), e["live"])
        ok(f"{label} lead announced when it appears (not before)", t_lead_on - 5 <= e["t"] <= t_lead_on + 50,
           f"at {e['t'] - t_mount:.0f} ms after mount, shown at {t_lead_on - t_mount:.0f}")
    again = [e for e in live if e["text"] == LEAD and e["t"] >= t_tap]
    ok(f"{label} lead not re-announced after the tap", not again, json.dumps(again, ensure_ascii=False))


def run():
    page_path = PAGE
    root, url_path, body, _ = page_for(page_path)
    httpd = serve(APP, (url_path, body))
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    rel_root = os.path.relpath(root, APP)
    url = base + url_path
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        try:
            for (w, h) in PORTRAIT + [LAND]:
                landscape = (w, h) == LAND
                ctx = br.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, locale="ko-KR")
                pg = ctx.new_page()
                errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                pg.route(CDN, lambda r: r.abort())
                pg.route("https://fonts.googleapis.com/**", lambda r: r.abort())
                pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
                pg.add_init_script(INIT)
                pg.clock.install()
                pg.goto(url)
                pg.clock.run_for(800)
                variants = [(r, False) for r in RIDES]
                if (w, h) in [(320, 568), (390, 844)]:
                    variants += [("mist", True), ("elevator", True)]
                for ride, art in variants:
                    label = f"{w}x{h} {ride}{' +art' if art else ''}"
                    if art:
                        pg.evaluate("""() => { if (!window.__urlOrig) window.__urlOrig = Gate0.assets.url;
                          Gate0.assets.url = id => id.indexOf('ride-') === 0 ? '/test/ride/fixtures/ride-test.jpg'
                            : id === 'card-back' ? '/test/ride/fixtures/cardback-test.jpg' : null; }""")
                    pg.evaluate("() => { window.__mount = 0; window.__leadOn = 0; }")
                    pg.evaluate(f"() => Gate0.go('s7', {{ ride: '{ride}' }})")
                    for _ in range(200):   # the core may hold the mount until the old screen has faded
                        if pg.evaluate("() => window.__mount"):
                            break
                        pg.clock.run_for(10)
                    t_mount = pg.evaluate("() => window.__mount")
                    pg.clock.run_for(max(0, int(t_mount + 1500 - pg.evaluate("() => performance.now()"))))
                    t_lead_on = pg.evaluate("() => window.__leadOn || -1")
                    if art:
                        pg.wait_for_timeout(150)
                        pg.clock.run_for(50)
                    t_tap = pg.evaluate("() => performance.now()")
                    pg.click(".s7-card")
                    pg.clock.run_for(2500)
                    pg.wait_for_timeout(30)
                    # At tap+2500: is the dash still on, and what end time does its animation have? CSS animation
                    # time does not follow the stepped clock exactly here, so the end is read from the animation's
                    # own timing (delay + duration from the tap) and then forced with finish() to see the end state.
                    run_info = pg.evaluate("""() => { const r = document.querySelector('.g0-screen.s7:not(.g0-leaving) .s7-run');
                      if (!r) return { op: -1, end: null, op2: -1 };
                      const op = +getComputedStyle(r).opacity, an = r.getAnimations();
                      const end = an.length ? an[0].effect.getComputedTiming().endTime : null;
                      an.forEach(a => a.finish());
                      return { op, end, n: an.length, op2: +getComputedStyle(r).opacity }; }""")
                    run_op, run_op2 = run_info["op"], run_info["op2"]
                    pg.clock.run_for(900)
                    pg.clock.run_for(2600)
                    pg.wait_for_timeout(50)
                    m = pg.evaluate(MEASURE)
                    check_layout(label, m, landscape)
                    if landscape:
                        ok(f"{label} landscape button box inside the {h}px view",
                           m["board"] and m["board"]["t"] >= 0 and m["board"]["b"] <= h, f"{m['board']}")
                    if not art:
                        ok(f"{label} border light still lit at tap+2500", run_op > 0.5, f"opacity {run_op}")
                        ok(f"{label} border light animation ends at tap+3300 (as the GL trail)",
                           run_info["end"] is not None and abs(run_info["end"] - 3300) < 1, f"{run_info}")
                        ok(f"{label} border light off at its end", run_op2 < 0.05, f"{run_info}")
                    live = pg.evaluate("() => window.__live")
                    lead_checks(label, live, t_mount, t_tap, t_lead_on)
                    RESULTS.append({"case": label, "cw": m["cw"], "wide": m["wide"], "board": m["board"],
                                    "card": m["card"], "items": [{k: it[k] for k in ("k", "fs", "lines", "wb")}
                                                                 for it in m["items"]],
                                    "borderLight": run_info,
                                    "live": [e for e in live if e["t"] >= t_mount - 1]})
                    print(f"{label}: cw={m['cw']} fonts=" + ",".join(f"{it['k']}{it['fs']:.1f}/{it['lines']}l" for it in m["items"])
                          + f" board={m['board']['t'] if m['board'] else None}-{m['board']['b'] if m['board'] else None}"
                          + f" live={[e['text'][:14] for e in live if e['t'] >= t_mount - 1]}")
                    if SHOTS and (w, h) in [(320, 568), (390, 844), LAND]:
                        pg.wait_for_timeout(1300)   # let the real-time CSS transitions finish for the picture
                        pg.screenshot(path=str(Path(G0_OUT) / f"s7_{ride}{'_art' if art else ''}_{w}x{h}.png"))
                    pg.evaluate("() => Gate0.go('home')")
                    pg.clock.run_for(600)
                    pg.evaluate("() => { window.__live = []; if (window.__urlOrig) Gate0.assets.url = window.__urlOrig; }")
                ok(f"{w}x{h} no page errors", not errs, str(errs))
                ctx.close()
        finally:
            br.close()
            httpd.shutdown()
    name = "check_results_before.json" if BEFORE else "check_results.json"
    (Path(G0_OUT) / name).write_text(json.dumps({"page": str(page_path), "passed": PASSES, "failed": len(FAILS),
                                         "fails": FAILS, "cases": RESULTS}, ensure_ascii=False, indent=1),
                             encoding="utf-8")
    print(f"\nL16 check ({'BEFORE: old s7' if BEFORE else 'new s7'}): {PASSES + len(FAILS)} checks, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(run())
