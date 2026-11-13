#!/usr/bin/env python3
"""L19 focus check: after every in-screen re-render on s6, profile and universe, focus stays inside the screen
on the intended element (never <body>), by touch (390x844, hasTouch + isMobile, taps) and by keyboard (desktop,
Enter / Space on a focused control). No outline ring after a tap.

Runs against the current tree ("after", must have 0 failures) and against the L19 .before copies ("before",
must have at least one failure, proving the check bites). Exit 0 only when both hold.
Usage: flock /tmp/gate0.lock python3 loop/L19/check.py
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

ACTIVE = """() => {
  const a = document.activeElement, sec = document.querySelector('section.g0-screen:not(.g0-leaving)');
  if (!a) return {tag: 'none'};
  const cs = getComputedStyle(a);
  let markShadow = null;
  if (a.classList && a.classList.contains('g0r-move__box')) {
    const m = a.nextElementSibling && a.nextElementSibling.querySelector('.g0r-move__mark');
    markShadow = m ? getComputedStyle(m).boxShadow : null;
  }
  return {
    tag: a.tagName.toLowerCase(), id: a.id || '', cls: (a.className && a.className.baseVal === undefined) ? a.className : '',
    text: (a.textContent || '').trim().slice(0, 30), body: a === document.body,
    inside: !!(sec && sec.contains(a) && a !== sec), editable: /^(input|textarea)$/i.test(a.tagName) && a.type !== 'checkbox',
    outline: cs.outlineStyle === 'none' || parseFloat(cs.outlineWidth) === 0 ? 'none' : cs.outlineStyle + ' ' + cs.outlineWidth,
    markShadow: markShadow, checked: !!a.checked,
    coarse: matchMedia('(pointer: coarse)').matches
  };
}"""


class Run:
    def __init__(self, label):
        self.label, self.passed, self.failed, self.lines = label, 0, 0, []

    def ok(self, cond, msg):
        self.lines.append(("  ok   " if cond else "  FAIL ") + msg)
        print(f"[{self.label}] " + self.lines[-1], flush=True)
        if cond:
            self.passed += 1
        else:
            self.failed += 1


def btn(page, text):
    return page.locator("section.g0-screen:not(.g0-leaving) button.g0-btn", has_text=text).first


def act(page, how, locator):
    if how == "touch":
        locator.tap()
    else:
        locator.focus()
        page.keyboard.press("Enter" if locator.evaluate("n => n.tagName") != "INPUT" else "Space")


def sample(page):
    """Active element 30 ms and 300 ms after an action (both must be inside the screen)."""
    page.wait_for_timeout(30)
    early = page.evaluate(ACTIVE)
    page.wait_for_timeout(270)
    late = page.evaluate(ACTIVE)
    return early, late


def expect(R, how, where, early, late, want, desc):
    R.ok(not early["body"] and early["inside"], f"{how} {where}: 30 ms after, focus inside the screen (got {early['tag']}.{early['cls'][:30]})")
    R.ok(not late["body"] and late["inside"], f"{how} {where}: 300 ms after, focus inside the screen (got {late['tag']}.{late['cls'][:30]})")
    R.ok(want(late), f"{how} {where}: focus on {desc} (got {late['tag']}#{late['id']}.{late['cls'][:30]} '{late['text'][:16]}')")
    if how == "touch":
        R.ok(late["outline"] == "none", f"{how} {where}: no ring after a tap (outline {late['outline']})")
        R.ok(not late["editable"], f"{how} {where}: no text field focused (no on-screen keyboard)")


def s6_flow(R, page, base, how):
    common.open_screen(page, base, "s6", seed=None)
    first = page.evaluate(ACTIVE)
    R.lines.append(f"  .    {how} s6 first page: focus {first['tag']}.{first['cls'][:30]} coarse={first['coarse']}")
    print(R.lines[-1], flush=True)
    for step in range(1, 5):
        if how == "touch":
            page.locator("#g0r-s6-q%d" % (step - 1)).fill("답 %d" % step)
        act(page, how, btn(page, "다음"))
        e, l = sample(page)
        if how == "touch":
            expect(R, how, f"s6 다음 -> q{step + 1}", e, l, lambda a: a["tag"] == "label" and "g0r-question" in a["cls"], "the question")
        else:
            expect(R, how, f"s6 다음 -> q{step + 1}", e, l, lambda a, s=step: a["id"] == "g0r-s6-q%d" % s, "the answer field")
    act(page, how, btn(page, "이전"))
    e, l = sample(page)
    if how == "touch":
        expect(R, how, "s6 이전 -> q4", e, l, lambda a: a["tag"] == "label", "the question")
    else:
        expect(R, how, "s6 이전 -> q4", e, l, lambda a: a["id"] == "g0r-s6-q3", "the answer field")
    act(page, how, btn(page, "다음"))
    sample(page)
    act(page, how, btn(page, "다음"))
    e, l = sample(page)
    if how == "touch":
        expect(R, how, "s6 다음 -> 이름/연도/정체성", e, l, lambda a: a["tag"] == "label" and "g0r-label" in a["cls"], "the first label")
    else:
        expect(R, how, "s6 다음 -> 이름/연도/정체성", e, l, lambda a: a["id"] == "g0r-s6-name", "the name field")
    page.locator("#g0r-s6-name").fill("하늘")
    act(page, how, btn(page, "저장하기"))
    e, l = sample(page)
    expect(R, how, "s6 저장하기 -> card", e, l, lambda a: a["tag"] == "article" and "g0r-card" in a["cls"], "the saved card")
    R.ok(page.evaluate("JSON.parse(localStorage.getItem('gate0.profile')||'null')?.name") == "하늘", f"{how} s6: profile saved")


def profile_flow(R, page, base, how):
    common.open_screen(page, base, "profile", seed={"profile": common.PROFILE})
    act(page, how, btn(page, "고치기"))
    e, l = sample(page)
    if how == "touch":
        expect(R, how, "profile 고치기", e, l, lambda a: a["tag"] == "h1", "the form heading")
    else:
        expect(R, how, "profile 고치기", e, l, lambda a: a["id"] == "g0r-p-name", "the first field (이름)")
    act(page, how, btn(page, "취소"))
    e, l = sample(page)
    expect(R, how, "profile 취소", e, l, lambda a: a["tag"] == "article" and "g0r-card" in a["cls"], "the card")
    act(page, how, btn(page, "고치기"))
    sample(page)
    page.locator("#g0r-p-identity").fill("별을 세는 사람 2")
    act(page, how, btn(page, "저장하기"))
    e, l = sample(page)
    expect(R, how, "profile 저장하기", e, l, lambda a: a["tag"] == "article" and "g0r-card" in a["cls"], "the card")
    R.ok(page.evaluate("JSON.parse(localStorage.getItem('gate0.profile')).identity") == "별을 세는 사람 2", f"{how} profile: saved")


def universe_flow(R, page, base, how):
    seed = {"journal": [common.entry("2026-11-12"), common.entry("2026-11-11", night="plain", ride="train")]}
    common.open_screen(page, base, "universe", seed=seed)
    for n, want_checked in ((1, True), (2, False)):
        if how == "touch":
            page.locator(".g0r-move__label").first.tap()
        else:
            box = page.locator(".g0r-move__box").first
            box.focus()
            page.keyboard.press("Space")
        e, l = sample(page)
        expect(R, how, f"universe tick #{n}", e, l, lambda a: a["tag"] == "input" and "g0r-move__box" in a["cls"], "the checkbox")
        R.ok(l["checked"] == want_checked, f"{how} universe tick #{n}: checked={l['checked']}")
        if how == "touch":
            R.ok(l["markShadow"] in (None, "none"), f"{how} universe tick #{n}: no ring on the box (mark shadow {l['markShadow']})")


def run(variant):
    out = common.HERE / ("page_" + variant)
    common.build(variant, out)
    srv, base = common.serve(out)
    R = Run(variant)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for how in ("touch", "keyboard"):
                if how == "touch":
                    ctx = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True,
                                        device_scale_factor=2)
                else:
                    ctx = b.new_context(viewport={"width": 390, "height": 844})
                for flow in (s6_flow, profile_flow, universe_flow):
                    page = ctx.new_page()
                    try:
                        flow(R, page, base, how)
                    except Exception as ex:  # a missing element etc. counts as a failure
                        R.ok(False, f"{how} {flow.__name__}: exception {str(ex).splitlines()[0][:160]}")
                    errs = page.evaluate("window.__errors || []")
                    R.ok(not errs, f"{how} {flow.__name__}: no page errors {errs[:2]}")
                    page.close()
                ctx.close()
            b.close()
    finally:
        srv.shutdown()
    return R


def main():
    after = run("after")
    before = run("before")
    for R in (after, before):
        print(f"== {R.label}: {R.passed} passed, {R.failed} failed")
        print("\n".join(R.lines))
    good = after.failed == 0 and before.failed > 0
    print(f"RESULT after {after.passed}/{after.failed} (passed/failed), before {before.passed}/{before.failed}: "
          + ("PASS" if good else "FAIL"))
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
