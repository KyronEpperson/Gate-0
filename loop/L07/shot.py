#!/usr/bin/env python3
"""L07 screenshot: S4 right after returning from a hidden page during the hold (clock paused), 390x844."""
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "test" / "entrance"))
import shutil, subprocess, tempfile
from pathlib import Path
import s4_choice as T
from playwright.sync_api import sync_playwright
OUT = Path(__file__).resolve().parent
tmp = Path(tempfile.mkdtemp(prefix="g0_l07_"))
subprocess.run([sys.executable, str(T.APP / "build.py"), "--out", str(tmp / "frag.html")], check=True, capture_output=True)
(tmp / "index.html").write_text(T.SHELL.format(frag=(tmp / "frag.html").read_text(encoding="utf-8")), encoding="utf-8")
httpd = T.serve(tmp)
url = f"http://127.0.0.1:{httpd.server_address[1]}/index.html"
with sync_playwright() as pw:
    b = pw.chromium.launch(); ctx = b.new_context(viewport={"width": 390, "height": 844}); p = ctx.new_page()
    p.add_init_script(T.INIT); p.add_init_script(T.LIFE_INIT)
    p.route("**/cdnjs.cloudflare.com/**", lambda r: r.abort()); p.route("**/fonts.g*/**", lambda r: r.abort())
    p.clock.install(); p.goto(url, wait_until="domcontentloaded")
    p.wait_for_function("() => window.Gate0 && Gate0.current() === 's1'")
    p.evaluate("() => Gate0.go('s3')"); p.wait_for_timeout(300); p.evaluate("() => Gate0.next()")
    p.wait_for_function("() => window.__t.mounts.some(m => m[0] === 's4')"); p.wait_for_timeout(900)
    hit = p.evaluate(T.HIT, "heavy")
    p.clock.pause_at((p.evaluate("Date.now()") + 250) / 1000)
    p.mouse.click(hit["target"]["x"], hit["target"]["y"]); p.clock.run_for(100)
    p.evaluate("() => __sig('hideVis')"); p.clock.run_for(30000); p.evaluate("() => __sig('showVis')")
    p.wait_for_timeout(300)   # CSS settles in real time; JS clock still paused
    print(p.evaluate(T.STATE)); p.screenshot(path=str(OUT / "s4_returned_390.png"))
    b.close()
httpd.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
