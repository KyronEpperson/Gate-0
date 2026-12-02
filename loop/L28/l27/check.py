#!/usr/bin/env python3
"""L27 check (exits 1 on any failure). Pages are built from loop/L27/snap_before (HEAD) and loop/L27/snap_after
(HEAD + the seven L27 files), each with its own assets/manifest.json, served from loop/L27/www on a free port.

Item 3  missing (404) and slow (6 s) picture on s3, s9, home: no slot, no picture look, stars on and at full
        strength (bright-star pixels vs the no-picture page) after 7 s; a picture that loads after 1 s: slot in,
        picture look on (real time, no fake clock).
Item 4  s9 share card and wallpaper with an arrival picture held until 3 s after the tap: the preview is up
        within 300 ms (star background), then redrawn with the picture (Ready card .art, preview src changes);
        the "GATE 0" mark on the redrawn card: real colour vs the backing around it.
Item 5  no picture: s2, s3, s4, s9 step 1, home, universe, profile at 390x844 and 320x568, before vs after,
        fake clock and seeded random (test/layout Run, read only): mean and 99.9th-percentile pixel difference.
Extra   button edges over the bright picture (home trip, s3 door): gold border vs the backing inside and the
        halo just outside, 3:1.
Screens over bright and dark pictures for s3, s9 step 1 and home at both sizes go to loop/L27/shots/.
Usage: python3 loop/L27/check.py [--only 3,4,5,edge,shots]
"""
import argparse
import os
import functools
import http.server
import importlib.util
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

APP = Path(__file__).resolve().parents[3]
L27 = APP / "loop" / "L28" / "l27"
WWW = L27 / "www"
SHOTS = L27 / "shots"
ART = APP / "loop" / "L27" / "audit_after" / "www" / "art"
SLOTS = ("terminal", "arrival", "home")
SESSION9 = {"night": "heavy", "ride": "train", "text": "오늘 회의에서 했던 말이"}
SHELL = ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
         '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n{frag}'
         '</head><body></body></html>\n')
HOLD = threading.Event()
results = []


def ok(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f"  {detail}" if detail else ""), flush=True)


# ---------------------------------------------------------------- pages and server
def build(tag, name, images):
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
    frag.unlink()


MINE = ["src/core/core.css", "src/screens/s3.js", "src/screens/s3.css", "src/screens/s9.js", "src/screens/s9.css",
        "src/screens/home.js", "src/screens/home.css"]


def pages():
    for f in MINE:                      # snap_after = HEAD + the current L27 files (HEAD core.js on both sides)
        shutil.copy(Path(os.environ.get("L28_MINE_FROM", str(APP))) / f, L27 / "snap_after" / f)  # L28: optional source
    WWW.mkdir(parents=True, exist_ok=True)
    for kind in ("bright", "dark"):
        shutil.copytree(ART / kind, WWW / "art" / kind, dirs_exist_ok=True)
    every = lambda p: {s: p.format(s=s) for s in SLOTS}  # noqa: E731
    build("before", "none_before", {})
    build("after", "none_after", {})
    build("after", "missing", every("art/none/{s}.png"))
    build("after", "slow6", every("slow6/art/bright/{s}.png"))
    build("after", "slow1", every("slow1/art/bright/{s}.png"))
    build("after", "hold", every("hold/art/bright/{s}.png"))
    build("after", "bright", every("art/bright/{s}.png"))
    build("after", "dark", every("art/dark/{s}.png"))
    build("before", "bright_before", every("art/bright/{s}.png"))


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        p = self.path
        for pre, wait in (("/slow6/", 6), ("/slow1/", 1)):
            if p.startswith(pre):
                time.sleep(wait)
                self.path = p = p[len(pre) - 1:]
        if p.startswith("/hold/"):
            HOLD.wait(30)
            self.path = p[5:]
        super().do_GET()


def serve():
    h = functools.partial(Handler, directory=str(WWW))
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    s.daemon_threads = True
    s.handle_error = lambda *a: None
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


# ---------------------------------------------------------------- real-time helpers
NOSHARE = "try{delete Navigator.prototype.share;delete Navigator.prototype.canShare}catch(e){}"


def open_page(browser, base, name, size="390x844"):
    w, h = map(int, size.split("x"))
    ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1, locale="ko-KR")
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.route("https://**", lambda r: r.abort())
    page.add_init_script(NOSHARE)
    page.goto(f"{base}/{name}.html")
    page.wait_for_function("window.Gate0 && Gate0.current()")
    page.wait_for_timeout(300)
    return ctx, page, errs


def go(page, screen):
    page.evaluate("""([s, sess]) => { Gate0.newNight(); Object.assign(Gate0.session, sess); Gate0.go(s); }""",
                  [screen, SESSION9 if screen == "s9" else {}])


STATE_JS = """() => { const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  return { screen: Gate0.current(), slot: !!sec.querySelector('.g0-slot'), onpic: sec.classList.contains('g0-onpic'),
    stars: document.querySelector('[data-g0-frame]').getAttribute('data-stars') }; }"""


def star_pixels(page):
    page.add_style_tag(content="*,*::before,*::after{color:transparent!important;-webkit-text-fill-color:transparent!important}")
    buf = page.screenshot()
    page.evaluate("() => { const s = document.querySelectorAll('style'); s[s.length - 1].remove(); }")
    import io
    a = np.asarray(Image.open(io.BytesIO(buf)).convert("RGB"), dtype=np.float32)
    L = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    return int((L > 70).sum())


def item3(browser, base):
    print("== item 3: missing, slow and late pictures", flush=True)
    ref = {}
    for screen in ("s3", "s9", "home"):
        ctx, page, _ = open_page(browser, base, "none_after")
        go(page, screen)
        page.wait_for_timeout(7000)
        ref[screen] = (page.evaluate(STATE_JS), star_pixels(page))
        ctx.close()
    for variant in ("missing", "slow6"):
        for screen in ("s3", "s9", "home"):
            ctx, page, errs = open_page(browser, base, variant)
            go(page, screen)
            page.wait_for_timeout(7000)
            st, n = page.evaluate(STATE_JS), star_pixels(page)
            rst, rn = ref[screen]
            ok(f"3 {variant} {screen}: default look after 7 s (no slot, no picture look, stars '{st['stars']}')",
               st["screen"] == screen and not st["slot"] and not st["onpic"] and st["stars"] == rst["stars"]
               and st["stars"] != "off", json.dumps(st))
            ok(f"3 {variant} {screen}: stars at full strength", n >= 0.75 * rn, f"star pixels {n} vs no-picture {rn}")
            ok(f"3 {variant} {screen}: no page error", not errs, "; ".join(errs[:2]))
            ctx.close()
    for screen in ("s3", "s9", "home"):
        ctx, page, errs = open_page(browser, base, "slow1")
        go(page, screen)
        page.wait_for_timeout(600)
        early = page.evaluate(STATE_JS)
        page.wait_for_timeout(1900)
        st = page.evaluate(STATE_JS)
        ok(f"3 late 1 s {screen}: default look while loading, picture look after it loads",
           not early["slot"] and not early["onpic"] and st["slot"] and st["onpic"],
           f"at 0.6 s {json.dumps(early)}; at 2.5 s {json.dumps(st)}")
        ctx.close()


# ---------------------------------------------------------------- item 4
def lum(rgb):
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def cr(a, b):
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


MARK_JS = """(kind) => { const st = document.querySelector('.s9').__s9, c = st.cards[kind + 'Ready'];
  const cv = c.canvas, x = cv.getContext('2d'), W = cv.width, H = cv.height, u = W / 1080;
  const yb = kind === 'wallpaper' ? H * 0.9 : H - 70 * u;
  const rows = [], glyph = [];
  for (let y = Math.round(yb - 20 * u); y <= Math.round(yb + 20 * u); y++) {
    const d = x.getImageData(Math.round(W / 2 - 80 * u), y, Math.round(160 * u), 1).data;
    const inGlyph = Math.abs(y - yb) <= 13 * u;
    for (let i = 0; i < d.length; i += 4) (inGlyph ? glyph : rows).push([d[i], d[i + 1], d[i + 2]]);
  }
  return { art: c.art, rows, glyph }; }"""


def item4(browser, base):
    print("== item 4: share card and wallpaper with a slow arrival picture", flush=True)
    for kind, label in (("share", "카드 저장·공유"), ("wallpaper", "배경화면 받기")):
        HOLD.clear()
        ctx, page, errs = open_page(browser, base, "hold")
        go(page, "s9")
        page.wait_for_selector(".s9-step--1 .s9-next.is-in button", timeout=15000)
        page.click(".s9-step--1 .s9-next button")
        page.wait_for_selector(".s9-step--2.is-in .s9-tools.is-in button", timeout=15000)
        page.wait_for_timeout(700)
        t0 = time.time()
        page.evaluate("(l) => Array.from(document.querySelectorAll('.s9-tools button')).find(b => b.textContent.trim() === l).click()", label)
        page.wait_for_selector(".s9-preview", timeout=10000, state="attached")
        ms = round((time.time() - t0) * 1000)
        first = page.evaluate("() => document.querySelector('.s9-preview-img').src.length")
        art0 = page.evaluate(f"() => document.querySelector('.s9').__s9.cards['{kind}Ready'].art")
        ok(f"4 {kind}: preview drawn {ms} ms after the tap, picture still on its way (star background)",
           ms <= 300 and art0 is False, f"art={art0}")
        page.wait_for_timeout(3000 - ms)
        HOLD.set()
        page.wait_for_function(f"() => document.querySelector('.s9').__s9.cards['{kind}Ready'].art === true", timeout=8000)
        page.wait_for_timeout(300)
        second = page.evaluate("() => document.querySelector('.s9-preview-img').src.length")
        ok(f"4 {kind}: redrawn with the picture after it arrived, open preview updated", second != first,
           f"preview src {first} -> {second} chars")
        m = page.evaluate(MARK_JS, kind)
        rows = np.array(m["rows"], dtype=np.float64)
        L = lum(rows)
        worst = float(np.percentile(L, 98))
        c_mark = cr(lum(np.array([251, 249, 246])), worst)
        ok(f"4 {kind}: GATE 0 mark (cream) on its backing >= 4.5:1", c_mark >= 4.5,
           f"{c_mark:.2f}:1 vs the 98th-percentile brightest backing pixel around it")
        # what test/art/collect.js reports (it assumes the old lavender at 85%)
        lav = 0.85 * np.array([201, 182, 228]) + 0.15 * rows[np.argsort(L)[int(len(L) * 0.98)]]
        print(f"     (test/art brand formula, lavender assumed: {cr(float(lum(lav)), worst):.2f}:1)")
        ok(f"4 {kind}: no page error", not errs, "; ".join(errs[:2]))
        ctx.close()


# ---------------------------------------------------------------- item 5 (pixel comparison, no picture)
def layout_mod():
    sys.path.insert(0, str(APP / "test"))
    spec = importlib.util.spec_from_file_location("layout_audit", APP / "test" / "layout" / "audit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def item5(browser, base):
    print("== item 5: no picture, before vs after", flush=True)
    lay = layout_mod()
    out = SHOTS / "px"
    out.mkdir(parents=True, exist_ok=True)
    states = [("s2", None), ("s3", None), ("s4", None), ("s9", 1), ("home", None), ("universe", None), ("profile", None)]
    for size in ("390x844", "320x568"):
        shots = {}
        for tag in ("before", "after"):
            r = lay.Run(browser, base, f"/none_{tag}.html", size, out, 250, False, 20261116)
            r.store(profile=None, journal=[], email="")
            for sid, step in states:
                if sid == "s9":
                    lay._s9_to(r, 1)
                    r.until("document.querySelector('.s9-step--1 .s9-next.is-in button')", limit=15000)
                    r.tick(600)
                elif sid == "s3":
                    r.go("s3", wait=300)
                    r.until("document.querySelector('.s3[data-s3=ready]')")
                    r.tick(300)
                else:
                    r.go(sid, wait=1500)
                if sid == "s2":
                    # the seeded Math.random of the test harness is keyed by call-site line:column, so any edit
                    # that moves s2.js down the bundle picks another of her three greetings: pin the first one
                    r.js("() => { document.querySelector('.s2-greet').textContent = Gate0.copy.s2.greetings[0]; }")
                r.page.wait_for_timeout(250)
                p = out / f"{sid}__{size}__{tag}.png"
                r.page.screenshot(path=str(p), animations="disabled")
                shots[(sid, tag)] = p
                r.js("() => Gate0.go('home')")
                r.tick(900)
            r.ctx.close()
        for sid, _ in states:
            a = np.asarray(Image.open(shots[(sid, "before")]).convert("RGB"), dtype=np.int16)
            b = np.asarray(Image.open(shots[(sid, "after")]).convert("RGB"), dtype=np.int16)
            d = np.abs(a - b).max(axis=2)
            mean, p999, changed = float(d.mean()), float(np.percentile(d, 99.9)), float((d > 24).mean() * 100)
            ok(f"5 {sid} @ {size}: unchanged with no picture", mean < 0.15 and changed < 0.05,
               f"mean diff {mean:.3f}, p99.9 {p999:.0f}, pixels > 24 levels {changed:.3f}%")


# ---------------------------------------------------------------- edges and screenshots
EDGE_JS = """(sel) => { const b = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child ' + sel);
  const r = b.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; }"""


def edge_check(page, sel, name):
    """WCAG 1.4.11 compares colours: the button's declared border colour (opaque) against the rendered backing
    just inside (4 px in) and the halo just outside (2 px out), along the middle third of both round sides.
    (At DPR 1 the 1 px line is anti-aliased on the round sides; rendered pixels are not used here.)"""
    import io
    r = page.evaluate(EDGE_JS, sel)
    bc = page.evaluate("""(sel) => getComputedStyle(document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child '
        + sel)).borderLeftColor""", sel)
    border = [float(v) for v in bc[bc.index("(") + 1:bc.index(")")].split(",")[:3]]
    lb = float(lum(np.array(border)))
    a = np.asarray(Image.open(io.BytesIO(page.screenshot(animations="disabled"))).convert("RGB"), dtype=np.float64)
    worst = 99.0
    for yy in range(int(r["y"] + r["h"] / 3), int(r["y"] + 2 * r["h"] / 3)):
        for x_edge, sgn in ((r["x"], 1), (r["x"] + r["w"] - 1, -1)):
            inside = a[yy, int(round(x_edge + sgn * 4))]
            outside = a[yy, int(round(x_edge - sgn * 2))]
            worst = min(worst, cr(lb, float(lum(inside))), cr(lb, float(lum(outside))))
    ok(f"edge {name}: border {bc} vs backing inside and halo outside >= 3:1", worst >= 3.0,
       f"worst {worst:.2f}:1")


def to_screen(page, screen):
    go(page, screen)
    if screen == "s3":
        page.wait_for_selector(".s3[data-s3=ready]", timeout=20000)
        page.wait_for_timeout(1500)
    elif screen == "s9":
        page.wait_for_selector(".s9-step--1 .s9-next.is-in button", timeout=15000)
        page.wait_for_timeout(1500)
    else:
        page.wait_for_timeout(1500)


def edges_and_shots(browser, base, do_edges, do_shots):
    print("== button edges and screenshots", flush=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    for variant in ("bright", "dark", "bright_before"):
        for size in ("390x844", "320x568"):
            for screen in ("s3", "s9", "home"):
                if variant == "bright_before" and not do_shots:
                    continue
                ctx, page, errs = open_page(browser, base, variant, size)
                to_screen(page, screen)
                st = page.evaluate(STATE_JS)
                if variant != "bright_before":
                    ok(f"look {variant} {screen} @ {size}: picture look on", st["slot"] and st["onpic"], json.dumps(st))
                if do_shots:
                    page.screenshot(path=str(SHOTS / f"{screen}__{variant}__{size}.png"), animations="disabled")
                if do_edges and variant == "bright":
                    if screen == "home":
                        edge_check(page, ".home__trip", f"home 오늘 밤의 여행 @ {size}")
                    if screen == "s3":
                        edge_check(page, ".s3-door", f"s3 문 열기 @ {size}")
                ctx.close()


def merged(browser, base):
    """The live core.js (another worker's imageSlot: children hidden until its own probe loads) with the L27
    files: on bright, slot in, picture look on, picture and layer at full opacity; on 404, no slot."""
    print("== merged: live core.js + L27 files", flush=True)
    live = L27 / "snap_live"
    if live.exists():
        shutil.rmtree(live)
    shutil.copytree(L27 / "snap_after", live)
    shutil.copy(APP / "src" / "core" / "core.js", live / "src" / "core" / "core.js")
    every = lambda p: {s: p.format(s=s) for s in SLOTS}  # noqa: E731
    build("live", "live_bright", every("art/bright/{s}.png"))
    build("live", "live_missing", every("art/none/{s}.png"))
    js = """() => { const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
      const sl = sec.querySelector('.g0-slot'), op = e => e ? parseFloat(getComputedStyle(e).opacity) : null;
      return { slot: !!sl, onpic: sec.classList.contains('g0-onpic'), state: sl && sl.getAttribute('data-g0-slot'),
        img: op(sl && sl.querySelector('.g0-slot__img')), scrim: op(sl && sl.querySelector('.g0-slot__scrim')),
        layer: op(sl) }; }"""
    for screen in ("s3", "s9", "home"):
        ctx, page, errs = open_page(browser, base, "live_bright")
        to_screen(page, screen)
        st = page.evaluate(js)
        ok(f"merged bright {screen}: slot in, picture look, picture and layer shown", st["slot"] and st["onpic"]
           and st["img"] == 1 and st["scrim"] == 1 and st["layer"] == 1 and not errs, json.dumps(st) + " " + "; ".join(errs[:1]))
        ctx.close()
        ctx, page, errs = open_page(browser, base, "live_missing")
        go(page, screen)
        page.wait_for_timeout(5000)
        st = page.evaluate(js)
        ok(f"merged 404 {screen}: no slot, no picture look", not st["slot"] and not st["onpic"] and not errs,
           json.dumps(st) + " " + "; ".join(errs[:1]))
        ctx.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="3,4,5,edge,shots,merged")
    a = ap.parse_args()
    only = set(a.only.split(","))
    pages()
    srv = serve()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            if "3" in only:
                item3(browser, base)
            if "4" in only:
                item4(browser, base)
            if "5" in only:
                item5(browser, base)
            if "merged" in only:
                merged(browser, base)
            if "edge" in only or "shots" in only:
                edges_and_shots(browser, base, "edge" in only, "shots" in only)
            browser.close()
    finally:
        HOLD.set()
        srv.shutdown()
    bad = [r for r in results if not r[1]]
    print(f"\nL27 check: {len(results) - len(bad)}/{len(results)} passed")
    (L27 / "check_result.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
