#!/usr/bin/env python3
"""Rebuild a src/ tree from a built page, so harness checks test the page under test.

build.py (without --min) inlines every file verbatim: each script as `<script>/* name */\\n<code>\\n</script>`,
the CSS as tokens.css + core.css + one `/* screens/<f>.css */` block per screen, then shell.html. This module
cuts them back out into <dest>/src/..., <dest>/assets/manifest.json, and copies the hand-written harness pages
(test/mind, test/ride, test/arrival) beside them with their shell block regenerated from the page's own shell.
So a change (or a seeded fault) in the page reaches the harness checks too, and nothing reads the working tree.

  python3 test/regress/pagetree.py PAGE DEST [--compare SRC_DIR]   (compare: byte-equal to an src/ tree?)
"""
import json
import re
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP / "test"))
import make_harness  # noqa: E402  (read only: marker format)

SCRIPT = re.compile(r"<script>/\* ([\w./-]+) \*/\n(.*?)\n</script>", re.S)
SCREEN_CSS = re.compile(r"\n(?=/\* screens/[\w.-]+\.css \*/\n)")
CORE_CSS_START = "/* Gate 0 core styles"
HARNESS = {  # files copied from test/ into the tree (relative paths kept)
    "test/mind/index.html": "mind", "test/mind/three-mock.js": None,
    "test/ride/harness.html": "ride", "test/ride/three_mock.js": None,
    "test/arrival/index.html": "arrival", "test/arrival/fixture-arrival.svg": None,
}
FIXTURE_DIRS = ["test/ride/fixtures"]


class PageError(Exception):
    pass


def split(text):
    """{relative path: text} for every file the page carries (src/..., assets/manifest.json)."""
    if "/* core/tokens.css */" in text:
        raise PageError("a build.py --min page (files are stripped); build without --min")
    files = {}
    s0 = text.find("<style>\n")
    s1 = text.find("\n</style>", s0)
    if s0 < 0 or s1 < 0:
        raise PageError("no <style> block")
    css = text[s0 + len("<style>\n"):s1]
    parts = SCREEN_CSS.split(css)
    base = parts[0]
    k = base.find("\n" + CORE_CSS_START)
    if k >= 0:
        files["src/core/tokens.css"] = base[:k]
        files["src/core/core.css"] = base[k + 1:]
    else:  # unknown first line: same cascade with everything in core.css
        files["src/core/tokens.css"] = ""
        files["src/core/core.css"] = base
    for p in parts[1:]:
        head, _, body = p.partition("\n")
        name = head[len("/* "):-len(" */")]
        files["src/" + name] = body
    sh0 = text.find("\n", s1 + 1)
    sh1 = text.find('\n<script id="g0-three"', sh0)
    if sh1 < 0:
        raise PageError("no g0-three script after the shell")
    files["src/core/shell.html"] = text[sh0 + 1:sh1]
    n = 0
    for m in SCRIPT.finditer(text):
        name, code = m.group(1), m.group(2)
        if name == "boot":
            continue
        if name == "assets/manifest.json":
            js = code.strip()
            if not (js.startswith("window.GATE0_MANIFEST = ") and js.endswith(";")):
                raise PageError("manifest script not recognised")
            files[name] = json.dumps(json.loads(js[len("window.GATE0_MANIFEST = "):-1]), ensure_ascii=False, indent=2)
            continue
        files["src/" + name] = code
        n += 1
    for need in ("src/core/core.js", "src/core/copy.js", "src/core/fx.js"):
        if need not in files:
            raise PageError(f"{need} not found in the page (not a build.py page?)")
    return files


def shell_block(shell):
    return f"{make_harness.BEGIN}\n{shell.strip()}\n{make_harness.END}"


def make_tree(page, dest):
    """Write the page's files and the harness pages under dest. Returns {relpath: text}."""
    page, dest = Path(page), Path(dest)
    files = split(page.read_text(encoding="utf-8"))
    for rel, txt in files.items():
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt, encoding="utf-8")
    block = shell_block(files["src/core/shell.html"])
    for rel, kind in HARNESS.items():
        src, out = APP / rel, dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if kind:
            t = src.read_text(encoding="utf-8")
            if make_harness.MARKED.search(t):
                t = make_harness.MARKED.sub(lambda m: block, t, count=1)
            out.write_text(t, encoding="utf-8")
        else:
            shutil.copy(src, out)
    for d in FIXTURE_DIRS:
        shutil.copytree(APP / d, dest / d, dirs_exist_ok=True)
    return files


def swap(text, rel, new):
    """The page text with one inlined file (src/screens/x.js|css, src/core/core.css) replaced by `new`."""
    files = split(text)
    old = files[rel]
    if rel.endswith(".js"):
        name = rel[len("src/"):]
        a = f"<script>/* {name} */\n{old}\n</script>"
        b = f"<script>/* {name} */\n{new}\n</script>"
    elif rel == "src/core/core.css":
        a, b = old, new
    else:
        name = rel[len("src/"):]
        a = f"/* {name} */\n{old}"
        b = f"/* {name} */\n{new}"
    if text.count(a) != 1:
        raise PageError(f"{rel}: not found exactly once in the page")
    return text.replace(a, b)


def set_manifest(text, images=None, audio=None):
    """The page text with its inlined manifest's image (and audio) slots replaced (as build.py would inline)."""
    m = re.search(r"<script>/\* assets/manifest\.json \*/\nwindow\.GATE0_MANIFEST = (.*);\n</script>", text)
    if not m:
        raise PageError("manifest script not found")
    man = json.loads(m.group(1))
    if images is not None:
        for k in man["images"]:
            man["images"][k] = images.get(k)
    if audio is not None:
        for k in man.get("audio", {}):
            man["audio"][k] = audio.get(k)
    line = "window.GATE0_MANIFEST = " + json.dumps(man, ensure_ascii=False) + ";"
    return text[:m.start(1) - len("window.GATE0_MANIFEST = ")] + line + text[m.end(1) + 1:]


def compare(files, src_dir):
    """Paths whose text differs from src_dir (an src/ folder); shell.html compared stripped."""
    src_dir = Path(src_dir)
    bad = []
    for rel, txt in files.items():
        if not rel.startswith("src/"):
            continue
        ref = (src_dir / rel[len("src/"):]).read_text(encoding="utf-8")
        if rel.endswith("shell.html"):
            ref, txt = ref.strip(), txt.strip()
        if ref != txt:
            bad.append(rel)
    want = {"src/" + str(p.relative_to(src_dir)) for p in src_dir.rglob("*") if p.is_file()}
    missing = sorted(want - set(files))
    return bad, missing


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    f = make_tree(a[0], a[1])
    print(f"pagetree: {len(f)} files from {a[0]} into {a[1]}")
    if "--compare" in a:
        bad, missing = compare(f, a[a.index("--compare") + 1])
        print(f"pagetree compare: {len(bad)} differ {bad}, {len(missing)} not in the page {missing}")
        sys.exit(1 if bad else 0)
