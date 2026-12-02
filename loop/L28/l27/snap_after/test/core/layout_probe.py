#!/usr/bin/env python3
"""Dump the computed position and box of every element inside s5, s7 and s8 (via their own harnesses),
on a frozen clock, so a core.css change can be compared before/after.
Usage: python3 test/core/layout_probe.py OUT.json   then   python3 test/core/layout_probe.py --diff A.json B.json
"""
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
CASES = [
    ("mind/index.html?night=plain", 4000),
    ("mind/index.html?night=heavy", 4000),
    ("mind/index.html?night=wish", 4000),
    ("mind/index.html?night=wish&cat=love", 4000),
    ("ride/harness.html?screen=s7&ride=train", 1500),
    ("ride/harness.html?screen=s7&ride=mist", 6000),
    ("ride/harness.html?screen=s8&night=plain", 5000),
    ("ride/harness.html?screen=s8&night=heavy", 12000),
]
DUMP = """() => {
  const sec = document.querySelector('[data-g0-screens] > section:last-child');
  if (!sec) return null;
  const out = [];
  sec.querySelectorAll('*').forEach((e, i) => {
    const b = e.getBoundingClientRect(), cs = getComputedStyle(e);
    out.push([i, e.tagName + '.' + (typeof e.className === 'string' ? e.className : ''), cs.position, cs.zIndex,
      Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)]);
  });
  return out;
}"""


def collect(out):
    from playwright.sync_api import sync_playwright

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(APP)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/test/"
    res = {}
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for url, ms in CASES:
            ctx = b.new_context(viewport={"width": 390, "height": 844})
            pg = ctx.new_page()
            pg.route("https://**/*", lambda r: r.abort())
            pg.clock.install(time=0)
            pg.goto(base + url)
            pg.clock.run_for(ms)
            res[url] = pg.evaluate(DUMP)
            ctx.close()
        b.close()
    httpd.shutdown()
    Path(out).write_text(json.dumps(res))
    print("wrote", out, {k: len(v or []) for k, v in res.items()})


def diff(a, b):
    A, B = json.loads(Path(a).read_text()), json.loads(Path(b).read_text())
    n = 0
    for k in A:
        ea, eb = A.get(k) or [], B.get(k) or []
        if len(ea) != len(eb):
            print(f"{k}: element count {len(ea)} -> {len(eb)}")
            n += 1
            continue
        for x, y in zip(ea, eb):
            if x != y:
                print(f"{k}: {x} -> {y}")
                n += 1
    print(f"{n} difference(s)")


if __name__ == "__main__":
    if sys.argv[1] == "--diff":
        diff(sys.argv[2], sys.argv[3])
    else:
        collect(sys.argv[1])
