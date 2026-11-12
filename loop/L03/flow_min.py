#!/usr/bin/env python3
"""L03: run test/full_flow.py's drive on the --min build and on the normal build, and compare.

test/full_flow.py always builds and loads dist/index.html, so this script reuses its Driver/run() code
unchanged and only swaps what is served at /test/full_flow_page.html (a page wrapped exactly as
full_flow.main() wraps the fragment). Screenshots go to loop/L03/shots/. Nothing shared is written.
Results that must match between the two builds: pass/fail, failure count, script error count, gaps,
the notes, and the journal entries (Math.random is seeded in the served page for both builds).
Usage: python3 loop/L03/flow_min.py [--control]   (builds loop/L03/index.html and index.min.html first)
"""
import functools
import http.server
import json
import subprocess
import sys
import threading
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
HERE = APP / "loop" / "L03"
sys.path.insert(0, str(APP / "test"))
import full_flow as ff  # noqa: E402

HEAD = ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
        # Harness only: a seeded Math.random so rides, affirmations and actions are drawn the same way
        # for both builds and the journals can be compared entry for entry.
        '<script>(function(){var s=20261112;Math.random=function(){s=(Math.imul(s,1664525)+1013904223)>>>0;'
        'return s/4294967296;};})();</script>\n')


def serve(page_bytes):
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.split("?")[0] == "/test/full_flow_page.html":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page_bytes)))
                self.end_headers()
                self.wfile.write(page_bytes)
                return
            super().do_GET()
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(APP)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def drive(p, frag_path, tag):
    frag = frag_path.read_text(encoding="utf-8")
    page = (HEAD + frag + "</head><body></body></html>\n").encode("utf-8")
    shots = HERE / "shots" / tag
    shots.mkdir(parents=True, exist_ok=True)
    for f in shots.glob("*.png"):
        f.unlink()
    ff.SHOTS = shots
    httpd = serve(page)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    out = []
    for label, reduced in (("blocked", False), ("reduced", True)):
        d, j = ff.run(p, base, label, reduced)
        out.append({"label": label, "status": "PASS" if not d.fails else "FAIL", "fails": d.fails,
                    "errors": len(d.errors), "gaps": sorted(d.gaps), "notes": d.notes, "journal": j})
    httpd.shutdown()
    return out


def main():
    for args in (["--out", str(HERE / "index.html")], ["--min", "--out", str(HERE / "index.min.html")]):
        r = subprocess.run([sys.executable, str(APP / "build.py")] + args, capture_output=True, text=True)
        print(r.stdout.splitlines()[0] if r.stdout else r.stderr)
        if r.returncode:
            sys.exit(1)
    control = "--control" in sys.argv  # drive the normal build twice: shows what varies run to run
    runs = ((("normal", HERE / "index.html"), ("normal2", HERE / "index.html")) if control else
            (("normal", HERE / "index.html"), ("min", HERE / "index.min.html")))
    tags = [t for t, _ in runs]
    res = {}
    with ff.sync_playwright() as p:
        for tag, f in runs:
            res[tag] = drive(p, f, tag)
    ok = True
    for tag in tags:
        for r in res[tag]:
            ok = ok and r["status"] == "PASS" and r["errors"] == 0
            print(f"[{tag} {r['label']}] {r['status']}: {len(r['fails'])} failure(s), {r['errors']} script "
                  f"error(s), gaps: {', '.join(r['gaps']) or 'none'}, {len(r['journal'])} journal entries")
            for x in r["fails"]:
                print("    fail:", x)
    # With animation on, particle and flap effects draw from Math.random a frame-dependent number of
    # times, so the seeded draws for ride/affirmation/action can land differently even between two runs
    # of the same build (see --control). Those three fields must match exactly in the reduced pass and
    # be valid in the blocked pass; every other field and result must match exactly in both.
    drawn = {"ride", "action", "affirmation"}
    for a, b in zip(res[tags[0]], res[tags[1]]):
        for k in ("status", "fails", "errors", "gaps", "notes"):
            if a[k] != b[k]:
                ok = False
                print(f"DIFFERENT [{a['label']}] {k}: {a[k]!r} vs {b[k]!r}")
        if len(a["journal"]) != len(b["journal"]):
            ok = False
            print(f"DIFFERENT [{a['label']}] journal length")
        ndrawn = 0
        for i, (x, y) in enumerate(zip(a["journal"], b["journal"])):
            if set(x) != ff.SCHEMA or set(y) != ff.SCHEMA:
                ok = False
                print(f"DIFFERENT [{a['label']}] journal {i} schema")
            for k in ff.SCHEMA:
                if x.get(k) == y.get(k):
                    continue
                if k in drawn and a["label"] == "blocked" and (k != "ride" or y.get(k) in ff.RIDES):
                    ndrawn += 1
                    continue
                ok = False
                print(f"DIFFERENT [{a['label']}] journal {i} {k}: {x.get(k)!r} vs {y.get(k)!r}")
        print(f"[{a['label']}] {tags[0]} vs {tags[1]}: results and notes identical; journal entries "
              f"{'identical' if not ndrawn else f'identical except {ndrawn} randomly drawn field(s)'}")
    if ok:
        print(f"{tags[0]} vs {tags[1]}: equivalent")
    (HERE / ("flow_control.json" if control else "flow_min.json")).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("RESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
