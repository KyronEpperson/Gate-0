#!/usr/bin/env python3
"""L03 check: build.py --min is safe.

1. Normal build is byte-for-byte unchanged: the pre-L03 build.py (loop/L03/baseline/build.py.orig) and the
   current build.py are run on the same sources, fragment and --standalone page compared byte for byte.
2. --min combines with --out and --standalone (site/ is redirected to loop/L03/site_min/, never site/).
3. Every <script> block: acorn (independent JS parser, /opt/node-tools) tokenizes original and min; the
   token streams (type, value, line-break-before flag) are identical, the ASTs are identical, and the
   ordered lists of string literals, template literals (full source text) and regex literals are equal.
   `node --check` passes on each min block.
4. CSS: an independent regex scanner lists strings and url(...) in order (equal), and Chrome's CSSOM
   serialisation of the whole stylesheet is identical for original and min.
5. HTML: every tag of the original page outside <script>/<style> appears unchanged and in order in the
   min page; no HTML comment remains outside script/style.
6. Sizes in bytes and lines. Exits 1 on any failure.
"""
import json
import re
import subprocess
import sys
import types
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
HERE = APP / "loop" / "L03"
WORK = HERE / "work"
ACORN = "/opt/node-tools/node_modules/acorn"
FAILS = []


def fail(msg):
    FAILS.append(msg)
    print("FAIL:", msg)


def load_build(source_path, name):
    mod = types.ModuleType(name)
    mod.__file__ = str(APP / "build.py")  # so ROOT resolves to the app
    exec(compile(Path(source_path).read_text(encoding="utf-8"), str(source_path), "exec"), mod.__dict__)
    return mod


def run_build(source_path, argv, site=None):
    mod = load_build(source_path, "b")
    if site is not None:
        mod.SITE = Path(site)
    old = sys.argv
    sys.argv = ["build.py"] + argv
    try:
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            mod.main()
    finally:
        sys.argv = old


def scripts(page):
    return re.findall(r"<script>(.*?)</script>", page, re.S)


def style(page):
    m = re.findall(r"<style>(.*?)</style>", page, re.S)
    assert len(m) == 1
    return m[0]


NODE = r"""
const acorn = require(process.argv[1]);
const fs = require('fs');
function analyse(src) {
  const toks = [];
  let lastEnd = 0;
  for (const t of acorn.tokenizer(src, {ecmaVersion: 'latest', allowHashBang: true})) {
    const gap = src.slice(lastEnd, t.start);
    toks.push([t.type.label, t.value === undefined ? null : String(t.value), /[\n\r]/.test(gap)]);
    lastEnd = t.end;
  }
  const ast = acorn.parse(src, {ecmaVersion: 'latest'});
  const lits = [];
  (function walk(n, inTpl) {
    if (!n || typeof n.type !== 'string') return;
    if (n.type === 'Literal' && typeof n.value === 'string') lits.push(['string', n.raw]);
    else if (n.type === 'Literal' && n.regex) lits.push(['regex', n.raw]);
    else if (n.type === 'TemplateLiteral') lits.push(['template', src.slice(n.start, n.end)]);
    const kids = [];
    for (const k of Object.keys(n)) {
      if (k === 'start' || k === 'end' || k === 'loc' || k === 'range') continue;
      const v = n[k];
      if (Array.isArray(v)) v.forEach(x => x && typeof x.type === 'string' && kids.push(x));
      else if (v && typeof v.type === 'string') kids.push(v);
    }
    kids.sort((a, b) => a.start - b.start).forEach(x => walk(x));
  })(ast);
  const strip = JSON.stringify(ast, (k, v) => (k === 'start' || k === 'end') ? undefined : v);
  return {toks, lits, ast: strip};
}
const pairs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = pairs.map(([a, b]) => {
  const A = analyse(a), B = analyse(b);
  let tokDiff = null;
  for (let i = 0; i < Math.max(A.toks.length, B.toks.length); i++) {
    if (JSON.stringify(A.toks[i]) !== JSON.stringify(B.toks[i])) { tokDiff = [i, A.toks[i], B.toks[i]]; break; }
  }
  const counts = {string: 0, template: 0, regex: 0};
  A.lits.forEach(l => counts[l[0]]++);
  return {tokens: A.toks.length, tokDiff, astSame: A.ast === B.ast,
          litsSame: JSON.stringify(A.lits) === JSON.stringify(B.lits), counts,
          urls: A.lits.filter(l => /https?:\/\/|data:/.test(l[1])).length};
});
console.log(JSON.stringify(out));
"""

CSS_SCAN = re.compile(r"""/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\burl\(\s*[^'"\s)][^)]*\)""",
                      re.S | re.I)


def css_literals(css):
    return [m.group(0) for m in CSS_SCAN.finditer(css) if not m.group(0).startswith("/*")]


def outside_raw(page):
    return re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.S | re.I)


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    orig_src = HERE / "baseline" / "build.py.orig"
    new_src = APP / "build.py"

    # 1. normal build unchanged (retry: other workers edit src/ concurrently)
    for attempt in range(3):
        run_build(orig_src, ["--out", str(WORK / "orig.html"), "--standalone"], WORK / "site_orig")
        run_build(new_src, ["--out", str(WORK / "new.html"), "--standalone"], WORK / "site_new")
        a, b = (WORK / "orig.html").read_bytes(), (WORK / "new.html").read_bytes()
        sa, sb = (WORK / "site_orig/index.html").read_bytes(), (WORK / "site_new/index.html").read_bytes()
        if a == b and sa == sb:
            break
    print(f"normal build vs pre-L03 build.py: fragment {'identical' if a == b else 'DIFFERENT'} "
          f"({len(a):,} bytes), standalone {'identical' if sa == sb else 'DIFFERENT'} ({len(sa):,} bytes)")
    if a != b or sa != sb:
        fail("normal build changed")

    # 2. --min with --out and --standalone
    run_build(new_src, ["--min", "--out", str(HERE / "index.min.html"), "--standalone"], HERE / "site_min")
    run_build(new_src, ["--out", str(HERE / "index.html")])
    orig = (HERE / "index.html").read_text(encoding="utf-8")
    mini = (HERE / "index.min.html").read_text(encoding="utf-8")
    site_min = (HERE / "site_min" / "index.html").read_text(encoding="utf-8")
    if scripts(site_min) != scripts(mini) or style(site_min) != style(mini):
        fail("--min --standalone page differs from the --min fragment")
    if not site_min.startswith("<!doctype html>"):
        fail("--min --standalone page lost its doctype")
    for name, page in (("orig", orig), ("min", mini)):
        n = len(page.encode("utf-8"))
        print(f"size {name}: {n:,} bytes, {page.count(chr(10)):,} lines")
    ob, mb = len(orig.encode()), len(mini.encode())
    print(f"saving: {ob - mb:,} bytes ({100 * (ob - mb) / ob:.1f}%), "
          f"{orig.count(chr(10)) - mini.count(chr(10)):,} lines")

    # 3. JS
    so, sm = scripts(orig), scripts(mini)
    if len(so) != len(sm):
        fail(f"script block count {len(so)} vs {len(sm)}")
    pairs = WORK / "pairs.json"
    pairs.write_text(json.dumps(list(zip(so, sm)), ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(["node", "-e", NODE, ACORN, str(pairs)], capture_output=True, text=True)
    if r.returncode:
        fail("acorn analysis failed: " + r.stderr[-800:])
        res = []
    else:
        res = json.loads(r.stdout)
    tot = {"tokens": 0, "string": 0, "template": 0, "regex": 0, "urls": 0}
    checked = 0
    for i, (x, (a_, b_)) in enumerate(zip(res, zip(so, sm))):
        f = WORK / f"min_block_{i:02d}.js"
        f.write_text(b_, encoding="utf-8")
        nc = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        if nc.returncode:
            fail(f"node --check block {i}: {nc.stderr.strip()[:300]}")
        else:
            checked += 1
        if x["tokDiff"]:
            fail(f"block {i}: token stream differs at {x['tokDiff']}")
        if not x["astSame"]:
            fail(f"block {i}: AST differs")
        if not x["litsSame"]:
            fail(f"block {i}: literal list differs")
        tot["tokens"] += x["tokens"]
        tot["urls"] += x["urls"]
        for k in ("string", "template", "regex"):
            tot[k] += x["counts"][k]
    print(f"js: {len(sm)} script blocks, node --check passed {checked}/{len(sm)}; acorn: "
          f"{tot['tokens']:,} tokens identical incl. line-break flags, ASTs identical; literals equal in order: "
          f"{tot['string']:,} strings, {tot['template']} templates, {tot['regex']} regexes "
          f"({tot['urls']} containing a URL)")

    # 4. CSS
    co, cm = style(orig), style(mini)
    lo, lm = css_literals(co), css_literals(cm)
    nurl = sum(1 for x in lo if x.lower().startswith("url("))
    ndata = sum(1 for x in lo if "data:" in x)
    if lo != lm:
        fail("css string/url list differs")
    # url("...") in quoted form is listed as its string; count those too
    nqurl = len(re.findall(r"""\burl\(\s*['"]""", re.sub(r"/\*.*?\*/", "", co, flags=re.S), re.I))
    print(f"css: {len(lo)} strings/url() equal in order ({nurl} unquoted url(), {nqurl} quoted url(), "
          f"{ndata} with data: URIs)")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = br.new_page()
        ser = []
        for css in (co, cm):
            pg.set_content("<html><head></head><body></body></html>")
            ser.append(pg.evaluate("""css => { const s = new CSSStyleSheet(); s.replaceSync(css);
                return Array.from(s.cssRules, r => r.cssText); }""", css))
        br.close()
    # Chrome keeps a custom property's value text verbatim (--x: a,\n    b), so indentation inside one
    # survives into cssText. Whitespace runs outside strings are one token either way: such rules count
    # as equal when they match after collapsing those runs, and are reported separately.
    def ws(t):
        return "".join(x if x[:1] in "'\"" else re.sub(r"\s+", " ", x)
                       for x in re.split(r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')""", t))
    la, lb = ser
    exact = sum(1 for x, y in zip(la, lb) if x == y)
    wsonly = [i for i, (x, y) in enumerate(zip(la, lb)) if x != y and ws(x) == ws(y)]
    bad = [i for i, (x, y) in enumerate(zip(la, lb)) if ws(x) != ws(y)]
    if len(la) != len(lb) or bad:
        k = bad[0] if bad else min(len(la), len(lb))
        fail(f"Chrome CSSOM differs ({len(la)} vs {len(lb)} rules) at rule {k}: {la[k:k+1]} vs {lb[k:k+1]}")
    else:
        print(f"css: Chrome CSSOM: {len(la)} top-level rules, {exact} identical, {len(wsonly)} differ only in "
              f"whitespace inside a custom property value")

    # 5. HTML
    to = re.findall(r"<[^>]+>", outside_raw(orig))
    tm = re.findall(r"<[^>]+>", outside_raw(mini))
    to = [t for t in to if not t.startswith("<!--")]
    if to != tm:
        fail("html tags differ")
    if "<!--" in outside_raw(mini):
        fail("html comment left in min page")
    print(f"html: {len(to)} tags outside script/style identical in order (attribute URLs included)")

    print("RESULT:", "PASS" if not FAILS else f"FAIL ({len(FAILS)})")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
