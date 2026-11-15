#!/usr/bin/env python3
"""Unit cases for test/layout/audit.js on small hand-made pages (no app, no build; about 2 s).

Checks that the audit
  - skips text hidden visually for screen readers (.g0-sr, .s9-sr, [data-g0-announce], and any 1px clip box
    without those classes), even when that text is far wider than the frame;
  - still reports a normally visible paragraph placed off the right edge (offscreen);
  - judges the #debug overlay only by its own rule: nothing about its small text, small copy button, ellipsis
    or self-overlap; a "debug" covers-text finding when the strip lies on a line of screen text, and
    covers-control when it lies on a control's centre (and no "unreachable" for that control).
Usage: python3 test/layout/unit_audit.py [--audit OTHER_audit.js]    Exit code: 0 all pass, 1 a case failed.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
AUDIT_JS = Path(sys.argv[sys.argv.index("--audit") + 1] if "--audit" in sys.argv else HERE / "audit.js").read_text(encoding="utf-8")

SR_CSS = ("position:absolute;width:1px;height:1px;margin:-1px;padding:0;border:0;overflow:hidden;"
          "clip:rect(0 0 0 0);clip-path:inset(50%);white-space:nowrap")
DEBUG_CSS = """
.g0-debug{position:absolute;left:4px;right:4px;bottom:0;z-index:10;display:flex;align-items:center;gap:4px;height:13px;
  padding:0 0 0 5px;background:rgba(0,0,0,.5);color:#ccc;pointer-events:none}
.g0-debug__text{flex:1 1 auto;min-width:0;margin:0;font:9px/13px monospace;white-space:pre;overflow:hidden;text-overflow:ellipsis}
.g0-debug__copy{flex:none;height:13px;padding:0 6px;font:9px/11px monospace;background:none;border:1px solid #888;pointer-events:auto}
"""
LONG = "다 해결하지 못해도, 당신은 여전히 소중한 사람입니다. " * 4


def page_html(screen, debug=""):
    return f"""<!doctype html><meta charset=utf-8><style>
html,body{{margin:0;background:#000;color:#fff;font:16px/1.4 sans-serif}}
main{{position:relative;width:320px;height:568px;overflow:hidden}}
section{{position:absolute;inset:0;padding:40px 24px}}
p{{margin:0 0 12px;max-width:260px}}
button.b{{display:block;width:200px;height:48px;font:16px sans-serif}}
{DEBUG_CSS}
.g0-sr,.s9-sr{{{SR_CSS}}}</style>
<main data-g0-frame class="g0-frame"><div data-g0-screens><section class="g0-screen t">{screen}</section></div>{debug}</main>"""


DEBUG_STRIP = ('<div class="g0-debug" data-g0-debug><pre class="g0-debug__text">screen s4 1.3s · stars 2d · THREE no · '
               '320×568@1 · reduced off · a very long diagnostic line that ends in an ellipsis</pre>'
               '<button class="g0-debug__copy">copy</button></div>')

CASES = []


def case(name, screen, debug, expect):
    CASES.append((name, page_html(screen, debug), expect))


# 1. screen-reader-only text: classes, the announcer attribute, and a bare 1px clip box
case("sr text skipped",
     f'<p>보이는 문장</p><div class="s9-sr"><p>{LONG}</p></div><p class="g0-sr">{LONG}</p>'
     f'<div class="g0-layer"><p data-g0-announce>{LONG}</p></div><span style="{SR_CSS}">{LONG}</span>', "",
     lambda fs: [f for f in fs] == [] or f"unexpected findings {summ(fs)}")
# 2. a visible paragraph off the right edge is still reported
case("visible text off the right edge reported",
     f'<p>보이는 문장</p><div class="s9-sr"><p>{LONG}</p></div>'
     '<p style="position:absolute;left:290px;top:200px;white-space:nowrap;max-width:none">밖으로 나간 문장입니다</p>', "",
     lambda fs: (any(f["check"] == "offscreen" and f["selector"].endswith("> p") and "밖으로" in f["text"] for f in fs)
                 and not any("sr" in f["selector"] for f in fs)) or f"offscreen not reported: {summ(fs)}")
# 3. debug strip clear of the screen: no finding at all (own font, button size, ellipsis, self-overlap ignored)
case("debug strip alone: no finding",
     '<p>보이는 문장</p><button class="b">계속</button>', DEBUG_STRIP,
     lambda fs: fs == [] or f"unexpected findings {summ(fs)}")
# 4. debug strip over a line of screen text: one covers-text finding, nothing about the strip itself
case("debug strip over screen text",
     '<p style="position:absolute;left:24px;bottom:2px;margin:0">아래쪽 문장</p>', DEBUG_STRIP,
     lambda fs: ([(f["check"], f["numbers"].get("kind")) for f in fs] == [("debug", "covers-text")]
                 and "g0-debug" not in fs[0]["selector"]) or f"want one debug/covers-text: {summ(fs)}")
# 5. debug strip over a control's centre: covers-control (and covers-text of its label), not unreachable
case("debug strip over a control centre",
     '<button class="b" style="position:absolute;left:24px;bottom:-10px;height:30px">계속</button>', DEBUG_STRIP,
     lambda fs: (any(f["check"] == "debug" and f["numbers"].get("kind") == "covers-control" for f in fs)
                 and not any(f["check"] == "unreachable" or "g0-debug" in f["selector"] for f in fs))
     or f"want debug/covers-control only: {summ(fs)}")


def summ(fs):
    return "; ".join(f"{f['check']}/{f['numbers'].get('kind', '') if isinstance(f['numbers'], dict) else ''} "
                     f"{f['selector']}" for f in fs) or "none"


def main():
    bad = 0
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = b.new_page(viewport={"width": 320, "height": 568})
        for name, html, expect in CASES:
            pg.set_content(html)
            res = pg.evaluate(AUDIT_JS, {})
            # the target and fold checks are about the test page's own button, not the cases: drop "target"
            fs = [f for f in res["findings"] if f["check"] not in ("target",)]
            v = expect(fs)
            ok = v is True
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {v}"))
        b.close()
    print(f"unit_audit: {len(CASES) - bad}/{len(CASES)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
