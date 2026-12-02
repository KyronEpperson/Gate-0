#!/usr/bin/env python3
"""Gate 0 art audit (test only; fixes nothing): what breaks when the owner's real pictures go in.

Generates plain test cards (test/art/cards.py: no scenery, a centred "subject box" on each), builds the page
from loop/L22/head (git archive of HEAD) once per picture variant by writing that copy's
assets/manifest.json and running its build.py --out, serves it on its own ports (8770-8779), and drives
every screen and state that shows an image slot at 320x568 and 390x844, reusing the driving helpers of
test/layout/audit.py (Run, sc_s7, sc_home, _s9_to; imported, not edited).

Variants (every slot gets the same kind of file):
  none      no files (the baseline: stars and text)
  bright    1200x1600 light busy card, same origin, referenced by URL   } text, dark layer and contrast are
  dark      1200x1600 dark busy card                                    } measured on these
  white     flat white  } measurement only: the same states rendered with a white and with a black picture
  black     flat black  } give, per pixel, how much of the picture reaches the screen (the dark layer)
  wide 3:1, tall 1:3, small 200px, large 3000x4000: geometry (stretch, subject crop, cover, load)
  embed     bright cards embedded in the page as data: URIs (build.py inlines the manifest)
  cors      bright cards from a second origin (other port) sending Access-Control-Allow-Origin: *
  nocors    bright cards from the second origin without CORS headers
  missing   every slot points at a file that answers 404
  slow      every slot answers after 3 s

Checks, per state and size (numbers in report.txt, crops under loop/L22/shots/crops/):
  layer      live text over a picture whose dark layer (1 - share of the picture reaching the screen,
             from the white/black renders) is outside black 40 to 60% (or absent)
  contrast   text contrast under 4.5:1 against the rendered pixels behind it (text hidden, same frame),
             2nd-percentile worst case over every pixel of the text's line boxes, on bright and dark cards;
             "control-contrast" when the text is a button, link or the ride card
  stretched / crop / cover / load / upscale: CSS slots (.g0-slot__img background) and canvas draws
             (s7 card faces, s9 share card and wallpaper, recorded by wrapping drawImage)
  card-*     s9 canvases: drawn with the arrival picture, toBlob works and the canvas is readable (not
             tainted) for same origin, embedded and CORS; without CORS: star background, no throw, not blank
  s7-*       ride card: each ride picture on the revealed face, card-back on the back
  fallback-* missing (404) and slow (3 s) files: text still shown, stars still visible, flow not delayed

The lock /tmp/gate0.lock is taken per (variant, size) unit only (fcntl), never while idle.
With --page PAGE --work DIR (used by test/art/run_art.py) every variant is cut from that built page instead (its
inlined manifest is replaced, as build.py would inline it; test/regress/pagetree.py) and everything is written
under DIR instead of loop/L22; nothing in the app folder is touched. When GATE0_LOCK_HELD is set (test/run_all.sh
holds the lock) the audit does not take the lock itself.
Usage: python3 test/art/audit.py [--sizes 320x568,390x844] [--variants a,b] [--analyze] [--fault]
                                 [--page PAGE --work DIR]
  --analyze  only re-analyse the raw records already in loop/L22/raw/
  --fault    seeded-fault proof: a copy of the page with the s3 slot's dark layer removed and the home picture
             stretched; exits 1 unless both are caught (report: loop/L22/fault/report.txt)
Exit code 0 when it ran (findings are data); 2 when a scenario could not be driven.
"""
import argparse
import base64
import fcntl
import functools
import hashlib
import http.server
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
sys.path.insert(0, str(HERE))
import cards  # noqa: E402

_spec = importlib.util.spec_from_file_location("layout_audit", APP / "test" / "layout" / "audit.py")
layout = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(layout)          # read only: Run, Stuck, sc_s7, sc_home, _s9_to
from full_flow import wrap  # noqa: E402  (on sys.path through the layout audit)
from playwright.sync_api import sync_playwright  # noqa: E402

L22 = APP / "loop" / "L22"
HEAD = L22 / "head"
WWW = L22 / "www"
SHOTS = L22 / "shots"
CROPS = SHOTS / "crops"
PX = L22 / "_px"
RAW = L22 / "raw"
LOCK = "/tmp/gate0.lock"
PAGE = None   # --page: variants cut from this built page (fragment or standalone) instead of loop/L22/head
SIZES = ["320x568", "390x844"]
SIZE_W = {"320x568": 0.85, "390x844": 1.0}
TICK_STEP = 1000
LOCK_BUDGET = 40   # seconds of work per lock hold
FRAME_MS = 100     # animation frame interval while ticking (0 = off)
LAYER_LO, LAYER_HI = 0.395, 0.605   # black 40-60%, with 0.005 measuring tolerance
GEO_ONLY = {"wide", "tall", "small", "large", "embed", "cors", "nocors"}  # no hidden-text render needed
COLLECT_JS = (HERE / "collect.js").read_text(encoding="utf-8")
SUBJ = cards.SUBJECT_FRAC
RIDES = layout.RIDES

VARIANTS = {
    "none": (None, "none"), "bright": ("bright", "same"), "dark": ("dark", "same"),
    "white": ("white", "same"), "black": ("black", "same"),
    "wide": ("wide", "same"), "tall": ("tall", "same"), "small": ("small", "same"), "large": ("large", "same"),
    "embed": ("bright", "embed"), "cors": ("bright", "cors"), "nocors": ("bright", "nocors"),
    "missing": ("bright", "missing"), "slow": ("bright", "slow"),
}
FAULT_CSS = ("<style id=\"l22-fault\">.s3 .g0-slot__scrim{display:none!important}"
             ".home .g0-slot__img{background-size:100% 100%!important}</style>")

INIT_JS = r"""(() => {
  const log = window.__g0draws = []; let seq = 0;
  const P = CanvasRenderingContext2D.prototype, orig = P.drawImage;
  P.drawImage = function (img, ...a) {
    try {
      if (img && img.tagName === 'IMG') {
        const t = this.getTransform();
        log.push({ cv: this.canvas, src: img.currentSrc || img.src, nw: img.naturalWidth, nh: img.naturalHeight,
                   a: a.map(Number), cw: this.canvas.width, ch: this.canvas.height, tf: [t.a, t.b, t.c, t.d, t.e, t.f], seq: ++seq });
      }
    } catch (e) {}
    return orig.call(this, img, ...a);
  };
})();"""
HIDE_CSS = ("*,*::before,*::after{color:transparent!important;-webkit-text-fill-color:transparent!important;"
            "caret-color:transparent!important;text-decoration-color:transparent!important}"
            "::placeholder{color:transparent!important}")
NOSHADOW_CSS = "*,*::before,*::after{text-shadow:none!important}"


# ---------------------------------------------------------------- servers (own ports, own process)
class Handler(http.server.SimpleHTTPRequestHandler):
    """/slow/<p>: 3 s delay; /cors/<p>: Access-Control-Allow-Origin: *; /nocors/<p>: plain. Missing files 404."""

    def log_message(self, *a):
        pass

    def do_GET(self):
        p = self.path.split("?")[0]
        self._cors = False
        if p.startswith("/slow/"):
            time.sleep(3)
            p = p[5:]
        if p.startswith("/cors/"):
            self._cors, p = True, p[5:]
        elif p.startswith("/nocors/"):
            p = p[7:]
        self.path = p
        super().do_GET()

    def end_headers(self):
        if getattr(self, "_cors", False):
            self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()


def start_servers():
    for a in range(8770, 8779):
        try:
            h = functools.partial(Handler, directory=str(WWW))
            s1 = http.server.ThreadingHTTPServer(("127.0.0.1", a), h)
            try:
                s2 = http.server.ThreadingHTTPServer(("127.0.0.1", a + 1), h)
            except OSError:
                s1.server_close()
                continue
            for s in (s1, s2):
                s.daemon_threads = True
                s.handle_error = lambda *a: None          # browsers drop slow/cancelled requests: not an error
                threading.Thread(target=s.serve_forever, daemon=True).start()
            return s1, s2
        except OSError:
            continue
    sys.exit("no free port pair in 8770-8779")


@contextmanager
def locked():
    if os.environ.get("GATE0_LOCK_HELD"):   # the caller (test/run_all.sh) already holds it: taking it again would block
        yield
        return
    with open(LOCK, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


# ---------------------------------------------------------------- pictures and pages
def manifest_for(variant, info, port_b):
    st, mode = VARIANTS[variant]
    imgs = {}
    for slot in cards.SLOTS:
        if mode == "none":
            imgs[slot] = None
            continue
        rel = info[st][slot][0]
        if mode == "same":
            imgs[slot] = f"art/{rel}"
        elif mode == "embed":
            imgs[slot] = "data:image/png;base64," + base64.b64encode((WWW / "art" / rel).read_bytes()).decode()
        elif mode == "cors":
            imgs[slot] = f"http://127.0.0.1:{port_b}/cors/art/{rel}"
        elif mode == "nocors":
            imgs[slot] = f"http://127.0.0.1:{port_b}/nocors/art/{rel}"
        elif mode == "missing":
            imgs[slot] = f"art/missing/{slot}.png"
        elif mode == "slow":
            imgs[slot] = f"slow/art/{rel}"
    return imgs


def build_pages(variants, info, port_b):
    """Build each variant from loop/L22/head with its own manifest (build.py --out), wrapped as a page."""
    if PAGE:
        return pages_from_page(variants, info, port_b)
    mf = HEAD / "assets" / "manifest.json"
    orig = mf.read_text(encoding="utf-8")
    sizes, stamps = {}, {}
    try:
        for v in variants:
            base_v = v[len("fault-"):] if v.startswith("fault-") else v
            m = json.loads(orig)
            m["images"] = manifest_for(base_v, info, port_b)
            mf.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
            frag = WWW / "_frag" / f"{base_v}.html"
            frag.parent.mkdir(parents=True, exist_ok=True)
            res = subprocess.run([sys.executable, str(HEAD / "build.py"), "--out", str(frag)], capture_output=True,
                                 text=True, cwd=str(HEAD))
            if res.returncode:
                sys.exit("build failed for " + v + ": " + res.stderr[-400:])
            page = wrap(frag.read_text(encoding="utf-8"))
            if v.startswith("fault-"):
                page = page.replace("</head>", FAULT_CSS + "</head>", 1)
            (WWW / f"{v}.html").write_text(page, encoding="utf-8")
            sizes[v] = len(page.encode("utf-8"))
            stamps[v] = hashlib.sha1(page.encode("utf-8")).hexdigest()[:12]
    finally:
        mf.write_text(orig, encoding="utf-8")
    return sizes, stamps


def pages_from_page(variants, info, port_b):
    """--page: each variant is the given built page with its inlined manifest's image slots replaced."""
    sys.path.insert(0, str(APP / "test" / "regress"))
    import pagetree
    text = Path(PAGE).read_text(encoding="utf-8")
    standalone = text.lstrip("\ufeff \t\r\n")[:20].lower().startswith(("<!doctype", "<html"))
    sizes, stamps = {}, {}
    WWW.mkdir(parents=True, exist_ok=True)
    for v in variants:
        base_v = v[len("fault-"):] if v.startswith("fault-") else v
        page = pagetree.set_manifest(text, images=manifest_for(base_v, info, port_b))
        page = page if standalone else wrap(page)
        if v.startswith("fault-"):
            page = page.replace("</head>", FAULT_CSS + "</head>", 1)
        (WWW / f"{v}.html").write_text(page, encoding="utf-8")
        sizes[v] = len(page.encode("utf-8"))
        stamps[v] = hashlib.sha1(page.encode("utf-8")).hexdigest()[:12]
    return sizes, stamps


def set_work(work):
    """--work: every output (pages, cards, raw records, screenshots, crops, report) under work."""
    global L22, WWW, SHOTS, CROPS, PX, RAW
    L22 = Path(work).resolve()
    WWW, SHOTS, PX, RAW = L22 / "www", L22 / "shots", L22 / "_px", L22 / "raw"
    CROPS = SHOTS / "crops"


# ---------------------------------------------------------------- driving
class _Browser:
    """Hands Run a context that has the drawImage log and records every response."""

    def __init__(self, browser, netlog):
        self.b, self.netlog = browser, netlog

    def new_context(self, **kw):
        ctx = self.b.new_context(**kw)
        ctx.add_init_script(INIT_JS)
        ctx.on("response", lambda r: self.netlog.append((r.url, r.status, time.time())))
        ctx.on("requestfailed", lambda q: self.netlog.append((q.url, "failed " + str(q.failure), time.time())))
        return ctx


class ArtRun(layout.Run):
    def __init__(self, browser, base, url, size, variant, settle, seed, netlog):
        self.variant, self.records, self.netlog = variant, [], netlog
        (SHOTS / variant).mkdir(parents=True, exist_ok=True)
        (PX / variant).mkdir(parents=True, exist_ok=True)
        super().__init__(_Browser(browser, netlog), base, url, size, SHOTS, settle, False, seed)

    def throttle(self):
        """While the fake clock is advanced, animation frames run every FRAME_MS instead of every 16 ms. The
        page's animations are time based (starfield, card reveal), so they reach the same states with fewer
        frames; each 16 ms frame of the starfield cost ~5 ms of real time. Off again at every checkpoint."""
        self.js("""(ms) => { if (window.__l22raf) return; const raf = window.requestAnimationFrame.bind(window),
          caf = window.cancelAnimationFrame.bind(window); window.__l22raf = true; window.__l22slow = true;
          window.requestAnimationFrame = cb => window.__l22slow ? -setTimeout(() => cb(performance.now()), ms) : raf(cb);
          window.cancelAnimationFrame = id => id < 0 ? clearTimeout(-id) : caf(id); }""", FRAME_MS)

    def tick(self, ms):
        if not getattr(self, "_thr", False) and FRAME_MS:
            self._thr = True
            self.throttle()
        # Fewer clock round trips than the layout runner (250 ms steps): transitions are off and run_for fires
        # every timer in order, so 1 s steps reach the same states (s7 went from ~4 s to ~2 s per ride).
        while ms > 0:
            self.page.clock.run_for(min(TICK_STEP, ms))
            ms -= TICK_STEP

    def wait_real(self, cond, limit_ms):
        t0 = time.time()
        while (time.time() - t0) * 1000 < limit_ms:
            if self.js(cond):
                return round((time.time() - t0) * 1000)
            self.tick(100)
            time.sleep(0.05)
        raise layout.Stuck(f"timed out (real {limit_ms} ms) waiting for {cond[:60]} on {self.cur()}")

    def cp(self, state, cards_=False, extra=None):
        if getattr(self, "_thr", False):
            # normal frames again for the last 100 ms before the screenshot
            self.js("() => { window.__l22slow = false; }")
            self.page.clock.run_for(100)
        self.page.wait_for_timeout(self.settle)
        slug = re.sub(r"[^a-z0-9+_-]+", "_", state.lower())
        shot = SHOTS / self.variant / f"{slug}__{self.size}.png"
        hid = PX / self.variant / f"{slug}__{self.size}.png"
        t_shot = time.time()
        self.page.screenshot(path=str(shot), animations="disabled")
        mode = VARIANTS[base(self.variant)][1]
        if base(self.variant) not in GEO_ONLY:
            css = HIDE_CSS + (NOSHADOW_CSS if self.variant.endswith(("white", "black")) else "")
            self.js("(c) => { const s = document.createElement('style'); s.id = '__l22hide'; s.textContent = c; document.head.appendChild(s); }", css)
            self.page.screenshot(path=str(hid), animations="disabled")
            self.js("() => { const s = document.getElementById('__l22hide'); if (s) s.remove(); }")
        # slow: no decode probe (it would wait 3 s per state and load the file before later states)
        rec = self.js(COLLECT_JS, {"load": mode not in ("none", "slow"), "cards": cards_})
        for k, c in (rec.get("cards") or {}).items():
            th = c.pop("thumb", None)
            if th:
                p = SHOTS / self.variant / f"{slug}__{self.size}__canvas-{k}.png"
                p.write_bytes(base64.b64decode(th.split(",", 1)[1]))
                c["thumbPath"] = str(p.relative_to(L22))
        n0, self._nseen = getattr(self, "_nseen", 0), len(self.netlog)
        rec["netBad"] = [[u, s] for u, s, _ in self.netlog[n0:] if "/art/" in u and s not in (200, 304)]  # since the last checkpoint
        rec.update(state=state, size=self.size, variant=self.variant, shot=str(shot.relative_to(L22)),
                   hid=str(hid.relative_to(L22)) if hid.is_file() and base(self.variant) not in GEO_ONLY else None,
                   errors=list(self.errors), tShot=t_shot, extra=extra or {})
        if mode == "slow":
            # was each slow file still on its way when the screenshot was taken? (response time vs shot time)
            got = {u: t for u, s, t in self.netlog if "/slow/" in u}
            rec["slowPending"] = {sl["slot"]: (sl["urlAbs"] not in got or got[sl["urlAbs"]] > t_shot)
                                  for sl in rec["slots"] if sl.get("urlAbs")}
            for d in rec["draws"]:
                rec["slowPending"].setdefault(d["slot"] or "?", False)
        if getattr(self, "_thr", False):
            self.js("() => { window.__l22slow = true; }")
        self.records.append(rec)
        print(f"  {self.variant:13} {self.size:8} {state:26} texts {len(rec['texts']):2} slots {len(rec['slots'])} "
              f"draws {len(rec['draws'])}", flush=True)
        return rec


def base(v):
    return v[len("fault-"):] if v.startswith("fault-") else v


def sc_s3(r):
    r.go("s3", wait=300)
    r.until("document.querySelector('.s3[data-s3=ready]')")
    r.tick(300)
    r.cp("s3 ready")


def sc_s8(r):
    r.go("s8", {"night": "plain", "ride": "train"}, wait=300)
    for i in (0, 3):
        r.until(f"(() => {{ const l = document.querySelectorAll('.s8-line')[{i}]; return l && parseFloat(l.style.opacity || 0) >= 0.99; }})()",
                limit=30000, step=200)
        r.cp(f"s8 loading-line-{i + 1}")


def sc_s9(r):
    r.store(profile=None, journal=[], email="")
    layout._s9_to(r, 1)
    r.until("document.querySelector('.s9-step--1 .s9-next.is-in button')", limit=15000)
    r.tick(600)
    r.cp("s9 step-1-arrival")
    r.click(".s9-step--1 .s9-next button")
    r.until("document.querySelector('.s9-step--2.is-in .s9-next.is-in button')", limit=15000)
    r.tick(2000)
    r.cp("s9 step-2-affirmation")
    for kind, label in (("share", "카드 저장·공유"), ("wallpaper", "배경화면 받기")):
        r.click(".s9-tools button", label)
        ms = r.wait_real("!!document.querySelector('.s9-preview.is-in')", 15000)
        r.tick(200)
        r.cp(f"s9 preview-{kind}", cards_=True, extra={"previewMs": ms})
        r.click(".s9-preview button", "닫기")
        r.tick(200)


def sc_s7(r, rides=None):
    """Same states as test/layout sc_s7 (face-down, then each ride revealed), fewer clock round trips."""
    rides = rides or RIDES
    for i, ride in enumerate(rides):
        r.go("s7", params={"ride": ride})
        r.tick(1400)
        if i == 0:
            r.cp("s7 face-down")
        r.click(".s7-card[role=button], [role=button]")
        r.until("(() => { const b = Array.from(document.querySelectorAll('.s7 button')).find(x => x.textContent.trim() === '탑승하기'); return b && !b.disabled; })()",
                limit=9000, step=500)
        r.tick(800)
        r.cp(f"s7 revealed-{ride}")
        r.js("() => Gate0.go('home')")
        r.tick(600)


def sc_home(r):
    r.go("home")
    r.cp("home")


SCENARIOS = [("s3", sc_s3), ("s7", sc_s7), ("s8", sc_s8), ("s9", sc_s9), ("home", sc_home)]
# --only accepts slot ids (and screen names): slot -> (scenario, ride filter for s7)
SLOT_SCENARIO = {"terminal": ("s3", None), "card-back": ("s7", ["train"]), "wormhole": ("s8", None),
                 "arrival": ("s9", None), "home": ("home", None)}
SLOT_SCENARIO.update({f"ride-{x}": ("s7", [x]) for x in RIDES})


def parse_only(text):
    """'ride-comet,home' -> {'s7': ['comet'], 'home': None}; screen names give the whole scenario."""
    out = {}
    for tok in [t for t in text.split(",") if t]:
        if tok in SLOT_SCENARIO:
            sc, rides = SLOT_SCENARIO[tok]
        elif tok in dict(SCENARIOS):
            sc, rides = tok, None
        else:
            sys.exit(f"--only: unknown slot or screen {tok!r} (slots: {', '.join(cards.SLOTS)}; screens: s3,s7,s8,s9,home)")
        if sc in out and (out[sc] is None or rides is None):
            out[sc] = None
        else:
            out[sc] = sorted(set((out.get(sc) or []) + rides), key=RIDES.index) if rides else None
    return out


def raw_name(v, size, scen, rides):
    tag = scen if not rides or (scen == "s7" and list(rides) == RIDES) else f"{scen}@{'+'.join(rides)}"
    return RAW / f"{v}__{size}__{tag}.json"




class Worker(threading.Thread):
    """Owns one Playwright instance and browser (Playwright's sync API is per thread) and runs jobs it is handed."""

    def __init__(self, base_url, settle, seed):
        super().__init__(daemon=True)
        import queue
        self.inbox, self.outbox = queue.Queue(), queue.Queue()
        self.base_url, self.settle, self.seed = base_url, settle, seed

    def run(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path="/usr/bin/google-chrome")
            while True:
                job = self.inbox.get()
                if job is None:
                    break
                v, size, name, rides = job
                net, recs, fails = [], [], []
                r = None
                t0 = time.time()
                try:
                    r = ArtRun(browser, self.base_url, f"/{v}.html", size, v, self.settle, self.seed, net)
                    fn = dict(SCENARIOS)[name]
                    fn(r, rides) if name == "s7" else fn(r)
                except layout.Stuck as e:
                    fails.append({"variant": v, "size": size, "screen": name, "error": str(e)})
                    print(f"  NOT DRIVEN {v} {size} {name}: {e}", flush=True)
                except Exception as e:  # a harness error must not stop the other jobs
                    fails.append({"variant": v, "size": size, "screen": name, "error": f"{type(e).__name__}: {str(e)[:200]}"})
                    print(f"  ERROR {v} {size} {name}: {e}", flush=True)
                finally:
                    if r:
                        recs.extend(r.records)
                        try:
                            r.close()
                        except Exception:
                            pass
                self.outbox.put((job, recs, net, fails, time.time() - t0))
            browser.close()


def run_units(units, base_url, settle, seed, only=None, resume=False, stamps=None, jobs=2):
    """Jobs are (variant, size, scenario). They run in waves of `jobs` at once (own browsers); the lock is
    held per wave only (about 5-30 s of work) and each job's records go to raw/ as soon as it ends, so a
    restart loses at most one wave (--resume). The slow variant runs alone (its checks use real time)."""
    failures = []
    only = only or {}
    timing = {"locked": 0.0, "wait": 0.0, "skipped": 0, "ran": 0}
    todo = []
    for v, size in units:
        for name, _ in SCENARIOS:
            if only and name not in only:
                continue
            rides = only.get(name) if name == "s7" else None
            out = raw_name(v, size, name, rides)
            stamp = (stamps or {}).get(v)
            if resume and out.is_file():
                try:
                    if json.loads(out.read_text()).get("stamp") == stamp:
                        timing["skipped"] += 1
                        continue
                except ValueError:
                    pass
            todo.append((v, size, name, rides))
    cost = {"s7": 4, "s9": 2, "s8": 2}
    todo.sort(key=lambda j: (base(j[0]) == "slow", -cost.get(j[2], 1)))
    waves, cur = [], []
    for j in todo:
        if base(j[0]) == "slow":
            waves.append([j])
            continue
        cur.append(j)
        if len(cur) == jobs:
            waves.append(cur)
            cur = []
    if cur:
        waves.append(cur)
    workers = [Worker(base_url, settle, seed) for _ in range(min(jobs, max(1, len(todo))))]
    for w in workers:
        w.start()
    try:
        k = 0
        while k < len(waves):
            t0 = time.time()
            with locked():                     # one hold covers waves until LOCK_BUDGET s of work (fewer hand-offs)
                t1 = time.time()
                while k < len(waves) and time.time() - t1 < LOCK_BUDGET:
                    wave = waves[k]
                    k += 1
                    tw = time.time()
                    for w, job in zip(workers, wave):
                        w.inbox.put(job)
                    results = [w.outbox.get() for w, _ in zip(workers, wave)]
                    for (v, size, name, rides), recs, net, fails, dt in results:
                        timing["ran"] += 1
                        failures += fails
                        out = raw_name(v, size, name, rides)
                        RAW.mkdir(parents=True, exist_ok=True)
                        tmp = out.with_suffix(".tmp")
                        tmp.write_text(json.dumps({"stamp": (stamps or {}).get(v), "rides": rides, "records": recs, "net": net,
                                                   "failures": fails, "jobS": round(dt, 1)}, ensure_ascii=False))
                        tmp.replace(out)                          # atomic: a restart never leaves half a file
                    print(f"[wave {k}/{len(waves)}] " + ", ".join(f"{j[0]} {j[1]} {j[2]}" for j in wave)
                          + f": {time.time() - tw:.0f} s", flush=True)
            t2 = time.time()
            timing["wait"] += t1 - t0
            timing["locked"] += t2 - t1
            print(f"[lock] held {t2 - t1:.0f} s" + (f" after waiting {t1 - t0:.0f} s" if t1 - t0 > 1 else ""), flush=True)
    finally:
        for w in workers:
            w.inbox.put(None)
        for w in workers:
            w.join(timeout=30)
    print(f"run: {timing['ran']} job(s) run, {timing['skipped']} reused (--resume); "
          f"locked work {timing['locked']:.0f} s, lock wait {timing['wait']:.0f} s", flush=True)
    return failures, timing


# ---------------------------------------------------------------- pixel helpers
_IMG = {}


def img(rel):
    if rel not in _IMG:
        if len(_IMG) > 24:
            _IMG.clear()
        _IMG[rel] = np.asarray(Image.open(L22 / rel).convert("RGB"), dtype=np.float32)
    return _IMG[rel]


def lin(c):
    c = np.asarray(c, dtype=np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lum(rgb):
    L = lin(rgb)
    return 0.2126 * L[..., 0] + 0.7152 * L[..., 1] + 0.0722 * L[..., 2]


def ratio(a, b):
    return (np.maximum(a, b) + 0.05) / (np.minimum(a, b) + 0.05)


def pixels(arr, rects):
    h, w = arr.shape[:2]
    parts = []
    for r in rects:
        x0, y0 = max(0, int(r["x"])), max(0, int(r["y"]))
        x1, y1 = min(w, int(np.ceil(r["x"] + r["w"]))), min(h, int(np.ceil(r["y"] + r["h"])))
        if x1 > x0 and y1 > y0:
            parts.append(arr[y0:y1, x0:x1].reshape(-1, arr.shape[2]) if arr.ndim == 3 else arr[y0:y1, x0:x1].reshape(-1))
    return np.concatenate(parts) if parts else None


def union(rects):
    x0 = min(r["x"] for r in rects)
    y0 = min(r["y"] for r in rects)
    return {"x": x0, "y": y0, "w": max(r["x"] + r["w"] for r in rects) - x0, "h": max(r["y"] + r["h"] for r in rects) - y0}


def crop(shot_rel, rect, tag, pad=14):
    im = Image.open(L22 / shot_rel)
    W, H = im.size
    box = (max(0, int(rect["x"] - pad)), max(0, int(rect["y"] - pad)),
           min(W, int(rect["x"] + rect["w"] + pad)), min(H, int(rect["y"] + rect["h"] + pad)))
    if box[2] - box[0] < 8 or box[3] - box[1] < 8:
        box = (0, 0, W, min(H, 160))
    CROPS.mkdir(parents=True, exist_ok=True)
    key = hashlib.md5(f"{shot_rel}{box}{tag}".encode()).hexdigest()[:8]
    p = CROPS / f"{Path(shot_rel).stem}__{tag}__{key}.png"
    if not p.is_file():
        im.crop(box).save(p)
    return str(p.relative_to(L22))


def inter(a, b):
    x0, y0 = max(a["x"], b["x"]), max(a["y"], b["y"])
    x1, y1 = min(a["x"] + a["w"], b["x"] + b["w"]), min(a["y"] + a["h"], b["y"] + b["h"])
    return {"x": x0, "y": y0, "w": max(0, x1 - x0), "h": max(0, y1 - y0)}


def area(r):
    return max(0, r["w"]) * max(0, r["h"])


# ---------------------------------------------------------------- analysis
SEV = {"card-throw": 100, "card-blank": 100, "card-tainted": 95, "card-no-art": 80, "card-not-ready": 95,
       "control-contrast": 92, "contrast": 88, "layer": 85, "load": 90, "stretched": 80,
       "fallback-text": 85, "fallback-stars": 70, "fallback-delay": 75, "fallback-blocked": 100, "page-error": 90,
       "cover": 70, "s7-no-art": 65, "crop": 55, "brand-contrast": 50, "layer-dark": 25,
       "upscale": 15, "slow-preview": 75, "cors-card": 45}
ODD = {"wide", "tall", "small", "large"}
SCREEN_OF = lambda state: state.split()[0]  # noqa: E731


class Findings:
    def __init__(self):
        self.items = []
        self.infos = []     # kind `info`: facts worth printing, never findings (not matched against the baseline)

    def info(self, rec, owner, sel, numbers):
        k = (base(rec["variant"]), rec["size"], rec["state"], sel)
        if any((i["variant"], i["size"], i["state"], i["sel"]) == k for i in self.infos):
            return
        self.infos.append({"kind": "info", "check": "info-other-loader", "variant": base(rec["variant"]), "size": rec["size"],
                           "state": rec["state"], "screen": SCREEN_OF(rec["state"]), "owner": owner, "sel": sel, "numbers": numbers})

    def add(self, check, rec, owner, sel, text, numbers, crop_rel, note=""):
        sev = SEV[check]
        v = base(rec["variant"])
        if check == "crop" and v in ODD:
            sev = 35
        self.items.append({"check": check, "sev": sev, "variant": v, "size": rec["size"], "state": rec["state"],
                           "screen": SCREEN_OF(rec["state"]), "owner": owner, "sel": sel, "text": text,
                           "numbers": numbers, "crop": crop_rel, "note": note})

    def ranked(self):
        groups = {}
        for f in self.items:
            key = (f["owner"], f["check"], f["screen"], re.sub(r"ride-[a-z]+", "ride-*", f["sel"]))
            g = groups.setdefault(key, {"owner": f["owner"], "check": f["check"], "screen": f["screen"], "sel": key[3],
                                        "text": f["text"], "note": f["note"], "sev": f["sev"], "items": []})
            g["sev"] = max(g["sev"], f["sev"])
            g["items"].append(f)
        out = []
        for g in groups.values():
            it = g["items"]
            g["worst"] = min(it, key=worst_key)
            g["variants"] = sorted({f["variant"] for f in it})
            g["sizes"] = sorted({f["size"] for f in it})
            g["states"] = sorted({f["state"] for f in it})
            g["score"] = round(g["sev"] * max(SIZE_W[s] for s in g["sizes"]) + 2 * min(len(g["states"]), 8)
                               + 2 * min(len(g["variants"]), 6), 1)
            out.append(g)
        out.sort(key=lambda g: -g["score"])
        return out


def worst_key(f):
    n = f["numbers"]
    for k in ("contrastP2", "visible", "coverGap"):
        if k in n and isinstance(n[k], (int, float)):
            return n[k] if k != "coverGap" else -n[k]
    if "layer" in n:
        return -abs(n["layer"] - 0.5)
    if "aspectError" in n:
        return -n["aspectError"]
    if "lostPct" in n:
        return -n["lostPct"]
    return 0


def owner_text(screen, t):
    cls = {c for lvl in t["classes"] for c in lvl}
    if "s7-front" in cls or "s7-back" in cls or "s7-card" in cls:
        return "src/screens/s7.css"
    return f"src/screens/{screen}.css"


def analyse_text(F, recs, roles):
    """Dark layer and contrast of every live text box over a picture (roles: bright/dark/white/black variants)."""
    idx = {(r["variant"], r["size"], r["state"]): r for r in recs}
    stats = {"boxes": 0, "over": 0, "unsynced": 0}
    for (v, size, state), rb in sorted(idx.items()):
        if v != roles["bright"]:
            continue
        rw, rk = idx.get((roles["white"], size, state)), idx.get((roles["black"], size, state))
        rd = idx.get((roles.get("dark"), size, state))
        if not rw or not rk:
            continue
        W, B = img(rw["hid"]), img(rk["hid"])
        T = (W - B).mean(axis=2) / 255.0
        hb = img(rb["hid"])
        hd = img(rd["hid"]) if rd else None
        screen = rb["screen"] or SCREEN_OF(state)
        def on_top(texts):
            # an open modal (s9 preview) covers the screen: only text inside it is on top
            if any(t.get("inModal") for t in texts):
                return [t for t in texts if t.get("inModal")]
            if any("s9-preview" in c for t in texts for lvl in t["classes"] for c in lvl):
                return [t for t in texts if any("s9-preview" in c for lvl in t["classes"] for c in lvl)]
            return texts
        rb = dict(rb, texts=on_top(rb["texts"]))
        rw = dict(rw, texts=on_top(rw["texts"]))
        wsel = [(t["sel"], round(t["rects"][0]["x"]), round(t["rects"][0]["y"])) for t in rw["texts"]]
        for i, t in enumerate(rb["texts"]):
            stats["boxes"] += 1
            key = (t["sel"], round(t["rects"][0]["x"]), round(t["rects"][0]["y"]))
            if key not in wsel and not any(k[0] == key[0] and abs(k[1] - key[1]) <= 2 and abs(k[2] - key[2]) <= 2 for k in wsel):
                stats["unsynced"] += 1
                continue
            tp = pixels(T, t["rects"])
            if tp is None:
                continue
            over = tp > 0.03
            if over.mean() < 0.2:
                continue                              # not over a picture
            stats["over"] += 1
            Tm = float(np.median(tp[over]))
            layer = round(1 - Tm, 3)
            u = union(t["rects"])
            own = owner_text(screen, t)
            label = t["control"] and "control" or "text"
            nums = {"layer": layer, "layerRange": [round(1 - float(np.percentile(tp[over], 95)), 3),
                                                   round(1 - float(np.percentile(tp[over], 5)), 3)],
                    "overPicturePct": round(100 * float(over.mean())), "fontPx": t["fontPx"], "kind": label}
            if layer < LAYER_LO:
                F.add("layer", rb, own, t["sel"], t["text"], dict(nums, rule="black 40-60%"),
                      crop(rb["shot"], u, "layer"), "no dark layer" if layer < 0.1 else "dark layer weaker than 40%")
            elif layer > LAYER_HI:
                F.add("layer-dark", rb, own, t["sel"], t["text"], dict(nums, rule="black 40-60%"),
                      crop(rb["shot"], u, "layer-dark"), "dark layer stronger than 60% (picture barely shows)")
            for which, arr, rr in (("bright", hb, rb), ("dark", hd, rd)):
                if arr is None:
                    continue
                beh = pixels(arr, t["rects"])[over]
                c, a = np.array(t["color"][:3], dtype=np.float32), float(min(1.0, t["alpha"]))
                fg = a * c + (1 - a) * beh
                cr = ratio(lum(fg), lum(beh))
                p2, mn = float(np.percentile(cr, 2)), float(cr.min())
                if p2 < 4.5:
                    worst_px = beh[int(np.argmin(cr))]
                    scrim_ok = LAYER_LO <= layer <= LAYER_HI
                    own2 = own
                    if scrim_ok and own.endswith(f"{screen}.css") and screen in ("s3", "s8", "s9", "home"):
                        own2 = "src/core/core.css"
                    F.add("control-contrast" if t["control"] else "contrast", rr, own2, t["sel"], t["text"],
                          dict(nums, picture=which, contrastP2=round(p2, 2), contrastMin=round(mn, 2),
                               color=[round(x) for x in t["color"][:3]], alpha=round(a, 2),
                               worstBehind=[int(x) for x in worst_px], shadow=t["shadow"], control=t["control"]),
                          crop(rr["shot"], u, "contrast"),
                          "inside the 40-60% rule but still under 4.5:1" if scrim_ok else "")
    return stats


def bg_render(size_s, pos_s, bw, bh, iw, ih):
    toks = size_s.split(",")[0].split()
    if toks[0] in ("cover", "contain"):
        s = max(bw / iw, bh / ih) if toks[0] == "cover" else min(bw / iw, bh / ih)
        rw, rh = iw * s, ih * s
    else:
        if len(toks) == 1:
            toks.append("auto")

        def L(t, full):
            if t.endswith("%"):
                return float(t[:-1]) / 100 * full
            if t.endswith("px"):
                return float(t[:-2])
            return None
        rw, rh = L(toks[0], bw), L(toks[1], bh)
        if rw is None and rh is None:
            rw, rh = iw, ih
        elif rw is None:
            rw = iw * rh / ih
        elif rh is None:
            rh = ih * rw / iw
    pt = pos_s.split(",")[0].split()

    def P(t, free):
        if t.endswith("%"):
            return float(t[:-1]) / 100 * free
        if t.endswith("px"):
            return float(t[:-2])
        return {"left": 0, "top": 0, "center": free / 2, "right": free, "bottom": free}.get(t, free / 2)
    x = P(pt[0], bw - rw) if pt else (bw - rw) / 2
    y = P(pt[1], bh - rh) if len(pt) > 1 else (bh - rh) / 2
    return x, y, rw, rh


def geometry_checks(F, rec, info, net_ok, stats):
    v = base(rec["variant"])
    st, mode = VARIANTS[v]
    if mode in ("none",):
        return
    expect_load = mode not in ("missing",)
    vw, vh = rec["vw"], rec["vh"]
    view = {"x": 0, "y": 0, "w": vw, "h": vh}
    screen = rec["screen"] or SCREEN_OF(rec["state"])
    # L28b: a failed request for a picture, seen since the last checkpoint. The core slot layer removes itself when
    # its file fails, so the failure is not always on screen as a slot. Judged per URL over the whole run: if the
    # same URL also loaded fine (the slot's own plain load), the failed request belonged to another loader (s9's CORS
    # load for its share card) and is an `info` row; if it never loaded, it is a `load` finding.
    if expect_load and mode != "slow":
        for u, st_ in rec.get("netBad") or []:
            stem = re.sub(r"\.[A-Za-z0-9]+$", "", u.split("?")[0].rsplit("/", 1)[-1])
            sel = f"{stem} slot"
            if any(x in (200, 304) for x in (net_ok.get(u) or [])):
                F.info(rec, "src/core/core.js", sel, {"otherLoaderFailed": st_, "url": u, "slotLoaded": True,
                       "note": "failed request to a slot URL by a different loader (a CORS canvas load: s9 share card, s7 card); the slot's own load succeeded"})
            elif not any(f["check"] == "load" and f["state"] == rec["state"] and f["size"] == rec["size"]
                         and f["variant"] == v and f["sel"] == sel for f in F.items):
                F.add("load", rec, "src/core/core.js", sel, "", {"status": st_, "decoded": None, "url": u, "slotLayer": "absent"},
                      crop(rec["shot"], view, "load"))
    for s in rec["slots"]:
        if s["opacity"] < 0.05:
            continue
        stats["slots"] += 1
        iw, ih = info[st][s["slot"]][1:]
        ok = s["loaded"]
        seen = ["data"] if s["isData"] else (net_ok.get(s["urlAbs"]) or [None])
        good = [x for x in seen if x in ("data", 200, 304)]
        status = good[0] if good else seen[-1]
        # L28b: the slot is judged by its own outcome: the layer's data-g0-slot, the decoded size of the plain
        # (non-CORS) load, and a successful response for its URL. A failed request to the same URL that some
        # other loader made (s9's private CORS load for the share card on a host without CORS headers) is not
        # the slot's failure: it is reported as an `info` row (never new, never fails the run).
        own_state = s.get("g0slot")
        if expect_load and mode != "slow" and (ok is False or own_state not in (None, "loaded") or not good):
            if any(f["check"] == "load" and f["state"] == rec["state"] and f["size"] == rec["size"] and f["variant"] == v
                   and f["sel"] == f"{s['slot']} slot" for f in F.items):
                continue        # the same slot already reported from its failed request above
            F.add("load", rec, "src/core/core.js", f"{s['slot']} slot", "", {"status": status, "decoded": ok, "url": s["url"]},
                  crop(rec["shot"], view, "load"))
            continue
        if ok and list(ok) != [iw, ih]:
            iw, ih = ok
        box = {"x": s["img"]["x"], "y": s["img"]["y"], "w": s["img"]["w"], "h": s["img"]["h"]}
        sx = box["w"] / s["ow"] if s["ow"] else 1
        sy = box["h"] / s["oh"] if s["oh"] else 1
        x, y, rw, rh = bg_render(s["size"], s["pos"], s["ow"], s["oh"], iw, ih)
        pic = {"x": box["x"] + x * sx, "y": box["y"] + y * sy, "w": rw * sx, "h": rh * sy}
        aspect_err = abs((pic["w"] / iw) / (pic["h"] / ih) - 1)
        frame = inter(inter(s["section"], view), s["layer"])
        own = "src/core/core.css"
        if aspect_err > 0.01:
            F.add("stretched", rec, own if s["size"] in ("cover", "contain") else f"src/screens/{screen}.css",
                  f"{s['slot']} slot (.g0-slot__img)", "",
                  {"aspectError": round(aspect_err, 3), "picture": [iw, ih], "drawn": [round(pic["w"]), round(pic["h"])],
                   "backgroundSize": s["size"]}, crop(rec["shot"], view, "stretched"))
        need = inter(box, frame)
        gap = max(pic["x"] - need["x"], pic["y"] - need["y"], (need["x"] + need["w"]) - (pic["x"] + pic["w"]),
                  (need["y"] + need["h"]) - (pic["y"] + pic["h"]), 0)
        lgap = max(s["layer"]["x"] - frame["x"], 0, (frame["x"] + frame["w"]) - (s["layer"]["x"] + s["layer"]["w"]))
        if gap > 1 or area(inter(s["layer"], view)) < 0.98 * area(inter(s["section"], view)):
            F.add("cover", rec, own, f"{s['slot']} slot", "", {"coverGap": round(max(gap, lgap), 1),
                                                                "picture": [round(pic["x"]), round(pic["y"]), round(pic["w"]), round(pic["h"])],
                                                                "box": [round(need["x"]), round(need["y"]), round(need["w"]), round(need["h"])]},
                  crop(rec["shot"], view, "cover"))
        subj = {"x": pic["x"] + pic["w"] * (1 - SUBJ) / 2, "y": pic["y"] + pic["h"] * (1 - SUBJ) / 2,
                "w": pic["w"] * SUBJ, "h": pic["h"] * SUBJ}
        vis = area(inter(subj, need)) / area(subj)
        if vis < 0.9:
            F.add("crop", rec, own, f"{s['slot']} slot", "", {"visible": round(vis, 3), "lostPct": round(100 * (1 - vis), 1),
                                                              "picture": [iw, ih], "screen": [vw, vh], "fit": s["size"]},
                  crop(rec["shot"], view, "crop"), "subject box cut by the cover fit")
        up = 2 * pic["w"] / iw
        if up > 2.0:
            F.add("upscale", rec, own, f"{s['slot']} slot", "", {"devicePxPerPicturePx@dpr2": round(up, 2), "picture": [iw, ih]},
                  crop(rec["shot"], view, "upscale"), "picture smaller than the screen: blurry")


def draw_geometry(d):
    a, nw, nh = d["a"], d["nw"], d["nh"]
    if len(a) == 2:
        sx0, sy0, sw, sh, dx, dy, dw, dh = 0, 0, nw, nh, a[0], a[1], nw, nh
    elif len(a) == 4:
        sx0, sy0, sw, sh, (dx, dy, dw, dh) = 0, 0, nw, nh, a
    else:
        sx0, sy0, sw, sh, dx, dy, dw, dh = a[:8]
    tf = d["tf"]
    dx, dy, dw, dh = tf[0] * dx + tf[4], tf[3] * dy + tf[5], tf[0] * dw, tf[3] * dh
    kx, ky = dw / sw, dh / sh
    aspect_err = abs(kx / ky - 1)
    canvas = {"x": 0, "y": 0, "w": d["cw"], "h": d["ch"]}
    pic = {"x": dx - sx0 * kx, "y": dy - sy0 * ky, "w": nw * kx, "h": nh * ky}
    subj = {"x": pic["x"] + pic["w"] * (1 - SUBJ) / 2, "y": pic["y"] + pic["h"] * (1 - SUBJ) / 2,
            "w": pic["w"] * SUBJ, "h": pic["h"] * SUBJ}
    dest = inter({"x": dx, "y": dy, "w": dw, "h": dh}, canvas)
    vis = area(inter(subj, dest)) / area(subj) if area(subj) else 0
    gap = max(dest["x"], dest["y"], d["cw"] - (dest["x"] + dest["w"]), d["ch"] - (dest["y"] + dest["h"]), 0)
    return aspect_err, vis, gap, kx


def canvas_checks(F, rec, stats):
    v = base(rec["variant"])
    st, mode = VARIANTS[v]
    if mode == "none":
        return
    last = {}
    for d in rec["draws"]:
        if d["role"] in last and last[d["role"]]["seq"] > d["seq"]:
            continue
        last[d["role"]] = d
    screen = SCREEN_OF(rec["state"])
    view = {"x": 0, "y": 0, "w": rec["vw"], "h": rec["vh"]}
    for role, d in last.items():
        stats["draws"] += 1
        aspect_err, vis, gap, k = draw_geometry(d)
        own = "src/screens/s7.js" if role.startswith("s7") else "src/screens/s9.js"
        tag = f"{role} canvas ({d['slot']})"
        if aspect_err > 0.01:
            F.add("stretched", rec, own, tag, "", {"aspectError": round(aspect_err, 3), "picture": [d["nw"], d["nh"]], "args": d["a"]},
                  crop(rec["shot"], view, "stretched"))
        if gap > 1:
            F.add("cover", rec, own, tag, "", {"coverGap": round(gap, 1), "canvas": [d["cw"], d["ch"]], "args": [round(x) for x in d["a"]]},
                  crop(rec["shot"], view, "cover"))
        if vis < 0.9:
            F.add("crop", rec, own, tag, "", {"visible": round(vis, 3), "lostPct": round(100 * (1 - vis), 1),
                                               "picture": [d["nw"], d["nh"]], "canvas": [d["cw"], d["ch"]]},
                  crop(rec["shot"], view, "crop"), "subject box cut by the cover fit")
    if screen == "s7":
        loads = mode in ("same", "embed", "cors") or (mode == "slow" and False)
        ride = rec["state"].split("revealed-")[-1] if "revealed-" in rec["state"] else None
        want = {"s7-back": "card-back"}
        if ride:
            want["s7-front"] = f"ride-{ride}"
        for role, slot in want.items():
            got = last.get(role)
            if loads and (not got or got["slot"] != slot):
                F.add("s7-no-art", rec, "src/screens/s7.js", f"{role} canvas", "",
                      {"expected": slot, "drawn": got and got["slot"]}, crop(rec["shot"], view, "s7-no-art"))
            if mode == "nocors" and not got:
                F.add("cors-card", rec, "src/screens/s7.js", f"{role} canvas", "",
                      {"expected": slot, "drawn": None, "why": "img.crossOrigin='anonymous' on a server without CORS headers"},
                      crop(rec["shot"], view, "cors-card"),
                      "ride card shows the star pattern instead of her picture when files are on another origin without CORS")


def card_checks(F, rec, stats):
    if "cards" not in rec or not rec["cards"]:
        return
    v = base(rec["variant"])
    st, mode = VARIANTS[v]
    kind = rec["state"].split("preview-")[-1]
    c = rec["cards"].get(kind) or {}
    stats["cards"] += 1
    view = {"x": 0, "y": 0, "w": rec["vw"], "h": rec["vh"]}
    shot = crop(rec["shot"], view, "card")
    own = "src/screens/s9.js"
    tag = f"{kind} canvas"
    errs = rec.get("errors") or []
    if errs:
        F.add("card-throw", rec, own, tag, "", {"pageErrors": errs[:3]}, shot)
    if not c.get("ready"):
        F.add("card-not-ready", rec, own, tag, "", {"ready": False}, shot)
        return
    if c.get("tainted"):
        F.add("card-tainted", rec, own, tag, "", {"err": c.get("err")}, shot)
        return
    if not c.get("blob"):
        F.add("card-blank", rec, own, tag, "", {"blob": c.get("blob"), "why": "toBlob gave nothing"}, shot)
    drawn = any(d["role"] == f"s9-{kind}" and d["slot"] == "arrival" for d in rec["draws"])
    expect_art = mode in ("same", "embed", "cors", "slow")
    if expect_art and not drawn:
        F.add("card-no-art", rec, own, tag, "", {"drawnWithArrival": False, "mode": mode}, shot)
    if not expect_art:
        if drawn:
            F.add("card-no-art", rec, own, tag, "", {"drawnWithArrival": True, "mode": mode, "why": "expected the star fallback"}, shot)
        if c.get("stdL", 0) < 3 or c.get("brightFrac", 0) < 0.0005 or c.get("nearBgFrac", 0) < 0.3:
            F.add("card-blank", rec, own, tag, "", {k: round(c.get(k, 0), 4) for k in ("stdL", "brightFrac", "nearBgFrac")}
                  | {"why": "no star background"}, shot)
    b = c.get("brand") or {}
    if expect_art and st == "bright" and b.get("contrastP98", 99) < 4.5:
        F.add("brand-contrast", rec, own, f"{kind} canvas brand mark", "GATE 0 mark (--text2 at 85%) on the 50% scrim",
              {"contrastP98": round(b["contrastP98"], 2), "behindP98": b.get("behindP98")}, c.get("thumbPath") or shot)
    ms = (rec.get("extra") or {}).get("previewMs")
    if mode == "slow" and ms and ms > 2500:
        F.add("slow-preview", rec, own, tag, "", {"tapToPreviewMs": ms}, shot, "the preview waits for the arrival file")


def star_count(arr, texts):
    L = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    return int((L > 70).sum())


def fallback_checks(F, recs, failures, stats):
    idx = {(r["variant"], r["size"], r["state"]): r for r in recs}
    for (v, size, state), r in sorted(idx.items()):
        if v not in ("missing", "slow"):
            continue
        n = idx.get(("none", size, state))
        view = {"x": 0, "y": 0, "w": r["vw"], "h": r["vh"]}
        if not n:
            continue
        stats["fallback"] += 1
        screen = SCREEN_OF(state)
        if v == "slow":
            pend = dict(r.get("slowPending") or {})
            if screen == "s7":                    # canvas faces: a slot not drawn yet means its file had not arrived
                drawn = {d["slot"] for d in r["draws"]}
                want = ["card-back"] + ([f"ride-{state.split('revealed-')[1]}"] if "revealed-" in state else [])
                for sl in want:
                    pend[sl] = sl not in drawn
            stats.setdefault("slowStates", []).append(f"{state} @ {size}: " + (", ".join(
                f"{k} {'pending' if x else 'arrived'}" for k, x in sorted(pend.items())) or "no slot on screen"))
        tv = [t for t in r["texts"] if t["alpha"] > 0.3]
        tn = [t for t in n["texts"] if t["alpha"] > 0.3]
        if len(tv) < len(tn):
            F.add("fallback-text", r, f"src/screens/{screen}.js", "live text", "",
                  {"textBoxes": len(tv), "withoutPictures": len(tn)}, crop(r["shot"], view, "fallback-text"))
        cs, cn = star_count(img(r["hid"]), r["texts"]), star_count(img(n["hid"]), n["texts"])
        if cn >= 30 and cs < 0.3 * cn:
            if screen == "s3":
                own, why = "src/screens/s3.js", ("s3.js switches the stars off 900 ms after mount whenever the slot has a URL, "
                                                 "whether or not the file loads")
            else:
                own, why = "src/core/core.js", "the slot's dark layer stays over the stars when the file fails or is still loading"
            F.add("fallback-stars", r, own, "star background", why,
                  {"starPixels": cs, "withoutPictures": cn, "pct": round(100 * cs / cn)},
                  crop(r["shot"], view, "fallback-stars"),
                  "stars dimmed or switched off while the picture is missing" if v == "missing" else "stars hidden while the picture loads")
        # (s9 previews: wait_real advances the fake clock itself while waiting, so the real-time wait is the
        # measure there: slow-preview)
        if abs(r["now"] - n["now"]) > 1000 and not (r.get("extra") or {}).get("previewMs"):
            F.add("fallback-delay", r, f"src/screens/{screen}.js", "flow timing", "",
                  {"clockMs": r["now"] - n["now"]}, crop(r["shot"], view, "fallback-delay"))
        errs = r.get("errors") or []
        if errs:
            F.add("page-error", r, f"src/screens/{screen}.js", "page error", "", {"errors": errs[:3]}, crop(r["shot"], view, "error"))
    for f in failures:
        if f["variant"] in ("missing", "slow", "nocors"):
            r = {"variant": f["variant"], "size": f["size"], "state": f["screen"] + " (not driven)"}
            F.add("fallback-blocked", r, f"src/screens/{f['screen']}.js", "flow", "", {"error": f["error"]}, "")


def analyse(roles=None, out_dir=None, variants=None, sizes=SIZES, page_sizes=None, stamps=None, timing=None):
    roles = roles or {"bright": "bright", "dark": "dark", "white": "white", "black": "black"}
    out_dir = out_dir or L22
    info = cards.generate(WWW / "art")
    recs, failures, nets = {}, {}, {}
    stale = []
    for f in sorted(RAW.glob("*.json"), key=lambda p: p.stat().st_mtime):    # newest last: it wins per state
        parts = f.stem.split("__")
        if len(parts) != 3:
            continue                                                        # old layout (one file per unit)
        v, size, tag = parts
        if variants and v not in variants:
            continue
        if size not in sizes:
            continue
        try:
            d = json.loads(f.read_text())
        except ValueError:
            continue
        if stamps is not None and d.get("stamp") != stamps.get(v):
            stale.append(f.name)
            continue
        for r in d["records"]:
            recs[(r["variant"], r["size"], r["state"])] = r
        failures[(v, size, tag.split("@")[0])] = d["failures"]
        for u, s, _ in d["net"]:       # every response of a URL: more than one loader can ask for the same file
            lst = nets.setdefault((v, size), {}).setdefault(u, [])
            if s not in lst:
                lst.append(s)
    recs = list(recs.values())
    failures = [x for fl in failures.values() for x in fl]
    if stale:
        print(f"analysis: ignored {len(stale)} raw file(s) from an older page build", flush=True)
    if CROPS.is_dir() and out_dir == L22:
        for p in CROPS.glob("*.png"):
            p.unlink()
    F = Findings()
    stats = {"slots": 0, "draws": 0, "cards": 0, "fallback": 0}
    tstats = analyse_text(F, recs, roles)
    for r in recs:
        if r["variant"] in (roles["white"], roles["black"]):
            continue
        geometry_checks(F, r, info, nets.get((r["variant"], r["size"]), {}), stats)
        canvas_checks(F, r, stats)
        card_checks(F, r, stats)
        if r.get("errors") and base(r["variant"]) not in ("missing", "slow") and not r["state"].startswith("s9 preview"):
            F.add("page-error", r, f"src/screens/{SCREEN_OF(r['state'])}.js", "page error", "", {"errors": r["errors"][:3]}, "")
    fallback_checks(F, recs, failures, stats)
    groups = F.ranked()
    stats["staleRaw"] = stale
    stats["infos"] = F.infos
    write_report(out_dir, groups, recs, failures, tstats, stats, page_sizes, timing)
    return groups, recs, failures


def where(g):
    by = {}
    for f in g["items"]:
        by.setdefault((f["variant"], f["state"]), set()).add(f["size"].split("x")[0])
    parts = [f"{v}: {s} @ {','.join(sorted(z))}" for (v, s), z in sorted(by.items())]
    return "; ".join(parts[:5]) + (f"; (+{len(parts) - 5} more)" if len(parts) > 5 else "")


def write_report(out_dir, groups, recs, failures, tstats, stats, page_sizes, timing=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    js = {"groups": [{k: v for k, v in g.items() if k != "items"} | {"n": len(g["items"])} for g in groups],
          "failures": failures, "text": tstats, "stats": stats, "pageSizes": page_sizes, "head": head_commit(),
          "staleRaw": stats.get("staleRaw", []), "timing": timing, "info": stats.get("infos", []),
          "coverage": sorted({(r["variant"], r["state"], r["size"], r["shot"]) for r in recs}),
          "findings": [{k: f[k] for k in ("check", "variant", "size", "state", "screen", "owner", "sel", "text", "numbers")}
                       for g in groups for f in g["items"]]}
    (out_dir / "report.json").write_text(json.dumps(js, ensure_ascii=False, indent=1, default=str))
    t = timing or {}
    L = [f"Gate 0 art audit  (loop/L22/head = commit {head_commit()})  {time.strftime('%Y-%m-%d %H:%M')}",
         f"this invocation: {t.get('ran', 0)} scenario run(s), {t.get('skipped', 0)} reused; locked work {t.get('locked', 0):.0f} s, "
         f"lock wait {t.get('wait', 0):.0f} s, wall {t.get('wallS', 0)} s",
         f"states measured: {len(recs)} over {len({r['variant'] for r in recs})} variants x sizes "
         f"{', '.join(sorted({r['size'] for r in recs}))}; scenarios not driven: {len(failures)}",
         f"text boxes checked: {tstats['boxes']}, over a picture: {tstats['over']}, not matched across renders: {tstats['unsynced']}; "
         f"CSS slots measured: {stats['slots']}; canvas draws: {stats['draws']}; s9 canvases: {stats['cards']}; "
         f"fallback states: {stats['fallback']}",
         "Score = severity x size weight (320: 0.85) + spread over states and variants. Owner = file likely to need the fix.",
         "Contrast = 2nd-percentile worst pixel behind the text (text hidden, same frame); layer = 1 - share of the picture "
         "that reaches the screen (white vs black picture renders).", ""]
    if page_sizes:
        L.append("page sizes: " + ", ".join(f"{k} {v / 1024:.0f} KB" for k, v in page_sizes.items()))
        L.append("")
    for f in failures:
        L.append(f"NOT DRIVEN: {f['variant']} {f['size']} {f['screen']}: {f['error']}")
    L.append("== ranked findings")
    for i, g in enumerate(groups, 1):
        g["rank"] = i
        w = g["worst"]
        L.append(f" {i:3}. score {g['score']:5}  [{g['check']}] {g['screen']}  {g['sel']}  -> fix in {g['owner']}")
        if g["text"]:
            L.append(f"      text: \"{g['text']}\"")
        if g["note"]:
            L.append(f"      note: {g['note']}")
        L.append(f"      worst: {w['variant']} {w['state']} @ {w['size']}: {json.dumps(w['numbers'], ensure_ascii=False)}")
        L.append(f"      where ({len(g['items'])} findings; variants {', '.join(g['variants'])}; sizes {', '.join(g['sizes'])}): {where(g)}")
        if w["crop"]:
            L.append(f"      crop: loop/L22/{w['crop']}")
    L.append("")
    L.append("== info (not findings; never new, never fail the run)")
    for i in stats.get("infos", []):
        L.append(f"   [info] {i['variant']} {i['state']} @ {i['size']} {i['sel']}: {json.dumps(i['numbers'], ensure_ascii=False, default=str)}")
    L.append("")
    L.append("== by screen file")
    for scr in ("s3", "s7", "s8", "s9", "home"):
        gs = [g for g in groups if g["screen"] == scr]
        L.append(f"-- src/screens/{scr}.*  ({len(gs)} issues)")
        for g in gs:
            L.append(f"   #{g['rank']:<3} [{g['check']}] {g['sel']} ({g['owner']}): {json.dumps(g['worst']['numbers'], ensure_ascii=False)[:160]}")
    L.append("")
    L.append("== pass evidence: s9 canvases (variant size kind: arrival drawn / readable / toBlob bytes)")
    for r in sorted(recs, key=lambda r: (r["variant"], r["size"], r["state"])):
        if r["state"].startswith("s9 preview-") and r.get("cards"):
            k = r["state"].split("preview-")[1]
            c = r["cards"].get(k) or {}
            drawn = any(d["role"] == f"s9-{k}" and d["slot"] == "arrival" for d in r["draws"])
            L.append(f"   {r['variant']:9} {r['size']:8} {k:9} arrival {'drawn' if drawn else 'NOT drawn (stars)'}; "
                     f"{'TAINTED' if c.get('tainted') else 'readable' if c.get('ready') else 'not ready'}; "
                     f"blob {c.get('blob')} B; errors {len(r.get('errors') or [])}")
    L.append("== pass evidence: s7 card (variant size state: back slot / front slot drawn)")
    for r in sorted(recs, key=lambda r: (r["variant"], r["size"], r["state"])):
        if r["state"].startswith("s7 ") and base(r["variant"]) not in ("white", "black"):
            last = {}
            for d in r["draws"]:
                if d["role"] not in last or d["seq"] > last[d["role"]]["seq"]:
                    last[d["role"]] = d
            L.append(f"   {r['variant']:9} {r['size']:8} {r['state']:22} back {(last.get('s7-back') or {}).get('slot')}; "
                     f"front {(last.get('s7-front') or {}).get('slot')}")
    L.append("")
    if stats.get("slowStates"):
        L.append("== slow (3 s) files: was each file still loading when the screenshot was taken?")
        L += [f"   {x}" for x in stats["slowStates"]]
        L.append("")
    L.append("== coverage (variant, state, size -> screenshot)")
    for v, s, z, shot in js["coverage"]:
        L.append(f"  {v:9} {s:26} {z:8} loop/L22/{shot}")
    (out_dir / "report.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"report: {out_dir / 'report.txt'}  ({len(groups)} issues)")


# ---------------------------------------------------------------- main
def prepare(variants):
    WWW.mkdir(parents=True, exist_ok=True)
    info = cards.generate(WWW / "art")
    return info


def refresh_head():
    """loop/L22/head = src, build.py and assets of the last commit (other workers' uncommitted edits stay out)."""
    import shutil
    if HEAD.exists():
        shutil.rmtree(HEAD)
    HEAD.mkdir(parents=True)
    arc = subprocess.run(["git", "archive", "HEAD", "src", "build.py", "assets"], cwd=str(APP), capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(HEAD)], input=arc.stdout, check=True)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(APP), capture_output=True, text=True).stdout.strip()
    (HEAD / ".commit").write_text(commit + "\n")
    print(f"head refreshed from {commit}", flush=True)


def head_commit():
    if PAGE:
        return "page " + str(PAGE)
    p = HEAD / ".commit"
    return p.read_text().strip() if p.is_file() else "unknown"


def serve_and_run(variants, sizes, settle, seed, only, resume, jobs=2):
    info = prepare(variants)
    s1, s2 = start_servers()
    base_url = f"http://127.0.0.1:{s1.server_address[1]}"
    try:
        psz, stamps = build_pages(variants, info, s2.server_address[1])
        failures, timing = run_units([(v, z) for v in variants for z in sizes], base_url, settle, seed, only, resume, stamps, jobs)
    finally:
        for s in (s1, s2):
            s.shutdown()
            s.server_close()
    return psz, stamps, failures, timing


def main():
    ap = argparse.ArgumentParser(description="Gate 0 art audit (test only)")
    ap.add_argument("--sizes", default=",".join(SIZES))
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--only", default="", help="slots (terminal, ride-train, ..., card-back, wormhole, arrival, home) "
                                               "or screens (s3,s7,s8,s9,home); comma separated")
    ap.add_argument("--settle", type=int, default=250)
    ap.add_argument("--seed", type=int, default=20261112)
    ap.add_argument("--analyze", action="store_true", help="only re-analyse loop/L22/raw/")
    ap.add_argument("--fault", action="store_true")
    ap.add_argument("--resume", action="store_true", help="reuse scenarios already in raw/ for the same page build")
    ap.add_argument("--jobs", type=int, default=2, help="scenarios run side by side (own browsers)")
    ap.add_argument("--refresh-head", action="store_true", help="re-extract loop/L22/head from the last commit first")
    ap.add_argument("--page", default=None, help="cut every variant from this built page (no loop/L22/head)")
    ap.add_argument("--work", default=None, help="write everything here instead of loop/L22")
    a = ap.parse_args()
    t0 = time.time()
    global PAGE
    if a.work:
        set_work(a.work)
    if a.page:
        PAGE = str(Path(a.page).resolve())
    if a.refresh_head:
        refresh_head()
    sizes = [s for s in a.sizes.split(",") if s]
    only = parse_only(a.only)
    if not PAGE and not (HEAD / "build.py").is_file():
        sys.exit("loop/L22/head missing: run with --refresh-head")
    if a.fault:
        return fault_proof(a)
    variants = [v for v in a.variants.split(",") if v]
    bad = [v for v in variants if v not in VARIANTS]
    if bad:
        sys.exit(f"unknown variant(s) {bad}; known: {', '.join(VARIANTS)}")
    timing = None
    if not a.analyze:
        psz, stamps, failures, timing = serve_and_run(variants, sizes, a.settle, a.seed, only, a.resume, a.jobs)
        (L22 / "timing.json").write_text(json.dumps(timing))
        old = json.loads((L22 / "stamps.json").read_text()) if (L22 / "stamps.json").is_file() else {}
        (L22 / "stamps.json").write_text(json.dumps(old | stamps | {"_head": head_commit()}))
        oldp = json.loads((L22 / "page_sizes.json").read_text()) if (L22 / "page_sizes.json").is_file() else {}
        (L22 / "page_sizes.json").write_text(json.dumps(oldp | psz))
    stamps = json.loads((L22 / "stamps.json").read_text()) if (L22 / "stamps.json").is_file() else None
    psz = json.loads((L22 / "page_sizes.json").read_text()) if (L22 / "page_sizes.json").is_file() else None
    if timing is None and (L22 / "timing.json").is_file():
        timing = json.loads((L22 / "timing.json").read_text()) | {"note": "last run"}
    timing = (timing or {}) | {"wallS": round(time.time() - t0)}
    groups, recs, failures = analyse(page_sizes=psz, stamps=stamps, timing=timing)
    print(f"total {time.time() - t0:.0f} s", flush=True)
    return 2 if failures else 0


def fault_proof(a):
    """Seeded fault: a copy of the page with the s3 slot's dark layer removed and the home picture stretched
    (FAULT_CSS); both must be caught, and the fault CSS must really have hit both elements."""
    global RAW, CROPS
    variants = ["fault-bright", "fault-white", "fault-black"]
    RAW = L22 / "fault" / "raw"
    CROPS = L22 / "fault" / "crops"
    for f in list(RAW.glob("*.json")) + list(CROPS.glob("*.png")):
        f.unlink()
    psz, stamps, failures, timing = serve_and_run(variants, ["390x844"], a.settle, a.seed, {"s3": None, "home": None}, False)
    groups, recs, failures = analyse({"bright": "fault-bright", "white": "fault-white", "black": "fault-black"},
                                     out_dir=L22 / "fault", sizes=["390x844"], stamps=stamps, timing=timing)
    hit_s3 = [s["scrim"] and s["scrim"]["opacity"] for r in recs if r["state"] == "s3 ready" for s in r["slots"]]
    hit_home = [s["size"] for r in recs if r["state"] == "home" for s in r["slots"]]
    applied = bool(hit_s3) and all(x == 0 for x in hit_s3) and bool(hit_home) and all(x == "100% 100%" for x in hit_home)
    layer = [g for g in groups if g["check"] == "layer" and g["screen"] == "s3"]
    stretch = [g for g in groups if g["check"] == "stretched" and g["screen"] == "home"]
    print(f"fault CSS applied: s3 scrim opacity {hit_s3}, home background-size {hit_home}")
    print(f"seeded fault: s3 layer findings {len(layer)}"
          + (f" (worst layer {layer[0]['worst']['numbers']['layer']})" if layer else "")
          + f"; home stretched findings {len(stretch)}"
          + (f" (aspect error {stretch[0]['worst']['numbers']['aspectError']})" if stretch else ""))
    ok = applied and bool(layer) and bool(stretch) and not failures
    (L22 / "fault" / "verdict.json").write_text(json.dumps({"applied": applied, "s3Layer": len(layer), "homeStretched": len(stretch),
                                                           "failures": failures, "ok": ok}))
    print("SEEDED FAULT " + ("CAUGHT" if ok else "MISSED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
