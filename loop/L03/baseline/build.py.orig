#!/usr/bin/env python3
"""Build Gate 0 into one page fragment: dist/index.html.

Order (ARCHITECTURE.md section 2): title, font links, all CSS, markup shell, core JS, screen JS, boot.
- CSS: src/core/tokens.css, src/core/core.css, then every src/screens/*.css (sorted).
- Core JS: assets/manifest.json (inlined as window.GATE0_MANIFEST), core.js, copy.js, fx.js,
  then src/core/mail-config.js when present (Mailchimp settings, owned by the Records worker).
- Then src/content/*.js, then every src/screens/*.js (in flow order, then any others sorted).
- Each JS file gets its own <script> tag, so one broken screen cannot stop the others.
- Three.js r128 from cdnjs, async and optional.
Fails loudly when a core file is missing. Prints the output size.
Usage: python3 build.py [--standalone] [--screens id,id,...] [--out path]
  --standalone  also write site/index.html: a complete page for hosting (doctype, lang="ko", charset,
                viewport with viewport-fit=cover, theme colour) around the same content, and copy every
                file the manifest points to into site/. dist/index.html stays a fragment.
  --screens     include only these screen ids (tests use this to see core placeholders)
  --out         write the fragment somewhere other than dist/index.html
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
CORE = SRC / "core"
SCREENS = SRC / "screens"
CONTENT = SRC / "content"
DIST = ROOT / "dist" / "index.html"
SITE = ROOT / "site"

STANDALONE_HEAD = (
    '<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
    '<meta name="theme-color" content="#1B1A3A">\n<meta name="color-scheme" content="dark">\n'
)
MANIFEST = ROOT / "assets" / "manifest.json"

CORE_FILES = ["tokens.css", "core.css", "shell.html", "core.js", "copy.js", "fx.js"]
FLOW_ORDER = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "home", "universe", "profile"]

FONTS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
    'family=Gowun+Batang:wght@400;700&family=Josefin+Sans:wght@300;400&display=swap">'
)
THREE = ('<script id="g0-three" async '
         'src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>')


def die(msg):
    print("BUILD FAILED: " + msg, file=sys.stderr)
    sys.exit(1)


def read(p):
    try:
        return p.read_text(encoding="utf-8")
    except OSError as e:
        die(f"cannot read {p}: {e}")


def screen_order(paths):
    def key(p):
        stem = p.stem
        return (FLOW_ORDER.index(stem) if stem in FLOW_ORDER else len(FLOW_ORDER), stem)
    return sorted(paths, key=key)


def script(code, name):
    if "</script" in code.lower():
        die(f"{name} contains a literal </script> and would break the page")
    return f"<script>/* {name} */\n{code}\n</script>"


def write_site(parts, manifest):
    """site/index.html: head = title, fonts, CSS; body = shell and scripts. Same content as the fragment."""
    head, body = parts[:3], parts[3:]  # title, fonts, <style> | shell, three, scripts..., boot
    page = (STANDALONE_HEAD + "\n".join(head) + "\n</head>\n<body>\n" + "\n".join(body) +
            "\n</body>\n</html>\n")
    SITE.mkdir(parents=True, exist_ok=True)
    (SITE / "index.html").write_text(page, encoding="utf-8")
    copied, missing = 0, []
    for group in ("images", "audio"):
        for slot, rel in (manifest.get(group) or {}).items():
            if not isinstance(rel, str) or not rel or "://" in rel or rel.startswith("data:"):
                continue
            src = (ROOT / rel).resolve()
            if ROOT not in src.parents or not src.is_file():
                missing.append(f"{slot} -> {rel}")
                continue
            dst = SITE / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src.read_bytes())
            copied += 1
    size = (SITE / "index.html").stat().st_size
    print(f"built {SITE / 'index.html'}: {size:,} bytes ({size / 1024:.1f} KB), {copied} asset file(s) copied")
    if missing:
        die("manifest points to missing file(s): " + ", ".join(missing))


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--screens", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--standalone", action="store_true")
    args = ap.parse_args()
    only = set(x for x in args.screens.split(",") if x) if args.screens is not None else None
    dist = Path(args.out).resolve() if args.out else DIST

    missing = [f for f in CORE_FILES if not (CORE / f).is_file()]
    if missing:
        die("missing core file(s): " + ", ".join("src/core/" + m for m in missing))
    if not MANIFEST.is_file():
        die("missing assets/manifest.json")
    try:
        manifest = json.loads(read(MANIFEST))
    except json.JSONDecodeError as e:
        die(f"assets/manifest.json is not valid JSON: {e}")

    screen_css = screen_order(SCREENS.glob("*.css")) if SCREENS.is_dir() else []
    screen_js = screen_order(SCREENS.glob("*.js")) if SCREENS.is_dir() else []
    if only is not None:
        screen_css = [p for p in screen_css if p.stem in only]
        screen_js = [p for p in screen_js if p.stem in only]
    content_js = sorted(CONTENT.glob("*.js")) if CONTENT.is_dir() else []

    css = [read(CORE / "tokens.css"), read(CORE / "core.css")]
    for p in screen_css:
        css.append(f"/* screens/{p.name} */\n" + read(p))
    style = "<style>\n" + "\n".join(css) + "\n</style>"

    parts = [
        "<title>Gate 0</title>",
        FONTS,
        style,
        read(CORE / "shell.html").strip(),
        THREE,
        script("window.GATE0_MANIFEST = " + json.dumps(manifest, ensure_ascii=False) + ";",
               "assets/manifest.json"),
        script(read(CORE / "core.js"), "core/core.js"),
        script(read(CORE / "copy.js"), "core/copy.js"),
        script(read(CORE / "fx.js"), "core/fx.js"),
    ]
    # Optional Mailchimp settings (Records worker): included right after the core when present.
    if (CORE / "mail-config.js").is_file():
        parts.append(script(read(CORE / "mail-config.js"), "core/mail-config.js"))
    for p in content_js:
        parts.append(script(read(p), "content/" + p.name))
    for p in screen_js:
        parts.append(script(read(p), "screens/" + p.name))
    parts.append(script("Gate0.boot();", "boot"))

    out = "\n".join(parts) + "\n"
    dist.parent.mkdir(parents=True, exist_ok=True)
    dist.write_text(out, encoding="utf-8")
    size = len(out.encode("utf-8"))
    print(f"built {dist}: {size:,} bytes ({size / 1024:.1f} KB)")
    if args.standalone:
        write_site(parts, manifest)
    print(f"  screens css: {', '.join(p.name for p in screen_css) or 'none'}")
    print(f"  screens js:  {', '.join(p.name for p in screen_js) or 'none'}")
    print(f"  content js:  {', '.join(p.name for p in content_js) or 'none'}")


if __name__ == "__main__":
    main()
