#!/usr/bin/env python3
"""L29: L26 and L27 copies -> regress checks (pages from the page under test with small before-file fixtures,
temp output, no self-taken lock, no git, no snapshot folders)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from port_common import edit, C  # noqa: E402

edit("L26/check.py", [
    ('ART = HERE / "audit_after" / "www" / "art"\nPAGES = HERE / "pages"\nOUT = HERE / "shots"',
     'W = Path(G0_OUT)  # regress: pages, test cards, screenshots and results all in the temp folder\n'
     'ART = W / "art"\nPAGES = W / "pages"\nOUT = W / "shots"'),
    ('''@contextmanager
def locked():
    with open("/tmp/gate0.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)''',
     '''@contextmanager
def locked():  # regress: the caller (run_all.sh / flock) holds the lock; taking it again here would deadlock
    yield'''),
    ('''def build_pages():
    head = HERE / "head"
    PAGES.mkdir(exist_ok=True)
    try:
        for name, src in (("before", {e: HERE / f"s7.before.{e}" for e in ("js", "css")}),
                          ("after", {e: APP / "src/screens" / f"s7.{e}" for e in ("js", "css")})):
            for e, p in src.items():
                shutil.copy(p, head / "src/screens" / f"s7.{e}")
            frag = PAGES / f"{name}.frag.html"
            r = subprocess.run([sys.executable, "build.py", "--out", str(frag)], cwd=str(head), capture_output=True, text=True)
            if r.returncode:
                sys.exit("build failed: " + r.stderr[-300:])
            (PAGES / f"{name}.html").write_text(wrap(frag.read_text(encoding="utf-8")), encoding="utf-8")
    finally:
        for e in ("js", "css"):
            shutil.copy(APP / "src/screens" / f"s7.{e}", head / "src/screens" / f"s7.{e}")''',
     '''def build_pages():
    # regress: "after" = the page under test; "before" = the same page with the pre-L26 s7.js/.css swapped in
    sys.path.insert(0, str(APP / "test" / "regress"))
    import pagetree
    PAGES.mkdir(parents=True, exist_ok=True)
    text = Path(sys.argv[sys.argv.index("--page") + 1]).read_text(encoding="utf-8")
    before = text
    for e in ("js", "css"):
        before = pagetree.swap(before, f"src/screens/s7.{e}", (HERE / f"s7.before.{e}").read_text(encoding="utf-8"))
    for name, frag in (("before", before), ("after", text)):
        (PAGES / f"{name}.html").write_text(wrap(frag), encoding="utf-8")'''),
    ('functools.partial(Q, directory=str(APP)))', 'functools.partial(Q, directory=str(W)))'),
    ('    rel = lambda p: "/" + str(p.relative_to(APP))  # noqa: E731', '    rel = lambda p: "/" + str(p.relative_to(W))  # noqa: E731'),
    ('    OUT.mkdir(exist_ok=True)\n    tmp = HERE / "_px"\n    tmp.mkdir(exist_ok=True)',
     '    OUT.mkdir(parents=True, exist_ok=True)\n    tmp = W / "_px"\n    tmp.mkdir(exist_ok=True)'),
    ('    (HERE / "check_results.json").write_text(', '    (W / "check_results.json").write_text('),
])
p = C / "L26/check.py"
s = p.read_text()
s = s.replace('f"{A}/loop/L26/pages/{name}.html"', 'f"{A}/pages/{name}.html"')
p.write_text(s)
print("ported L26")

# ---------------------------------------------------------------- L27
edit("L27/check.py", [
    ('L27 = APP / "loop" / "L27"\nWWW = L27 / "www"\nSHOTS = L27 / "shots"\nART = L27 / "audit_after" / "www" / "art"',
     'L27 = Path(__file__).resolve().parent  # regress: before/ = the seven files as they were before L27\n'
     'W = Path(G0_OUT)\nWWW = W / "www"\nSHOTS = W / "shots"\nART = W / "art"'),
    ('''def build(tag, name, images):
    snap = L27 / f"snap_{tag}"
    mf = snap / "assets" / "manifest.json"
    orig = subprocess.run(["git", "show", "HEAD:assets/manifest.json"], cwd=APP, capture_output=True, text=True,
                          check=True).stdout
    m = json.loads(orig)
    for k in m["images"]:
        m["images"][k] = images.get(k)
    mf.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    frag = WWW / f"_{name}.frag"
    r = subprocess.run([sys.executable, str(snap / "build.py"), "--out", str(frag)], cwd=snap, capture_output=True,
                       text=True)
    mf.write_text(orig, encoding="utf-8")
    if r.returncode:
        sys.exit(f"build {name} failed: {r.stderr[-400:]}")
    (WWW / f"{name}.html").write_text(SHELL.format(frag=frag.read_text(encoding="utf-8")), encoding="utf-8")
    frag.unlink()''',
     '''def page_text(tag):
    """regress: "after"/"live" = the page under test; "before" = it with the pre-L27 files swapped in."""
    sys.path.insert(0, str(APP / "test" / "regress"))
    import pagetree
    text = Path(sys.argv[sys.argv.index("--page") + 1]).read_text(encoding="utf-8")
    if tag == "before":
        for f in MINE:
            text = pagetree.swap(text, f, (L27 / "before" / Path(f).name).read_text(encoding="utf-8"))
    return text, pagetree


def build(tag, name, images):
    text, pagetree = page_text(tag)
    text = pagetree.set_manifest(text, images=images)
    (WWW / f"{name}.html").write_text(SHELL.format(frag=text), encoding="utf-8")'''),
    ('''    for f in MINE:                      # snap_after = HEAD + the current L27 files (HEAD core.js on both sides)
        shutil.copy(APP / f, L27 / "snap_after" / f)
    WWW.mkdir(parents=True, exist_ok=True)''',
     '''    sys.path.insert(0, str(APP / "test" / "art"))
    import cards
    cards.SETS = {k: v for k, v in cards.SETS.items() if k in ("bright", "dark")}
    cards.generate(ART)
    WWW.mkdir(parents=True, exist_ok=True)'''),
    ('''    live = L27 / "snap_live"
    if live.exists():
        shutil.rmtree(live)
    shutil.copytree(L27 / "snap_after", live)
    shutil.copy(APP / "src" / "core" / "core.js", live / "src" / "core" / "core.js")
''', '''    # regress: the page under test already carries its own core.js, so "live" is the page itself
'''),
    ('    (L27 / "check_result.json").write_text(', '    (W / "check_result.json").write_text('),
])
p = C / "L27/check.py"
s = p.read_text()
s = s.replace('    ap.add_argument("--only", default="3,4,5,edge,shots,merged")',
              '    ap.add_argument("--only", default="3,4,5,edge,shots,merged")\n    ap.add_argument("--page", required=True)')
p.write_text(s)
print("ported L27")

# L26: only the picture sets it uses (no 3000x4000 "large", no "small")
edit("L26/check.py", [
    ('    info = cards.generate(ART)',
     '    cards.SETS = {k: v for k, v in cards.SETS.items() if k in ("bright", "dark", "white", "black", "wide", "tall")}\n'
     '    info = cards.generate(ART)'),
], header=False)

# app folder depth: the copies sit two levels deeper (test/regress/checks/<ID>/) than loop/<ID>/
for rel, a, b in (("L12/check.py", "APP = HERE.parent.parent", "APP = HERE.parents[3]"),
                  ("L15/check.py", "APP = HERE.parent.parent", "APP = HERE.parents[3]"),
                  ("L16/check.py", "APP = HERE.parent.parent", "APP = HERE.parents[3]"),
                  ("L23/check.py", "APP = HERE.parent.parent", "APP = HERE.parents[3]"),
                  ("L24/check.py", "APP = HERE.parent.parent", "APP = HERE.parents[3]"),
                  ("L26/check.py", "APP = HERE.parent.parent", "APP = HERE.parents[3]"),
                  ("L27/check.py", "APP = Path(__file__).resolve().parents[2]", "APP = Path(__file__).resolve().parents[4]")):
    edit(rel, [(a, b)], header=False)
print("depth fixed")
