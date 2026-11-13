#!/usr/bin/env python3
"""L20 check of the seeded stream across a reload (no app needed; a tiny page served from memory).
The page draws 3 values from one call site on each load. With the old SEED_JS (loop/L20/full_flow.before.py)
the values after the reload repeat the first load; with the new one they differ, a new tab repeats the
first run exactly (reproducible), and load 0 draws exactly what the old SEED_JS drew (so single-load
harnesses such as the layout audit are unchanged). Exit 1 on any failure."""
import importlib.util
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP / "test"))
import full_flow  # noqa: E402


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


OLD = load(APP / "loop/L20/full_flow.before.py", "ff_before").SEED_JS
NEW = full_flow.SEED_JS
PAGE = (b"<!doctype html><script>\nwindow.draws = [Math.random(), Math.random(), Math.random()];\n</script>")


def draws(p, base, seed_js, seed, loads=2):
    ctx = p.new_context()
    pg = ctx.new_page()
    pg.add_init_script(f"{seed_js}({seed})")
    out = []
    for _ in range(loads):
        pg.goto(base + "/p.html")
        out.append(pg.evaluate("window.draws"))
    ctx.close()
    return out


def main():
    httpd = full_flow.serve(APP, ("/p.html", PAGE))
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    fails = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        for seed in (20261112, 7, 4242):
            old = draws(b, base, OLD, seed)
            new1 = draws(b, base, NEW, seed)
            new2 = draws(b, base, NEW, seed)
            print(f"seed {seed}: old load0 {old[0][0]:.6f} load1 {old[1][0]:.6f} | "
                  f"new load0 {new1[0][0]:.6f} load1 {new1[1][0]:.6f}")
            if old[0] != old[1]:
                fails.append(f"seed {seed}: old SEED_JS did not repeat after reload (premise)")
            if new1[0] == new1[1]:
                fails.append(f"seed {seed}: new SEED_JS repeats after reload")
            if new1 != new2:
                fails.append(f"seed {seed}: new SEED_JS not reproducible in a fresh tab")
            if new1[0] != old[0]:
                fails.append(f"seed {seed}: first load differs from the old SEED_JS")
        b.close()
    httpd.shutdown()
    for f in fails:
        print("FAIL", f)
    print(f"check_seed: {len(fails)} failure(s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
