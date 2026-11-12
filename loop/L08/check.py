#!/usr/bin/env python3
"""L08 check. Exits non-zero on any failure.

Static (always):
  1. Normal build byte-for-byte unchanged: loop/L08/baseline/build.py.orig (saved before editing) vs the
     current build.py, same sources, fragment and --standalone page (SITE redirected into loop/L08/work/).
  2. --min: every <script> block (not the src= Three.js tag) starts with its /* name */ label, the labels
     equal the normal build's, in order; every CSS file has its label in the style block; the min output
     with the new label lines removed equals the old --min output (nothing else changed).
  3. node --check on every script block of the min output (fragment and standalone).
  4. full_flow.page_for: fragment is wrapped, standalone served as is; the seed script is installed and
     deterministic in a real page (standalone min page loaded once in Chrome, no full flow).
Flow (with --flow-logs): parses three full_flow runs made by hand under flock:
  a, b = --page min fragment, default seed; c = same page, --seed 7.
  a and b must PASS with identical journals (compared as JSON); c must PASS and its ride sequence differ.
"""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
HERE = APP / "loop" / "L08"
WORK = HERE / "work"
sys.path.insert(0, str(APP / "test"))
FAILS = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        FAILS.append(msg)


def load(path, name):
    from importlib.machinery import SourceFileLoader
    spec = importlib.util.spec_from_loader(name, SourceFileLoader(name, str(path)))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    # The saved copy lives in loop/L08/baseline/: point every path at the app's real sources.
    m.ROOT, m.SRC = APP, APP / "src"
    m.CORE, m.SCREENS, m.CONTENT = m.SRC / "core", m.SRC / "screens", m.SRC / "content"
    m.DIST, m.MANIFEST = APP / "loop" / "L08" / "work" / "unused.html", APP / "assets" / "manifest.json"
    return m


def build(mod_path, name, out, *flags):
    """Run a build.py copy's main() in-process with SITE redirected; returns (fragment, standalone)."""
    m = load(mod_path, name)
    m.SITE = out.parent / (out.stem + "_site")
    argv = sys.argv
    sys.argv = ["build.py", "--out", str(out), "--standalone", *flags]
    try:
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            m.main()
    finally:
        sys.argv = argv
    return out.read_text(encoding="utf-8"), (m.SITE / "index.html").read_text(encoding="utf-8")


SCRIPT = re.compile(r"<script>(.*?)</script>", re.S)


def static():
    WORK.mkdir(parents=True, exist_ok=True)
    old_f, old_s = build(HERE / "baseline" / "build.py.orig", "b_old", WORK / "old.html")
    new_f, new_s = build(APP / "build.py", "b_new", WORK / "new.html")
    check(old_f == new_f, f"normal fragment byte-identical to pre-L08 build.py ({len(new_f.encode()):,} bytes)")
    check(old_s == new_s, f"normal standalone byte-identical to pre-L08 build.py ({len(new_s.encode()):,} bytes)")
    oldm_f, oldm_s = build(HERE / "baseline" / "build.py.orig", "b_oldm", WORK / "old.min.html", "--min")
    min_f, min_s = build(APP / "build.py", "b_newm", WORK / "new.min.html", "--min")
    (HERE / "index.min.html").write_text(min_f, encoding="utf-8")
    (HERE / "site_min.html").write_text(min_s, encoding="utf-8")

    normal_labels = [m.group(1) for m in re.finditer(r"<script>/\* (.+?) \*/\n", new_f)]
    for tag, page in (("fragment", min_f), ("standalone", min_s)):
        blocks = SCRIPT.findall(page)
        labels = [re.match(r"/\* (.+?) \*/\n", b) for b in blocks]
        check(len(blocks) > 0 and all(labels), f"min {tag}: {sum(bool(x) for x in labels)}/{len(blocks)} script blocks labelled")
        check([x.group(1) for x in labels if x] == normal_labels,
              f"min {tag}: labels equal the normal build's, in order ({len(normal_labels)})")
        bad = 0
        for i, b in enumerate(blocks):
            f = WORK / f"min_{tag}_{i:02d}.js"
            f.write_text(b, encoding="utf-8")
            r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
            if r.returncode:
                bad += 1
                print("    node --check:", f.name, r.stderr.strip().splitlines()[:2])
        check(bad == 0, f"min {tag}: node --check {len(blocks) - bad}/{len(blocks)} script blocks")
    css_names = ["core/tokens.css", "core/core.css"] + ["screens/" + p.name for p in sorted((APP / "src" / "screens").glob("*.css"))]
    style = re.search(r"<style>\n(.*?)</style>", min_f, re.S).group(1)
    missing = [n for n in css_names if f"/* {n} */\n" not in style]
    check(style.startswith("/* core/tokens.css */\n") and not missing,
          f"min style block: {len(css_names) - len(missing)}/{len(css_names)} CSS file labels" +
          (f" (missing {missing})" if missing else ""))
    # Old min + labels == new min: drop the label lines and compare.
    unlabel = re.sub(r"<script>/\* .+? \*/\n", "<script>\n", min_f)
    unlabel = re.sub(r"(?m)^/\* (core|screens)/[\w.-]+\.css \*/\n", "", unlabel)
    check(unlabel == oldm_f, "min fragment minus label lines == pre-L08 --min output")
    print(f"     sizes: min {len(min_f.encode()):,} bytes (pre-L08 min {len(oldm_f.encode()):,}, "
          f"+{len(min_f.encode()) - len(oldm_f.encode())} for labels)")

    import full_flow as ff
    root, url, data, standalone = ff.page_for(HERE / "index.min.html")
    check(not standalone and data.decode().startswith("<!doctype html>") and url == "/__full_flow_index.min.html"
          and root == HERE, "page_for: fragment detected and wrapped")
    root, url, data, standalone = ff.page_for(HERE / "site_min.html")
    check(standalone and data.decode() == min_s, "page_for: standalone detected and served unchanged")

    # One real page load of the standalone min page with the seed script (not a full flow run).
    from playwright.sync_api import sync_playwright
    httpd = ff.serve(root, (url, data))
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    draws = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for seed in (ff.DEFAULT_SEED, ff.DEFAULT_SEED, 7):
            ctx = b.new_context(viewport={"width": 390, "height": 844})
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.route(ff.CDN, lambda r: r.abort())
            pg.route("https://fonts.**/**", lambda r: r.abort())
            pg.add_init_script("window.__early = String(Math.random).includes('streams');")
            pg.add_init_script(f"{ff.SEED_JS}({seed})")
            pg.add_init_script("window.__seeded = String(Math.random).includes('streams');")
            pg.goto(base + url)
            pg.wait_for_function("window.Gate0 && Gate0.current()")
            r = pg.evaluate("""() => { const f = () => Math.random(); const g = () => Math.random();
              return {cur: Gate0.current(), seeded: window.__seeded, a: [f(), f(), f()], b: [g(), g()]}; }""")
            r["errors"] = errs
            draws.append(r)
            ctx.close()
        b.close()
    httpd.shutdown()
    d0, d1, d2 = draws
    check(all(d["cur"] == "s1" and d["seeded"] and not d["errors"] for d in draws),
          "standalone min page boots to s1 with the seeded Math.random installed before app scripts, no errors")
    check(d0["a"] == d1["a"] and d0["b"] == d1["b"] and d0["a"] != d2["a"], "seeded draws repeat for a seed, differ for another")


def journals(log):
    """{label: [entries]} from a full_flow summary, plus {label: (status, fails, errors)}."""
    out, res, cur = {}, {}, None
    for line in log.splitlines():
        m = re.match(r"^\[(\w+)\] (PASS|FAIL): (\d+) failure\(s\), (\d+) script error\(s\)", line)
        if m:
            cur = m.group(1)
            res[cur] = (m.group(2), int(m.group(3)), int(m.group(4)))
            out[cur] = []
        elif cur and line.startswith("    journal: "):
            out[cur].append(json.loads(line[len("    journal: "):]))
    return out, res


def flows():
    logs = {k: (HERE / f"flow_{k}.log") for k in "abc"}
    for k, f in logs.items():
        if not f.exists():
            check(False, f"missing {f.name}")
            return
    j, r = {}, {}
    for k, f in logs.items():
        j[k], r[k] = journals(f.read_text(encoding="utf-8"))
        ok = set(r[k]) == {"blocked", "reduced"} and all(v[0] == "PASS" and v[2] == 0 for v in r[k].values())
        check(ok, f"flow {k}: {r[k]}")
        check(all(len(v) == 4 for v in j[k].values()), f"flow {k}: 4 journal entries per pass")
    check(json.dumps(j["a"], sort_keys=True) == json.dumps(j["b"], sort_keys=True),
          "flow a vs b (same page, same seed): journals identical as JSON (both passes)")
    rides = {k: {lab: [e["ride"] for e in v] for lab, v in j[k].items()} for k in "abc"}
    for k in "abc":
        print(f"     rides {k}: {rides[k]}")
    check(rides["a"] != rides["c"], "flow c (seed 7) ride sequence differs from seed 20261112")
    (HERE / "flow_journals.json").write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if "--flow-logs" in sys.argv:
        flows()
    else:
        static()
    print("RESULT:", "PASS" if not FAILS else f"FAIL ({len(FAILS)})")
    sys.exit(1 if FAILS else 0)
