#!/usr/bin/env python3
"""L29 seeded regressions (pages only; src untouched): s7 tag at 9px, and s9 step beats not pausable."""
import sys
from pathlib import Path
APP = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(APP / "test" / "regress"))
import pagetree
page = (APP / "loop/L29/index.html").read_text(encoding="utf-8")
f = pagetree.split(page)
css = f["src/screens/s7.css"]
a = "  font-size: max(12px, calc(var(--cw) * 0.042));\n  letter-spacing: 0.12em;"
assert css.count(a) == 1
p1 = pagetree.swap(page, "src/screens/s7.css", css.replace(a, "  font-size: 9px;\n  letter-spacing: 0.12em;"))
(APP / "loop/L29/seed/s7tag9.html").write_text(p1, encoding="utf-8")
js = f["src/screens/s9.js"]
b = "var beat = function (fn, ms) { return ui.later(fn, ms, { pausable: true }); };"
assert js.count(b) == 1
p2 = pagetree.swap(page, "src/screens/s9.js", js.replace(b, "var beat = function (fn, ms) { return ui.later(fn, ms); };"))
(APP / "loop/L29/seed/s9nopause.html").write_text(p2, encoding="utf-8")
print("seeds written")
