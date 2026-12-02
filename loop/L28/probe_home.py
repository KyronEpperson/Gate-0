"""L28: time from Gate0.go('home') to the slot insertion / .g0-onpic, before vs after (live core, bright picture)."""
import importlib.util, sys, json
from pathlib import Path
spec = importlib.util.spec_from_file_location("c27", Path(__file__).parent / "l27" / "check.py")
C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
import shutil
from playwright.sync_api import sync_playwright
# probe_after: snap_probe with the after home.js
shutil.copy(C.APP / "src/screens/home.js", C.L27 / "snap_probe/src/screens/home.js")
#C.build("probe", "probe_after", {s: f"art/bright/{s}.png" for s in C.SLOTS})
import http.server, functools, threading
httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(C.Handler, directory=str(C.WWW)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{httpd.server_address[1]}"
JS = """() => new Promise(res => { const t0 = performance.now(), out = {};
  const mo = new MutationObserver(() => { const sec = document.querySelector('[data-g0-screens] > section[data-screen=home]');
    if (sec && out.mount == null) out.mount = performance.now() - t0;
    if (sec && sec.classList.contains('g0-onpic') && out.onpic == null) out.onpic = performance.now() - t0; });
  mo.observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['class']});
  Gate0.newNight(); Gate0.go('home'); setTimeout(() => { mo.disconnect(); const sl = document.querySelector('section[data-screen=home] .g0-slot');
    out.layer = sl && getComputedStyle(sl).opacity; out.anims = sl && sl.getAnimations().map(a => [a.animationName || a.transitionProperty, a.playState, a.currentTime, a.startTime]);
    out.kids = sl && [...sl.children].map(k => [getComputedStyle(k).opacity, k.getAnimations().map(a => [a.transitionProperty || a.animationName, a.playState, a.currentTime])]);
    res(out); }, 1500); })"""
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for name in ("probe_before", "probe_after") * 3:
        ctx, page, errs = C.open_page(b, base, name)
        print(name, json.dumps(page.evaluate(JS)), errs[:1])
        ctx.close()
    b.close()
httpd.shutdown()
