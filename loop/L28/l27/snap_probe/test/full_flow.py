#!/usr/bin/env python3
"""Full-flow check: builds the app, then drives the whole thing in headless Chrome at 390x844.

Path: first load (S1) -> night 1 plain (first visit: S6 appears, skipped) -> home -> night 2 hopeful
-> reload (S1 again, returning visitor) -> night 3 heavy -> home -> night 4 wish (no profile: S6 appears,
filled and saved) -> home -> My Universe -> home -> profile.
Runs twice: Three.js blocked; Three.js blocked + prefers-reduced-motion. Google Fonts blocked too.
The page clock is frozen at 2026-11-12 22:00 and advanced in steps, so the 22-34 s wormhole costs no
real time.

Asserts: S1 is the first screen and shows only stars, the monologue and 건너뛰기; no script errors; no
horizontal scroll on any screen; a skipped S6 does not come back that night; the journal gains exactly
one entry per night with the documented schema. A screen that is not registered (core placeholder)
is reported as a gap, not a failure.
Math.random is replaced, before any app script runs, by a seeded generator with one stream per call
site (the caller's line:column, found from the stack). Ride, greeting, affirmation and action picks then
repeat run to run for the same build and seed, however many frames the animated effects draw from their
own call sites. Line positions differ between the normal and the --min build, so the same seed draws
differently in the two builds. The stream continues across the mid-run reload: each page load in the tab
gets its own derived seed (load 0 uses the seed itself, load k uses "seed:k"; the load count is kept in
sessionStorage), so nights 3 and 4 do not repeat the draws of nights 1 and 2. The ride and greeting
drawn each night are printed ("draws:" note).

Usage: python3 test/full_flow.py [--page PATH] [--seed N] [--shots DIR]
  (no --page)   build dist/index.html with build.py and drive it, as always
  --page PATH   drive an already-built page instead of building: a fragment (as build.py writes it; it is
                wrapped exactly like dist/index.html) or a standalone page (starts with <!doctype or
                <html; served as it is). Served from memory beside PATH, so relative files resolve from
                PATH's folder; test/full_flow_page.html is not written.
  --seed N      seed for Math.random (default 20261112)
  --shots DIR   screenshot folder (default test/full_flow_shots/; its PNGs are deleted first)
"""
import functools
import http.server
import json
import re
import subprocess
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parent.parent
SHOTS = APP / "test" / "full_flow_shots"
PREVIEW = APP / "test" / "full_flow_page.html"
CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
FROZEN = "2026-11-12T22:00:00"
TODAY = "2026-11-12"
SCHEMA = {"date", "night", "wishCategory", "ride", "summary", "action", "actionDone", "affirmation"}
RIDES = {"train", "ferry", "comet", "liner", "mist", "elevator"}
HEAVY_TEXT = "오늘 회의에서 했던 말이 계속 마음에 걸려요. 그래도 괜찮아요."
WISH_TEXT = "그 사람과 다시 편하게 웃으며 이야기하고 싶어요."
DEFAULT_SEED = 20261112
SEED = DEFAULT_SEED  # read by Driver; main() sets it from --seed
PAGE_URL = "/test/full_flow_page.html"  # path of the page on the test server; main() sets it for --page

# Harness only: seeded Math.random, one mulberry32 stream per call site. The stream for a site starts
# from hash(load seed, "line:col") and advances only when that site draws, so particle and flap effects
# (their own sites, a frame-dependent number of draws) cannot shift the ride or affirmation picks.
# Load seed: the seed itself on the tab's first load (so a single-load harness such as the layout audit
# draws exactly as before), "seed:k" on its k-th reload. The count lives in sessionStorage, which
# survives a reload in the same tab; only the top frame counts a load. window.__g0Seed reports it.
SEED_JS = r"""(seed => {
  let load = 0;
  try {
    const k = '__g0_seed_load', prev = sessionStorage.getItem(k);
    if (window.top === window) { load = prev === null ? 0 : parseInt(prev, 10) + 1; sessionStorage.setItem(k, String(load)); }
    else load = prev === null ? 0 : parseInt(prev, 10);
  } catch (e) { load = 0; }
  const base = load ? seed + ':' + load : String(seed);
  window.__g0Seed = { seed: seed, load: load };
  const streams = new Map();
  const hash = (str, h) => { for (let i = 0; i < str.length; i++) h = Math.imul(h ^ str.charCodeAt(i), 16777619);
    return h >>> 0; };
  Math.random = function random() {
    const lim = Error.stackTraceLimit;
    Error.stackTraceLimit = 2;
    const line = (new Error().stack || '').split('\n')[2] || '';
    Error.stackTraceLimit = lim;
    const m = /:(\d+):(\d+)\)?\s*$/.exec(line);
    const key = m ? m[1] + ':' + m[2] : line.trim();
    let s = streams.get(key);
    if (s === undefined) s = hash(key, hash(base, 2166136261));
    s = (s + 0x6D2B79F5) >>> 0;
    streams.set(key, s);
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
})"""
NAV_SKIP = {"카드 저장·공유", "배경화면 받기", "받기", "닫기", "파일로 저장", "이전"}

# Mark one element in the live screen to click; returns a description or null.
PICK = r"""([kind, arg, avoid]) => {
  const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  if (!sec) return null;
  document.querySelectorAll('[data-ff]').forEach(e => e.removeAttribute('data-ff'));
  const vis = e => {
    if (!e || e.disabled) return false;
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    for (let n = e; n && n !== sec.parentNode; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05 ||
          cs.pointerEvents === 'none') return false;
    }
    return true;
  };
  const all = s => Array.from(sec.querySelectorAll(s)).filter(vis);
  let el = null;
  if (kind === 'sel') el = all(arg)[0] || null;
  else if (kind === 'lastbtn') {
    const bs = all('button, [role=button]').filter(b => !avoid.includes(b.textContent.trim()));
    el = bs.length ? bs[bs.length - 1] : null;
  } else if (kind === 'primary') {
    const bs = all('.g0-btn--primary').filter(b => !avoid.includes(b.textContent.trim()));
    el = bs.length ? bs[bs.length - 1] : null;
  } else if (kind === 'fields') {
    return all('textarea, input:not([type=checkbox]):not([type=email])')
      .filter(f => !f.value).map((f, i) => { f.setAttribute('data-ff' + i, ''); return f.type || 'textarea'; });
  } else if (kind === 'checkbox') {
    el = all('input[type=checkbox]').filter(c => !c.checked)[0] || null;
  }
  if (!el) return null;
  el.setAttribute('data-ff', '');
  return (el.tagName + ' ' + el.textContent.trim()).slice(0, 40);
}"""

STATE = r"""() => {
  const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  const de = document.documentElement;
  return {
    cur: window.Gate0 ? Gate0.current() : null,
    placeholder: !!(sec && sec.classList.contains('g0-placeholder')),
    // A screen that clips its overflow (overflow-x hidden/clip) cannot be scrolled sideways.
    hscroll: de.scrollWidth > de.clientWidth || document.body.scrollWidth > document.body.clientWidth ||
      !!(sec && sec.scrollWidth > sec.clientWidth + 1 && !/hidden|clip/.test(getComputedStyle(sec).overflowX)),
    secW: sec ? sec.scrollWidth : 0,
  };
}"""

S1_CHECK = r"""() => {
  const sec = document.querySelector('[data-g0-screens] > section:last-child');
  const frame = document.querySelector('[data-g0-frame]');
  const strip = s => s.replace(/\s+/g, '');
  const mono = Gate0.copy.s1.monologue.flat();
  const want = strip(mono.join('') + Gate0.copy.s1.skip);
  const got = strip(sec.textContent);
  const skip = Array.from(sec.querySelectorAll('button')).find(b => b.textContent.trim() === Gate0.copy.s1.skip);
  const sr = skip ? skip.getBoundingClientRect() : null;
  const imgs = frame.querySelectorAll('img, .g0-slot, svg image, video').length;
  let bgImages = 0;
  sec.querySelectorAll('*').forEach(e => { const b = getComputedStyle(e).backgroundImage;
    if (b && b !== 'none' && /url\(/.test(b)) bgImages++; });
  return {
    screen: Gate0.current(), textOk: got === want, got: got.slice(0, 80), skipVisible: !!sr && sr.width > 0 &&
      sr.bottom <= innerHeight && getComputedStyle(skip).visibility !== 'hidden' && parseFloat(getComputedStyle(skip).opacity) > 0.2,
    images: imgs, bgImages: bgImages, stars: frame.dataset.stars,
    plain: frame.hasAttribute('data-plain'),
    frameBg: getComputedStyle(frame).backgroundImage === 'none' ? getComputedStyle(frame).backgroundColor : 'image',
    glow: parseFloat(getComputedStyle(frame, '::before').opacity),
    grain: parseFloat(getComputedStyle(document.querySelector('.g0-grain')).opacity),
    sections: document.querySelectorAll('[data-g0-screens] > section').length
  };
}"""


def serve(root, page=None):
    """Serve root; with page=(url_path, bytes), that path answers with the bytes (nothing written)."""
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if page and self.path.split("?")[0] == page[0]:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page[1])))
                self.end_headers()
                self.wfile.write(page[1])
                return
            super().do_GET()
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


class Driver:
    def __init__(self, p, base, label, reduced):
        self.label = label
        self.browser = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        self.ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                            reduced_motion="reduce" if reduced else "no-preference",
                                            locale="ko-KR")
        self.page = self.ctx.new_page()
        self.errors, self.fails, self.gaps, self.notes = [], [], set(), []
        self.draws = []  # (night, page load, ride, greeting) per night
        self.page.on("pageerror", lambda e: self.errors.append("pageerror: " + str(e)))
        self.page.on("console", self._console)
        self.page.route(CDN, lambda r: r.abort())
        self.page.route("https://fonts.googleapis.com/**", lambda r: r.abort())
        self.page.route("https://fonts.gstatic.com/**", lambda r: r.abort())
        self.page.route("https://**.list-manage.com/**", lambda r: r.abort())
        self.page.clock.install(time=FROZEN)
        self.page.add_init_script(f"{SEED_JS}({int(SEED)})")
        # Samples every animation frame: how many screens are visible at once (must never exceed 1),
        # and whether the glow / grain ever show while S1 is up.
        self.page.add_init_script("""(() => {
          window.__overlap = {max: 0, at: []};
          const tick = () => {
            const secs = Array.from(document.querySelectorAll('[data-g0-screens] > section'));
            const vis = secs.filter(s => parseFloat(getComputedStyle(s).opacity) > 0.02 && s.textContent.trim());
            if (vis.length > window.__overlap.max) {
              window.__overlap.max = vis.length;
              window.__overlap.at.push(vis.map(s => s.dataset.screen).join('+'));
            }
            requestAnimationFrame(tick);
          };
          requestAnimationFrame(tick);
        })()""")
        self.base = base
        self.shots = 0

    def _console(self, m):
        if m.type == "error" and "Failed to load resource" not in m.text:
            self.errors.append("console.error: " + m.text)

    def fail(self, msg):
        self.fails.append(msg)
        print(f"  [{self.label}] FAIL: {msg}", flush=True)

    def shot(self, name):
        self.shots += 1
        self.page.screenshot(path=str(SHOTS / f"{self.label}_{self.shots:02d}_{name}.png"))

    def tick(self, ms=500):
        self.page.clock.run_for(ms)
        self.page.wait_for_timeout(40)  # let CSS transitions (real time) move a little

    def state(self):
        st = self.page.evaluate(STATE)
        if st["hscroll"]:
            self.fail(f"horizontal scroll on {st['cur']} (scrollWidth {st['secW']})")
        if st["placeholder"]:
            self.gaps.add(st["cur"])
        return st

    def click(self, kind, arg=None, avoid=()):
        what = self.page.evaluate(PICK, [kind, arg, list(avoid)])
        if not what:
            return None
        try:
            self.page.locator("[data-ff]").first.click(timeout=1500)
        except Exception:
            return None
        return what

    def fill_fields(self, text_for):
        kinds = self.page.evaluate(PICK, ["fields", None, []]) or []
        for i, k in enumerate(kinds):
            val = text_for(k, i)
            try:
                self.page.locator(f"[data-ff{i}]").first.fill(val, timeout=1500)
            except Exception:
                pass
        return len(kinds)

    def journal(self):
        return self.page.evaluate("Gate0.store.get('journal', [])")

    def goto_first(self):
        self.page.goto(self.base + PAGE_URL)
        self.page.wait_for_function("window.Gate0 && Gate0.current()")
        self.tick(300)
        s1 = self.page.evaluate(S1_CHECK)
        if s1["screen"] != "s1":
            self.fail(f"first screen is {s1['screen']}, not s1")
        if not s1["textOk"]:
            self.fail(f"s1 shows other text: {s1['got']}")
        if not s1["skipVisible"]:
            self.fail("s1: 건너뛰기 not visible on the first frame")
        if s1["images"] or s1["bgImages"]:
            self.fail(f"s1: images present (img/slot {s1['images']}, css {s1['bgImages']})")
        if not (s1["plain"] and s1["frameBg"] == "rgb(27, 26, 58)" and s1["glow"] == 0 and s1["grain"] == 0):
            self.fail(f"s1 background not flat navy: plain={s1['plain']} bg={s1['frameBg']} "
                      f"glow={s1['glow']} grain={s1['grain']}")
        if s1["sections"] != 1:
            self.fail(f"s1: {s1['sections']} screens mounted")
        self.shot("s1")
        return s1

    def night(self, night, skip_s6=False, fill_s6=False, from_s1=False):
        import time
        t_start = time.time()
        before = len(self.journal())
        seen, last, s6_count, shots_taken = [], None, 0, set()
        greeting = None
        for _ in range(900):
            st = self.state()
            cur = st["cur"]
            if cur == "s2" and greeting is None:
                greeting = self.page.evaluate(
                    "(() => { const g = document.querySelector('[data-screen=s2] .s2-greet');"
                    " return g ? g.textContent.trim() : null; })()")
            if cur != last:
                seen.append(cur)
                last = cur
                if cur == "s6":
                    s6_count += 1
            if cur not in shots_taken and cur in ("s4", "s5", "s6", "s7", "s9", "home"):
                self.tick(1200)
                self.shot(f"{night}_{cur}")
                shots_taken.add(cur)
            if cur == "home" and seen.count("home") and len(seen) > 1:
                break
            if cur == "s1":
                self.click("sel", ".s1-skip") or self.click("lastbtn")
            elif cur in ("s2", "s3"):
                if self.page.evaluate("document.querySelector('[data-g0-frame]').hasAttribute('data-plain')"):
                    self.fail(f"{cur}: still has the plain background")
                self.click("lastbtn")
            elif cur == "s4":
                self.click("sel", f"[data-night={night}]")
            elif cur == "s5":
                if not self.click("sel", ".s5-cat[data-cat=love]"):
                    if self.fill_fields(lambda k, i: HEAVY_TEXT if night == "heavy" else WISH_TEXT):
                        self.tick(200)
                    self.click("sel", ".s5-go")
            elif cur == "s6":
                if skip_s6:
                    self.click("sel", ".g0r-skip")
                else:
                    self.fill_fields(lambda k, i: "2031" if k == "number" else
                                     (f"미래의 답 {i + 1}" if k == "textarea" else "별"))
                    self.click("primary", avoid=("이전",))
            elif cur == "s7":
                self.click("sel", "[role=button]") or self.click("lastbtn")
            elif cur == "s8":
                pass
            elif cur == "s9":
                self.click("checkbox")
                self.click("lastbtn", avoid=NAV_SKIP)
            elif st["placeholder"]:
                self.click("lastbtn")
            self.tick(2000 if cur == "s8" else 500)
        else:
            self.fail(f"{night}: never reached home (stuck on {last}); path {' > '.join(seen)}")
        if s6_count > 1:
            self.fail(f"{night}: s6 shown {s6_count} times in one night")
        if skip_s6 and "s6" in seen and seen[seen.index("s6") + 1:seen.index("s6") + 2] != ["s7"]:
            self.fail(f"{night}: after skipping s6 the flow went to {seen[seen.index('s6') + 1]}")
        j = self.journal()
        if len(j) != before + 1:
            self.fail(f"{night}: journal went {before} -> {len(j)} entries (want +1)")
        elif j:
            e = j[-1]
            if set(e) != SCHEMA:
                self.fail(f"{night}: journal keys {sorted(e)} != {sorted(SCHEMA)}")
            checks = [
                (e.get("date") == TODAY, f"date {e.get('date')}"),
                (e.get("night") == night, f"night {e.get('night')}"),
                (e.get("ride") in RIDES, f"ride {e.get('ride')}"),
                (e.get("actionDone") is False, f"actionDone {e.get('actionDone')}"),
                (isinstance(e.get("summary"), str) and len(e.get("summary")) <= 21, f"summary {e.get('summary')!r}"),
                (isinstance(e.get("action"), str), f"action {e.get('action')!r}"),
                (isinstance(e.get("affirmation"), str) and e.get("affirmation"), f"affirmation {e.get('affirmation')!r}"),
                (e.get("wishCategory") == ("love" if night == "wish" else None), f"wishCategory {e.get('wishCategory')}"),
            ]
            if night == "heavy":
                checks.append((e.get("summary") == "".join(list(re.sub(r"\s+", " ", HEAVY_TEXT))[:20]),
                               f"heavy summary {e.get('summary')!r}"))
            if night == "wish":
                checks.append((e.get("summary") == "".join(list(WISH_TEXT)[:20]), f"wish summary {e.get('summary')!r}"))
            if night in ("plain", "hopeful"):
                checks.append((e.get("summary") == "", f"{night} summary {e.get('summary')!r}"))
            for okk, msg in checks:
                if not okk:
                    self.fail(f"{night}: journal {msg}")
        expect_s6 = skip_s6 or fill_s6
        if expect_s6 != ("s6" in seen):
            self.fail(f"{night}: s6 {'missing' if expect_s6 else 'shown unexpectedly'}")
        load = self.page.evaluate("window.__g0Seed ? __g0Seed.load : null")
        self.draws.append((night, load, j[-1].get("ride") if len(j) > before else None, greeting))
        print(f"  [{self.label}] {night}: {' > '.join(seen)}  (journal {before} -> {len(j)}, {time.time() - t_start:.0f}s)", flush=True)
        return seen

    def from_home(self, sel_text):
        btn = self.page.locator(".home button", has_text=sel_text).first
        try:
            btn.click(timeout=3000)
        except Exception:
            self.fail(f"home button {sel_text!r} not clickable (on {self.state()['cur']})")
            return self.state()["cur"]
        for _ in range(10):
            self.tick(300)
        return self.state()["cur"]

    def close(self):
        self.browser.close()


def run(p, base, label, reduced):
    d = Driver(p, base, label, reduced)
    print(f"[{label}]", flush=True)
    d.goto_first()
    d.night("plain", skip_s6=True)
    d.from_home("오늘 밤의 여행")
    d.night("hopeful")
    # A returning visitor reloads: the app opens on S1 again.
    ov = d.page.evaluate("window.__overlap")
    if ov["max"] > 1:
        d.fail(f"two screens visible at once: {ov['at']}")
    d.notes.append(f"max screens visible at once, first load: {ov['max']}")
    s1 = d.goto_first()
    d.notes.append(f"reload -> {s1['screen']}")
    d.night("heavy")
    d.from_home("오늘 밤의 여행")
    d.night("wish", fill_s6=True)
    profile = d.page.evaluate("Gate0.store.get('profile', null)")
    if not profile or len([a for a in profile.get("answers", []) if a]) != 5:
        d.fail(f"wish night: profile not saved with 5 answers ({profile})")
    cur = d.from_home("나의 여정 기록")
    if cur != "universe":
        d.fail(f"home -> My Universe went to {cur}")
    d.tick(1500)
    d.shot("universe")
    d.state()
    rows = d.page.evaluate("document.querySelector('[data-screen=universe]').textContent")
    if "당신의 현실은, 쌓인 선택들로 만들어지고 있습니다." not in rows:
        d.fail("universe: closing line missing")
    d.page.evaluate("Gate0.go('home')")
    d.tick(1000)
    cur = d.from_home("미래의 나")
    if cur != "profile":
        d.fail(f"home -> profile went to {cur}")
    d.tick(1500)
    d.shot("profile")
    d.state()
    ptext = d.page.evaluate("document.querySelector('[data-screen=profile]').textContent")
    if profile and profile.get("answers") and profile["answers"][0] not in ptext:
        d.notes.append("profile screen does not show the first answer text (may be by design)")
    ov = d.page.evaluate("window.__overlap")
    if ov["max"] > 1:
        d.fail(f"two screens visible at once: {ov['at']}")
    d.notes.append(f"max screens visible at once after reload: {ov['max']}")
    j = d.journal()
    if len(j) != 4:
        d.fail(f"journal has {len(j)} entries after four nights")
    d.notes.append("draws: " + "; ".join(f"{n} (load {ld}) ride={r} greeting={g!r}" for n, ld, r, g in d.draws))
    pairs = [(r, g) for _, _, r, g in d.draws]
    if len(pairs) == 4 and pairs[2:] == pairs[:2]:
        d.notes.append("draws: nights 3-4 repeat nights 1-2 (seeded stream restarted at the reload)")
    for e in d.errors:
        d.fail(e)
    d.close()
    return d, j


def wrap(frag):
    """A fragment as build.py writes it, wrapped into a page (the same wrapper as always)."""
    return ('<!doctype html>\n<html lang="ko"><head><meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            + frag + "</head><body></body></html>\n")


def page_for(path):
    """--page: (folder to serve, url path, page bytes). A standalone page is served as it is."""
    path = Path(path).resolve()
    text = path.read_text(encoding="utf-8")
    head = text.lstrip("\ufeff \t\r\n")[:20].lower()
    standalone = head.startswith("<!doctype") or head.startswith("<html")
    return path.parent, "/__full_flow_" + path.name, (text if standalone else wrap(text)).encode("utf-8"), standalone


def main():
    import argparse
    global SEED, PAGE_URL, SHOTS
    ap = argparse.ArgumentParser(description="Gate 0 full-flow check")
    ap.add_argument("--page", default=None, help="drive this built fragment or standalone page; do not build")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED, help=f"Math.random seed (default {DEFAULT_SEED})")
    ap.add_argument("--shots", default=None, help="screenshot folder (default test/full_flow_shots/)")
    args = ap.parse_args()
    SEED = args.seed
    if args.shots:
        SHOTS = Path(args.shots).resolve()
    SHOTS.mkdir(parents=True, exist_ok=True)
    for f in SHOTS.glob("*.png"):
        f.unlink()
    if args.page:
        if not Path(args.page).is_file():
            print(f"--page: no such file: {args.page}")
            sys.exit(1)
        root, PAGE_URL, data, standalone = page_for(args.page)
        print(f"page {Path(args.page).resolve()} ({'standalone' if standalone else 'fragment'}, "
              f"{len(data):,} bytes served), seed {SEED}", flush=True)
        httpd = serve(root, (PAGE_URL, data))
    else:
        r = subprocess.run([sys.executable, str(APP / "build.py")], capture_output=True, text=True)
        print(r.stdout.strip(), flush=True)
        if r.returncode:
            print(r.stderr)
            sys.exit(1)
        frag = (APP / "dist" / "index.html").read_text(encoding="utf-8")
        PREVIEW.write_text(wrap(frag), encoding="utf-8")
        print(f"seed {SEED}", flush=True)
        httpd = serve(APP)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    results = []
    with sync_playwright() as p:
        for label, reduced in (("blocked", False), ("reduced", True)):
            results.append(run(p, base, label, reduced))
    httpd.shutdown()
    print()
    allok = True
    for d, j in results:
        status = "PASS" if not d.fails else "FAIL"
        allok = allok and not d.fails
        print(f"[{d.label}] {status}: {len(d.fails)} failure(s), {len(d.errors)} script error(s), "
              f"gaps (unregistered screens): {', '.join(sorted(d.gaps)) or 'none'}")
        for n in d.notes:
            print("    note:", n)
        for e in j:
            print("    journal:", json.dumps(e, ensure_ascii=False))
    sys.exit(0 if allok else 1)


if __name__ == "__main__":
    main()
