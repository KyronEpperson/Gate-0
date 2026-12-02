#!/usr/bin/env python3
"""Ride-and-jump harness: S7 (all six rides) and S8 (normal and heavy night) in headless Chrome, 390x844.

Modes
  blocked   Three.js request aborted, normal motion (2D / CSS paths)
  reduced   Three.js aborted, prefers-reduced-motion: reduce
  mock      a three.js API-surface mock (test/ride/three_mock.js) so the WebGL code paths run; the mock
            renders nothing, so GL screenshots show only the DOM parts. Used to check selection, timing,
            swap and dispose, not looks.
  img       blocked + abstract test images in the ride/card-back/wormhole slots
  real3d    only with --three PATH: serves a real three.min.js at the cdnjs URL

Writes screenshots to test/ride/shots/ and every string shown on the page to test/ride/shots/strings.json
(compare_copy.py checks those against the handoff). Exit code 1 on any page error or failed check.
Usage: python3 test/ride/run_ride.py [--three /path/to/three.min.js] [--modes blocked,reduced,...]
"""
import argparse
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
SHOTS = HERE / "shots"
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
RIDES = ["train", "ferry", "comet", "liner", "mist", "elevator"]
FAIL = []


def check(cond, msg):
    if not cond:
        FAIL.append(msg)
        print("  FAIL:", msg)


def serve(root):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


class Run:
    def __init__(self, p, base, mode, three_path, viewport=(390, 844)):
        self.mode, self.base = mode, base
        self.browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=[
            "--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        self.ctx = self.browser.new_context(
            viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=2,
            reduced_motion="reduce" if mode == "reduced" else "no-preference")
        self.three_path = three_path if mode == "real3d" else None

    def page(self, clock=False):
        page = self.ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append("pageerror: " + str(e)))
        page.on("console", lambda m: errs.append("console.error: " + m.text)
                if m.type == "error" and "Failed to load resource" not in m.text else None)

        def route_three(route):
            if self.three_path:
                route.fulfill(path=str(self.three_path), content_type="application/javascript")
            else:
                route.abort()
        page.route(CDN, route_three)
        page.route("https://fonts.googleapis.com/**", lambda r: r.abort())
        page.route("https://fonts.gstatic.com/**", lambda r: r.abort())
        if clock:
            page.clock.install()
        page.errs = errs
        return page

    def url(self, **q):
        if self.mode == "mock":
            q["three"] = "mock"
        if self.mode == "img":
            q["img"] = "1"
        return self.base + "/test/ride/harness.html?" + "&".join(f"{k}={v}" for k, v in q.items())

    def close(self):
        self.browser.close()


def shot(page, name):
    page.screenshot(path=str(SHOTS / f"{name}.png"))


S7_DUMP = """() => {
  const q = s => document.querySelector(s);
  const t = s => (q(s) ? q(s).textContent : null);
  const r = s => { const e = q(s); if (!e) return null; const b = e.getBoundingClientRect();
    return {l: b.left, t: b.top, r: b.right, b: b.bottom, w: b.width, h: b.height}; };
  const btn = q('.s7-after .g0-btn');
  return {
    ride: Gate0.session.ride, current: Gate0.current(),
    tag: t('.s7-tag'), en: t('.s7-en'), ko: t('.s7-ko'), desc: t('.s7-desc'), quote: t('.s7-quote'),
    lead: t('.s7-lead'), announce: t('.s7-announce'), board: btn ? btn.textContent : null,
    boardEnabled: btn ? !btn.disabled : false,
    card: r('.s7-inner'), words: r('.s7-words'), tagBox: r('.s7-tag'), announceBox: r('.s7-announce'),
    boardBox: r('.s7-after .g0-btn'), frame: r('[data-g0-frame]'),
    hscroll: document.querySelector('[data-screen=s7]').scrollWidth > document.querySelector('[data-screen=s7]').clientWidth,
    vscroll: document.querySelector('[data-screen=s7]').scrollHeight > document.querySelector('[data-screen=s7]').clientHeight + 1,
    gl: !!q('.s7-fx canvas'), cardCls: q('.s7-card').className,
    three: window.__threeLog || null
  };
}"""


def run_s7(run, tag, strings, rides=RIDES, viewport_label="390"):
    for ride in rides:
        page = run.page()
        page.goto(run.url(screen="s7", ride=ride))
        page.wait_for_selector(".s7-card.is-in")
        page.wait_for_timeout(1700)
        d0 = page.evaluate(S7_DUMP)
        check(d0["ride"] == ride, f"{tag}/{ride}: session.ride is {d0['ride']}")
        check(d0["en"] == "" and d0["desc"] == "", f"{tag}/{ride}: ride words present before the flip")
        if ride == rides[0]:
            shot(page, f"s7_{tag}_{viewport_label}_1_facedown")
        page.click(".s7-card")
        if run.mode == "mock":  # checked at once: the GL card hands over to the DOM card at 1.8 s
            dm = page.evaluate(S7_DUMP)
            check(dm["gl"] and "is-gl" in dm["cardCls"], f"{tag}/{ride}: GL path not taken with THREE present")
        if ride == rides[0]:
            page.wait_for_timeout(650)
            shot(page, f"s7_{tag}_{viewport_label}_2_midflip_a")
            page.wait_for_timeout(450)
            shot(page, f"s7_{tag}_{viewport_label}_3_midflip_b")
        page.wait_for_function("() => { const b = document.querySelector('.s7-after .g0-btn'); return b && !b.disabled; }",
                               timeout=9000)
        page.wait_for_timeout(1200)
        d = page.evaluate(S7_DUMP)
        shot(page, f"s7_{tag}_{viewport_label}_reveal_{ride}")
        strings.append({"where": f"{tag}/{ride}", **{k: d[k] for k in
                        ("ride", "tag", "en", "ko", "desc", "quote", "lead", "announce", "board")}})
        c, w, tb = d["card"], d["words"], d["tagBox"]
        check(w["t"] >= c["t"] and w["b"] <= c["b"] + 0.5 and w["l"] >= c["l"] and w["r"] <= c["r"],
              f"{tag}/{ride}: card words overflow the card {w} vs {c}")
        check(tb["b"] <= w["t"], f"{tag}/{ride}: tag overlaps the words")
        check(tb["r"] <= c["r"] and tb["t"] >= c["t"], f"{tag}/{ride}: tag outside the card")
        check(not d["hscroll"], f"{tag}/{ride}: horizontal scroll")
        check(not d["vscroll"], f"{tag}/{ride}: vertical overflow")
        check(d["boardBox"]["b"] <= d["frame"]["b"], f"{tag}/{ride}: board button below the screen")
        check(d["boardBox"]["h"] >= 44, f"{tag}/{ride}: board button under 44px")
        check(d["announceBox"]["w"] <= d["frame"]["w"] * 0.85 + 1, f"{tag}/{ride}: announce wider than 85%")
        if run.mode == "mock":
            th = d["three"]
            check(th and th["renders"] > 10, f"{tag}/{ride}: mock GL never rendered")
            check(not d["gl"], f"{tag}/{ride}: GL canvas still present after the flip")
        if ride == rides[0]:
            page.click(".s7-after .g0-btn")
            page.wait_for_timeout(300)
            check(page.evaluate("Gate0.current()") == "s8", f"{tag}: board did not go to s8")
            if run.mode == "mock":
                th = page.evaluate("window.__threeLog")
                print(f"  mock three after s7 unmount: {th}")
        check(not page.errs, f"{tag}/{ride}: page errors {page.errs}")
        page.close()


MOMENTS = [(0.08, "1_pullback"), (0.30, "2_stars_multiply"), (0.50, "3_bending"), (0.66, "4_tunnel"),
           (0.845, "5_blackout"), (0.95, "6_light_opens")]


def run_s8(run, tag, strings, nights=("plain", "heavy")):
    for night in nights:
        page = run.page(clock=True)
        page.goto(run.url(screen="s8", night=night))
        page.clock.pause_at(page.evaluate("Date.now()") + 5)  # time moves only via run_for from here
        page.wait_for_selector("[data-screen=s8]")
        D = int(page.get_attribute("[data-screen=s8]", "data-duration"))
        page.clock.run_for(400)
        page.wait_for_timeout(900)  # real time for the CSS cross-fade
        elapsed = 400
        lines_seen = []
        for u, name in MOMENTS:
            target = int(D * u)
            page.clock.run_for(target - elapsed)
            elapsed = target
            page.wait_for_timeout(120)
            shot(page, f"s8_{tag}_{night}_{name}")
            if page.evaluate("Gate0.current()") != "s8":
                check(False, f"{tag}/{night}: left s8 early, before u={u}")
                break
            info = page.evaluate("""() => ({u: +document.querySelector('[data-screen=s8]').dataset.u,
              renderer: document.querySelector('[data-screen=s8]').dataset.renderer,
              lines: [...document.querySelectorAll('.s8-line')].map(p => +p.style.opacity),
              black: +document.querySelector('.s8-black').style.opacity})""")
            print(f"  {tag}/{night} u={info['u']:.3f} renderer={info['renderer']} lines={info['lines']} black={info['black']}")
            lines_seen.append(info)
        # Each line must be fully shown at its window centre, in order.
        texts = page.evaluate("[...document.querySelectorAll('.s8-line')].map(p => p.textContent)")
        strings.append({"where": f"{tag}/s8/{night}", "lines": texts})
        page.clock.run_for(D - 600 - elapsed)
        check(page.evaluate("Gate0.current()") == "s8", f"{tag}/{night}: left s8 before {D - 600} ms")
        page.clock.run_for(1200)
        check(page.evaluate("Gate0.current()") == "s9", f"{tag}/{night}: did not reach s9 after {D} ms")
        check(not page.evaluate("Gate0.fx.lent ? Gate0.fx.lent() : false"), f"{tag}/{night}: shared renderer still lent after s8")
        audio = page.evaluate("window.__audioCalls")
        check(len(audio) == 1 and audio[0]["id"] == "wormhole" and audio[0]["opts"]["loop"] is True,
              f"{tag}/{night}: audio call {audio}")
        check(audio and audio[0]["stopped"], f"{tag}/{night}: audio not stopped on leaving")
        check(not page.errs, f"{tag}/{night}: page errors {page.errs}")
        if run.mode == "mock":
            print(f"  mock three after s8 unmount: {page.evaluate('window.__threeLog')}")
        print(f"  {tag}/{night}: D={D} ms")
        page.close()


def line_windows(run, tag):
    """Step through a normal night finely and record when each line is fully visible."""
    page = run.page(clock=True)
    page.goto(run.url(screen="s8", night="plain"))
    page.clock.pause_at(page.evaluate("Date.now()") + 5)
    page.wait_for_selector("[data-screen=s8]")
    D = int(page.get_attribute("[data-screen=s8]", "data-duration"))
    full = [[] for _ in range(4)]
    t = 0
    while t < D - 200:
        page.clock.run_for(250)
        t += 250
        ops = page.evaluate("[...document.querySelectorAll('.s8-line')].map(p => +p.style.opacity)")
        for i, o in enumerate(ops):
            if o >= 0.99:
                full[i].append(t)
        check(sum(1 for o in ops if o > 0.05) <= 1, f"{tag}: two lines visible at once at {t} ms {ops}")
    for i in range(4):
        check(full[i], f"{tag}: line {i + 1} never fully visible")
    starts = [f[0] for f in full if f]
    check(starts == sorted(starts), f"{tag}: lines out of order")
    print(f"  {tag}: lines fully visible (ms): " + ", ".join(f"{f[0]}-{f[-1]}" for f in full if f))
    page.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--three", default=None)
    ap.add_argument("--modes", default="blocked,reduced,mock,img")
    a = ap.parse_args()
    sys.path.insert(0, str(HERE.parent))
    import make_harness
    make_harness.ensure("ride")  # shell part of harness.html from src/core/shell.html
    SHOTS.mkdir(exist_ok=True)
    modes = a.modes.split(",")
    if a.three:
        modes.append("real3d")
    httpd = serve(APP)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    strings = []
    with sync_playwright() as p:
        for mode in modes:
            print(f"== {mode}")
            run = Run(p, base, mode, Path(a.three) if a.three else None)
            if mode == "img":
                run_s7(run, mode, strings, rides=["train", "mist"])
                run_s8(run, mode, strings, nights=("plain",))
            else:
                run_s7(run, mode, strings)
                run_s8(run, mode, strings)
                if mode in ("blocked", "reduced"):
                    line_windows(run, mode)
            run.close()
            if mode == "blocked":
                print("== blocked @360x740")
                small = Run(p, base, "blocked", None, viewport=(360, 740))
                run_s7(small, "blocked", strings, rides=["mist", "elevator"], viewport_label="360")
                small.close()
    httpd.shutdown()
    (SHOTS / "strings.json").write_text(json.dumps(strings, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(FAIL)} failure(s)")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
