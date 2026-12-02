#!/usr/bin/env python3
"""L29: the edits that turn each loop check copy (test/regress/checks/<ID>/) into a regress check.
Only paths (page, src tree, output folder), the lock and fixed ports change. Run once after copying;
loop/L29/diffs/<ID>.diff shows each copy against its loop original."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from port_common import edit  # noqa: E402

# L09: mind harness from the page's tree; results to the output folder (shots skipped with --page, as before)
edit("L09/check.py", [
    ('PAGE = os.path.join(ROOT, "test", "mind", "index.html")',
     'PAGE = os.path.join(G0_ROOT, "test", "mind", "index.html")'),
    ('OUT = os.path.dirname(os.path.abspath(__file__))', 'OUT = G0_OUT'),
])

# L11: own server on a free port serving the page's tree (both pages on one origin); shots to the output folder
edit("L11/check.py", [
    ('SHOTS = HERE / "shots"; SHOTS.mkdir(exist_ok=True)\n'
     'ARR = "http://localhost:8765/test/arrival/index.html?"\n'
     'UNI = "http://localhost:8765/loop/L11/universe.html"',
     'SHOTS = Path(G0_OUT) / "shots"; SHOTS.mkdir(parents=True, exist_ok=True)\n'
     'import functools, http.server, shutil, threading\n'
     '(Path(G0_ROOT) / "fix" / "L11").mkdir(parents=True, exist_ok=True)\n'
     'shutil.copy(HERE / "universe.html", Path(G0_ROOT) / "fix" / "L11" / "universe.html")\n'
     'class _Q(http.server.SimpleHTTPRequestHandler):\n'
     '    def log_message(self, *a):\n'
     '        pass\n'
     '_SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Q, directory=G0_ROOT))\n'
     'threading.Thread(target=_SRV.serve_forever, daemon=True).start()\n'
     'ARR = f"http://localhost:{_SRV.server_address[1]}/test/arrival/index.html?"\n'
     'UNI = f"http://localhost:{_SRV.server_address[1]}/fix/L11/universe.html"'),
])

# L12: --page only (no build); the wrapper page, walk.json and shots in the output folder, served from there
edit("L12/check.py", [
    ('SHOTS = HERE / "shots"', 'SHOTS = Path(G0_OUT) / "shots"'),
    ('    SHOTS.mkdir(exist_ok=True)\n', '    SHOTS.mkdir(parents=True, exist_ok=True)\n'),
    ('''        r = subprocess.run([sys.executable, str(APP / "build.py"), "--out", str(HERE / "index.html")], capture_output=True, text=True)
        if r.returncode:
            print(r.stdout, r.stderr)
            sys.exit(1)
        frag = (HERE / "index.html").read_text(encoding="utf-8")
    (HERE / "page.html").write_text(SHELL.format(frag=frag), encoding="utf-8")
    httpd = serve(APP)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/loop/L12/page.html"''',
     '''        sys.exit("regress copy: --page PAGE is required")
    (Path(G0_OUT) / "page.html").write_text(SHELL.format(frag=frag), encoding="utf-8")
    httpd = serve(G0_OUT)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/page.html"'''),
    ('    (HERE / "walk.json").write_text(', '    (Path(G0_OUT) / "walk.json").write_text('),
])

# L13 (the loop/L16/l13 copy): ride harness from the page's tree; shots and results to the output folder
edit("L13/check.py", [
    ('APP = os.path.abspath(os.path.join(HERE, "..", "..", ".."))  # L16: copy of loop/L13/check.py run from loop/L16/l13 so L13 evidence is untouched',
     'APP = G0_ROOT  # regress: the page\'s own tree (test/regress/pagetree.py)'),
    ('BEFORE = "--before" in sys.argv\nHARNESS = "loop/L13/harness_before.html" if BEFORE else "test/ride/harness.html"',
     'BEFORE = False\nHARNESS = "test/ride/harness.html"'),
    ('''        p.screenshot(path=os.path.join(HERE, "s7_css_held_midflip_390.png"))''',
     '''        p.screenshot(path=os.path.join(G0_OUT, "s7_css_held_midflip_390.png"))'''),
    ('''        p.screenshot(path=os.path.join(HERE, "s7_css_after_return_390.png"))''',
     '''        p.screenshot(path=os.path.join(G0_OUT, "s7_css_after_return_390.png"))'''),
    ('    with open(os.path.join(HERE, name), "w") as f:', '    with open(os.path.join(G0_OUT, name), "w") as f:'),
    ('p.screenshot(path=os.path.join(HERE, f"s7_{path}_kbd_focus_390.png"))',
     'p.screenshot(path=os.path.join(G0_OUT, f"s7_{path}_kbd_focus_390.png"))'),
    ('p.screenshot(path=os.path.join(HERE, f"s7_{path}_kbd_board_390.png"))',
     'p.screenshot(path=os.path.join(G0_OUT, f"s7_{path}_kbd_board_390.png"))'),
])

# L15: --page required (it already took one); nothing else written
edit("L15/check.py", [
    ('    ap.add_argument("--page", default=str(HERE / "index.html"))', '    ap.add_argument("--page", required=True)'),
], header=False)

# L16: --page; served from the page's tree (test/ride/fixtures for the +art cases); no --before; outputs to G0_OUT
edit("L16/check.py", [
    ('BEFORE = "--before" in sys.argv\nSHOTS = "--no-shots" not in sys.argv and not BEFORE',
     'BEFORE = False\nSHOTS = "--shots" in sys.argv\nPAGE = Path(sys.argv[sys.argv.index("--page") + 1]).resolve()\nAPP = Path(G0_ROOT)'),
    ('    page_path = make_before() if BEFORE else HERE / "index.html"', '    page_path = PAGE'),
    ('pg.screenshot(path=str(HERE / f"s7_{ride}', 'pg.screenshot(path=str(Path(G0_OUT) / f"s7_{ride}'),
    ('    (HERE / name).write_text(json.dumps({"page"', '    (Path(G0_OUT) / name).write_text(json.dumps({"page"'),
])

# L17: arrival harness from the page's tree; results to the output folder
edit("L17/check.py", [
    ('APP = os.path.abspath(os.path.join(HERE, "..", ".."))', 'APP = G0_ROOT  # regress: the page\'s own tree'),
    ('BEFORE = "--before" in sys.argv\nHARNESS = "loop/L17/harness_before.html" if BEFORE else "test/arrival/index.html"',
     'BEFORE = False\nHARNESS = "test/arrival/index.html"'),
    ('    out = os.path.join(HERE, "check_results_before.json" if BEFORE else "check_results.json")',
     '    out = os.path.join(G0_OUT, "check_results.json")'),
])

# L19: page argument required
edit("L19/check.py", [
    ('PAGE = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "index.html").resolve()',
     'PAGE = Path(sys.argv[1]).resolve()  # regress: page argument required'),
], header=False)

# L23: --page required; screenshots to the output folder
edit("L23/check.py", [
    ('    ap.add_argument("--page", default=str(HERE / "index.html"))', '    ap.add_argument("--page", required=True)'),
    ('run.pg.screenshot(path=str(HERE / f"shot_', 'run.pg.screenshot(path=str(Path(G0_OUT) / f"shot_'),
])

# L24: --page required; screen sources from the page's tree (--src given by the manifest)
edit("L24/check.py", [
    ('    ap.add_argument("--page", default=str(HERE / "index.html"))', '    ap.add_argument("--page", required=True)'),
], header=False)
print("ported")
