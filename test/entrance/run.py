#!/usr/bin/env python3
"""Entrance harness (s1 to s4) for one target, motion mode and viewport, in headless Chrome.

  python3 test/entrance/run.py --target app|proto --mode default|blocked|reduced --vp 390x844 --port N

target app   : the built page (dist/index.html wrapped in test/entrance/preview.html by run_all.py)
target proto : the approved Stage 1 prototype (/home/claude/gate0_web/index.html, copied to proto.html)
mode default : Three.js request left alone (no network in this sandbox, so it fails by itself)
mode blocked : Three.js request aborted by the harness
mode reduced : prefers-reduced-motion: reduce (Three.js aborted too)
Google Fonts are aborted in every mode (no network here): fallback faces render.
Real time throughout (no clock faking), so pacing is measured, not assumed.
Writes shots/<target>_<mode>_<w>/*.png and results/<target>_<mode>_<w>.json.
"""
import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
CHECKPOINTS = [3, 8, 14, 22, 31]          # seconds into the monologue
NIGHTS = ["plain", "hopeful", "heavy", "wish"]

INIT = r"""
window.__e = { t0: null, first: null, mounts: [], secs: [], maxVisible: 0, overlaps: [], frames: 0 };
(function watch() {
  var c = document.querySelector('[data-g0-screens]');
  if (c) {
    var now = performance.now(), vis = [];
    Array.prototype.forEach.call(c.children, function (s) {
      if (!s.__rec) { s.__rec = { id: s.getAttribute('data-screen'), seen: now, full: null, leaving: null, gone: null };
        window.__e.secs.push(s.__rec); }
      var o = parseFloat(getComputedStyle(s).opacity), r = s.__rec;
      if (o > 0.01) vis.push(r.id);
      if (r.full == null && o >= 0.99 && !s.classList.contains('g0-leaving')) r.full = now;
      if (r.leaving == null && s.classList.contains('g0-leaving')) r.leaving = now;
    });
    window.__e.secs.forEach(function (r) { if (r.gone == null && r.leaving != null) {
      var alive = Array.prototype.some.call(c.children, function (s) { return s.__rec === r && parseFloat(getComputedStyle(s).opacity) > 0.01; });
      if (!alive) r.gone = now; } });
    window.__e.frames++;
    if (vis.length > window.__e.maxVisible) window.__e.maxVisible = vis.length;
    if (vis.length > 1 && window.__e.overlaps.length < 50) window.__e.overlaps.push([Math.round(now), vis.join('+')]);
  }
  requestAnimationFrame(watch);
})();
new MutationObserver(function (muts) {
  muts.forEach(function (m) { m.addedNodes.forEach(function (n) {
    if (n.nodeType !== 1) return;
    var isApp = n.matches && n.matches('section.g0-screen');
    var isProto = n.matches && n.matches('#poem .ln') && !window.__e.t0;
    if (isApp) window.__e.mounts.push([n.getAttribute('data-screen'), performance.now()]);
    if ((isApp && n.getAttribute('data-screen') === 's1' && !window.__e.t0) || isProto) {
      var t = performance.now(); window.__e.t0 = t;
      var sec = isApp ? n : document.getElementById('s1');
      requestAnimationFrame(function () {
        var sk = sec.querySelector(isApp ? '.s1-skip' : '#btn-skip');
        var r = sk && sk.getBoundingClientRect();
        var op = 1, x = sk; while (x && x.nodeType === 1) { op *= parseFloat(getComputedStyle(x).opacity); x = x.parentElement; }
        window.__e.first = { dtMs: performance.now() - t, skipText: sk && sk.textContent, skipEffectiveOpacity: op,
          skipRect: r && [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
          sections: isApp ? document.querySelectorAll('[data-g0-screens] > section').length : null,
          shownLines: sec.querySelectorAll(isApp ? '.g0-shown' : '.ln.on').length };
      });
    }
  }); });
}).observe(document, { subtree: true, childList: true });
"""

# ---- page-side probes -------------------------------------------------------------------------------
JS_CUR = {"app": "() => Gate0.current()",
          "proto": "() => document.querySelector('.screen.shown').id"}
JS_LINES = {"app": "() => document.querySelectorAll(\".g0-screen[data-screen='s1'] .g0-line.g0-shown\").length",
            "proto": "() => document.querySelectorAll('#poem .ln.on').length"}
SKIP_SEL = {"app": ".g0-screen[data-screen='s1']:not(.g0-leaving) .s1-skip", "proto": "#btn-skip"}

JS_SKIP_VISIBLE = r"""(sel) => {
  const s = document.querySelector(sel); if (!s) return { ok: false, why: 'missing' };
  const r = s.getBoundingClientRect(), cx = r.x + r.width / 2, cy = r.y + r.height / 2;
  const top = document.elementFromPoint(cx, cy);
  let op = 1, n = s; while (n && n.nodeType === 1) { op *= parseFloat(getComputedStyle(n).opacity); n = n.parentElement; }
  return { ok: (top === s || s.contains(top)) && op > 0.5 && r.top >= 0 && r.bottom <= innerHeight && r.height >= 44,
           opacity: +op.toFixed(2), rect: [r.x, r.y, r.width, r.height].map(Math.round), text: s.textContent };
}"""

# Everything visible on screen that is not S1 itself, a star layer, or the frame/stage structure.
JS_OVERLAY = r"""() => {
  const s1 = document.querySelector(".g0-screen[data-screen='s1']");
  const frame = document.querySelector('[data-g0-frame]');
  const layers = Array.from(frame.children).map(c => ({
    tag: c.tagName.toLowerCase(), cls: c.className, z: getComputedStyle(c).zIndex,
    opacity: getComputedStyle(c).opacity, blend: getComputedStyle(c).mixBlendMode,
    pointer: getComputedStyle(c).pointerEvents, children: c.children.length,
    text: (c.textContent || '').trim().slice(0, 40), bg: getComputedStyle(c).backgroundImage.slice(0, 40) }));
  const extra = [];
  document.querySelectorAll('body *').forEach(el => {
    if (s1.contains(el) || el === s1) return;
    if (el.closest('.g0-layer')) return;
    if (['STYLE', 'SCRIPT', 'LINK', 'TITLE', 'META'].includes(el.tagName)) return;
    if (el.matches('.g0-stage, .g0-frame, [data-g0-screens]')) return;
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (r.width && r.height && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0)
      extra.push(el.tagName.toLowerCase() + '.' + el.className);
  });
  return { sections: Array.from(document.querySelectorAll('[data-g0-screens] > section')).map(s => s.getAttribute('data-screen')),
           frameBackground: getComputedStyle(frame).backgroundImage, layers, extra,
           starsMode: Gate0.fx.mode(), starsAttr: frame.getAttribute('data-stars') };
}"""

JS_FIT = {"app": r"""() => {
  const box = document.querySelector(".g0-screen[data-screen='s1'] .s1-poem");
  const fs = parseFloat(getComputedStyle(box).fontSize), lh = parseFloat(getComputedStyle(box).lineHeight);
  const lines = Array.from(box.querySelectorAll('.g0-line'));
  const frameW = document.querySelector('[data-g0-frame]').getBoundingClientRect().width;
  return { fontPx: fs, boxW: box.clientWidth, frameW, boxRatio: +(box.clientWidth / frameW).toFixed(3),
           widestLine: Math.max(...lines.map(l => l.scrollWidth)), wrapped: lines.filter(l => l.offsetHeight > lh * 1.4).length,
           wrapMode: box.classList.contains('s1-wrap'), lines: lines.length };
}""", "proto": r"""() => {
  const box = document.getElementById('poem');
  const fs = parseFloat(getComputedStyle(box).fontSize), lh = parseFloat(getComputedStyle(box).lineHeight);
  const lines = Array.from(box.querySelectorAll('.ln'));
  const frameW = document.getElementById('app').getBoundingClientRect().width;
  return { fontPx: fs, boxW: box.clientWidth, frameW, boxRatio: +(box.clientWidth / frameW).toFixed(3),
           widestLine: Math.max(...lines.map(l => l.scrollWidth)), wrapped: lines.filter(l => l.offsetHeight > lh * 1.4).length,
           wrapMode: box.classList.contains('fit'), lines: lines.length };
}"""}

# Text rules on the live screen: no horizontal scroll, text blocks within 85% of the screen + keep-all.
JS_TEXT_RULES = r"""(id) => {
  const sec = document.querySelector(`.g0-screen[data-screen='${id}']:not(.g0-leaving)`);
  const frameW = document.querySelector('[data-g0-frame]').getBoundingClientRect().width;
  const bad = [];
  sec.querySelectorAll('p, h1, .g0-line, .s4-choice, .s3-sign').forEach(el => {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (r.width > frameW * 0.85 + 1) bad.push(['wide', el.className, Math.round(r.width)]);
    if (el.matches('p, h1, .g0-line') && cs.wordBreak !== 'keep-all') bad.push(['word-break', el.className, cs.wordBreak]);
    const lh = parseFloat(cs.lineHeight) / parseFloat(cs.fontSize);
    if (el.matches('p, h1, .g0-line') && Math.abs(lh - 1.5) > 0.01) bad.push(['line-height', el.className, lh]);
  });
  return { bad, hscroll: sec.scrollWidth > sec.clientWidth + 1 || document.documentElement.scrollWidth > innerWidth };
}"""

JS_STRINGS = r"""(id) => {
  const sec = document.querySelector(`.g0-screen[data-screen='${id}']:not(.g0-leaving)`);
  const out = [];
  const add = (k, el) => { if (el) out.push([k, (el.textContent || '').trim()]); };
  if (id === 's1') { sec.querySelectorAll('.g0-line').forEach((l, i) => add('line' + i, l)); add('skip', sec.querySelector('.s1-skip'));
    out.push(['stanzas', String(sec.querySelectorAll('.g0-stanza').length)]); }
  if (id === 's2') { add('greet', sec.querySelector('.s2-greet')); add('button', sec.querySelector('.s2-enter')); }
  if (id === 's3') { out.push(['signLabel', sec.querySelector('.s3-sign').getAttribute('aria-label')]);
    out.push(['signTiles', Array.from(sec.querySelectorAll('.s3-row')).map(r => Array.from(r.querySelectorAll('.s3-tile')).map(t => t.getAttribute('data-c')).join('')).join(' / ')]);
    out.push(['signShown', Array.from(sec.querySelectorAll('.s3-row')).map(r => Array.from(r.querySelectorAll('.s3-tile')).map(t => t.querySelector('.s3-ch').textContent || ' ').join('')).join(' / ')]);
    sec.querySelectorAll('.s3-say').forEach((p, i) => add('say' + i, p)); add('button', sec.querySelector('.s3-door')); }
  if (id === 's4') { add('title', sec.querySelector('.s4-title'));
    sec.querySelectorAll('.s4-choice').forEach(b => { add('name:' + b.dataset.night, b.querySelector('.s4-name')); add('desc:' + b.dataset.night, b.querySelector('.s4-desc')); }); }
  return out;
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="app")
    ap.add_argument("--mode", default="default")
    ap.add_argument("--vp", default="390x844")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--extras", action="store_true", help="skip test, hidden-page pause, image slot, greetings")
    a = ap.parse_args()
    w, h = (int(x) for x in a.vp.split("x"))
    tag = f"{a.target}_{a.mode}_{w}" + ("_extras" if a.extras else "")
    shots = HERE / "shots" / tag
    shots.mkdir(parents=True, exist_ok=True)
    (HERE / "results").mkdir(exist_ok=True)
    base = f"http://127.0.0.1:{a.port}/test/entrance/" + ("preview.html" if a.target == "app" else "proto.html")
    T = a.target
    res = {"tag": tag, "errors": [], "checks": {}, "times": {}}

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome",
                                    args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2,
                                  reduced_motion="reduce" if a.mode == "reduced" else "no-preference")
        page = ctx.new_page()
        page.on("pageerror", lambda e: res["errors"].append("pageerror: " + str(e)))
        page.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text
                and res["errors"].append("console: " + m.text))
        if a.mode in ("blocked", "reduced"):
            page.route(CDN, lambda r: r.abort())
        page.route("https://fonts.googleapis.com/**", lambda r: r.abort())
        page.route("https://fonts.gstatic.com/**", lambda r: r.abort())
        page.add_init_script(INIT)

        def shot(name):
            page.screenshot(path=str(shots / f"{name}.png"))

        def now():
            return page.evaluate("performance.now()")

        def wait_to(t0, ms):
            d = t0 + ms - now()
            if d > 0:
                page.wait_for_timeout(d)

        def cur():
            return page.evaluate(JS_CUR[T])

        page.goto(base, wait_until="commit")
        page.wait_for_function("window.__e && window.__e.first")
        shot("00_first_frame")
        e = page.evaluate("window.__e")
        t0 = e["t0"]
        res["checks"]["first_frame"] = e["first"]
        res["checks"]["first_screen"] = cur()
        if T == "app":
            res["checks"]["overlay_at_start"] = page.evaluate(JS_OVERLAY)
            res["checks"]["plain_at_start"] = page.evaluate("""() => { const f = document.querySelector('[data-g0-frame]');
                return { dataPlain: f.hasAttribute('data-plain'), frameBg: getComputedStyle(f).backgroundColor,
                  glowOpacity: getComputedStyle(f, '::before').opacity,
                  grainOpacity: getComputedStyle(document.querySelector('.g0-grain')).opacity,
                  s1Background: getComputedStyle(document.querySelector(".g0-screen[data-screen='s1']")).backgroundImage + ' / ' +
                    getComputedStyle(document.querySelector(".g0-screen[data-screen='s1']")).backgroundColor }; }""")
            res["checks"]["first_mount_order"] = [m[0] for m in e["mounts"]]
        page.wait_for_timeout(600)
        res["checks"]["fit"] = page.evaluate(JS_FIT[T])

        if not a.extras:
            # ---- monologue checkpoints
            mono = []
            for s in CHECKPOINTS:
                wait_to(t0, s * 1000)
                # state first (with the real moment it was read), then the picture
                st = page.evaluate("(a) => ({ at: performance.now(), lines: (" + JS_LINES[T] + ")(), skip: (" +
                                   JS_SKIP_VISIBLE + ")(a) })", SKIP_SEL[T])
                shot_at = now()
                shot(f"01_s1_{s:02d}s")
                mono.append({"t": s, "readAtMs": round(st["at"] - t0), "shotStartMs": round(shot_at - t0),
                             "shotEndMs": round(now() - t0), "lines": st["lines"], "skip": st["skip"], "screen": cur()})
            res["checks"]["monologue"] = mono
            if T == "app":
                res["strings_s1"] = page.evaluate(JS_STRINGS, "s1")
                res["checks"]["text_rules_s1"] = page.evaluate(JS_TEXT_RULES, "s1")
            # ---- automatic hand-off to s2
            page.wait_for_function(JS_CUR[T].replace("() =>", "() => (") + ") === 's2'", timeout=15000)
            res["times"]["s1_to_s2_ms"] = round(now() - t0)
            page.wait_for_timeout(1700)
            shot("02_s2")
            if T == "app":
                res["strings_s2"] = page.evaluate(JS_STRINGS, "s2")
                res["checks"]["text_rules_s2"] = page.evaluate(JS_TEXT_RULES, "s2")
            # ---- s3
            page.click(".g0-screen[data-screen='s2']:not(.g0-leaving) .s2-enter" if T == "app" else "#btn-enter")
            c = now()
            wait_to(c, 2100)
            shot("03_s3_midflap")
            wait_to(c, 10600)
            shot("04_s3_ready")
            if T == "app":
                res["checks"]["s3_ready_attr"] = page.evaluate(
                    "document.querySelector(\".g0-screen[data-screen='s3']\").getAttribute('data-s3')")
                res["strings_s3"] = page.evaluate(JS_STRINGS, "s3")
                res["checks"]["text_rules_s3"] = page.evaluate(JS_TEXT_RULES, "s3")
            # ---- s4
            page.click(".g0-screen[data-screen='s3']:not(.g0-leaving) .s3-door" if T == "app" else "#btn-door")
            c = now()
            wait_to(c, 2000)
            shot("05_s4")
            if T == "app":
                res["strings_s4"] = page.evaluate(JS_STRINGS, "s4")
                res["checks"]["text_rules_s4"] = page.evaluate(JS_TEXT_RULES, "s4")
                # ---- hand-off into s5 for each night
                hand = []
                for i, night in enumerate(NIGHTS):
                    if i > 0:
                        page.evaluate("() => { Gate0.newNight(); Gate0.go('s4'); }")
                        page.wait_for_timeout(1600)
                    page.click(f".g0-screen[data-screen='s4']:not(.g0-leaving) .s4-choice[data-night='{night}']")
                    # S4 holds the lit card for a short beat (380 ms, 150 ms reduced) before Gate0.next(), so
                    # wait for the hand-off (up to 3 s, the limit in s4_choice.py) instead of reading at +120 ms.
                    tap = now()
                    try:
                        page.wait_for_function("() => Gate0.current() === 's5'", timeout=3000, polling=20)
                    except Exception:
                        pass
                    after = page.evaluate("() => ({ screen: Gate0.current(), night: Gate0.session.night })")
                    after["ms"] = round(now() - tap)
                    page.wait_for_timeout(1500)
                    shot(f"06_s5_{night}")
                    hand.append({"night": night, **after})
                res["checks"]["handoff"] = hand
                res["checks"]["screens_lifecycle"] = page.evaluate("""() => ({ maxVisible: window.__e.maxVisible,
                    overlaps: window.__e.overlaps, frames: window.__e.frames,
                    secs: window.__e.secs.map(r => ({ id: r.id, seen: Math.round(r.seen), full: r.full && Math.round(r.full),
                      leaving: r.leaving && Math.round(r.leaving), gone: r.gone && Math.round(r.gone) })) })""")
            else:
                page.click(".choice >> nth=0")
                page.wait_for_timeout(1400)
                shot("06_s4_after_pick")
        else:
            ex = {}
            # ---- skip right away
            page.wait_for_timeout(300)
            page.click(SKIP_SEL[T])
            c = now()
            page.wait_for_timeout(60)
            ex["skip"] = page.evaluate("""() => ({ screen: Gate0.current(),
                s2MountedWithin60ms: !!document.querySelector(".g0-screen[data-screen='s2'] .s2-greet"),
                s1Opacity: (s => s ? getComputedStyle(s).opacity : 'removed')(document.querySelector(".g0-screen[data-screen='s1']")) })""")
            shot("10_after_skip_60ms")
            page.wait_for_timeout(900)
            shot("11_after_skip_960ms")
            ex["skip"]["sections_after_960ms"] = page.evaluate(
                "Array.from(document.querySelectorAll('[data-g0-screens] > section')).map(s => s.getAttribute('data-screen'))")
            # ---- every greeting turns up on repeated entries
            # each entry mounts only after the previous screen has faded out, so wait for it every time
            seen = page.evaluate("""async () => { const s = new Set(); const sleep = ms => new Promise(r => setTimeout(r, ms));
                for (let i = 0; i < 30; i++) { const sec = Gate0.go('s2');
                  for (let k = 0; k < 100 && !(sec.isConnected && sec.querySelector('.s2-greet')); k++) await sleep(20);
                  s.add(sec.querySelector('.s2-greet').textContent); } return Array.from(s); }""")
            ex["greetings_seen_in_30_entries"] = seen
            # ---- page hidden pauses the monologue
            m0 = page.evaluate("""async () => { const sec = Gate0.go('s1');
                while (!sec.isConnected) await new Promise(r => setTimeout(r, 5)); return performance.now(); }""")
            wait_to(m0, 2000)
            page.evaluate("""() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
                Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
                document.dispatchEvent(new Event('visibilitychange')); }""")
            wait_to(m0, 8000)
            hidden_lines = page.evaluate(JS_LINES[T])
            page.evaluate("""() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => false });
                Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' });
                document.dispatchEvent(new Event('visibilitychange')); }""")
            wait_to(m0, 9100)
            before = page.evaluate(JS_LINES[T])
            wait_to(m0, 9900)
            after = page.evaluate(JS_LINES[T])
            ex["hidden_pause"] = {"lines_at_8s_hidden_since_2s": hidden_lines,
                                  "lines_at_9.1s_(expect_1)": before, "lines_at_9.9s_(expect_2)": after,
                                  "ok": hidden_lines == 1 and before == 1 and after == 2}
            # ---- leaving cancels the sequence: go to s4 mid-monologue, wait past the auto hand-off time
            page.evaluate("""async () => { const sec = Gate0.go('s1');
                while (!sec.isConnected) await new Promise(r => setTimeout(r, 5)); }""")
            page.wait_for_timeout(1500)
            ex["timers_cancelled_on_leave"] = page.evaluate("""() => new Promise(res => {
                const old = document.querySelector(".g0-screen[data-screen='s1']:not(.g0-leaving)");
                const shownBefore = old.querySelectorAll('.g0-shown').length;
                Gate0.go('s4');
                const timersAfter = Gate0._scope().timers.length;
                setTimeout(() => res({ shownBefore, shownAfter4s: old.querySelectorAll('.g0-shown').length,
                    coreTimersAfterLeave: timersAfter, screen: Gate0.current() }), 4000); })""")
            # ---- terminal image slot filled (fixture), then emptied
            svg = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='390' height='844'>"
                   "<rect width='390' height='844' fill='%2326254D'/><circle cx='195' cy='300' r='120' fill='%23F4C95D'/>"
                   "<rect x='60' y='520' width='270' height='200' fill='%23C9B6E4'/></svg>")
            page.evaluate(f"() => {{ Gate0.assets.manifest.images.terminal = \"{svg}\"; Gate0.go('s3'); }}")
            page.wait_for_timeout(2600)
            ex["slot_filled"] = page.evaluate("""() => { const s = document.querySelector(".g0-screen[data-screen='s3']:not(.g0-leaving)");
                const sl = s.querySelector('.g0-slot'); return { slot: !!sl, scrim: !!(sl && sl.querySelector('.g0-slot__scrim')),
                scrimBg: sl ? getComputedStyle(sl.querySelector('.g0-slot__scrim')).backgroundImage : null,
                starsAttr: document.querySelector('[data-g0-frame]').getAttribute('data-stars') }; }""")
            page.wait_for_timeout(8500)
            shot("12_s3_slot_filled_ready")
            page.click(".g0-screen[data-screen='s3']:not(.g0-leaving) .s3-door")
            page.wait_for_timeout(1200)
            ex["slot_after_leave"] = page.evaluate("""() => ({ starsAttr: document.querySelector('[data-g0-frame]').getAttribute('data-stars'),
                slotsLeft: document.querySelectorAll('.g0-slot').length, screen: Gate0.current() })""")
            page.evaluate("() => { Gate0.assets.manifest.images.terminal = null; Gate0.go('s3'); }")
            page.wait_for_timeout(1500)
            ex["slot_empty"] = page.evaluate("""() => ({ slot: !!document.querySelector(".g0-screen[data-screen='s3']:not(.g0-leaving) .g0-slot"),
                starsAttr: document.querySelector('[data-g0-frame]').getAttribute('data-stars') })""")
            res["checks"]["extras"] = ex
        browser.close()

    (HERE / "results" / f"{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{tag}] done, {len(res['errors'])} error(s)")


if __name__ == "__main__":
    main()
