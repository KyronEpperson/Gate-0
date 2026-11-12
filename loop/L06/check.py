#!/usr/bin/env python3
"""L06 check: on the heavy night (s5) the gold dust survives a 3D failure by carrying on in 2D.

Drives test/mind/index.html in headless Chrome (390x844, dpr 2). Three.js is either blocked or answered with
loop/L06/three_raster.js, a stand-in that rasterises s5's dust Points with a 2D context (real Three.js
cannot load here), so dust drawn "in 3D" is measurable on the fx gl overlay that copies the shared canvas.

Cases (heavy unless noted):
  healthy-3d          stand-in healthy, no failure (baseline: dust stays 3D)
  blocked             three.js blocked: 2D from the start
  nowebgl             THREE loads, WebGLRenderer throws: 2D from the start, s5 builds no renderer
  dead-before-submit  3D was on, context lost before 내려놓기: 2D from the start
  lent                shared renderer lent to a direct lease: 2D from the start, s5 never renders
  false-10/50/90      the gl canvas's render() returns false at 10/50/90 % of the scatter, i.e. of the span
                      from dust start (t=1.05 s) to the last frame with any dust lit in healthy-3d
  lost-50             WebGL context lost at 50 % (fx turns 3D off; render() then returns false)
  throw-render-50     an exception thrown from render() at 50 %
  throw-build         an exception while s5 builds its 3D points
  wish-3d             wish night with 3D available: the star stays 2D, untouched
  reduced-3d          reduced motion with 3D available: no canvas, both lines
Lit pixels = canvas pixels with alpha > 20, full resolution (alpha > 0 when the dust is nearly gone, as at 90 %). "Before" is the gl overlay in the last 3D
frame, "after" the 2D canvas two frames after the switch. A per-frame trace (downsampled) checks that no
frame between t=1.35 s and 3.8 s of the effect shows zero dust.
Usage: python3 loop/L06/check.py   (exit 1 on any failure)
"""
import json, os, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
PAGE = "file://" + os.environ.get("L06_PAGE", str(APP / "test/mind/index.html"))
RASTER = (HERE / "three_raster.js").read_text(encoding="utf-8")
HEAVY_TEXT = "오늘 회의에서 했던 말이 계속 마음에 걸려요.\n내일 다시 얘기하면 괜찮겠죠. 그냥 좀 지쳤어요."
LINES = ["오늘 밤, 해결하지 않아도 되는 것들을 잠시 이곳에 두고 가세요.", "이제 가벼워졌습니다."]
WISH_LINE = ["당신의 바람을 잠시 이곳에 맡겨두었습니다. 오늘 밤에는 결과를 쫓지 않아도 괜찮아요."]
DUST0 = 1.05   # s5 timeline: dust starts (SC.dust). Its end is measured on the healthy-3d run (last lit frame).
SPAN = {"end": 5.6}

results, failures, table = [], [], []


def ok(name, cond, detail=""):
    results.append((name, bool(cond)))
    if not cond:
        failures.append(name + (" :: " + detail if detail else ""))
    print(("PASS " if cond else "FAIL ") + name + (" :: " + detail if detail else ""), flush=True)


HELPERS = r"""
(() => {
  const lit = (cv, th) => {
    if (!cv || !cv.isConnected || !cv.width) return 0;
    const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let k = 0, t = th == null ? 20 : th;
    for (let i = 3; i < d.length; i += 4) if (d[i] > t) k++; return k;
  };
  const probe = document.createElement('canvas'); probe.width = 195; probe.height = 422;
  const pc = probe.getContext('2d', { willReadFrequently: true });
  const litSmall = (cv) => {
    if (!cv || !cv.isConnected || !cv.width) return 0;
    pc.clearRect(0, 0, 195, 422); pc.drawImage(cv, 0, 0, 195, 422);
    const d = pc.getImageData(0, 0, 195, 422).data; let k = 0;
    for (let i = 3; i < d.length; i += 4) if (d[i] > 4) k++; return k;
  };
  const cvs = () => {
    const all = Array.from(document.querySelectorAll('canvas.s5-canvas--fx'));
    return { gl: all.find(c => c.kind === 'gl') || null, c2: all.find(c => c.kind !== 'gl') || null, n: all.length };
  };
  window.__L6 = { lit, litSmall, cvs, trace: [], glSeen: null };
  // Per-frame trace from the moment the effect exists.
  (function tick() {
    const d = window.Gate0 && Gate0.debug && Gate0.debug.s5dust;
    if (d) {
      const c = cvs();
      if (c.gl) window.__L6.glSeen = c.gl;
      window.__L6.trace.push({ t: d.t, dust: d.dust, gl: litSmall(c.gl), c2: litSmall(c.c2), n: c.n });
    }
    requestAnimationFrame(tick);
  })();
  window.__L6.inject = (target, kind) => new Promise((res) => {
    (function wait() {
      const d = Gate0.debug.s5dust;
      if (!d || d.t < target) { requestAnimationFrame(wait); return; }
      const c = cvs(), gl = c.gl, c2 = c.c2;
      const before = { t: d.t, dust: d.dust, gl: lit(gl), c2: lit(c2), gl_faint: lit(gl, 0), c2_faint: lit(c2, 0), canvases: c.n };
      if (!gl) { res({ before, error: 'no gl canvas at injection' }); return; }
      if (kind === 'false') gl.render = () => false;
      else if (kind === 'throw') gl.render = () => { throw new Error('test: thrown inside the 3D path'); };
      else if (kind === 'lost') window.__rasterRenderer.__lose();
      requestAnimationFrame(() => requestAnimationFrame(() => {
        const d2 = Gate0.debug.s5dust, c3 = cvs();
        res({ before, after: { t: d2.t, dust: d2.dust, reason: d2.reason, at: d2.at, gl: lit(gl), glConnected: gl.isConnected,
          c2: lit(c3.c2), c2_faint: lit(c3.c2, 0), canvases: c3.n } });
      }));
    })();
  });
})();
"""


class Run:
    def __init__(self, pw, three="raster", cfg=None, reduced=False):
        self.b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True,
                                    args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-proxy-server"])
        self.ctx = self.b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                      reduced_motion="reduce" if reduced else "no-preference", locale="ko-KR")
        self.errors, self.warns = [], []

        def route(r):
            if "three" in r.request.url and three == "raster":
                r.fulfill(status=200, content_type="application/javascript", body=RASTER)
            else:
                r.abort()
        self.ctx.route(re.compile(r"^https?://"), route)
        self.ctx.add_init_script("window.__RASTER = " + json.dumps(cfg or {}) + ";")
        self.ctx.add_init_script(HELPERS)
        self.p = self.ctx.new_page()
        self.p.on("pageerror", lambda e: self.errors.append("pageerror: " + str(e)))
        self.p.on("console", self._console)

    def _console(self, m):
        if m.type == "error" and "Failed to load resource" not in m.text:
            self.errors.append(m.text)
        if m.type == "warning":
            self.warns.append(m.text)

    def js(self, e, arg=None):
        return self.p.evaluate(e, arg) if arg is not None else self.p.evaluate(e)

    def close(self):
        self.b.close()


def type_into(r, text):
    r.p.click(".s5-field")
    for i, line in enumerate(text.split("\n")):
        if i:
            r.p.keyboard.press("Enter")
        r.p.keyboard.insert_text(line)


def wait_effect_t(r, t, limit=15):
    end = time.time() + limit
    while time.time() < end:
        v = r.js("() => (Gate0.debug.s5dust || {}).t || 0")
        if v >= t:
            return v
        r.p.wait_for_timeout(50)
    return -1


ONLY = set(filter(None, os.environ.get("L06_ONLY", "").split(",")))


def heavy_case(pw, name, three="raster", cfg=None, pre=None, inject=None, expect3d_start=True, shot=False):
    if ONLY and name not in ONLY:
        return
    print(f"\n== {name}", flush=True)
    r = Run(pw, three=three, cfg=cfg)
    r.p.goto(PAGE + "?night=heavy")
    r.p.wait_for_timeout(900)
    if three == "raster" and not (cfg or {}).get("nowebgl"):
        r.p.wait_for_function("() => Gate0.fx.mode() === 'gl'", timeout=6000)
    if pre == "lose":
        r.js("() => window.__rasterRenderer.__lose()")
        r.p.wait_for_timeout(100)
    if pre == "lease":
        r.js("() => { window.__lease = Gate0.fx.canvas('gl', { direct: true }); return !!(window.__lease && window.__lease.direct); }")
        ok(f"{name}: direct lease held (Gate0.fx.lent())", r.js("() => Gate0.fx.lent()"))
    type_into(r, HEAVY_TEXT)
    renders0 = r.js("() => window.__raster ? window.__raster.dustRenders : 0")
    t0 = time.time()
    r.p.click(".s5-go")
    row = {"case": name}
    if inject:
        frac, kind = inject
        target = DUST0 + frac * (SPAN["end"] - DUST0)
        row["inject_t"] = round(target, 3)
        res = r.js("([f, k]) => __L6.inject(f, k)", [target, kind])
        b, a = res.get("before", {}), res.get("after")
        ok(f"{name}: 3D dust was drawing before the failure", b.get("dust") == "gl" and b.get("gl_faint", 0) > 0,
           json.dumps(b))
        if a:
            row.update(t_switch=round(a["at"], 3), before_gl=b["gl"], before_2d=b["c2"], after_2d=a["c2"], after_gl=a["gl"])
            ok(f"{name}: switched to 2D in place (reason recorded)", a["dust"] == "2d" and a["reason"], a["reason"])
            ok(f"{name}: GL overlay removed at the switch", not a["glConnected"] and a["canvases"] == 1, json.dumps(a))
            ok(f"{name}: animation time carried on (no restart)", a["t"] >= b["t"] and a["t"] - b["t"] < 0.2,
               f"before t={b['t']:.3f} after t={a['t']:.3f}")
            # Late in the fade (90 %) few pixels pass alpha > 20, so compare any-alpha pixels there.
            faint = b["gl"] < 200
            bv, av = (b["gl_faint"], a["c2_faint"]) if faint else (b["gl"], a["c2"])
            ratio = av / bv if bv else 0
            row.update(before_gl_faint=b["gl_faint"], after_2d_faint=a["c2_faint"], ratio=round(ratio, 2))
            ok(f"{name}: dust continues in 2D (lit after >= 0.6 x lit before{', alpha > 0' if faint else ''})", ratio >= 0.6,
               f"before {bv} lit (3D overlay), after {av} lit (2D canvas), ratio {ratio:.2f}")
            if shot:
                r.p.screenshot(path=str(HERE / f"shot_{name}_after.png"))
        else:
            ok(f"{name}: injection ran", False, json.dumps(res))
    else:
        wait_effect_t(r, 2.3)
        c = r.js("() => { const c = __L6.cvs(); return { gl: __L6.lit(c.gl), c2: __L6.lit(c.c2), n: c.n }; }")
        d = r.js("() => Gate0.debug.s5dust")
        row.update(mid_gl=c["gl"], mid_2d=c["c2"], dust=d["dust"], reason=d["reason"])
        if expect3d_start:
            ok(f"{name}: dust drawn in 3D mid-flight", d["dust"] == "gl" and c["gl"] > 500, json.dumps(c))
        else:
            ok(f"{name}: dust drawn in 2D from the start", d["dust"] == "2d" and d["at"] == 0 and c["c2"] > 500 and c["n"] == 1,
               json.dumps(c) + " " + json.dumps(d))
            ok(f"{name}: s5 never rendered through 3D", r.js("() => window.__raster ? window.__raster.dustRenders : 0") == renders0,
               str(r.js("() => window.__raster ? window.__raster.dustRenders : 0")))
        if shot:
            r.p.screenshot(path=str(HERE / f"shot_{name}_mid.png"))
    # Lines and moving on.
    r.p.wait_for_timeout(int(max(0, 12.5 - (time.time() - t0)) * 1000))
    lines = r.js("() => Array.from(document.querySelectorAll('.s5-after .g0-line.g0-shown')).map(n => n.textContent)")
    ok(f"{name}: her two lines, in order", lines == LINES, str(lines))
    ok(f"{name}: moved on (next() once)", r.js("() => __s5.next") == 1, str(r.js("() => __s5.next")))
    nr = r.js("() => window.__raster ? window.__raster.renderers : 0")
    want = 0 if three != "raster" else 1
    ok(f"{name}: no private WebGLRenderer (constructions = {want})", nr == want, str(nr))
    trace = r.js("() => __L6.trace")
    if os.environ.get("L06_TRACE"):
        for f in trace[::6]:
            print("   trace", json.dumps(f))
    gaps = [f for f in trace if 1.35 <= f["t"] <= 3.8 and f["gl"] + f["c2"] == 0]
    frames = [f for f in trace if 1.35 <= f["t"] <= 3.8]
    row["frames"], row["empty_frames"] = len(frames), len(gaps)
    row["min_lit_1.35-3.8"] = min((f["gl"] + f["c2"] for f in frames), default=0)
    ok(f"{name}: no frame without dust between 1.35 s and 3.8 s", frames and not gaps,
       f"{len(gaps)} empty of {len(frames)}" + (f", first at t={gaps[0]['t']:.3f}" if gaps else ""))
    ok(f"{name}: no script errors", not r.errors, "; ".join(r.errors))
    row["warnings"] = len([w for w in r.warns if "[s5]" in w])
    if name == "healthy-3d":
        lit_t = [f["t"] for f in trace if f["t"] > DUST0 and f["gl"] + f["c2"] > 0]
        if lit_t:
            SPAN["end"] = max(lit_t)
        row["dust_visible_until"] = round(SPAN["end"], 3)
        print(f"   scatter (visible dust) spans t={DUST0} .. {SPAN['end']:.3f} s", flush=True)
    table.append(row)
    r.close()


with sync_playwright() as pw:
    heavy_case(pw, "healthy-3d", shot=True)
    heavy_case(pw, "blocked", three="block", expect3d_start=False)
    heavy_case(pw, "nowebgl", cfg={"nowebgl": True}, expect3d_start=False)
    heavy_case(pw, "dead-before-submit", pre="lose", expect3d_start=False)
    heavy_case(pw, "lent", pre="lease", expect3d_start=False, shot=True)
    heavy_case(pw, "false-10", inject=(0.1, "false"), shot=True)
    heavy_case(pw, "false-50", inject=(0.5, "false"), shot=True)
    heavy_case(pw, "false-90", inject=(0.9, "false"))
    heavy_case(pw, "lost-50", inject=(0.5, "lost"))
    heavy_case(pw, "throw-render-50", inject=(0.5, "throw"))
    heavy_case(pw, "throw-build", cfg={"throwOnAAlpha": True}, expect3d_start=False)

    # Wish night with 3D available: the star is always 2D and must be unaffected.
    print("\n== wish-3d", flush=True)
    r = Run(pw)
    r.p.goto(PAGE + "?night=wish&cat=love")
    r.p.wait_for_timeout(900)
    r.p.wait_for_function("() => Gate0.fx.mode() === 'gl'", timeout=6000)
    type_into(r, "그 사람과 다시 편하게 웃으며 이야기하고 싶어요.")
    t0 = time.time()
    r.p.click(".s5-go")
    r.p.wait_for_timeout(9500)
    ok("wish-3d: one 2D canvas, no gl overlay", r.js("() => { const c = __L6.cvs(); return c.n === 1 && !c.gl && !__L6.glSeen; }"))
    ok("wish-3d: dust note says the star is 2D", r.js("() => Gate0.debug.s5dust.dust === '2d' && Gate0.debug.s5dust.at === 0"),
       json.dumps(r.js("() => Gate0.debug.s5dust")))
    star = r.js("""() => { const c = __L6.cvs().c2; const d = c.getContext('2d').getImageData(Math.round(c.width/2)-4, Math.round(c.height*0.2)-4, 9, 9).data;
        let m = 0; for (let i = 3; i < d.length; i += 4) m = Math.max(m, d[i]); return m; }""")
    ok("wish-3d: star kept at the top", star > 150 and r.js("() => document.querySelector('[data-screen=s5]').classList.contains('s5--kept')"), f"max alpha {star}")
    r.p.screenshot(path=str(HERE / "shot_wish-3d.png"))
    r.p.wait_for_timeout(int(max(0, 15.0 - (time.time() - t0)) * 1000))
    ok("wish-3d: her line", r.js("() => Array.from(document.querySelectorAll('.s5-after .g0-line')).map(n => n.textContent)") == WISH_LINE)
    ok("wish-3d: moved on", r.js("() => __s5.next") == 1)
    ok("wish-3d: no s5 3D renders", r.js("() => __raster.dustRenders") == 0)
    ok("wish-3d: no script errors", not r.errors, "; ".join(r.errors))
    r.close()

    # Reduced motion with 3D available: unchanged (no canvas, simple fades).
    print("\n== reduced-3d", flush=True)
    r = Run(pw, reduced=True)
    r.p.goto(PAGE + "?night=heavy")
    r.p.wait_for_timeout(1500)
    type_into(r, HEAVY_TEXT)
    r.p.click(".s5-go")
    r.p.wait_for_timeout(900)
    ok("reduced-3d: no effect canvas", r.js("() => !document.querySelector('canvas.s5-canvas--fx')"))
    r.p.wait_for_timeout(5200)
    ok("reduced-3d: both lines", r.js("() => Array.from(document.querySelectorAll('.s5-after .g0-line.g0-shown')).map(n => n.textContent)") == LINES)
    ok("reduced-3d: no s5 3D renders", r.js("() => window.__raster ? __raster.dustRenders : 0") == 0)
    ok("reduced-3d: no script errors", not r.errors, "; ".join(r.errors))
    r.close()

print("\nLit pixels (alpha > 20, full resolution):")
for row in table:
    print("  " + json.dumps(row, ensure_ascii=False))
print("\n%d checks, %d failed" % (len(results), len(failures)))
for f in failures:
    print("  FAIL", f)
sys.exit(1 if failures else 0)
