#!/usr/bin/env python3
"""L01 screenshots: S4 150 ms after a real touch tap on 무거운 밤 (390x844 and 360x740), built app.
Uses loop/L01/page.html written by probe.py (run that first). Writes loop/L01/s4_chosen_<w>.png."""
import functools
import http.server
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent


def main():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(APP)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for w, h in ((390, 844), (360, 740)):
            ctx = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2)
            page = ctx.new_page()
            page.route("**/cdnjs.cloudflare.com/**", lambda r: r.abort())
            page.route("**/fonts.g*/**", lambda r: r.abort())
            page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/loop/L01/page.html", wait_until="domcontentloaded")
            page.wait_for_function("() => window.Gate0 && Gate0.current() === 's1'")
            page.evaluate("() => Gate0.go('s4')")
            page.wait_for_timeout(1500)
            bb = page.locator(".s4-choice[data-night='heavy']").bounding_box()
            page.touchscreen.tap(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
            page.wait_for_timeout(150)
            page.screenshot(path=str(HERE / f"s4_chosen_{w}.png"))
            ctx.close()
        b.close()
    httpd.shutdown()


if __name__ == "__main__":
    main()
