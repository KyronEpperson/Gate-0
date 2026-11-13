#!/usr/bin/env python3
"""L19 screenshots: universe (empty, entries) and profile (saved, editing) at 320x568 and 390x844.
Usage: python3 loop/L19/shots.py PAGE PREFIX   -> loop/L19/shots/<PREFIX>_<state>_<size>.png (viewport only)"""
import sys, functools, http.server, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
HERE = Path(__file__).resolve().parent
page_path = Path(sys.argv[1]).resolve(); prefix = sys.argv[2]
(HERE / "shots").mkdir(exist_ok=True)
h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(page_path.parent))
http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
http.server.SimpleHTTPRequestHandler.extensions_map[".html"] = "text/html; charset=utf-8"
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/{page_path.name}"
P = {"name": "하늘", "year": "2031", "identity": "별을 세는 사람",
     "answers": ["매일 아침 산책해요", "", "작은 책방을 열었어요", "", "편안해요"], "createdAt": "2026-11-01T00:00:00Z"}
J = [{"date": "2026-11-%02d" % d, "night": ["plain", "hopeful", "heavy", "wish"][d % 4], "wishCategory": "love" if d % 4 == 3 else None,
      "ride": ["train", "ferry", "comet", "liner", "mist", "elevator"][d % 6], "summary": "오늘 회의에서 했던 말이 계속 마음에" if d % 2 else "",
      "action": "내일, 하고 싶었던 일 하나를 5분만 시작해보세요", "actionDone": d % 3 == 0, "affirmation": ""} for d in range(1, 7)]
STATES = [("universe-empty", {"journal": []}, "universe", None), ("universe-entries", {"journal": J}, "universe", None),
          ("profile-saved", {"profile": P}, "profile", None), ("profile-editing", {"profile": P}, "profile", "edit")]
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        for size in ("320x568", "390x844"):
            w, hh = map(int, size.split("x"))
            pg = b.new_page(viewport={"width": w, "height": hh})
            pg.route("https://fonts.googleapis.com/**", lambda r: r.abort())
            pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
            pg.route("https://cdnjs.cloudflare.com/**", lambda r: r.abort())
            pg.goto(url); pg.wait_for_function("window.Gate0 && Gate0.current()")
            for name, store, scr, act in STATES:
                pg.evaluate("() => Gate0.go('home')"); pg.wait_for_timeout(700)
                pg.evaluate("([s,sc]) => { for (const k in s) Gate0.store.set(k, s[k]); Gate0.go(sc); }", [store, scr])
                pg.wait_for_timeout(1400)
                if act == "edit":
                    pg.evaluate("() => Array.from(document.querySelectorAll('[data-g0-screens] > section:not(.g0-leaving) .g0-btn')).find(b => b.textContent.trim() === '고치기').click()")
                    pg.wait_for_timeout(900)
                pg.screenshot(path=str(HERE / "shots" / f"{prefix}_{name}_{size}.png"))
            pg.close()
        b.close()
finally:
    srv.shutdown()
print("ok")
