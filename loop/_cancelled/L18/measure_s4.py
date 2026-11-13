"""Lowest bottom edge of any s4 text (and of controls) at each portrait size, to size the #debug strip."""
import sys, json, functools, http.server, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
APP = Path(__file__).resolve().parents[2]
SHELL = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">{f}</head><body></body></html>'
(APP / "loop/L18/page.html").write_text(SHELL.format(f=(APP / "loop/L18/index.html").read_text()), encoding="utf-8")
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(APP)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
    for w, h in [(320, 568), (360, 740), (390, 844), (414, 896)]:
        pg = b.new_page(viewport={"width": w, "height": h})
        pg.route("https://**", lambda r: r.abort())
        pg.goto(f"http://127.0.0.1:{httpd.server_address[1]}/loop/L18/page.html")
        pg.wait_for_function("window.Gate0 && Gate0.current()")
        pg.evaluate("Gate0.go('s4')"); pg.wait_for_timeout(1500)
        r = pg.evaluate("""() => { const out=[]; const s=document.querySelector('[data-screen=s4]:not(.g0-leaving)');
          const tw=document.createTreeWalker(s,NodeFilter.SHOW_TEXT); let n;
          while((n=tw.nextNode())){ if(!n.textContent.trim()) continue; const rg=document.createRange(); rg.selectNodeContents(n);
            for(const q of rg.getClientRects()) out.push([Math.round(q.top),Math.round(q.bottom),n.textContent.trim().slice(0,12)]); }
          return out; }""")
        vis = [x for x in r if x[0] < h]
        print(w, h, "text rects in view, sorted by bottom:", sorted(vis, key=lambda x: -x[1])[:3])
    b.close()
httpd.shutdown()
