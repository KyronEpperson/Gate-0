"""Check that S8 (the real src/screens/s8.js) borrows the shared GL canvas directly (fx.canvas("gl", {direct:true}))
and hands it back, on the three.js stand-in. Prints one line per night; run_all.sh fails it on page errors.

  python3 test/core/s8direct/run.py [--src DIR]   DIR: the src/ folder to load (default: this app's src/)
(Until L29 the harness loaded a private copy, s8_direct.js, so the real screen was never tested.)
"""
import functools, http.server, os, shutil, sys, tempfile, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
APP = Path(__file__).resolve().parents[3]
src = Path(sys.argv[sys.argv.index("--src") + 1]).resolve() if "--src" in sys.argv else APP / "src"
root = Path(tempfile.mkdtemp(prefix="g0_s8direct_"))   # harness + stand-in + the chosen src/, nothing written in the app
(root / "test" / "core" / "s8direct").mkdir(parents=True)
(root / "test" / "ride").mkdir(parents=True)
shutil.copy(APP / "test/core/s8direct/harness.html", root / "test/core/s8direct/harness.html")
shutil.copy(APP / "test/ride/three_mock.js", root / "test/ride/three_mock.js")
os.symlink(src, root / "src")
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
h = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(root)))
threading.Thread(target=h.serve_forever, daemon=True).start()
print(f"s8direct: s8.js from {src}")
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
shutil.rmtree(root, ignore_errors=True)
