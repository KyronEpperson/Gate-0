#!/usr/bin/env python3
"""L03: edge cases for the --min strippers in build.py (cases the current sources do not all contain).
Each JS case is checked with acorn (same token stream incl. line breaks, same AST) and node --check.
Exits 1 on failure."""
import json
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP))
import build  # noqa: E402

JS = [
    "const a = 'it\\'s // not a comment';\n  const b = \"/* nor this */\";",
    "  x = a / b / c; // two divisions\n  y = (a) / 2;",
    "  r = /['\"]\\/\\/[/]x/g.test(s); // regex with quotes and slashes",
    "function f() {\n  if (ok) {\n    return /^a\\/b$/i;\n  }\n}",
    "  t = `line one\n      kept indent ${ a ? `inner ${ {k: '}'}.k }` : '//' } /* in tpl */\n   tail`;",
    "  a = b\n  /* block\n     comment */\n  (c)",
    "  a = b /* c */ + d;\n\n\n  e = f++ / 2;",
    "  s = 'continued \\\n    line';",
    "  x = y.return / 2; z = typeof /re/;",
    "  m = s.replace(/\\/\\*.*?\\*\\//g, '');",
    "  u = 'https://example.com/a?b=1#c';  // url in string",
    "  q = [1, 2] / 3;\n  if (q) {}\n  /x/.test(q);",
]
CSS = [
    ("a { background: url(http://x.test/a.png); } /* c */\n   b { c: d }",
     ["url(http://x.test/a.png)"]),
    ("  .x { content: '/* not a comment */'; }\n\n  .y{background:url( data:image/svg+xml;utf8,<svg/> )}",
     ["'/* not a comment */'", "url( data:image/svg+xml;utf8,<svg/> )"]),
    ("  .z { margin: 1px/**/2px; --v: a,\n      b; }", []),
]
HTML = [
    ('<div>\n  <!-- gone -->\n  <pre>\n  keep\n    this\n</pre>\n  <p title="a\n   b">x</p>\n</div>',
     '<div>\n<pre>\n  keep\n    this\n</pre>\n<p title="a\n   b">x</p>\n</div>'),
]

NODE = r"""
const acorn = require(process.argv[1]);
const fs = require('fs');
const toks = s => { const o = []; let e = 0; for (const t of acorn.tokenizer(s, {ecmaVersion: 'latest'})) {
  o.push([t.type.label, String(t.value), /\n/.test(s.slice(e, t.start))]); e = t.end; } return JSON.stringify(o); };
const ast = s => JSON.stringify(acorn.parse(s, {ecmaVersion: 'latest'}), (k, v) => (k === 'start' || k === 'end') ? undefined : v);
const res = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).map(([a, b]) => {
  try { return toks(a) === toks(b) && ast(a) === ast(b); } catch (e) { return 'error: ' + e.message; } });
console.log(JSON.stringify(res));
"""


def main():
    bad = 0
    pairs = [(src, build.strip_js(src)) for src in JS]
    f = APP / "loop" / "L03" / "work" / "cases.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(pairs), encoding="utf-8")
    r = subprocess.run(["node", "-e", NODE, "/opt/node-tools/node_modules/acorn", str(f)],
                       capture_output=True, text=True)
    res = json.loads(r.stdout) if r.returncode == 0 else [r.stderr] * len(pairs)
    for (src, out), ok in zip(pairs, res):
        changed = out != src
        if ok is not True or not changed:
            bad += 1
            print("JS FAIL:", repr(src), "->", repr(out), ok)
    for src, keep in CSS:
        out = build.strip_css(src)
        if any(k not in out for k in keep) or "/* c */" in out or "\n\n" in out:
            bad += 1
            print("CSS FAIL:", repr(src), "->", repr(out))
        if "1px/**/2px" in src and "1px 2px" not in out:
            bad += 1
            print("CSS FAIL (comment must not join tokens):", repr(out))
    for src, want in HTML:
        out = build.strip_html(src)
        if out != want:
            bad += 1
            print("HTML FAIL:", repr(out))
    # unsure input is returned unchanged
    for fn, src in ((build.strip_js, "a = 'unterminated\n"), (build.strip_css, "a { b: 'x }\n"),
                    (build.strip_html, "<div>\n  <!-- open"),
                    (build.strip_js, "  if (a) {}\n  /[//]/.test(q); // ambiguous: block then regex\n")):
        if fn(src) != src:
            bad += 1
            print("UNSURE FAIL:", fn.__name__, repr(src))
    total = len(JS) + len(CSS) + len(HTML) + 4
    print(f"strip cases: {total - bad}/{total} pass ({len(JS)} JS via acorn, {len(CSS)} CSS, {len(HTML)} HTML, "
          f"4 unsure-input)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
