#!/usr/bin/env python3
"""L04 check: the shared starfield survives every 3D failure, and fx.js touches only r128 members.

Serves loop/L04/index.html (built by build.py --out) wrapped in a shell, intercepts the cdnjs r128 URL and
answers it with loop/L04/three_stub.js (a stand-in; real Three.js cannot load here) or with a failure.
For each case a sampler inside the page measures, every 50 ms, how much starfield is on screen:
  opacity(2D layer) * [2D canvas has lit pixels] + opacity(GL layer) * [GL canvas has lit pixels]
and the case fails if that ever drops below 0.5 once the stars have first appeared.
Also checked per case: final mode, Gate0.fx.status() and Gate0.debug.fx3d reason, one console warning,
no page errors other than the simulated one, three() resolving null after a failure, gl overlay canvases
refusing to render without throwing, and no return to 3D for the rest of the session.
Usage: python3 loop/L04/check.py     (exit 1 on any failure)
"""
import functools
import http.server
import json
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
STUB = (HERE / "three_stub.js").read_text(encoding="utf-8")

SHELL = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">{frag}</head><body></body></html>"""

# Every THREE member fx.js may touch, checked against r128 (see loop/L04/audit.md). Anything recorded
# outside this list fails the check.
R128_ALLOWED = {
    "THREE.REVISION", "THREE.WebGLRenderer", "THREE.BufferGeometry", "THREE.BufferAttribute",
    "THREE.ShaderMaterial", "THREE.Points", "THREE.Scene", "THREE.PerspectiveCamera",
    "new WebGLRenderer(alpha,antialias,powerPreference)",
    "WebGLRenderer.debug", "WebGLRenderer.setPixelRatio", "WebGLRenderer.setClearColor", "WebGLRenderer.setSize",
    "WebGLRenderer.domElement", "WebGLRenderer.setRenderTarget", "WebGLRenderer.render", "WebGLRenderer.clear",
    "WebGLRenderer.dispose", "WebGLRenderer.compile", "WebGLRenderer.getContext", "WebGLRenderer.info",
    "WebGLInfo.programs",
    "new BufferGeometry()", "BufferGeometry.setAttribute",
    "attribute:position", "attribute:aColor", "attribute:size", "attribute:phase",
    "new BufferAttribute(Float32Array,3)", "new BufferAttribute(Float32Array,1)",
    "new ShaderMaterial(depthWrite,fragmentShader,transparent,uniforms,vertexShader)",
    "uniform:uTime", "uniform:uDpr", "uniform:uStill", "ShaderMaterial.uniforms",
    "new Points(geometry,material)", "Points.rotation", "Points.position",
    "Euler.z=", "Vector3.z=", "Vector3.x=", "Vector3.y=", "Vector3.set",
    "new Scene()", "Scene.add",
    "new PerspectiveCamera(number,number,number,number)", "PerspectiveCamera.position",
    "PerspectiveCamera.aspect=", "PerspectiveCamera.updateProjectionMatrix",
}

SAMPLER = r"""
(() => {
  window.__vis = { started: false, min: 9, low: [], n: 0, modes: [] };
  const probe = document.createElement('canvas'); probe.width = 195; probe.height = 422;
  const pc = probe.getContext('2d', { willReadFrequently: true }); pc.imageSmoothingEnabled = false;
  function lit(cv) {
    if (!cv || !cv.width || !cv.height) return 0;
    try {
      pc.clearRect(0, 0, 195, 422); pc.drawImage(cv, 0, 0, 195, 422);
      const d = pc.getImageData(0, 0, 195, 422).data;
      for (let i = 3; i < d.length; i += 4) if (d[i] > 8) return 1;
    } catch (e) { return 0; }
    return 0;
  }
  function op(el) { if (!el) return 0; const v = parseFloat(getComputedStyle(el).opacity); return isNaN(v) ? 1 : v; }
  setInterval(() => {
    const f = document.querySelector('[data-g0-frame]');
    if (!f || !window.Gate0 || !Gate0.fx) return;
    const l2 = document.querySelector('.g0-stars2d'), lg = document.querySelector('[data-g0-starsgl]');
    const c2 = l2 && l2.querySelector('canvas'), cg = lg && lg.querySelector('canvas');
    const v = op(l2) * lit(c2) + op(lg) * lit(cg);
    const V = window.__vis;
    if (!V.started) { if (v >= 0.5) V.started = true; else return; }
    V.n++;
    if (v < V.min) V.min = v;
    if (v < 0.5 && V.low.length < 5) V.low.push({ t: Math.round(performance.now()), v, stars: f.dataset.stars });
    const m = Gate0.fx.mode();
    if (V.modes[V.modes.length - 1] !== m) V.modes.push(m);
  }, 50);
})();
"""


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


# name, stub mode, network behaviour, ms to watch, expected final mode, reason substring, extra action
CASES = [
    ("healthy", "healthy", "ok", 3500, "gl", None, None),
    ("healthy-reduced", "healthy", "ok", 2500, "gl", None, None),
    ("script-404", "healthy", "404", 3000, "2d", "failed to load", None),
    ("script-blocked", "healthy", "abort", 3000, "2d", "failed to load", None),
    ("script-error", "syntax", "ok", 3000, "2d", "THREE is missing", None),
    ("slow-load", "healthy", "slow", 9000, "2d", "slower than", None),
    ("no-webgl", "nowebgl", "ok", 3000, "2d", "WebGL unavailable", None),
    ("shader-fail", "shader", "ok", 3000, "2d", "shader compile failure", None),
    ("context-lost", "healthy", "ok", 5000, "2d", "context lost", "lose"),
    ("loop-throw", "loopthrow", "ok", 4000, "2d", "exception", None),
    ("lost-during-lease", "healthy", "ok", 5000, "2d", "context lost", "lease"),
]

AFTER = r"""
async () => {
  const st = Gate0.fx.status();
  const T = await Gate0.fx.three();
  let glc = null, renderThrew = false, renderResult = null, direct = null;
  try {
    glc = Gate0.fx.canvas('gl');
    renderResult = glc ? glc.render({}, {}) : 'null-canvas';
    direct = Gate0.fx.canvas('gl', { direct: true });
    direct = direct ? !!direct.direct : null;
  } catch (e) { renderThrew = String(e); }
  return { mode: Gate0.fx.mode(), status: st, debug: (Gate0.debug && Gate0.debug.fx3d) || null,
    threeNull: T === null, glFlag: glc ? glc.gl : null, renderResult, renderThrew, direct,
    vis: window.__vis, stars: document.querySelector('[data-g0-frame]').dataset.stars,
    glCanvasInLayer: !!document.querySelector('[data-g0-starsgl] canvas') };
}
"""


def run_case(p, base, case):
    name, mode, net, watch, want_mode, want_reason, action = case
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              reduced_motion="reduce" if name.endswith("reduced") else "no-preference")
    ctx.add_init_script("window.__STUB = " + json.dumps({"mode": mode, "after": 25}) + ";")
    ctx.add_init_script(SAMPLER)
    page = ctx.new_page()
    errors, warns = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: (warns.append(m.text) if m.type == "warning" and "[Gate0 fx]" in m.text
                                  else errors.append("console.error: " + m.text) if m.type == "error" else None))

    def route_three(route):
        if net == "404":
            route.fulfill(status=404, body="not found", content_type="text/plain")
        elif net == "abort":
            route.abort()
        elif net == "slow":
            time.sleep(6.0)
            route.fulfill(body=STUB, content_type="application/javascript")
        else:
            route.fulfill(body=STUB, content_type="application/javascript")
    page.route(CDN, route_three)
    page.route("https://fonts.googleapis.com/**", lambda r: r.abort())
    page.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    page.goto(base + "/loop/L04/page.html", wait_until="domcontentloaded")
    page.wait_for_selector("[data-screen='s1']")
    out = {}
    if action == "lose":
        page.wait_for_timeout(2000)
        out["before"] = page.evaluate("Gate0.fx.mode()")
        page.evaluate("window.__stubRenderer.__lose()")
        page.wait_for_timeout(800)
        page.evaluate("window.__stubRenderer.__restore()")
        page.wait_for_timeout(watch - 2800)
    elif action == "lease":
        page.wait_for_timeout(2000)
        out["before"] = page.evaluate("Gate0.fx.mode()")
        out["lease"] = page.evaluate("""() => {
          const T = window.THREE, r = window.__leaseInfo = {};
          Gate0.screen('lease-test', { mount(root) {
            const cv = Gate0.fx.canvas('gl', { direct: true });
            r.direct = !!(cv && cv.direct);
            r.first = cv.render(new T.Scene(), new T.PerspectiveCamera(60, 1, 0.1, 10));
            window.__leased = cv;
          }, unmount() {} });
          Gate0.go('lease-test');
          return r;
        }""")
        page.wait_for_timeout(1200)
        out["lease"].update(page.evaluate("""() => {
          window.__stubRenderer.__lose();
          let threw = false, res;
          try { res = window.__leased.render({}, {}); } catch (e) { threw = String(e); }
          return Object.assign({}, window.__leaseInfo, { afterLost: res, threw });
        }"""))
        page.evaluate("Gate0.go('s1')")
        page.wait_for_timeout(watch - 3200)
        out["lease"]["canvasGone"] = page.evaluate("!document.contains(window.__leased)")
        out["lease"]["lent"] = page.evaluate("Gate0.fx.lent()")
    else:
        page.wait_for_timeout(watch)
    res = page.evaluate(AFTER)
    used = page.evaluate("window.__threeUsed || {}")
    shot = None
    if name in ("healthy", "shader-fail"):
        shot = str(HERE / f"shot_{name}.png")
        page.screenshot(path=shot)
    browser.close()

    fails = []
    vis = res["vis"]
    if not vis["started"]:
        fails.append("stars never appeared")
    elif vis["min"] < 0.5:
        fails.append(f"stars dropped to {vis['min']:.2f} {vis['low']}")
    if res["mode"] != want_mode:
        fails.append(f"mode {res['mode']} != {want_mode}")
    st = res["status"]
    if want_mode == "2d":
        if st["three"] != "off" or want_reason.lower() not in st["reason"].lower():
            fails.append(f"status {st}")
        if not res["debug"] or res["debug"].get("state") != "off" or want_reason.lower() not in res["debug"]["reason"].lower():
            fails.append(f"Gate0.debug.fx3d {res['debug']}")
        if sum(1 for w in warns if "3D off" in w) != 1:
            fails.append(f"expected one '3D off' warning, got {warns}")
        if not res["threeNull"]:
            fails.append("three() did not resolve null after failure")
        if res["renderThrew"] or res["renderResult"] is not False or res["glFlag"]:
            fails.append(f"gl canvas after failure: gl={res['glFlag']} render={res['renderResult']} threw={res['renderThrew']}")
        if res["direct"]:
            fails.append("direct lease granted after failure")
        if res["glCanvasInLayer"]:
            fails.append("dead GL canvas still in the starfield layer")
        if vis["modes"].count("gl") > 1 or (vis["modes"] and vis["modes"][-1] != "2d"):
            fails.append(f"mode history {vis['modes']}")
    else:
        if st["three"] != "on" or res["threeNull"]:
            fails.append(f"healthy status {st} threeNull={res['threeNull']}")
        if res["renderResult"] is not True:
            fails.append(f"healthy gl canvas render {res['renderResult']}")
    if action in ("lose", "lease") and out.get("before") != "gl":
        fails.append(f"was not in gl before {action}: {out.get('before')}")
    if action == "lease":
        L = out["lease"]
        if not (L.get("direct") and L.get("first") is True and L.get("afterLost") is False and not L.get("threw")
                and L.get("canvasGone") and not L.get("lent")):
            fails.append(f"lease {L}")
    # The only allowed errors: the simulated ones (stub script error, stub shader log, blocked resource).
    real = [e for e in errors if not ("stub" in e or "Failed to load resource" in e or "ERR_FAILED" in e)]
    if real:
        fails.append(f"errors {real}")
    bad_members = sorted(k for k in used if k not in R128_ALLOWED and not k.startswith("THREE.__"))
    if bad_members:
        fails.append(f"THREE members outside the r128 list: {bad_members}")
    return fails, res, used, shot


def main():
    httpd = serve(APP)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    frag = (HERE / "index.html").read_text(encoding="utf-8")
    (HERE / "page.html").write_text(SHELL.format(frag=frag), encoding="utf-8")
    total_fail = 0
    all_used = {}
    with sync_playwright() as p:
        for case in CASES:
            fails, res, used, shot = run_case(p, base, case)
            for k, v in used.items():
                all_used[k] = all_used.get(k, 0) + v
            v = res["vis"]
            line = (f"{case[0]:18s} {'PASS' if not fails else 'FAIL'}  mode={res['mode']:2s} "
                    f"minVisible={v['min']:.2f} samples={v['n']} modes={'>'.join(v['modes'])} "
                    f"reason={res['status']['reason']!r}")
            print(line)
            for f in fails:
                print("    - " + f)
            total_fail += bool(fails)
    print("THREE members touched by fx.js (all cases):")
    for k in sorted(all_used):
        print("   ", k)
    missing = sorted(R128_ALLOWED - set(all_used))
    print("allowed but not exercised:", missing or "none")
    (HERE / "page.html").unlink(missing_ok=True)
    httpd.shutdown()
    print(f"{len(CASES) - total_fail}/{len(CASES)} cases pass")
    sys.exit(1 if total_fail else 0)


if __name__ == "__main__":
    main()
