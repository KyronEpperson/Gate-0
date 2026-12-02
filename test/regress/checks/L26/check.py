#!/usr/bin/env python3
"""L26 check: the ride card's revealed face over her pictures (s7.js / s7.css). Exit 1 on any failure.

Pages: loop/L26/head (git archive of HEAD) built twice, once with loop/L26/s7.before.* and once with
src/screens/s7.* (everything else identical, so the live core files other workers are editing never enter
the comparison). Pictures: the art audit's plain test cards (loop/L26/audit_after/www/art), handed to the
page through Gate0.assets.url, as loop/L16/check.py does. Viewports 320x568 and 390x844, dpr 1.

Checks
 1. Colours: computed colour of every line with no picture (unchanged: tag gold, en cream, ko lavender,
    desc cream, quote gold) and with a picture (all cream; 24px+ could keep gold/lavender, none is that big).
 2. Layer: the CSS layer under the words is flat black 0.58-0.60 from above the first line box to the card's
    bottom edge, and the tag plate is black 0.58-0.60 over its whole box (rounded corners outside every line
    box). Measured too: the effective layer behind every line box (1 - median share of a white vs black
    picture reaching the screen, text hidden: the audit's own measure, so canvas grain counts) is 0.58-0.605.
    The picture stays clear above the words: the layer's fade begins no more than 2px higher than the old
    layer's (L16: max(28px, cw*0.14) above the words); the share of the card left clear is reported.
 3. Contrast: 2nd-percentile contrast of every line against the pixels behind it (text hidden), over the
    bright and the dark card, all six rides, both sizes: >= 4.5 (>= 3 for 24px and up).
 4. No picture: screenshots of the before and after pages, every ride, both sizes, face-down and revealed,
    are pixel-identical inside the card (corner squares outside the rounded face, where the star background
    shows, are reported, not failed); Math.random is seeded the same in both.
 5. No CORS: pictures from a second origin that sends no CORS headers are drawn on both faces, the revealed
    face matches the same-origin render (mean difference small) and not the star face, no page error, and
    the card never asks for a WebGL canvas (Gate0.fx.canvas spy, window.THREE stubbed); the same-origin
    control does ask (so the spy works).
 6. Wide 3:1 / tall 1:3: never stretched (drawImage aspect), cover (no gap); subject box (middle 30%) share
    visible on the canvas and share clear of the words' layer, before and after (report; after must not lose
    more than before on either number).
 7. Card back: no live text box over the card's back face (face-down, with a picture).
Locking: takes /tmp/gate0.lock itself (fcntl) per page x size chunk (about 20-40 s); do not wrap in flock.
Usage: python3 loop/L26/check.py [--no-shots]
"""
import os as _os  # regress: page/tree/output come from test/regress/run.py
G0_ROOT = _os.environ.get('G0_ROOT', '')
G0_OUT = _os.environ.get('G0_OUT') or __import__('tempfile').mkdtemp(prefix='g0_regress_')
import fcntl
import json
import shutil
import subprocess
import sys
import threading
import functools
import http.server
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
APP = HERE.parents[3]
sys.path.insert(0, str(APP / "test"))
sys.path.insert(0, str(APP / "test" / "art"))
from full_flow import wrap, CDN  # noqa: E402  (read only)
import cards  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

RIDES = ["train", "ferry", "comet", "liner", "mist", "elevator"]
SIZES = [(320, 568), (390, 844)]
SHOTS = "--no-shots" not in sys.argv
LINES = ["tag", "en", "ko", "desc", "quote"]
NOPIC = {"tag": "gold", "en": "cream", "ko": "lav", "desc": "cream", "quote": "gold"}
TOK = {"gold": [244, 201, 93], "cream": [251, 249, 246], "lav": [201, 182, 228]}
W = Path(G0_OUT)  # regress: pages, test cards, screenshots and results all in the temp folder
ART = W / "art"
PAGES = W / "pages"
OUT = W / "shots"
FAILS, PASSES = [], [0]
REPORT = {}


def ok(name, cond, detail=""):
    if cond:
        PASSES[0] += 1
    else:
        FAILS.append(f"{name}: {detail}")
        print("  FAIL", name, str(detail)[:300], flush=True)


@contextmanager
def locked():  # regress: the caller (run_all.sh / flock) holds the lock; taking it again here would deadlock
    yield


def build_pages():
    # regress: "after" = the page under test; "before" = the same page with the pre-L26 s7.js/.css swapped in
    sys.path.insert(0, str(APP / "test" / "regress"))
    import pagetree
    PAGES.mkdir(parents=True, exist_ok=True)
    text = Path(sys.argv[sys.argv.index("--page") + 1]).read_text(encoding="utf-8")
    before = text
    for e in ("js", "css"):
        before = pagetree.swap(before, f"src/screens/s7.{e}", (HERE / f"s7.before.{e}").read_text(encoding="utf-8"))
    for name, frag in (("before", before), ("after", text)):
        (PAGES / f"{name}.html").write_text(wrap(frag), encoding="utf-8")


def serve(cors):
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def end_headers(self):
            if cors:
                self.send_header("Access-Control-Allow-Origin", "*")
            super().end_headers()
    h = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(W)))
    threading.Thread(target=h.serve_forever, daemon=True).start()
    return h


INIT = r"""(() => {
  let s = 20261116 >>> 0;
  Math.random = function () { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const log = window.__draws = [];
  const P = CanvasRenderingContext2D.prototype, orig = P.drawImage;
  P.drawImage = function (img, ...a) {
    try { if (img && img.tagName === 'IMG') log.push({ face: this.canvas.closest && this.canvas.closest('.s7-front') ? 'front'
      : this.canvas.closest && this.canvas.closest('.s7-back') ? 'back' : '?', src: img.src, nw: img.naturalWidth,
      nh: img.naturalHeight, a: a.map(Number), cw: this.canvas.width, ch: this.canvas.height, tf: (t => [t.a, t.d, t.e, t.f])(this.getTransform()) }); } catch (e) {}
    return orig.call(this, img, ...a);
  };
  window.__errs = [];
  window.addEventListener('error', e => window.__errs.push(String(e.message)));
})();"""

SETUP = r"""(arg) => {
  if (!window.__urlOrig) window.__urlOrig = Gate0.assets.url;
  const map = arg.map;
  Gate0.assets.url = (id, kind) => (map && Object.prototype.hasOwnProperty.call(map, id)) ? map[id] : null;
  window.__glAsked = 0;
  if (arg.stubThree) {
    window.THREE = window.THREE || { __stub: true };
    if (!window.__fxOrig) { window.__fxOrig = Gate0.fx.canvas; }
    Gate0.fx.canvas = function (kind) { if (kind === 'gl') { window.__glAsked++; return null; } return window.__fxOrig.apply(this, arguments); };
  }
  window.__draws.length = 0;
}"""

MEASURE = r"""() => {
  const sec = document.querySelector('.g0-screen.s7:not(.g0-leaving)');
  if (!sec) return null;
  const R = r => ({ x: r.left, y: r.top, w: r.width, h: r.height });
  const front = sec.querySelector('.s7-front'), back = sec.querySelector('.s7-back'), words = sec.querySelector('.s7-words');
  const out = { card: R(sec.querySelector('.s7-inner').getBoundingClientRect()), hasArt: front.classList.contains('has-art'),
    flipped: sec.querySelector('.s7-card').classList.contains('is-flipped'), lines: {} };
  for (const k of ['tag', 'en', 'ko', 'desc', 'quote']) {
    const el = sec.querySelector('.s7-' + k), cs = getComputedStyle(el), rg = document.createRange();
    rg.selectNodeContents(el);
    out.lines[k] = { color: cs.color, fontPx: parseFloat(cs.fontSize), opacity: +getComputedStyle(el.closest('.s7-words') || el).opacity,
      rects: Array.from(rg.getClientRects()).filter(r => r.width > 1 && r.height > 1).map(R), box: R(el.getBoundingClientRect()),
      bg: cs.backgroundColor, radius: parseFloat(cs.borderTopLeftRadius) };
  }
  const b = getComputedStyle(words, '::before');
  out.layer = { content: b.content, bg: b.backgroundImage, top: parseFloat(b.top), words: R(words.getBoundingClientRect()) };
  out.radius = parseFloat(getComputedStyle(back).borderTopLeftRadius);
  // live text over the back face while face-down
  out.overBack = [];
  const br = back.getBoundingClientRect();
  const tw = document.createTreeWalker(sec, NodeFilter.SHOW_TEXT);
  for (let n = tw.nextNode(); n; n = tw.nextNode()) {
    if (!n.data.trim()) continue;
    const el = n.parentElement; if (el.closest('[hidden]') || el.closest('.s7-front')) continue;
    const st = getComputedStyle(el); if (st.visibility !== 'visible') continue;
    let o = 1; for (let e = el; e && e !== document.body; e = e.parentElement) o *= +getComputedStyle(e).opacity;
    if (o < 0.05) continue;
    const rg = document.createRange(); rg.selectNodeContents(n);
    for (const r of rg.getClientRects()) if (r.right > br.left && r.left < br.right && r.bottom > br.top && r.top < br.bottom)
      out.overBack.push(n.data.trim().slice(0, 20));
  }
  out.draws = window.__draws.slice(); out.glAsked = window.__glAsked; out.errs = window.__errs.slice();
  return out;
}"""

HIDE = ("*,*::before,*::after{color:transparent!important;-webkit-text-fill-color:transparent!important;"
        "text-shadow:none!important}")


def rgb(css):
    import re
    return [round(float(x)) for x in re.findall(r"[\d.]+", css)[:3]]


def alpha_stops(bg):
    import re
    return [float(m) for m in re.findall(r"rgba\(0, 0, 0, ([\d.]+)\)", bg)] + ([0.0] if "transparent" in bg else [])


class Page:
    def __init__(self, br, url, w, h):
        self.ctx = br.new_context(viewport={"width": w, "height": h}, device_scale_factor=1, locale="ko-KR")
        self.pg = self.ctx.new_page()
        self.errs = []
        self.pg.on("pageerror", lambda e: self.errs.append(str(e)))
        self.pg.route(CDN, lambda r: r.abort())
        self.pg.route("https://fonts.googleapis.com/**", lambda r: r.abort())
        self.pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
        self.pg.add_init_script(INIT)
        self.pg.clock.install()
        self.pg.goto(url)
        self.pg.clock.run_for(800)

    def ride(self, ride, pics, stub=False, face_down_shot=None):
        pg = self.pg
        pg.evaluate("() => Gate0.go('home')")
        pg.clock.run_for(900)
        pg.evaluate(SETUP, {"map": pics, "stubThree": stub})
        pg.evaluate(f"() => Gate0.go('s7', {{ ride: '{ride}' }})")
        pg.clock.run_for(1600)
        if pics:   # real network: let the pictures arrive (and a no-CORS retry), then a beat for the paint
            for _ in range(60):
                if pg.evaluate("() => { const s = document.querySelector('.g0-screen.s7:not(.g0-leaving) .s7-front'); return s && s.classList.contains('has-art') && window.__draws.filter(d => d.face === 'back').length > 0; }"):
                    break
                pg.wait_for_timeout(50)
            pg.clock.run_for(100)
        down = pg.evaluate(MEASURE)
        if face_down_shot:
            pg.screenshot(path=str(face_down_shot), animations="disabled")
        pg.click(".g0-screen.s7:not(.g0-leaving) .s7-card")
        pg.clock.run_for(6000)
        pg.wait_for_timeout(30)
        m = pg.evaluate(MEASURE)
        m["down"] = down
        return m

    def shot(self, path, hide=False):
        if hide:
            self.pg.evaluate("(c) => { const s = document.createElement('style'); s.id = '__h'; s.textContent = c; document.head.appendChild(s); }", HIDE)
        self.pg.screenshot(path=str(path), animations="disabled")
        if hide:
            self.pg.evaluate("() => document.getElementById('__h').remove()")
        return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)

    def close(self):
        self.ctx.close()


def lin(c):
    c = np.asarray(c, dtype=np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lum(a):
    L = lin(a)
    return 0.2126 * L[..., 0] + 0.7152 * L[..., 1] + 0.0722 * L[..., 2]


def px(arr, rects):
    parts = []
    for r in rects:
        x0, y0, x1, y1 = max(0, int(r["x"])), max(0, int(r["y"])), int(np.ceil(r["x"] + r["w"])), int(np.ceil(r["y"] + r["h"]))
        parts.append(arr[y0:y1, x0:x1].reshape(-1, arr.shape[2]) if arr.ndim == 3 else arr[y0:y1, x0:x1].reshape(-1))
    return np.concatenate(parts)


def inside_round(rect, plate, rad):
    """Every corner of rect inside the rounded rectangle plate (radius rad)."""
    for (x, y) in ((rect["x"], rect["y"]), (rect["x"] + rect["w"], rect["y"]), (rect["x"], rect["y"] + rect["h"]),
                   (rect["x"] + rect["w"], rect["y"] + rect["h"])):
        if not (plate["x"] - 0.5 <= x <= plate["x"] + plate["w"] + 0.5 and plate["y"] - 0.5 <= y <= plate["y"] + plate["h"] + 0.5):
            return False
        cx = min(max(x, plate["x"] + rad), plate["x"] + plate["w"] - rad)
        cy = min(max(y, plate["y"] + rad), plate["y"] + plate["h"] - rad)
        if (x - cx) ** 2 + (y - cy) ** 2 > rad * rad + 0.5:
            return False
    return True


def card_diff(a, b, card, rad):
    x0, y0 = int(round(card["x"])), int(round(card["y"]))
    x1, y1 = int(round(card["x"] + card["w"])), int(round(card["y"] + card["h"]))
    d = np.abs(a[y0:y1, x0:x1] - b[y0:y1, x0:x1]).max(axis=2)
    mask = np.ones_like(d, dtype=bool)
    r = int(np.ceil(rad)) + 1
    for (ys, xs) in ((slice(0, r), slice(0, r)), (slice(0, r), slice(-r, None)), (slice(-r, None), slice(0, r)), (slice(-r, None), slice(-r, None))):
        mask[ys, xs] = False
    full = np.abs(a - b).max(axis=2)
    outside = int((full > 0).sum()) - int((d > 0).sum())
    return int((d[mask] > 0).sum()), int((d[~mask] > 0).sum()), outside


def subject_numbers(m):
    """front-face draw: aspect error, cover gap, share of the subject box on the canvas and clear of the layer."""
    d = [x for x in m["draws"] if x["face"] == "front"]
    if not d:
        return None
    d = d[-1]
    a, (ta, td, te, tf) = d["a"], d["tf"]
    dx, dy, dw, dh = ta * a[0] + te, td * a[1] + tf, ta * a[2], td * a[3]
    asp = abs((dw / d["nw"]) / (dh / d["nh"]) - 1)
    gap = max(dx, dy, d["cw"] - (dx + dw), d["ch"] - (dy + dh), 0)
    sx0, sy0, sw, sh = dx + dw * 0.35, dy + dh * 0.35, dw * 0.3, dh * 0.3
    vis_w = max(0, min(sx0 + sw, d["cw"]) - max(sx0, 0)) / sw
    vis_h = max(0, min(sy0 + sh, d["ch"]) - max(sy0, 0)) / sh
    k = d["ch"] / m["card"]["h"]
    clear = (m["layer"]["words"]["y"] + m["layer"]["top"] - m["card"]["y"]) * k   # layer fade starts here
    clr_h = max(0, min(sy0 + sh, clear) - max(sy0, 0)) / sh
    return {"aspectErr": round(asp, 4), "coverGap": round(gap, 2), "visiblePct": round(100 * vis_w * vis_h, 1),
            "clearOfWordsPct": round(100 * vis_w * clr_h, 1), "subjY": [round(sy0), round(sy0 + sh)], "clearY": round(clear), "canvasH": d["ch"]}


def main():
    build_pages()
    cards.SETS = {k: v for k, v in cards.SETS.items() if k in ("bright", "dark", "white", "black", "wide", "tall")}
    info = cards.generate(ART)
    a_srv, b_srv = serve(False), serve(False)
    A = f"http://127.0.0.1:{a_srv.server_address[1]}"
    B = f"http://127.0.0.1:{b_srv.server_address[1]}"
    rel = lambda p: "/" + str(p.relative_to(W))  # noqa: E731

    def pics(setname, origin=""):
        return {slot: origin + rel(ART / info[setname][slot][0]) for slot in cards.SLOTS}
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = W / "_px"
    tmp.mkdir(exist_ok=True)
    REPORT.update(lines={}, layer={}, identity={}, nocors={}, subject={}, back={})
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for (w, h) in SIZES:
            sz = f"{w}x{h}"
            # ---- 4. no picture: before vs after (one lock hold per page and size)
            shots = {}
            for name in ("before", "after"):
                with locked():
                    pgx = Page(br, f"{A}/pages/{name}.html", w, h)
                    for ride in RIDES:
                        m = pgx.ride(ride, None, face_down_shot=tmp / f"none_{name}_{ride}_{sz}_down.png")
                        shots[(name, ride)] = (m, pgx.shot(tmp / f"none_{name}_{ride}_{sz}.png"),
                                               np.asarray(Image.open(tmp / f"none_{name}_{ride}_{sz}_down.png").convert("RGB"), dtype=np.float32))
                        if name == "after":
                            for k in LINES:
                                c = rgb(m["lines"][k]["color"])
                                ok(f"{sz} {ride} no picture: {k} colour {NOPIC[k]}", c == TOK[NOPIC[k]], c)
                            ok(f"{sz} {ride} no picture: no has-art, no layer", not m["hasArt"] and m["layer"]["content"] in ("none", "normal"), m["layer"]["content"])
                            ok(f"{sz} {ride} no picture: no page error", not pgx.errs and not m["errs"], pgx.errs + m["errs"])
                    pgx.close()
            for ride in RIDES:
                (mb, sb, db), (ma, sa, da) = shots[("before", ride)], shots[("after", ride)]
                ok(f"{sz} {ride} same card box", mb["card"] == ma["card"], (mb["card"], ma["card"]))
                n_in, n_corner, n_out = card_diff(sb, sa, ma["card"], ma["radius"])
                d_in, d_corner, d_out = card_diff(db, da, ma["card"], ma["radius"])
                REPORT["identity"][f"{sz} {ride}"] = {"revealed": [n_in, n_corner, n_out], "faceDown": [d_in, d_corner, d_out]}
                ok(f"{sz} {ride} no picture revealed: card pixel-identical", n_in == 0, f"{n_in} px differ inside the card")
                ok(f"{sz} {ride} no picture face-down: card pixel-identical", d_in == 0, f"{d_in} px differ inside the card")
                print(f"{sz} {ride} identity: revealed in/corner/outside {n_in}/{n_corner}/{n_out}; face-down {d_in}/{d_corner}/{d_out}", flush=True)
            if SHOTS:
                for ride in RIDES:
                    shutil.copy(tmp / f"none_after_{ride}_{sz}.png", OUT / f"s7_{ride}_none_{sz}.png")

            # ---- 1-3, 7: pictures (after page; the before page for the "before" numbers)
            for name in ("after", "before"):
                with locked():
                    pgx = Page(br, f"{A}/pages/{name}.html", w, h)
                    for ride in RIDES:
                        arr = {}
                        mm = {}
                        for st in ("bright", "dark", "white", "black"):
                            m = pgx.ride(ride, pics(st))
                            mm[st] = m
                            arr[st] = pgx.shot(tmp / f"{st}_{name}_{ride}_{sz}_hid.png", hide=True)
                            if SHOTS and name == "after" and st in ("bright", "dark"):
                                pgx.shot(OUT / f"s7_{ride}_{st}_{sz}.png")
                        m = mm["bright"]
                        T = (arr["white"] - arr["black"]).mean(axis=2) / 255.0
                        key = f"{sz} {ride}"
                        if name == "after":
                            ok(f"{key} picture: has-art", m["hasArt"], "")
                            ok(f"{key} picture: words shown", all(m["lines"][k]["opacity"] > 0.99 for k in LINES), "")
                            ok(f"{key} card back: no live text over the back face", not m["down"]["overBack"], m["down"]["overBack"])
                            REPORT["back"][key] = m["down"]["overBack"]
                            st = alpha_stops(m["layer"]["bg"])
                            flat = max(st) if st else 0
                            ok(f"{key} layer: CSS flat alpha 0.58-0.60", 0.58 <= flat <= 0.60, m["layer"]["bg"])
                            words = m["layer"]["words"]
                            first = min(r["y"] for k in ("en", "ko", "desc", "quote") for r in m["lines"][k]["rects"])
                            # the gradient reaches its flat alpha at (fade - 6px) or 0.82 fade, whichever is lower
                            fade = -m["layer"]["top"]
                            full_at = words["y"] - fade + max(fade - 6, 0.82 * fade)
                            ok(f"{key} layer: full alpha above the first line box", full_at <= first + 0.01, (full_at, first))
                            card = m["card"]
                            yb = int(card["y"] + card["h"] - 22)
                            edge = [1 - float(np.median(T[yb - 2:yb + 2, int(x) - 2:int(x) + 2])) for x in
                                    (card["x"] + 4, card["x"] + card["w"] / 2, card["x"] + card["w"] - 5)]
                            ok(f"{key} layer: reaches the card's bottom edge and both sides (effective >= 0.58)",
                               min(edge) >= 0.58, [round(e, 3) for e in edge])
                            clear_share = (words["y"] - fade - card["y"]) / card["h"]
                            # the old layer (L16) began max(28px, cw*0.14) above the words; the new one may begin at most
                            # 2px higher, so the picture keeps (about) the same clear part above the words
                            old_clear = (words["y"] - max(28, card["w"] * 0.14) - card["y"]) / card["h"]
                            ok(f"{key} layer: picture clear above the words not less than before (-2px)",
                               clear_share >= old_clear - 2 / card["h"], (round(clear_share, 3), round(old_clear, 3)))
                            tag = m["lines"]["tag"]
                            tbg = m["lines"]["tag"]["bg"]
                            import re
                            ta = float((re.findall(r"rgba\(0, 0, 0, ([\d.]+)\)", tbg) or [0])[0])
                            ok(f"{key} tag plate: black 0.58-0.60", 0.58 <= ta <= 0.60, tbg)
                            ok(f"{key} tag plate: every line box inside its rounded plate",
                               all(inside_round(r, tag["box"], tag["radius"]) for r in tag["rects"]), (tag["box"], tag["radius"], tag["rects"]))
                            REPORT["layer"][key] = {"cssFlat": flat, "tagPlate": ta, "clearShare": round(clear_share, 3),
                                                    "fullAlphaY": round(full_at, 1), "firstLineY": round(first, 1)}
                        for k in LINES:
                            L = m["lines"][k]
                            c = rgb(L["color"])
                            tp = px(T, L["rects"])
                            layer = 1 - float(np.median(tp))
                            res = {"color": c, "fontPx": L["fontPx"], "layer": round(layer, 3)}
                            for pic in ("bright", "dark"):
                                beh = px(arr[pic], L["rects"])
                                cr = (np.maximum(lum(np.array(c, dtype=np.float32)), lum(beh)) + 0.05) / (np.minimum(lum(np.array(c, dtype=np.float32)), lum(beh)) + 0.05)
                                res[pic] = round(float(np.percentile(cr, 2)), 2)
                            REPORT["lines"].setdefault(name, {})[f"{key} {k}"] = res
                            if name == "after":
                                need = 3.0 if L["fontPx"] >= 24 else 4.5
                                ok(f"{key} {k}: colour cream over a picture (or 24px+)", c == TOK["cream"] or L["fontPx"] >= 24, c)
                                ok(f"{key} {k}: effective layer 0.58-0.605", 0.58 <= layer <= 0.605, round(layer, 3))
                                ok(f"{key} {k}: contrast over the bright card >= {need}", res["bright"] >= need, res["bright"])
                                ok(f"{key} {k}: contrast over the dark card >= {need}", res["dark"] >= need, res["dark"])
                    pgx.close()

            # ---- 5. no CORS, 6. wide / tall
            with locked():
                for name in ("after", "before"):
                    pgx = Page(br, f"{A}/pages/{name}.html", w, h)
                    for ride in (RIDES if name == "after" else ["train"]):
                        m_same = pgx.ride(ride, pics("bright"), stub=True)
                        s_same = pgx.shot(tmp / f"same_{name}_{ride}_{sz}.png")
                        m_nc = pgx.ride(ride, pics("bright", B), stub=True)
                        s_nc = pgx.shot(tmp / f"nocors_{name}_{ride}_{sz}.png")
                        if SHOTS and name == "after":
                            shutil.copy(tmp / f"nocors_{name}_{ride}_{sz}.png", OUT / f"s7_{ride}_nocors_{sz}.png")
                        c = m_nc["card"]
                        y0, y1, x0, x1 = int(c["y"]), int(c["y"] + c["h"]), int(c["x"]), int(c["x"] + c["w"])
                        diff = float(np.abs(s_same[y0:y1, x0:x1] - s_nc[y0:y1, x0:x1]).mean())
                        faces = sorted({d["face"] for d in m_nc["draws"]})
                        rec = {"faces": faces, "meanDiffVsSameOrigin": round(diff, 2), "glAsked": m_nc["glAsked"],
                               "glAskedSameOrigin": m_same["glAsked"], "errors": pgx.errs + m_nc["errs"], "flipped": m_nc["flipped"]}
                        REPORT["nocors"][f"{name} {sz} {ride}"] = rec
                        if name == "after":
                            ok(f"{sz} {ride} nocors: both faces drawn", faces == ["back", "front"], faces)
                            ok(f"{sz} {ride} nocors: revealed face matches the same-origin picture", diff < 2.0, round(diff, 2))
                            ok(f"{sz} {ride} nocors: CSS flip (no WebGL canvas asked)", m_nc["glAsked"] == 0 and m_nc["flipped"], rec)
                            ok(f"{sz} {ride} same origin: WebGL asked (spy works)", m_same["glAsked"] >= 1, m_same["glAsked"])
                            ok(f"{sz} {ride} nocors: no page error", not rec["errors"], rec["errors"])
                    for st in ("wide", "tall"):
                        for ride in (["train", "mist"]):
                            m = pgx.ride(ride, pics(st))
                            if SHOTS and name == "after":
                                pgx.shot(OUT / f"s7_{ride}_{st}_{sz}.png")
                            REPORT["subject"].setdefault(f"{st} {sz} {ride}", {})[name] = subject_numbers(m)
                    pgx.close()
            for key, v in REPORT["subject"].items():
                if not key.endswith(tuple(f"{sz} {r}" for r in ("train", "mist"))):
                    continue
                b, a = v.get("before"), v.get("after")
                if not (a and b):
                    ok(f"{key} subject numbers", False, v)
                    continue
                ok(f"{key}: not stretched", a["aspectErr"] < 0.01, a)
                ok(f"{key}: cover, no gap", a["coverGap"] <= 1, a)
                ok(f"{key}: subject box on the canvas not less than before", a["visiblePct"] >= b["visiblePct"] - 0.1, (b, a))
                ok(f"{key}: subject box clear of the words not less than before", a["clearOfWordsPct"] >= b["clearOfWordsPct"] - 0.1, (b, a))
        br.close()
    for s in (a_srv, b_srv):
        s.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)
    (W / "check_results.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=1))
    print(f"\n{PASSES[0] + len(FAILS)} checks, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
