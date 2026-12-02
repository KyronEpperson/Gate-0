#!/usr/bin/env python3
"""Regenerate the markup shell inside the hand-written harness pages from src/core/shell.html.

The harness pages load src/ files one by one, so they carry their own copy of the shell. That copy is
generated here, between two marker comments, and must not be edited by hand:

    <!-- g0-shell: generated from src/core/shell.html by test/make_harness.py; do not edit -->
    ...shell.html, verbatim...
    <!-- /g0-shell -->

A page without the markers yet gets its first <div class="g0-stage"> ... </div> block (and a "copy of
shell.html" comment just above it) replaced. Pages handled: test/ride/harness.html, test/mind/index.html,
test/arrival/index.html. test/entrance/preview.html is not hand-written: test/entrance/run_all.py writes it
from the build, which inlines shell.html; check_built() verifies that. test/core/ harnesses are not handled.

Usage: python3 test/make_harness.py [--check] [ride|mind|arrival ...]
  (no names)  every page above
  --check     write nothing; exit 1 if a page's shell differs from shell.html
From a runner: import make_harness; make_harness.ensure("ride")
"""
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
SHELL = APP / "src" / "core" / "shell.html"
PAGES = {
    "ride": APP / "test" / "ride" / "harness.html",
    "mind": APP / "test" / "mind" / "index.html",
    "arrival": APP / "test" / "arrival" / "index.html",
}
BEGIN = "<!-- g0-shell: generated from src/core/shell.html by test/make_harness.py; do not edit -->"
END = "<!-- /g0-shell -->"
MARKED = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
# First-time conversion: an optional "copy of shell" comment line, then the stage block up to </main></div>.
LEGACY = re.compile(r"(?:<!--[^\n]*shell[^\n]*-->\n)?<div class=\"g0-stage\">.*?</main>\s*</div>", re.S)


def shell_text():
    return SHELL.read_text(encoding="utf-8").strip()


def block():
    return f"{BEGIN}\n{shell_text()}\n{END}"


def render(text):
    """The page text with its shell block regenerated (raises if the page has no shell block)."""
    new = block()
    if MARKED.search(text):
        return MARKED.sub(lambda m: new, text, count=1)
    if LEGACY.search(text):
        return LEGACY.sub(lambda m: new, text, count=1)
    raise ValueError("no shell block (markers or <div class=\"g0-stage\">) found")


def ensure(*names, check=False, quiet=False):
    """Regenerate (or with check=True only compare) the named pages. Returns the names that differed."""
    differed = []
    for name in names or PAGES:
        path = PAGES[name]
        old = path.read_text(encoding="utf-8")
        new = render(old)
        if new != old:
            differed.append(name)
            if not check:
                path.write_text(new, encoding="utf-8")
        if not quiet:
            state = "same" if new == old else ("DIFFERS" if check else "regenerated")
            print(f"make_harness: {path.relative_to(APP)}: {state}", flush=True)
    return differed


def check_built(path):
    """A page written from the build (test/entrance/preview.html) must contain shell.html verbatim."""
    ok = shell_text() in Path(path).read_text(encoding="utf-8")
    print(f"make_harness: {Path(path).name}: shell {'present' if ok else 'MISSING'} (from the build)", flush=True)
    return ok


def main(argv):
    check = "--check" in argv
    names = [a for a in argv if not a.startswith("--")]
    bad = [n for n in names if n not in PAGES]
    if bad:
        sys.exit(f"unknown page(s) {bad}; known: {', '.join(PAGES)}")
    differed = ensure(*names, check=check)
    sys.exit(1 if check and differed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
