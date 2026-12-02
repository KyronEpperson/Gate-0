"""Scratch check: s8 with the one-line change to fx.canvas("gl", {direct:true}), on the three.js mock."""
import functools, http.server, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
APP = Path(__file__).resolve().parents[3]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
h = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(APP)))
threading.Thread(target=h.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    for night in ["plain", "heavy"]:
        pg = b.new_page(viewport={"width": 390, "height": 844})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route("https://**/*", lambda r: r.abort())
        pg.clock.install(time=0)
        pg.goto(f"http://127.0.0.1:{h.server_address[1]}/test/core/s8direct/harness.html?screen=s8&night={night}&three=mock")
        pg.clock.run_for(3000)
        mid = pg.evaluate("""() => ({renderer: document.querySelector('[data-screen=s8]').dataset.renderer,
            lent: Gate0.fx.lent(), direct: !!document.querySelector('.s8-fx canvas.g0-fxcanvas--direct'),
            stars: document.querySelector('[data-g0-frame]').dataset.stars})""")
        pg.clock.run_for(40000)
        end = pg.evaluate("""() => ({current: Gate0.current(), lent: Gate0.fx.lent(),
            back: !!document.querySelector('[data-g0-starsgl] canvas'),
            stars: document.querySelector('[data-g0-frame]').dataset.stars})""")
        print(night, "mid", mid, "end", end, "errors", errs)
        pg.close()
    b.close()
h.shutdown()
