#!/usr/bin/env python3
"""L01: what the published Stage 1 page (/home/claude/gate0_web/index.html) does after a night is chosen.
Real taps all the way (touch, mobile context, 390x844): 건너뛰기 -> 입장하기 -> 문 열기 -> a night.
Writes loop/L01/stage1_after_choice.png and prints the state 2.5 s after the tap. Read-only for that file.
"""
import functools
import http.server
import json
import shutil
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PROTO = Path("/home/claude/gate0_web/index.html")
SHELL = ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
         '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
         '</head><body>\n{frag}\n</body></html>\n')


def main():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "index.html").write_text(SHELL.format(frag=PROTO.read_text(encoding="utf-8")), encoding="utf-8")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(tmp)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
        page = ctx.new_page()
        page.route("**/cdnjs.cloudflare.com/**", lambda r: r.abort())
        page.route("**/fonts.g*/**", lambda r: r.abort())
        page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/index.html", wait_until="domcontentloaded")

        def tap(sel):
            page.wait_for_selector(sel, state="visible", timeout=20000)
            bb = page.locator(sel).bounding_box()
            page.touchscreen.tap(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
        page.wait_for_timeout(800)
        tap("#btn-skip")
        page.wait_for_timeout(1500)
        tap("#btn-enter")
        page.wait_for_function("() => document.getElementById('btn-door').classList.contains('on')", timeout=30000)
        page.wait_for_timeout(1300)
        tap("#btn-door")
        page.wait_for_timeout(1500)
        tap("#choices .choice:nth-child(3)")
        page.wait_for_timeout(2500)
        st = page.evaluate("""() => ({
          shown: document.querySelector('.screen.shown') && document.querySelector('.screen.shown').id,
          pressed: Array.from(document.querySelectorAll('#choices .choice')).map(b => b.getAttribute('aria-pressed')),
          laterOn: document.getElementById('later').classList.contains('on'),
          laterText: document.querySelector('#later p').textContent,
          backText: document.getElementById('btn-back').textContent,
          sections: Array.from(document.querySelectorAll('.screen')).map(s => s.id) })""")
        page.screenshot(path=str(HERE / "stage1_after_choice.png"))
        print(json.dumps(st, ensure_ascii=False))
        b.close()
    httpd.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
