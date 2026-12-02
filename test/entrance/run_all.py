#!/usr/bin/env python3
"""Entrance verification driver. Builds the working tree with build.py into a temporary folder (dist/ is
never written), wraps the build in a temporary shell (test/entrance/preview.html), copies the prototype next
to it, serves the app folder, and runs run.py for every case in parallel (real time). Then: side-by-side
sheets (app vs prototype), copy compare, colour scan, and a summary in results/summary.json.
Usage: python3 test/entrance/run_all.py [--page BUILT_FRAGMENT]   (--page: use that build; nothing is built)
"""
import functools
import http.server
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
PROTO = Path("/home/claude/gate0_web/index.html")
SHELL = ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
         '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
         '{frag}\n</head><body></body></html>\n')

CASES = [(t, m, vp) for t in ("app",) for m in ("default", "blocked", "reduced") for vp in ("390x844", "360x740")]
CASES += [("proto", "blocked", "390x844"), ("proto", "blocked", "360x740"), ("proto", "reduced", "390x844")]
EXTRAS = [("app", "blocked", "390x844"), ("app", "reduced", "360x740")]


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    if "--page" in sys.argv:
        frag = Path(sys.argv[sys.argv.index("--page") + 1]).read_text(encoding="utf-8")
    else:  # build into a temporary folder (until L29 this rewrote dist/index.html as a side effect)
        tmp = Path(tempfile.mkdtemp(prefix="g0_entrance_"))
        r = subprocess.run([sys.executable, str(APP / "build.py"), "--out", str(tmp / "index.html")],
                           capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode:
            print(r.stderr)
            sys.exit(1)
        frag = (tmp / "index.html").read_text(encoding="utf-8")
        shutil.rmtree(tmp, ignore_errors=True)
    (HERE / "preview.html").write_text(SHELL.format(frag=frag), encoding="utf-8")
    # preview.html is the build itself, so its markup shell is shell.html as build.py inlines it (no hand copy).
    sys.path.insert(0, str(HERE.parent))
    import make_harness
    if not make_harness.check_built(HERE / "preview.html"):
        sys.exit("preview.html lacks src/core/shell.html")
    # The prototype is a fragment too: same temporary shell (charset + viewport), nothing else changed.
    (HERE / "proto.html").write_text(SHELL.format(frag=PROTO.read_text(encoding="utf-8")), encoding="utf-8")
    for d in ("shots", "results"):
        shutil.rmtree(HERE / d, ignore_errors=True)
    httpd = serve(APP)
    port = httpd.server_address[1]
    (HERE / "logs").mkdir(exist_ok=True)
    jobs = [(t, m, vp, False) for t, m, vp in CASES] + [(t, m, vp, True) for t, m, vp in EXTRAS]
    codes, running = {}, []
    MAX = 4  # at most 4 browsers at once, so screenshots stay timely in real time
    while jobs or running:
        while jobs and len(running) < MAX:
            t, m, vp, ex = jobs.pop(0)
            name = f"{t}_{m}_{vp}" + ("_extras" if ex else "")
            log = open(HERE / "logs" / f"{name}.log", "w")
            cmd = [sys.executable, str(HERE / "run.py"), "--target", t, "--mode", m, "--vp", vp, "--port", str(port)]
            running.append((name, subprocess.Popen(cmd + (["--extras"] if ex else []), stdout=log, stderr=log), log))
        for item in list(running):
            if item[1].poll() is not None:
                codes[item[0]] = item[1].returncode
                item[2].close()
                running.remove(item)
        time.sleep(0.5)
    httpd.shutdown()
    print("runner exit codes:", codes)
    subprocess.run([sys.executable, str(HERE / "compare.py")])


if __name__ == "__main__":
    main()
