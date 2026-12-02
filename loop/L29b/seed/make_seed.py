#!/usr/bin/env python3
"""L29b seeded fault (page only; src untouched): s5 focusStep no longer focuses the new step (L15's subject)."""
import sys
from pathlib import Path
APP = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(APP / "test" / "regress"))
import pagetree
page = (APP / "loop/L29/index.html").read_text(encoding="utf-8")
f = pagetree.split(page)
js = f["src/screens/s5.js"]
a = "    try { node.focus({ preventScroll: true }); } catch (e) { try { node.focus(); } catch (e2) {} }"
assert js.count(a) == 1
out = pagetree.swap(page, "src/screens/s5.js", js.replace(a, "    /* seeded fault: no focus */"))
(APP / "loop/L29b/seed/s5nofocus.html").write_text(out, encoding="utf-8")
print("ok")
