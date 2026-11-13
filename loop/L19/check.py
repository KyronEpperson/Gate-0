#!/usr/bin/env python3
"""L19 check: focus after every in-screen re-render of s6, profile and universe (touch, keyboard, mouse),
no ring after a tap, plus the bottom fade / 320x568 fit. Exit 1 on any failure.

Usage: python3 loop/L19/check.py [PAGE]      PAGE defaults to loop/L19/index.html
       (loop/L19/index_before.html = the same build with the pre-L19 screen files, must FAIL)
Focus is sampled on every animation frame for 700 ms after each action: it must never be <body> or
outside the current screen."""
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PAGE = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "index.html").resolve()
FAILS, PASSES = [], [0]


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if cond:
        PASSES[0] += 1
    else:
        FAILS.append(msg)


handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(PAGE.parent))
http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
http.server.SimpleHTTPRequestHandler.extensions_map[".html"] = "text/html; charset=utf-8"
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/{PAGE.name}"

PROFILE = {"name": "하늘", "year": "2031", "identity": "별을 세는 사람",
           "answers": ["매일 아침 산책해요", "", "작은 책방을 열었어요", "", "편안해요"], "createdAt": "2026-11-01T00:00:00Z"}
JOURNAL = [{"date": "2026-11-%02d" % d, "night": "heavy", "wishCategory": None, "ride": "mist", "summary": "",
            "action": "물 한 잔 마시기", "actionDone": False, "affirmation": ""} for d in (1, 2, 3, 4, 5, 6)]

SEC = "(() => { const a = Array.from(document.querySelectorAll('[data-g0-screens] > section:not(.g0-leaving)')); return a[a.length - 1]; })()"

MONITOR = """() => {
  window.__seen = []; const t0 = performance.now();
  const sec = %s;
  const look = () => {
    const a = document.activeElement;
    window.__seen.push(!a || a === document.body ? 'BODY' : (sec && sec.contains(a) ? 'IN' : 'OUT:' + a.tagName + '.' + a.className));
    if (performance.now() - t0 < 700) requestAnimationFrame(look);
  };
  requestAnimationFrame(look);
}""" % SEC

STATE = """() => {
  const sec = %s; const a = document.activeElement;
  const cs = a ? getComputedStyle(a) : null;
  const mark = a && a.classList && a.classList.contains('g0r-move__box') ? a.nextElementSibling.querySelector('.g0r-move__mark') : null;
  const r = a ? a.getBoundingClientRect() : null;
  return {
    seen: window.__seen || [],
    body: !a || a === document.body,
    inside: !!(sec && a && sec.contains(a)),
    tag: a ? a.tagName : null, id: a ? a.id : null, cls: a ? String(a.className) : null,
    text: a ? (a.textContent || '').trim().slice(0, 30) : null,
    field: !!(a && /^(INPUT|TEXTAREA)$/.test(a.tagName) && a.type !== 'checkbox'),
    ring: !!(cs && cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) || !!(mark && getComputedStyle(mark).boxShadow !== 'none'),
    checked: a && a.type === 'checkbox' ? a.checked : null,
    inView: !!(r && r.bottom > 0 && r.top < innerHeight)
  };
}""" % SEC


def button(page, text):
    return page.locator("[data-g0-screens] > section:not(.g0-leaving)").last.locator(".g0-btn", has_text=text).first


def act(page, mode, target):
    """Activate a locator by touch (tap), keyboard (focus + Enter/Space) or mouse (click)."""
    page.evaluate(MONITOR)
    if mode == "touch":
        target.tap()
    elif mode == "mouse":
        target.click()
    else:
        target.focus()
        is_box = target.evaluate("e => e.type === 'checkbox'")
        page.keyboard.press("Space" if is_box else "Enter")
    page.wait_for_timeout(750)
    return page.evaluate(STATE)


def expect(st, label, want, mode):
    bad = [s for s in st["seen"] if s != "IN"]
    check(not st["body"] and st["inside"] and not bad,
          f"{label}: focus inside the screen, never body (frames {len(st['seen'])}, off {len(bad)}{' ' + bad[0] if bad else ''})")
    check(want(st), f"{label}: on the right element (got {st['tag']}#{st['id']}.{st['cls']} '{st['text']}')")
    if mode == "touch":
        check(not st["ring"], f"{label}: no ring after a tap")
        check(not st["field"] or st["cls"].find("g0r-move") >= 0, f"{label}: no text field focused on touch (no keyboard pop-up)")
    check(st["inView"], f"{label}: focused element is in view")


def go(page, screen, store):
    page.evaluate("([sc, s]) => { try { localStorage.clear(); } catch (e) {} for (const k in s) Gate0.store.set(k, s[k]); Gate0.go('home'); }",
                  [screen, store])
    page.wait_for_timeout(700)
    page.evaluate("sc => Gate0.go(sc)", screen)
    page.wait_for_timeout(1000)


def is_q(i):
    return lambda st: (st["tag"] == "LABEL" and "g0r-question" in st["cls"]) if True else False


def run_s6(page, mode):
    go(page, "s6", {})
    for i in range(5):
        st = act(page, mode, button(page, "다음"))
        if i < 4:
            if mode == "touch":
                want = lambda st: st["tag"] == "LABEL" and "g0r-question" in st["cls"]
            else:
                want = (lambda k: lambda st: st["id"] == f"g0r-s6-q{k}")(i + 1)
            expect(st, f"s6 {mode} 다음 -> question {i + 2}", want, mode)
        else:
            want = (lambda st: "g0r-kicker" in st["cls"]) if mode == "touch" else (lambda st: st["id"] == "g0r-s6-name")
            expect(st, f"s6 {mode} 다음 -> name/year/identity", want, mode)
    st = act(page, mode, button(page, "이전"))
    want = (lambda st: "g0r-question" in st["cls"]) if mode == "touch" else (lambda st: st["id"] == "g0r-s6-q4")
    expect(st, f"s6 {mode} 이전 -> question 5", want, mode)
    act(page, mode, button(page, "다음"))
    page.evaluate("() => { const s = %s; s.querySelector('#g0r-s6-name').value = '하늘'; s.querySelector('#g0r-s6-identity').value = '별'; }" % SEC)
    if mode == "key":
        page.evaluate(MONITOR)
        page.locator("#g0r-s6-identity").focus()
        page.keyboard.press("Enter")   # Enter in the last field saves
        page.wait_for_timeout(750)
        st = page.evaluate(STATE)
    else:
        st = act(page, mode, button(page, "저장하기"))
    expect(st, f"s6 {mode} 저장하기 -> card", lambda st: st["tag"] == "ARTICLE" and "g0r-card" in st["cls"], mode)


def run_profile(page, mode):
    go(page, "profile", {"profile": PROFILE})
    st = act(page, mode, button(page, "고치기"))
    if mode == "key":
        want = lambda st: st["id"] == "g0r-p-name"
    else:
        want = lambda st: st["tag"] == "H1" and "g0r-title" in st["cls"]
    expect(st, f"profile {mode} 고치기 -> {'first field' if mode == 'key' else 'form heading'}", want, mode)
    card = lambda st: st["tag"] == "ARTICLE" and "g0r-card" in st["cls"]
    st = act(page, mode, button(page, "저장하기"))
    expect(st, f"profile {mode} 저장하기 -> card", card, mode)
    act(page, mode, button(page, "고치기"))
    st = act(page, mode, button(page, "취소"))
    expect(st, f"profile {mode} 취소 -> card", card, mode)


def run_universe(page, mode):
    go(page, "universe", {"journal": JOURNAL})
    sec = page.locator("[data-g0-screens] > section:not(.g0-leaving)").last
    target = sec.locator(".g0r-move__box").nth(1) if mode == "key" else sec.locator(".g0r-move__label").nth(1)
    for n in (1, 2):
        st = act(page, mode, target)
        expect(st, f"universe {mode} tick #{n} -> stays on the checkbox",
               lambda st: st["tag"] == "INPUT" and "g0r-move__box" in st["cls"] and st["checked"] == (n == 1), mode)


def run_universe_nofocus(page):
    # Safari/iOS do not move focus to a checkbox when its label is tapped; a scripted label click (which
    # never focuses in Chromium either) stands in for that. Focus must still end on the box.
    go(page, "universe", {"journal": JOURNAL})
    page.evaluate(MONITOR)
    page.evaluate("() => { const s = %s; const b = s.querySelector('.g0r-move__label'); b.focus && document.activeElement.blur(); b.click(); }" % SEC)
    page.wait_for_timeout(750)
    st = page.evaluate(STATE)
    check(st["tag"] == "INPUT" and "g0r-move__box" in st["cls"] and st["checked"] is True and not st["body"],
          f"universe label click without a focus move (Safari-like) -> checkbox (got {st['tag']}.{st['cls']})")
    check(not st["ring"], "universe Safari-like tick: no ring")


def run_layout(browser):
    # 320x568: profile saved and universe empty fit one view with their actions; the fade only when more is below.
    for size, rows in (("320x568", (("universe", {"journal": []}, False, ["홈으로"]),
                                    ("profile", {"profile": PROFILE}, False, ["고치기", "홈으로"]),
                                    ("universe", {"journal": JOURNAL}, True, []))),
                       ("390x844", (("universe", {"journal": JOURNAL}, True, []),))):
        w, h = map(int, size.split("x"))
        page = browser.new_page(viewport={"width": w, "height": h})
        block(page)
        page.goto(URL)
        page.wait_for_function("window.Gate0 && Gate0.current()")
        for screen, store, more, btns in rows:
            go(page, screen, store)
            info = page.evaluate("""(btns) => { const s = %s;
              const b = Array.from(s.querySelectorAll('.g0-btn')).filter(x => btns.includes(x.textContent.trim()))
                .map(x => { const r = x.getBoundingClientRect(); return [x.textContent.trim(), Math.round(r.top), Math.round(r.bottom)]; });
              return { more: s.classList.contains('g0r-more'), mask: getComputedStyle(s).webkitMaskImage || getComputedStyle(s).maskImage, b: b }; }""" % SEC, btns)
            label = f"{size} {screen} {'entries' if store.get('journal') else 'saved' if store.get('profile') else 'empty'}"
            check(info["more"] == more and (("gradient" in (info["mask"] or "")) == more),
                  f"{label}: bottom fade {'on' if more else 'off'} (class {info['more']}, mask {'gradient' if 'gradient' in (info['mask'] or '') else 'none'})")
            for name, top, bottom in info["b"]:
                check(bottom <= h, f"{label}: [{name}] in the first view (bottom {bottom} <= {h})")
            if more:
                page.evaluate("() => { const s = %s; s.scrollTop = s.scrollHeight; }" % SEC)
                page.wait_for_timeout(200)
                gone = page.evaluate("() => !(%s).classList.contains('g0r-more')" % SEC)
                check(gone, f"{label}: fade goes away once scrolled to the end")
        page.close()


def block(page):
    for pat in ("https://fonts.googleapis.com/**", "https://fonts.gstatic.com/**", "https://cdnjs.cloudflare.com/**",
                "https://**.list-manage.com/**"):
        page.route(pat, lambda r: r.abort())


try:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        print(f"L19 check against {PAGE}")
        for mode in ("touch", "key", "mouse"):
            if mode == "touch":
                ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True,
                                          device_scale_factor=1)
            else:
                ctx = browser.new_context(viewport={"width": 390, "height": 844})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            block(page)
            page.goto(URL)
            page.wait_for_function("window.Gate0 && Gate0.current()")
            page.wait_for_timeout(300)
            if mode == "touch":
                check(page.evaluate("matchMedia('(pointer: coarse)').matches"), "touch context reports pointer: coarse")
            for fn in (run_s6, run_profile, run_universe):
                try:
                    fn(page, mode)
                except Exception as e:  # a step that cannot run is a failure, not a crash
                    check(False, f"{fn.__name__} {mode}: could not run ({str(e).splitlines()[0][:120]})")
            if mode == "touch":
                run_universe_nofocus(page)
            check(not errors, f"{mode}: no page errors ({errors[:2]})")
            ctx.close()
        run_layout(browser)
        browser.close()
finally:
    srv.shutdown()

print(f"\n{PASSES[0]} passed, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
