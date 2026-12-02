#!/usr/bin/env python3
"""Gate 0 endurance run (L30): many consecutive nights in ONE tab, never reloaded, measuring what grows or
lingers between nights. Test-only; it never edits the app.

Plan per pass: rounds of plain, hopeful, heavy, wish (home -> 오늘 밤의 여행 each time). After each hopeful
night the driver visits My Universe and comes back; after each wish night, the profile. Night 1 is a first
visit (S6 shown, skipped); night 4 is the first wish night (S6 shown, filled and saved); later wish nights
have a profile, so no S6. All input is real clicks and typing; Math.random is seeded per call site (same
scheme as test/full_flow.py).

Every night is measured at the same resting point: home, 2 s (app time) after arrival. See
test/endurance/instrument.js for what is wrapped. Measures per night: listeners on window/document (by
type and by owning script label) and on detached nodes; pending timers, intervals, animation frames
pending at rest and callbacks per second at rest; running CSS/Web animations; live <canvas> elements and
canvas contexts alive after a forced GC (attached / detached), WebGL contexts made vs lost; Three.js
stand-in objects made vs disposed; DOM element count, detached HTMLElements (Runtime.queryObjects, grouped
by detached root) and JS heap used after HeapProfiler.collectGarbage; object URLs outstanding; Audio
elements made / alive; localStorage size, journal length (one entry per night) and session reset by
newNight (read at S4); live Mutation/Resize/IntersectionObservers; console errors/warnings and
Gate0.debug.snapshot() errors. Pass B adds frame windows (s5 dust, s7 flip, s8 tunnel) and long tasks.

Passes (each writes loop/L30/pass_<name>.json atomically; a pass with a complete JSON is skipped, so the
run resumes per pass after a restart):
  A              clean page, 12 nights, time warp k=12 (fast virtual clock), Three.js = L06 stand-in, dpr 1
  B              clean page, 12 nights, CPU 4x (CDP Emulation.setCPUThrottlingRate), Three.js blocked (2D),
                 dpr 2, real time (k=1) inside frame windows, k=8 elsewhere; windows in rounds 1 and 3
  seed-listener  4 nights; page copy: screens/s4.js mount adds a window "orientationchange" listener, never removed
  seed-canvas    4 nights; page copy: screens/s9.js mount leaves one canvas in the frame and keeps a second (detached
                 after unmount) in a closure array; both have a 2D context
  report         build loop/L30/report.txt from the JSON files (no browser)

Usage: python3 test/endurance/run.py [--pass A|B|seed-listener|seed-canvas|report|all] [--nights N]
         [--fresh] [--page FRAGMENT] [--out DIR]
  --page   built fragment to drive (default loop/L30/index.html, built from the last commit)
  --out    where pass JSONs and report.txt go (default loop/L30)
Run each browser pass on its own under `flock /tmp/gate0.lock`; report needs no lock.
"""
import argparse
import functools
import http.server
import json
import math
import os
import re
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
DEFAULT_PAGE = APP / "loop" / "L30" / "index.html"
DEFAULT_OUT = APP / "loop" / "L30"
STAND_IN = APP / "loop" / "L06" / "three_raster.js"
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
FROZEN_MS = 1794488400000  # 2026-11-12 22:00 KST; the warp runs on from here, so every night has one date
HEAVY_TEXT = "오늘 회의에서 했던 말이 계속 마음에 걸려요. 그래도 괜찮아요."
WISH_TEXT = "그 사람과 다시 편하게 웃으며 이야기하고 싶어요."
SEED = 20261116
NAV_SKIP = {"카드 저장·공유", "배경화면 받기", "받기", "닫기", "파일로 저장", "이전"}
NEW_TRIP = "오늘 밤의 여행"
ROUND = ["plain", "hopeful", "heavy", "wish"]

PASSES = {
    "A": dict(nights=12, k=12, three="standin", cpu=1, dpr=1, windows=False, seed=None),
    "B": dict(nights=12, k=8, three="blocked", cpu=4, dpr=2, windows=True, seed=None),
    "seed-listener": dict(nights=4, k=12, three="standin", cpu=1, dpr=1, windows=False, seed="listener"),
    "seed-canvas": dict(nights=4, k=12, three="standin", cpu=1, dpr=1, windows=False, seed="canvas"),
}

# Seeded Math.random, one stream per call site (copied from test/full_flow.py so other workers' edits there
# cannot change this run). This tab never reloads, so only load 0 is used.
SEED_JS = r"""(seed => {
  const base = String(seed);
  const streams = new Map();
  const hash = (str, h) => { for (let i = 0; i < str.length; i++) h = Math.imul(h ^ str.charCodeAt(i), 16777619);
    return h >>> 0; };
  Math.random = function random() {
    const lim = Error.stackTraceLimit;
    Error.stackTraceLimit = 2;
    const line = (new Error().stack || '').split('\n')[2] || '';
    Error.stackTraceLimit = lim;
    const m = /:(\d+):(\d+)\)?\s*$/.exec(line);
    const key = m ? m[1] + ':' + m[2] : line.trim();
    let s = streams.get(key);
    if (s === undefined) s = hash(key, hash(base, 2166136261));
    s = (s + 0x6D2B79F5) >>> 0;
    streams.set(key, s);
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
})"""

PICK = r"""([kind, arg, avoid]) => {
  const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  if (!sec) return null;
  document.querySelectorAll('[data-ff]').forEach(e => e.removeAttribute('data-ff'));
  const vis = e => {
    if (!e || e.disabled) return false;
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    for (let n = e; n && n !== sec.parentNode; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05 ||
          cs.pointerEvents === 'none') return false;
    }
    return true;
  };
  const all = s => Array.from(sec.querySelectorAll(s)).filter(vis);
  let el = null;
  if (kind === 'sel') el = all(arg)[0] || null;
  else if (kind === 'text') el = all('button, [role=button]').find(b => b.textContent.trim() === arg) || null;
  else if (kind === 'lastbtn') {
    const bs = all('button, [role=button]').filter(b => !avoid.includes(b.textContent.trim()));
    el = bs.length ? bs[bs.length - 1] : null;
  } else if (kind === 'primary') {
    const bs = all('.g0-btn--primary').filter(b => !avoid.includes(b.textContent.trim()));
    el = bs.length ? bs[bs.length - 1] : null;
  } else if (kind === 'fields') {
    return all('textarea, input:not([type=checkbox]):not([type=email])')
      .filter(f => !f.value).map((f, i) => { f.setAttribute('data-ff' + i, ''); return f.type || 'textarea'; });
  } else if (kind === 'checkbox') {
    el = all('input[type=checkbox]').filter(c => !c.checked)[0] || null;
  }
  if (!el) return null;
  el.setAttribute('data-ff', '');
  return (el.tagName + ' ' + el.textContent.trim()).slice(0, 40);
}"""

DETACHED_FN = r"""function () {
  var arr = this, det = 0, skipped = 0, roots = new Map();
  for (var i = 0; i < arr.length; i++) {
    var e = arr[i], conn;
    try { conn = e.isConnected; } catch (x) { skipped++; continue; } // prototype objects (HTMLDivElement.prototype, ...)
    if (conn) continue;
    det++;
    var r = e;
    while (r.parentNode && r.parentNode.nodeType === 1) r = r.parentNode;
    var ds = r.getAttribute && r.getAttribute('data-screen');
    var cls = typeof r.className === 'string' && r.className.trim() ? '.' + r.className.trim().split(/\s+/).slice(0, 2).join('.') : '';
    var key = r.tagName.toLowerCase() + (ds ? '[data-screen=' + ds + ']' : '') + cls;
    roots.set(key, (roots.get(key) || 0) + 1);
  }
  return { total: arr.length - skipped, detached: det, roots: Array.from(roots).sort(function (a, b) { return b[1] - a[1]; }).slice(0, 10) };
}"""


def log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------------------------------- page
def wrap(frag):
    return ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            + frag + "</head><body></body></html>\n")


def inject_mount(frag, label, code):
    """Insert code at the start of the mount function of the script labelled `label`."""
    start = frag.index(f"<script>/* {label} */")
    end = frag.index("</script>", start)
    body = frag[start:end]
    m = re.search(r"mount: function \(root[^)]*\) \{|function mount\(root[^)]*\) \{", body)
    if not m:
        raise SystemExit(f"seed: no mount function in {label}")
    at = start + m.end()
    return frag[:at] + "\n" + code + "\n" + frag[at:]


SEED_LISTENER = ('window.addEventListener("orientationchange", function () { /* L30 seeded leak */ });')
SEED_CANVAS = ('(function () { /* L30 seeded leak */ var f = document.querySelector("[data-g0-frame]");'
               ' var a = document.createElement("canvas"); a.className = "l30-seed-left"; a.width = 8; a.height = 8;'
               ' a.getContext("2d"); f.appendChild(a);'
               ' var b = document.createElement("canvas"); b.className = "l30-seed-kept"; b.width = 8; b.height = 8;'
               ' b.getContext("2d"); root.appendChild(b); (window.__l30keep = window.__l30keep || []).push(b); })();')


def page_text(frag_path, seed):
    frag = Path(frag_path).read_text(encoding="utf-8")
    if seed == "listener":
        frag = inject_mount(frag, "screens/s4.js", SEED_LISTENER)
    elif seed == "canvas":
        frag = inject_mount(frag, "screens/s9.js", SEED_CANVAS)
    return wrap(frag)


def script_ranges(text):
    """[[first line, last line, label]] (1-based) of every <script>/* label */ ... </script> in text."""
    out, lines = [], text.split("\n")
    i = 0
    while i < len(lines):
        m = re.match(r"\s*<script>/\* (.+?) \*/", lines[i])
        if m:
            j = i
            while j < len(lines) and "</script>" not in lines[j]:
                j += 1
            out.append([i + 1, j + 1, m.group(1)])
            i = j
        i += 1
    return out


def serve(root, path, data):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.split("?")[0] == path:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            super().do_GET()
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


# ------------------------------------------------------------------------------------------- driver
class Stuck(Exception):
    pass


class Pass:
    def __init__(self, pw, name, cfg, frag_path, out_dir):
        self.name, self.cfg, self.out = name, cfg, out_dir
        text = page_text(frag_path, cfg["seed"])
        self.ranges = script_ranges(text)
        self.httpd = serve(Path(frag_path).resolve().parent, "/l30_endurance.html", text.encode("utf-8"))
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/l30_endurance.html"
        self.browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome",
                                          args=["--js-flags=--expose-gc", "--no-proxy-server"])
        self.ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=cfg["dpr"],
                                            locale="ko-KR")
        self.page = self.ctx.new_page()
        self.console, self.pageerrors = [], []
        self.page.on("console", self._console)
        self.page.on("pageerror", lambda e: self.pageerrors.append({"night": self.night_no, "text": str(e)[:300]}))
        stand_in = STAND_IN.read_text(encoding="utf-8") + "\n" + (HERE / "three_count.js").read_text(encoding="utf-8")

        def route(r):
            u = r.request.url
            if u.startswith("http://127.0.0.1"):
                return r.continue_()
            if u == CDN and cfg["three"] == "standin":
                return r.fulfill(status=200, content_type="application/javascript", body=stand_in)
            return r.abort()
        self.page.route("**/*", route)
        self.page.add_init_script("window.__L30CFG = " + json.dumps(
            {"k": cfg["k"], "frozenMs": FROZEN_MS, "ranges": self.ranges}) + ";")
        self.page.add_init_script(f"{SEED_JS}({SEED})")
        self.page.add_init_script((HERE / "instrument.js").read_text(encoding="utf-8"))
        self.cdp = self.ctx.new_cdp_session(self.page)
        self.cdp.send("Animation.enable")
        if cfg["cpu"] > 1:
            self.cdp.send("Emulation.setCPUThrottlingRate", {"rate": cfg["cpu"]})
        self.k = cfg["k"]
        self.night_no = 0
        self.nights, self.windows, self.notes, self.fails = [], [], [], []

    def _console(self, m):
        if m.type in ("error", "warning"):
            t = m.text
            if "Failed to load resource" in t:
                return
            self.console.append({"night": self.night_no, "type": m.type, "text": t[:300]})

    def set_k(self, k):
        self.k = k
        self.page.evaluate("k => __L30.setK(k)", k)
        try:
            self.cdp.send("Animation.setPlaybackRate", {"playbackRate": float(k)})
        except Exception as e:  # noqa: BLE001
            self.notes.append(f"Animation.setPlaybackRate failed: {e}")

    def close(self):
        try:
            self.browser.close()
        finally:
            self.httpd.shutdown()

    # ------------------------------------------------------------------- input helpers
    def cur(self):
        return self.page.evaluate("window.Gate0 ? Gate0.current() : null")

    def click(self, kind, arg=None, avoid=()):
        what = self.page.evaluate(PICK, [kind, arg, list(avoid)])
        if not what:
            return None
        try:
            self.page.locator("[data-ff]").first.click(timeout=2000)
        except Exception:
            return None
        return what

    def fill_fields(self, text_for):
        kinds = self.page.evaluate(PICK, ["fields", None, []]) or []
        for i, kd in enumerate(kinds):
            try:
                self.page.locator(f"[data-ff{i}]").first.fill(text_for(kd, i), timeout=2000)
            except Exception:
                pass
        return len(kinds)

    def wait_app(self, ms):
        """Wait ms of app time (real ms / k)."""
        self.page.wait_for_timeout(max(15, ms / self.k))

    # ------------------------------------------------------------------- frame windows
    def window(self, name, real_ms=None, until=None, limit_ms=20000):
        self.set_k(1)
        self.page.evaluate("n => __L30.winStart(n)", name)
        t0 = time.time()
        if real_ms:
            self.page.wait_for_timeout(real_ms)
        else:
            while time.time() - t0 < limit_ms / 1000 and not self.page.evaluate(until):
                self.page.wait_for_timeout(250)
        w = self.page.evaluate("__L30.winStop()")
        w["night"], w["nightType"], w["realMs"] = self.night_no, self.night_type, round((time.time() - t0) * 1000)
        self.windows.append(w)
        self.set_k(self.cfg["k"])
        log(f"    window {name}: {w['frames']} frames avg {w['avg']} ms max {w['max']} ms, script/frame avg "
            f"{w['scriptAvg']} max {w['scriptMax']} ms, long tasks {len(w['longTasks'])}")

    # ------------------------------------------------------------------- one night
    def run_night(self, night, s6):
        self.night_type = night
        limit = 240 if self.cfg["cpu"] > 1 else 150
        t0 = time.time()
        seen, last, s6_count = [], None, 0
        win_on = self.cfg["windows"] and ((self.night_no - 1) // 4) in (0, 2)
        done = set()
        before = len(self.page.evaluate("Gate0.store.get('journal', [])"))
        session_at_s4 = None
        while True:
            if time.time() - t0 > limit:
                raise Stuck(f"night {self.night_no} {night}: stuck on {last} after {limit}s; path {' > '.join(seen)}")
            cur = self.cur()
            if cur != last:
                seen.append(cur)
                last = cur
                if cur == "s6":
                    s6_count += 1
                if cur == "s4" and session_at_s4 is None:
                    session_at_s4 = self.page.evaluate("__L30.session()")
                if cur == "s8":
                    self.page.evaluate("__L30.s8reset()")
            if cur == "home" and len(seen) > 1:
                break
            if cur == "s1":
                self.click("sel", ".s1-skip") or self.click("lastbtn")
            elif cur in ("s2", "s3"):
                self.click("lastbtn")
            elif cur == "s4":
                self.click("sel", f"[data-night={night}]")
            elif cur == "s5":
                if night == "wish" and self.click("sel", ".s5-cat[data-cat=love]"):
                    pass
                else:
                    if self.fill_fields(lambda kd, i: HEAVY_TEXT if night == "heavy" else WISH_TEXT):
                        self.wait_app(200)
                    go = self.page.evaluate(PICK, ["sel", ".s5-go", []])
                    if go:
                        if win_on and night == "heavy" and "dust" not in done:
                            done.add("dust")
                            self.set_k(1)
                            self.page.locator("[data-ff]").first.click(timeout=2000)
                            self.window("s5 dust", real_ms=6000)
                        else:
                            self.click("sel", ".s5-go")
            elif cur == "s6":
                if s6 == "skip":
                    self.click("sel", ".g0r-skip")
                else:
                    self.fill_fields(lambda kd, i: "2031" if kd == "number" else
                                     (f"미래의 답 {i + 1}" if kd == "textarea" else "별"))
                    self.click("primary", avoid=("이전",))
            elif cur == "s7":
                if win_on and "flip" not in done:
                    what = self.page.evaluate(PICK, ["sel", "[role=button]", []])
                    if what and self.page.evaluate("!!document.querySelector('[data-screen=s7] [role=button]:not([aria-disabled=true])')"):
                        done.add("flip")
                        self.set_k(1)
                        try:
                            self.page.locator("[data-ff]").first.click(timeout=2000)
                            self.window("s7 flip", real_ms=3000)
                        except Exception:
                            self.set_k(self.cfg["k"])
                else:
                    self.click("sel", "[role=button]") or self.click("lastbtn")
            elif cur == "s8":
                if win_on and "tunnel" not in done:
                    d = self.page.evaluate("+(document.querySelector('[data-screen=s8]') || {getAttribute(){return 0}}).getAttribute('data-duration') || 0")
                    if d and self.page.evaluate("__L30.s8()") >= 0.45 * d:
                        done.add("tunnel")
                        self.window("s8 tunnel", until=f"__L30.s8() >= {0.65 * d}", limit_ms=30000)
            elif cur == "s9":
                self.click("checkbox")
                self.click("lastbtn", avoid=NAV_SKIP)
            self.wait_app(400 if cur != "s8" else 1000)
        j = self.page.evaluate("Gate0.store.get('journal', [])")
        return {"path": seen, "s6": s6_count, "journalBefore": before, "journalAfter": len(j),
                "entry": j[-1] if len(j) > before else None, "sessionAtS4": session_at_s4,
                "seconds": round(time.time() - t0, 1)}

    # ------------------------------------------------------------------- rest point
    def rest(self):
        arrived = self.page.evaluate("__L30.vnow()")
        self.page.wait_for_function(f"__L30.vnow() - {arrived} >= 2000", polling=50)
        self.set_k(1)
        r = self.page.evaluate("__L30.rest()")
        c0 = self.page.evaluate("__L30.rafCounts()")
        self.page.wait_for_timeout(1000)
        c1 = self.page.evaluate("__L30.rafCounts()")
        r["rafPerSec"] = {kk: c1.get(kk, 0) - c0.get(kk, 0) for kk in c1 if c1.get(kk, 0) - c0.get(kk, 0) > 0}
        for _ in range(2):
            self.cdp.send("HeapProfiler.collectGarbage")
        self.page.wait_for_timeout(50)
        for _ in range(2):
            self.cdp.send("HeapProfiler.collectGarbage")
        r["weak"] = self.page.evaluate("__L30.restWeak()")
        r["heapUsed"] = self.cdp.send("Runtime.getHeapUsage")["usedSize"]
        try:
            proto = self.cdp.send("Runtime.evaluate", {"expression": "HTMLElement.prototype", "objectGroup": "l30"})
            objs = self.cdp.send("Runtime.queryObjects", {"prototypeObjectId": proto["result"]["objectId"],
                                                          "objectGroup": "l30"})
            res = self.cdp.send("Runtime.callFunctionOn", {"functionDeclaration": DETACHED_FN,
                                                           "objectId": objs["objects"]["objectId"],
                                                           "returnByValue": True, "objectGroup": "l30"})
            r["elements"] = res["result"].get("value") or {"error": json.dumps(res)[:400]}
        except Exception as e:  # noqa: BLE001
            r["elements"] = {"error": str(e)}
        finally:
            try:
                self.cdp.send("Runtime.releaseObjectGroup", {"objectGroup": "l30"})
            except Exception:
                pass
        self.set_k(self.cfg["k"])
        return r

    def visit(self, title, want):
        if not self.click("text", title):
            self.fails.append(f"night {self.night_no}: home button {title!r} not found")
            return
        for _ in range(60):
            self.wait_app(300)
            if self.cur() == want:
                break
        self.wait_app(1500)
        back = None
        if self.cur() == want:
            back = self.click("lastbtn", avoid=NAV_SKIP)
        for _ in range(40):
            self.wait_app(300)
            if self.cur() == "home":
                break
        how = f"button {back!r}" if back else None
        if self.cur() != "home":
            self.page.evaluate("Gate0.go('home')")
            how = "Gate0.go('home') (no way back found)"
            self.wait_app(1200)
        self.notes.append(f"night {self.night_no}: visited {want}, back to home by {how}")
        self.wait_app(800)

    # ------------------------------------------------------------------- the pass
    def run(self, nights):
        self.page.goto(self.url)
        self.page.wait_for_function("window.Gate0 && Gate0.current() && window.__L30")
        self.set_k(self.cfg["k"])
        t_all = time.time()
        for i in range(nights):
            self.night_no = i + 1
            night = ROUND[i % 4]
            if i > 0:
                if not self.click("text", NEW_TRIP):
                    raise Stuck(f"night {self.night_no}: {NEW_TRIP} not clickable on {self.cur()}")
            s6 = "skip" if i == 0 else ("fill" if i == 3 else None)
            info = self.run_night(night, s6)
            rest = self.rest()
            info.update({"night": self.night_no, "type": night, "rest": rest})
            self.nights.append(info)
            log(f"  [{self.name}] night {self.night_no:2d} {night:7s} {' > '.join(info['path'])} "
                f"({info['seconds']}s) win/doc listeners {rest['win']['total']}/{rest['doc']['total']} "
                f"timers {rest['timers']['total']} raf {rest['rafPending']['total']} anim {rest['anim']['total']} "
                f"canvas {rest['canvasDom']['total']} ctx {rest['weak']['ctx']['alive']} "
                f"detached {rest['elements'].get('detached')} heap {rest['heapUsed'] / 1e6:.1f}MB "
                f"journal {len(rest['journal'] or [])}")
            if night == "hopeful":
                self.visit("나의 여정 기록", "universe")
            elif night == "wish":
                self.visit("미래의 나", "profile")
        lt = self.page.evaluate("__L30.longTasks()")
        return {"pass": self.name, "cfg": self.cfg, "complete": True, "nights": self.nights,
                "windows": self.windows, "longTasks": lt, "console": self.console, "pageerrors": self.pageerrors,
                "notes": self.notes, "fails": self.fails, "seconds": round(time.time() - t_all, 1),
                "ranges": self.ranges}


def run_pass(name, frag, out_dir, nights=None, fresh=False):
    from playwright.sync_api import sync_playwright
    dest = out_dir / f"pass_{name}.json"
    if dest.exists() and not fresh:
        try:
            if json.loads(dest.read_text()).get("complete"):
                log(f"[{name}] already complete ({dest}); skipped (use --fresh to redo)")
                return True
        except Exception:
            pass
    cfg = PASSES[name]
    n = nights or cfg["nights"]
    log(f"[{name}] {n} nights, k={cfg['k']}, cpu x{cfg['cpu']}, three={cfg['three']}, dpr={cfg['dpr']}, "
        f"seed={cfg['seed']}")
    with sync_playwright() as pw:
        p = Pass(pw, name, cfg, frag, out_dir)
        try:
            res = p.run(n)
        except Stuck as e:
            log(f"[{name}] STUCK: {e}")
            res = {"pass": name, "cfg": cfg, "complete": False, "error": str(e), "nights": p.nights,
                   "windows": p.windows, "console": p.console, "pageerrors": p.pageerrors, "notes": p.notes}
        finally:
            p.close()
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    os.replace(tmp, dest)
    log(f"[{name}] wrote {dest} ({res.get('seconds', '?')} s, complete={res['complete']})")
    return res["complete"]


# ------------------------------------------------------------------------------------------- analysis
def owner_file(label):
    m = re.match(r"(screens|core|content)/([\w.-]+\.js)", label or "")
    if m:
        return f"src/{m.group(1)}/{m.group(2)}"
    m = re.search(r"\[data-screen=(\w+)\]", label or "")
    if m:
        return f"src/screens/{m.group(1)}.js"
    return label or "?"


def series(nights):
    """{metric: [value per night]} flattened from the rest records."""
    out = {}

    def put(key, i, v):
        out.setdefault(key, [0] * len(nights))[i] = v
    for i, n in enumerate(nights):
        r = n["rest"]
        w = r["weak"]
        put("listeners on window (total)", i, r["win"]["total"])
        put("listeners on document (total)", i, r["doc"]["total"])
        for kk, v in r["win"]["keys"].items():
            put("listeners on window: " + kk, i, v)
        for kk, v in r["doc"]["keys"].items():
            put("listeners on document: " + kk, i, v)
        put("listeners on detached nodes (total)", i, w["detached"]["total"])
        for kk, v in w["detached"]["keys"].items():
            put("listeners on detached nodes: " + kk, i, v)
        put("listeners on other targets (total)", i, w["other"]["total"])
        for kk, v in w["other"]["keys"].items():
            put("listeners on other targets: " + kk, i, v)
        put("listeners on live nodes (total)", i, r["nodeLive"])
        put("pending timeouts (total)", i, r["timers"]["total"])
        for kk, v in r["timers"]["byOwner"].items():
            put("pending timeout: " + kk, i, v)
        put("intervals (total)", i, r["intervals"]["total"])
        for kk, v in r["intervals"]["byOwner"].items():
            put("interval: " + kk, i, v)
        put("rAF pending at rest (total)", i, r["rafPending"]["total"])
        for kk, v in r["rafPending"]["byOwner"].items():
            put("rAF pending: " + kk, i, v)
        put("rAF callbacks per s at rest (total)", i, sum(r["rafPerSec"].values()))
        for kk, v in r["rafPerSec"].items():
            put("rAF callbacks per s: " + kk, i, v)
        put("running animations at rest (total)", i, r["anim"]["total"])
        for kk, v in r["anim"]["byKey"].items():
            put("running animation: " + kk, i, v)
        put("canvas elements in DOM (total)", i, r["canvasDom"]["total"])
        for kk, v in r["canvasDom"]["byClass"].items():
            put("canvas in DOM: ." + kk, i, v)
        put("canvas contexts alive after GC (total)", i, w["ctx"]["alive"])
        put("canvas contexts alive, detached canvas", i, w["ctx"]["detached"])
        for kk, v in w["ctx"]["keys"].items():
            put("canvas context: " + kk, i, v)
        put("WebGL contexts made", i, w["ctx"]["webglMade"])
        put("WebGL contexts made but not lost", i, w["ctx"]["webglMade"] - w["ctx"]["lostWebgl"])
        for cls, c in (r.get("three") or {}).items():
            put(f"Three stand-in {cls} not disposed", i, c["made"] - c["disposed"])
        el = r.get("elements") or {}
        put("DOM elements in document", i, r["domElements"])
        if "detached" in el:
            put("detached HTMLElements after GC (total)", i, el["detached"])
            for kk, v in el["roots"]:
                put("detached HTMLElements under root: " + kk, i, v)
        put("JS heap used after GC (MB)", i, round(r["heapUsed"] / 1e6, 2))
        put("object URLs outstanding", i, r["urls"]["outstanding"])
        put("Audio elements alive", i, w["audioAlive"])
        put("Audio elements made (cumulative)", i, r["made"]["audio"])
        put("observers live (total)", i, w["observers"]["total"])
        for kk, v in w["observers"]["keys"].items():
            put("observer: " + kk, i, v)
        put("localStorage chars (expected to grow)", i, r["storageChars"])
        put("journal entries (expected +1 per night)", i, len(r["journal"] or []))
        put("snapshot errors", i, len((r.get("snapshot") or {}).get("errors") or []))
    return out


def fit(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    res = [y - (my + slope * (x - mx)) for x, y in zip(xs, ys)]
    sd = math.sqrt(sum(r * r for r in res) / max(1, n - 2))
    return slope, sd


EXPECTED = ("localStorage chars", "journal entries", "Audio elements made", "WebGL contexts made")
WEIGHT = [("rAF", 10), ("interval", 10), ("canvas", 6), ("WebGL", 6), ("Three", 5), ("observer", 5),
          ("listeners on window", 4), ("listeners on document", 4), ("pending timeout", 3),
          ("listeners on detached", 3), ("object URLs", 3), ("Audio", 3), ("detached HTMLElements", 2),
          ("running animation", 2), ("JS heap", 1), ("DOM elements", 1), ("listeners on", 1)]


def floor_for(metric):
    if metric.startswith("JS heap"):
        return 1.0      # MB
    if metric.startswith("DOM elements") or metric.startswith("detached HTMLElements"):
        return 20
    if metric.startswith("rAF callbacks per s"):
        return 20       # one extra loop is about +60 per s
    return 1            # counts: more than 1 (so +2 or more)


def findings(nights):
    """A metric is a finding when night N exceeds night 2 by more than noise and the fitted slope over
    nights 2..N is positive. noise = max(floor, 2 x residual standard deviation of the fit)."""
    if len(nights) < 3:
        return []
    s = series(nights)
    xs = list(range(2, len(nights) + 1))
    out = []
    for metric, vals in s.items():
        if metric.startswith(EXPECTED) or metric == "snapshot errors":
            continue
        ys = vals[1:]
        slope, sd = fit(xs, ys)
        delta = ys[-1] - ys[0]
        noise = max(floor_for(metric), 2 * sd)
        if delta > noise and slope > 0:
            w = next((wt for pre, wt in WEIGHT if pre in metric), 1)
            out.append({"metric": metric, "slope": round(slope, 3), "delta": round(delta, 2), "noise": round(noise, 2),
                        "values": vals, "score": w * (slope if not metric.startswith("detached HTML") else slope / 10)})
    # A parent total and its own breakdown both qualify: keep both, the breakdown names the owner.
    out.sort(key=lambda f: -f["score"])
    for f in out:
        m = re.search(r"(screens|core|content)/[\w.-]+\.js|\[data-screen=\w+\]", f["metric"])
        f["owner"] = owner_file(m.group(0)) if m else None
    return out


def expected_checks(nights):
    """Journal: one entry per night, matching the night type; session blank at S4 (newNight)."""
    issues = []
    blank = {"night": None, "wishCategory": None, "text": "", "ride": None, "affirmation": None,
             "futureNote": None, "action": None, "actionAccepted": False, "email": None}
    for n in nights:
        if n["journalAfter"] != n["journalBefore"] + 1:
            issues.append(f"night {n['night']}: journal {n['journalBefore']} -> {n['journalAfter']} (want +1)")
        e = n.get("entry") or {}
        if e.get("night") != n["type"]:
            issues.append(f"night {n['night']}: last journal entry is {e.get('night')}, not {n['type']}")
        s = n.get("sessionAtS4")
        if s is not None and s != blank:
            diff = {kk: v for kk, v in s.items() if blank.get(kk, "<extra>") != v}
            issues.append(f"night {n['night']}: session at S4 not blank: {diff}")
        if n["night"] > 1 and s is None:
            issues.append(f"night {n['night']}: S4 not seen")
    j = (nights[-1]["rest"]["journal"] or []) if nights else []
    if len(j) != len(nights):
        issues.append(f"journal has {len(j)} entries after {len(nights)} nights")
    return issues


def fmt_row(vals):
    return " ".join(f"{(round(v, 1) if isinstance(v, float) else v):>6}" for v in vals)


TABLE_METRICS = [
    "listeners on window (total)", "listeners on document (total)", "listeners on detached nodes (total)",
    "listeners on other targets (total)", "listeners on live nodes (total)", "pending timeouts (total)",
    "intervals (total)", "rAF pending at rest (total)", "rAF callbacks per s at rest (total)",
    "running animations at rest (total)", "canvas elements in DOM (total)", "canvas contexts alive after GC (total)",
    "canvas contexts alive, detached canvas", "WebGL contexts made", "WebGL contexts made but not lost",
    "DOM elements in document", "detached HTMLElements after GC (total)", "JS heap used after GC (MB)",
    "object URLs outstanding", "Audio elements made (cumulative)", "Audio elements alive", "observers live (total)",
    "localStorage chars (expected to grow)", "journal entries (expected +1 per night)", "snapshot errors"]


def pass_section(res):
    L = []
    cfg = res["cfg"]
    nights = res["nights"]
    L.append(f"== pass {res['pass']}: {len(nights)} nights, time warp k={cfg['k']}, CPU x{cfg['cpu']}, "
             f"Three.js {cfg['three']}, dpr {cfg['dpr']}, seed {cfg['seed']}, complete={res['complete']}, "
             f"{res.get('seconds', '?')} s")
    if res.get("error"):
        L.append("   ERROR: " + res["error"])
    if not nights:
        return L, []
    L.append("   night            " + fmt_row([n["night"] for n in nights]))
    L.append("   type             " + " ".join(f"{n['type'][:6]:>6}" for n in nights))
    s = series(nights)
    width = max(len(m) for m in TABLE_METRICS)
    for m in TABLE_METRICS:
        if m in s:
            L.append(f"   {m:<{width}} {fmt_row(s[m])}")
    # Three stand-in rows
    for m in sorted(x for x in s if x.startswith("Three")):
        L.append(f"   {m:<{width}} {fmt_row(s[m])}")
    L.append("   breakdown at rest, last night (what is there, by owning script; 'via' = the core helper used):")
    last = nights[-1]["rest"]
    for title, d in (("window listeners", last["win"]["keys"]), ("document listeners", last["doc"]["keys"]),
                     ("pending timeouts", last["timers"]["byOwner"]), ("intervals", last["intervals"]["byOwner"]),
                     ("rAF pending", last["rafPending"]["byOwner"]), ("rAF callbacks/s", last["rafPerSec"]),
                     ("running animations", last["anim"]["byKey"]), ("canvases in DOM", last["canvasDom"]["byClass"]),
                     ("contexts alive", last["weak"]["ctx"]["keys"]), ("observers", last["weak"]["observers"]["keys"]),
                     ("detached-node listeners", last["weak"]["detached"]["keys"]),
                     ("other-target listeners", last["weak"]["other"]["keys"]),
                     ("detached element roots", dict((last.get("elements") or {}).get("roots") or []))):
        if d:
            L.append(f"     {title}:")
            for kk, v in sorted(d.items(), key=lambda x: -x[1])[:12]:
                L.append(f"       {v:4d}  {kk}")
    fs = findings(nights)
    L.append(f"   findings (night {len(nights)} vs night 2 beyond noise, positive slope): {len(fs)}")
    for i, f in enumerate(fs, 1):
        L.append(f"     {i:2d}. {f['metric']}  +{f['delta']} (noise {f['noise']}), slope {f['slope']}/night, "
                 f"owner {f['owner'] or 'see breakdown'}")
        L.append(f"         per night: {fmt_row(f['values'])}")
    ex = expected_checks(nights)
    L.append(f"   journal/session checks: {'ok' if not ex else '; '.join(ex)}")
    paths = {}
    for n in nights:
        paths.setdefault(" > ".join(n["path"]), []).append(n["night"])
    for p, ns in paths.items():
        L.append(f"   path {p}: nights {ns}")
    errs = {}
    for c in res.get("console", []):
        errs.setdefault((c["type"], c["text"][:160]), []).append(c["night"])
    for c in res.get("pageerrors", []):
        errs.setdefault(("pageerror", c["text"][:160]), []).append(c["night"])
    snap = {}
    for n in nights:
        for e in (n["rest"].get("snapshot") or {}).get("errors") or []:
            snap.setdefault(f"{e.get('message')} ({e.get('screen')})", []).append(n["night"])
    L.append(f"   console errors/warnings: {sum(len(v) for v in errs.values())}")
    for (t, txt), ns in sorted(errs.items(), key=lambda x: x[1][0]):
        L.append(f"     {t}: {txt}  (nights {sorted(set(ns))})")
    L.append(f"   Gate0.debug.snapshot() errors at rest: {len(snap)}")
    for txt, ns in snap.items():
        L.append(f"     {txt}  (nights {ns})")
    if res.get("windows"):
        L.append("   frame windows (CPU x%d, real time; native rAF intervals; script = time inside app rAF callbacks per frame):" % cfg["cpu"])
        L.append("     night type    window       frames  avg   p95   max  >50ms  script avg/max  longest 5")
        for w in res["windows"]:
            L.append(f"     {w['night']:5d} {w['nightType']:7s} {w['name']:11s} {w['frames']:6d} {w['avg']:5.1f} {w['p95']:5.1f} "
                     f"{w['max']:5.1f} {w['over50']:5d}  {w['scriptAvg']:5.1f}/{w['scriptMax']:<6.1f}  {w['top']}")
            for owner, c in sorted(w["cb"].items(), key=lambda x: -x[1]["total"])[:3]:
                L.append(f"           {owner}: {c['n']} callbacks, avg {c['total'] / max(1, c['n']):.1f} ms, max {c['max']:.1f} ms")
    lts = [t for t in res.get("longTasks", []) if t["dur"] > 200]
    if cfg["cpu"] > 1 or lts:
        L.append(f"   long tasks over 200 ms: {len(lts)}")
        for t in lts[:20]:
            L.append(f"     {t['dur']} ms on {t['scr']}{' in window ' + t['win'] if t.get('win') else ''}")
    for nt in res.get("notes", [])[:6]:
        L.append("   note: " + nt)
    for f in res.get("fails", []):
        L.append("   FAIL: " + f)
    return L, fs


def report(out_dir):
    L = ["Gate 0 endurance report (L30) - test/endurance/run.py", ""]
    allf = {}
    for name in PASSES:
        p = out_dir / f"pass_{name}.json"
        if not p.exists():
            L.append(f"== pass {name}: not run")
            continue
        res = json.loads(p.read_text())
        sec, fs = pass_section(res)
        allf[name] = fs
        L += sec + [""]
    (out_dir / "report.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    log(f"wrote {out_dir / 'report.txt'}")
    return allf


def main():
    ap = argparse.ArgumentParser(description="Gate 0 endurance run (L30)")
    ap.add_argument("--pass", dest="which", default="all", choices=list(PASSES) + ["report", "all"])
    ap.add_argument("--nights", type=int, default=None)
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--page", default=str(DEFAULT_PAGE))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    ok = True
    names = list(PASSES) if a.which == "all" else ([] if a.which == "report" else [a.which])
    for n in names:
        ok = run_pass(n, a.page, out, a.nights, a.fresh) and ok
    report(out)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
