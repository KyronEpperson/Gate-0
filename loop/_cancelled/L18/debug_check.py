"""L18 #debug overlay check on s4 (and home, s1) at 320x568, 360x740, 390x844, 414x896 using loop/L18/index.html.
Fails if the overlay box intersects any screen text rect, if the box is not pointer-events:none, if "copy" is not
pointer-events:auto, or if the box is off the bottom edge / outside the 16px gutter. Screenshots of s4 go to loop/L18/."""
import sys, functools, http.server, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
HERE = Path(__file__).resolve().parent
APP = HERE.parents[1]
SHELL = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">{f}</head><body></body></html>'
(HERE / "page.html").write_text(SHELL.format(f=(HERE / "index.html").read_text(encoding="utf-8")), encoding="utf-8")
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(APP)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
MEASURE = r"""() => {
  const d = document.querySelector('[data-g0-debug]'); if (!d) return null;
  const b = d.getBoundingClientRect(); const s = document.querySelector('[data-g0-screens] > section:not(.g0-leaving)');
  const hits = []; const tw = document.createTreeWalker(s, NodeFilter.SHOW_TEXT); let n;
  while ((n = tw.nextNode())) { if (!n.textContent.trim()) continue; const rg = document.createRange(); rg.selectNodeContents(n);
    for (const q of rg.getClientRects()) if (q.width > 0 && q.left < b.right && q.right > b.left && q.top < b.bottom && q.bottom > b.top)
      hits.push(n.textContent.trim().slice(0, 16)); }
  return { box: [b.left, b.top, b.right, b.bottom].map(Math.round), vw: innerWidth, vh: innerHeight, hits,
    pe: getComputedStyle(d).pointerEvents, cpe: getComputedStyle(d.querySelector('.g0-debug__copy')).pointerEvents,
    text: d.textContent };
}"""
fails = 0
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    for w, h in [(320, 568), (360, 740), (390, 844), (414, 896)]:
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
        pg.route("https://**", lambda r: r.abort())
        pg.goto(f"http://127.0.0.1:{httpd.server_address[1]}/loop/L18/page.html#debug")
        pg.wait_for_function("window.Gate0 && Gate0.current()")
        for sid in ("s1", "s4", "home"):
            if sid != "s1":
                pg.evaluate(f"Gate0.go('{sid}')")
            pg.wait_for_timeout(2500)
            m = pg.evaluate(MEASURE)
            good = (m and not m["hits"] and m["pe"] == "none" and m["cpe"] == "auto" and m["box"][3] == h
                    and m["box"][0] >= 16 and m["box"][2] <= w - 16 and "screen " + sid in m["text"])
            fails += not good
            print(f"{'ok  ' if good else 'FAIL'} {w}x{h} {sid}: box={m and m['box']} hits={m and m['hits']} pe={m and m['pe']}/{m and m['cpe']}")
            if sid == "s4" and (w, h) in ((320, 568), (390, 844)):
                pg.screenshot(path=str(HERE / f"debug_s4_{w}x{h}.png"))
        pg.close()
    b.close()
httpd.shutdown()
print(f"debug_check: {12 - fails}/12 ok")
sys.exit(1 if fails else 0)
