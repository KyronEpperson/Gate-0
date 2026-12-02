#!/usr/bin/env python3
"""Seeded real failure: the core slot layer asks for a 404 file for the arrival slot (s9's private CORS load keeps
the real URL). Page only; src untouched."""
import sys
from pathlib import Path
APP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP / "test" / "regress"))
import pagetree
page = (APP / "loop/L28b/index.html").read_text(encoding="utf-8")
f = pagetree.split(page)
js = f["src/core/core.js"]
a = 'var url = G.assets.url(slotId, "image");\n      if (!url) return null;'
b = a + '\n      if (slotId === "arrival") url = String(url).replace(/[^\\/]*$/, "gone-404.png");'
assert js.count(a) == 1
(APP / "loop/L28b/seed_404.html").write_text(pagetree.swap(page, "src/core/core.js", js.replace(a, b)), encoding="utf-8")
print("seed written")
