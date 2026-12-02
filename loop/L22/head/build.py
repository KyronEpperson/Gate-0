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
Usage: python3 build.py [--standalone] [--screens id,id,...] [--out path] [--min]
  --standalone  also write site/index.html: a complete page for hosting (doctype, lang="ko", charset,
                viewport with viewport-fit=cover, theme colour) around the same content, and copy every
                file the manifest points to into site/. dist/index.html stays a fragment.
  --screens     include only these screen ids (tests use this to see core placeholders)
  --out         write the fragment somewhere other than dist/index.html
  --min         publishing build: comments, blank lines and indentation removed from the CSS, JS and
                markup shell by a tokenizer (strings, template literals, regexes, url(...) and data URIs
                are copied unchanged; one statement per line, no lines joined, nothing renamed, so ASI and
                line-based error reports are unaffected). Each script and each CSS file keeps its one-line
                /* name */ label at the top. Combines with --out and --standalone. Without --min the
                output is byte-for-byte what it always was.
"""
import json
import re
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


# ---------------------------------------------------------------------------------------------------
# --min: a conservative stripper. Each stripper tokenizes its language into code, comments and
# protected spans (literals, raw elements). Comments are dropped; then every line is stripped of
# leading/trailing blanks and blank lines are dropped, except where the line break sits inside a
# protected span (a multi-line template literal, an escaped newline in a string, a multi-line tag).
# When the tokenizer is unsure it leaves text as it was.

_BLANKS = " \t\r\f\v"


def _strip_lines(out, spans):
    """out: text; spans: sorted, non-overlapping [a, b) ranges that must not be touched."""
    inside = bytearray(len(out) + 1)  # 1 where a newline at that index is inside a protected span
    for a, b in spans:
        for i in range(a, b):
            if out[i] == "\n":
                inside[i] = 1
    lines, start = [], 0
    while start <= len(out):
        end = out.find("\n", start)
        last = end == -1
        if last:
            end = len(out)
        line = out[start:end]
        head_in = start > 0 and inside[start - 1]
        tail_in = not last and inside[end]
        if not head_in:
            line = line.lstrip(_BLANKS)
        if not tail_in:
            line = line.rstrip(_BLANKS)
        if line or head_in or tail_in:
            lines.append((line, tail_in))
        if last:
            break
        start = end + 1
    return "\n".join(l for l, _ in lines)


def _assemble(segments):
    """segments: (kind, text). 'code' is kept, 'lit' is kept and protected, 'cut' is removed (a line
    comment; its line ending stays), 'drop' becomes a newline when it held one, else a space."""
    buf, spans, n = [], [], 0
    for kind, text in segments:
        if kind == "cut":
            continue
        if kind == "drop":
            text = "\n" if "\n" in text else " "
        elif kind == "lit":
            spans.append((n, n + len(text)))
        buf.append(text)
        n += len(text)
    return _strip_lines("".join(buf), spans)


_JS_WORD = re.compile(r"[A-Za-z0-9_$\u0080-￿\\#]+")
_JS_REGEX_AFTER_WORD = {"return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw",
                        "case", "do", "else", "yield", "await"}


class _Unsure(Exception):
    pass


def _js_string(src, i):
    q, j, n = src[i], i + 1, len(src)
    while j < n:
        c = src[j]
        if c == "\\":
            j += 2
            continue
        if c == q:
            return j + 1
        if c == "\n":
            raise _Unsure(f"unterminated string at {i}")
        j += 1
    raise _Unsure(f"unterminated string at {i}")


def _js_regex(src, i):
    """End index of the regex literal starting at src[i] == '/', or None when it is not one."""
    j, n, cls = i + 1, len(src), False
    while j < n:
        c = src[j]
        if c == "\n":
            return None
        if c == "\\":
            j += 2
            continue
        if cls:
            if c == "]":
                cls = False
        elif c == "[":
            cls = True
        elif c == "/":
            j += 1
            while j < n and (src[j].isalnum() or src[j] == "_" or src[j] == "$"):
                j += 1
            return j
        j += 1
    return None


def _js_template(src, i):
    """End index of the template literal starting at src[i] == '`' (nested ${...} lexed as JS)."""
    j, n = i + 1, len(src)
    while j < n:
        c = src[j]
        if c == "\\":
            j += 2
            continue
        if c == "`":
            return j + 1
        if c == "$" and j + 1 < n and src[j + 1] == "{":
            _, j = _js_lex(src, j + 2, in_expr=True)
            j += 1  # the closing }
            continue
        j += 1
    raise _Unsure(f"unterminated template at {i}")


def _js_lex(src, i=0, in_expr=False):
    """Split JS into segments. With in_expr, stop at the unmatched '}' and return its index."""
    segs, n, depth = [], len(src), 0
    prev = ""        # last significant token: a word, or a punctuator character
    prev2 = ""       # the significant token before prev
    code_start = i

    def flush(upto):
        if upto > code_start:
            segs.append(("code", src[code_start:upto]))

    while i < n:
        c = src[i]
        if c in " \t\r\n\f\v ﻿":
            i += 1
            continue
        nxt = src[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":
            end = src.find("\n", i)
            end = n if end == -1 else end
            flush(i)
            segs.append(("cut", src[i:end]))
            i = code_start = end
            continue
        if c == "/" and nxt == "*":
            end = src.find("*/", i + 2)
            if end == -1:
                raise _Unsure(f"unterminated comment at {i}")
            flush(i)
            segs.append(("drop", src[i:end + 2]))
            i = code_start = end + 2
            continue
        if c in "'\"" or c == "`" or c == "/":
            if c == "`":
                end = _js_template(src, i)
            elif c == "/":
                regex_ok = (prev == "" or
                            (prev in _JS_REGEX_AFTER_WORD and prev2 != ".") or
                            (not _JS_WORD.fullmatch(prev) and prev not in ")]}"
                             and prev not in ("++", "--")))
                end = _js_regex(src, i) if regex_ok else None
                if end is None and prev in ")]}":
                    # ')' ']' '}' usually end an expression (so '/' divides), but '}' can end a block and
                    # 'if (x) /re/' is legal. If the text would also read as a regex holding comment or
                    # quote characters, the two readings strip differently: leave the file as it is.
                    alt = _js_regex(src, i)
                    if alt is not None and any(t in src[i + 1:alt] for t in ("//", "/*", "'", '"', "`")):
                        raise _Unsure(f"'/' after '{prev}' at {i} could start a regex")
                if end is None:  # division operator
                    prev2, prev = prev, "/"
                    i += 1
                    continue
            else:
                end = _js_string(src, i)
            flush(i)
            segs.append(("lit", src[i:end]))
            prev2, prev = prev, "x"  # a literal acts like a word: a following '/' divides
            i = code_start = end
            continue
        m = _JS_WORD.match(src, i)
        if m:
            prev2, prev = prev, m.group(0)
            i = m.end()
            continue
        if in_expr:
            if c == "{":
                depth += 1
            elif c == "}":
                if depth == 0:
                    flush(i)
                    return segs, i
                depth -= 1
        if c in "+-" and nxt == c:
            prev2, prev = prev, c + c
            i += 2
            continue
        prev2, prev = prev, c
        i += 1
    if in_expr:
        raise _Unsure("unterminated ${ in template")
    flush(n)
    return segs, n


UNSURE = []  # (name, reason) for inputs the strippers left unchanged


def strip_js(src, name="js"):
    """Comments, indentation and blank lines removed; literals untouched. Unsure -> source unchanged."""
    try:
        segs, _ = _js_lex(src)
    except _Unsure as e:
        UNSURE.append((name, str(e)))
        return src
    return _assemble(segs)


def strip_css(src):
    segs, i, n, start = [], 0, len(src), 0
    try:
        while i < n:
            c = src[i]
            if c == "/" and src.startswith("/*", i):
                end = src.find("*/", i + 2)
                if end == -1:
                    raise _Unsure("unterminated comment")
                segs.append(("code", src[start:i]))
                segs.append(("drop", src[i:end + 2]))
                i = start = end + 2
                continue
            if c in "'\"":
                end = _js_string(src, i)  # CSS strings: same escape and newline rules
                segs.append(("code", src[start:i]))
                segs.append(("lit", src[i:end]))
                i = start = end
                continue
            if (c in "uU" and src[i:i + 4].lower() == "url(" and
                    (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "-_\\"))):
                j = i + 4
                while j < n and src[j] in " \t\r\n\f":
                    j += 1
                if j < n and src[j] not in "'\"":  # unquoted url: protect up to the closing paren
                    end = src.find(")", j)
                    if end == -1:
                        raise _Unsure("unterminated url(")
                    segs.append(("code", src[start:i]))
                    segs.append(("lit", src[i:end + 1]))
                    i = start = end + 1
                    continue
                i += 4  # quoted url: the string branch protects it
                continue
            i += 1
        segs.append(("code", src[start:]))
    except _Unsure as e:
        UNSURE.append(("css", str(e)))
        return src
    return _assemble(segs)


_HTML_RAW = re.compile(r"<(script|style|pre|textarea)\b", re.I)


def strip_html(src):
    """HTML comments, indentation and blank lines removed; tags and raw elements untouched."""
    segs, i, n, start = [], 0, len(src), 0
    try:
        while i < n:
            if src[i] != "<":
                i += 1
                continue
            if src.startswith("<!--", i):
                end = src.find("-->", i + 4)
                if end == -1:
                    raise _Unsure("unterminated comment")
                segs.append(("code", src[start:i]))
                segs.append(("drop", src[i:end + 3]))
                i = start = end + 3
                continue
            m = _HTML_RAW.match(src, i)
            if m:
                close = re.compile(r"</" + m.group(1) + r"\s*>", re.I).search(src, i)
                if not close:
                    raise _Unsure("unclosed raw element")
                end = close.end()
            else:
                j, q = i + 1, ""
                while j < n:
                    ch = src[j]
                    if q:
                        if ch == q:
                            q = ""
                    elif ch in "'\"":
                        q = ch
                    elif ch == ">":
                        break
                    j += 1
                if j >= n:
                    raise _Unsure("unterminated tag")
                end = j + 1
            segs.append(("code", src[start:i]))
            segs.append(("lit", src[i:end]))
            i = start = end
        segs.append(("code", src[start:]))
    except _Unsure as e:
        UNSURE.append(("html", str(e)))
        return src
    return _assemble(segs)


def screen_order(paths):
    def key(p):
        stem = p.stem
        return (FLOW_ORDER.index(stem) if stem in FLOW_ORDER else len(FLOW_ORDER), stem)
    return sorted(paths, key=key)


MINIFY = False  # set by --min


def script(code, name):
    if "</script" in code.lower():
        die(f"{name} contains a literal </script> and would break the page")
    if MINIFY:  # the one-line label stays, so error reports and readers can name the file
        return f"<script>/* {name} */\n{strip_js(code, name)}\n</script>"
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
    ap.add_argument("--min", action="store_true")
    args = ap.parse_args()
    global MINIFY
    MINIFY = args.min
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
    shell = read(CORE / "shell.html").strip()
    if MINIFY:
        # Each CSS file is stripped on its own and keeps a one-line /* name */ label at its top.
        named = [("core/tokens.css", css[0]), ("core/core.css", css[1])]
        named += [("screens/" + p.name, read(p)) for p in screen_css]
        style = "<style>\n" + "\n".join(f"/* {n} */\n" + strip_css(c) for n, c in named) + "\n</style>"
        shell = strip_html(shell)

    parts = [
        "<title>Gate 0</title>",
        FONTS,
        style,
        shell,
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
    if MINIFY:
        print(f"  min: {len(UNSURE)} input(s) left unstripped" +
              "".join(f"\n    {n}: {why}" for n, why in UNSURE))
    print(f"  screens css: {', '.join(p.name for p in screen_css) or 'none'}")
    print(f"  screens js:  {', '.join(p.name for p in screen_js) or 'none'}")
    print(f"  content js:  {', '.join(p.name for p in content_js) or 'none'}")


if __name__ == "__main__":
    main()
