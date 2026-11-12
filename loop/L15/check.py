#!/usr/bin/env python3
"""L15 check (focus after every s5 step change). Exits non-zero on failure.

For each night (plain, hopeful, heavy, wish with each category) and each s5 step, right after the step
appears (0 ms) and again 400 ms later: document.activeElement is inside the live s5 section and is not
<body>. Also: a pointer-chosen category never focuses the text field (no on-screen keyboard), a key-chosen
one does; no focus ring after a pointer action. Sizes 390x844 and 844x390.

Usage: python3 loop/L15/check.py [--page loop/L15/index.html] [--shots PREFIX]
  --shots PREFIX  also save the wish writing step (love) at 390x844 and 844x390 as PREFIX_<size>.png
Run under: flock /tmp/gate0.lock python3 loop/L15/check.py
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
sys.path.insert(0, str(APP / "test" / "layout"))
import audit  # noqa: E402  (reused, not edited: page_for + serve)
from playwright.sync_api import sync_playwright  # noqa: E402

SIZES = [(390, 844), (844, 390)]
CATS = ["love", "career", "self", "other"]
SEC = "[data-g0-screens] > section.s5:not(.g0-leaving)"
PROBE = """(sel) => {
  const sec = document.querySelector(sel), a = document.activeElement;
  const d = a ? (a.tagName.toLowerCase() + (a.className && typeof a.className === 'string' ? '.' + a.className.trim().split(/\\s+/).join('.') : '')) : 'null';
  const cs = a ? getComputedStyle(a) : null;
  const ring = !!(cs && cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0);
  return {inside: !!(sec && a && a !== document.body && sec.contains(a)), body: a === document.body,
          desc: d, tag: a ? a.tagName : null, ring: ring};
}"""

results = []


def rec(name, ok, detail=""):
    results.append((name, ok))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + detail if detail else ""), flush=True)


def probe(p):
    return p.evaluate(PROBE, SEC)


def expect_focus(p, label, extra=None):
    """Check now (0 ms) and 400 ms later."""
    for when in (0, 400):
        if when:
            p.wait_for_timeout(when)
        f = probe(p)
        ok = f["inside"] and not f["body"]
        msg = f"active={f['desc']}"
        if ok and extra:
            ok2, why = extra(f)
            ok, msg = ok and ok2, msg + ("" if ok2 else " " + why)
        rec(f"{label} @{when}ms", ok, msg)


def start(p, night):
    p.evaluate("""(n) => { Gate0.newNight(); Gate0.session.night = n; Gate0.go('s5'); }""", night)
    p.wait_for_function("(sel) => !!document.querySelector(sel)", arg=SEC)
    p.wait_for_timeout(700)   # core cross-fade; s5's own 50 ms focus on the categories


def sel(s):
    return SEC + " " + s


def no_ring(f):
    return (not f["ring"], "ring shown after a pointer action")


def run(page, shots):
    root, url, data, _ = audit.page_for(page)
    httpd = audit.serve(root, (url, data))
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        for w, h in SIZES:
            sz = f"{w}x{h}"
            ctx = b.new_context(viewport={"width": w, "height": h}, locale="ko-KR")
            ctx.route("**/*", lambda r: r.abort() if not r.request.url.startswith(base) and
                      not r.request.url.startswith("data:") else r.continue_())
            p = ctx.new_page()
            p.goto(base + url)
            p.wait_for_function("window.Gate0 && Gate0.current()")
            p.wait_for_timeout(300)

            for night in ("plain", "hopeful"):
                start(p, night)
                f = probe(p)
                rec(f"{sz} {night} beat (screen entry)", f["inside"], f"active={f['desc']}")

            # heavy: entry, then 내려놓기 by pointer and by key
            for how in ("pointer", "key"):
                start(p, "heavy")
                f = probe(p)
                rec(f"{sz} heavy write (screen entry)", f["inside"], f"active={f['desc']}")
                p.fill(sel(".s5-field"), "오늘 회의에서 했던 말이 계속 마음에 걸려요.")
                if how == "pointer":
                    p.click(sel(".s5-go"))
                else:
                    p.focus(sel(".s5-go"))
                    p.keyboard.press("Enter")
                p.wait_for_timeout(60)   # IME settle promise + safety hook (microtasks)
                expect_focus(p, f"{sz} heavy after-lines ({how})", no_ring if how == "pointer" else None)

            # wish: categories, each category by pointer and by key, chip back, submit
            for how in ("pointer", "key"):
                start(p, "wish")
                f = probe(p)
                rec(f"{sz} wish categories (screen entry, {how} pass)", f["inside"], f"active={f['desc']}")
                for c in CATS:
                    if how == "pointer":
                        p.click(sel(f".s5-cat[data-cat={c}]"))
                        chk = lambda f: ((f["tag"] != "TEXTAREA" and not f["ring"]),
                                         "pointer choice focused the field or showed a ring")
                    else:
                        p.focus(sel(f".s5-cat[data-cat={c}]"))
                        p.keyboard.press("Enter")
                        chk = lambda f: (f["tag"] == "TEXTAREA", "key choice did not focus the field")
                    expect_focus(p, f"{sz} wish write {c} ({how})", chk)
                    if shots and how == "pointer" and c == "love":
                        p.wait_for_timeout(600)
                        p.screenshot(path=f"{shots}_{sz}.png")
                    if c != CATS[-1]:
                        if how == "pointer":
                            p.click(sel(".s5-chip"))
                        else:
                            p.focus(sel(".s5-chip"))
                            p.keyboard.press("Enter")
                        expect_focus(p, f"{sz} wish categories again after {c} ({how})",
                                     no_ring if how == "pointer" else None)
                p.fill(sel(".s5-field"), "그 사람과 다시 편하게 웃으며 이야기하고 싶어요.")
                if how == "pointer":
                    p.click(sel(".s5-go"))
                else:
                    p.focus(sel(".s5-go"))
                    p.keyboard.press("Enter")
                p.wait_for_timeout(60)
                expect_focus(p, f"{sz} wish after-line ({how})", no_ring if how == "pointer" else None)
            ctx.close()
        b.close()
    httpd.shutdown()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default=str(HERE / "index.html"))
    ap.add_argument("--shots", default="")
    a = ap.parse_args()
    run(a.page, a.shots)
    bad = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(bad)} passed, {len(bad)} failed  ({a.page})")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
