#!/usr/bin/env python3
"""Gate 0 layout audit (test only; fixes nothing).

Drives every screen and state of a built page at 320x568, 360x740, 390x844, 414x896 and 844x390, on a
frozen clock with a seeded Math.random (Three.js, Google Fonts and Mailchimp blocked), and runs
test/layout/audit.js on each state. It reports: horizontal scroll, text or controls past the frame edge,
clipped text, overlapping text/controls, touch targets under 44px, text blocks wider than 85% of the frame,
text closer than 16px to the edge, and controls that no user scroll can reach (or that are covered);
low-ranked notes: text rendered under 12px, controls reachable only by scrolling (fold).
Text hidden visually for screen readers (1px clipped boxes: .g0-sr, .s9-sr, [data-g0-announce]) is not measured.
The #debug overlay is judged only by check "debug": its box covering screen text (covers-text) or a screen
control's centre (covers-control); its own text size, target size, measure or ellipsis are not findings.
Landscape (844x390) is not a target layout: only unreachable controls (and debug covers-control) are reported there.

Each state is also run with long user content where the content is user-supplied (a 60-character name, a
500-character answer, a long email): those states carry "+long" in their name.

Usage:
  python3 test/layout/audit.py --page loop/L14/index.html --out loop/L14/audit
      [--sizes 390x844,360x740] [--only s2,s9] [--seed N] [--settle MS] [--no-crops] [--jobs N]
  Faster paths: --sizes and --only measure a subset; --jobs N measures the sizes in N parallel processes
  (one size per process, same scenarios, seed and settle, so the same findings; merged into one report).
  Never builds and never writes dist/ or site/. Writes into --out: report.json, report.txt (findings grouped
  by owner file and ranked), index.html (every state at every size with its screenshot), shots/, crops/.
Exit code: 0 when it ran (findings are data, not failures); 2 when a scenario could not be driven.

Measured with CSS transitions switched off (transition-duration/-delay 0) so every measurement is the
settled layout; keyframe animations still run (a short real-time settle before each measurement).
"""
import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
sys.path.insert(0, str(APP / "test"))
from full_flow import SEED_JS, CDN, serve, page_for  # noqa: E402  (shared harness bits, read only)

from playwright.sync_api import sync_playwright  # noqa: E402

SIZES = ["320x568", "360x740", "390x844", "414x896", "844x390"]
LANDSCAPE = {"844x390"}
FROZEN = "2026-11-12T22:00:00"
FROZEN_INSTALL = "2026-11-12T21:59:00"
AUDIT_JS = (HERE / "audit.js").read_text(encoding="utf-8")
NO_TRANSITIONS = ("*,*::before,*::after{transition-duration:0s!important;transition-delay:0s!important}")

# ---------------------------------------------------------------- long user content
LONG_NAME = ("하늘을나는고래와함께걷는별빛여행자" * 4)[:60]                      # 60 chars, no spaces
assert len(LONG_NAME) == 60
_SENT = "오늘은 정말 길고 긴 하루였고 마음속에 하고 싶은 말이 아주 많이 쌓여 있어서 천천히 하나씩 적어 내려가 보려고 해요. "
LONG_ANSWER = (_SENT * 20)[:500]
assert len(LONG_ANSWER) == 500
LONG_EMAIL = "someone.with.a.really.long.address.for.layout.tests+gate0.nightly@mail.example-long-domain.co.kr"
LONG_IDENTITY = ("나는 매일 밤 별을 세며 내일을 조용히 준비하는 사람이다 " * 3)[:60]

RIDES = ["train", "ferry", "comet", "liner", "mist", "elevator"]
CATS = ["love", "career", "self", "other"]

# Which states a real user meets often (weights the ranking): every night / some nights / rarely.
FREQ = {"s1": 1.0, "s2": 1.0, "s3": 1.0, "s4": 1.0, "s5": 0.8, "s6": 0.6, "s7": 1.0, "s8": 1.0, "s9": 1.0,
        "home": 1.0, "universe": 0.7, "profile": 0.6, "debug": 0.1}
SEVERITY = {"unreachable": 100, "offscreen": 80, "hscroll": 80, "clipped": 70, "overlap": 60, "target": 40,
            "measure": 15, "edge": 10, "small": 20, "fold": 12, "cut": 50, "debug": 60}
VIEW_W = {"320x568": 0.6, "360x740": 1.0, "390x844": 1.0, "414x896": 0.9, "844x390": 0.5}


class Stuck(Exception):
    pass


class Run:
    """One page at one size; scenarios call these helpers and checkpoint states with cp()."""

    def __init__(self, browser, base, url, size, out, settle, crops, seed, hash_=""):
        w, h = map(int, size.split("x"))
        self.size, self.out, self.settle, self.crops = size, out, settle, crops
        self.ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1,
                                       locale="ko-KR")
        self.page = self.ctx.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        for pat in (CDN, "https://fonts.googleapis.com/**", "https://fonts.gstatic.com/**",
                    "https://**.list-manage.com/**"):
            self.page.route(pat, lambda r: r.abort())
        # Install a minute early, then pause at FROZEN: installing at FROZEN itself let the fake clock run past
        # it under load, and pause_at then failed ("Cannot fast-forward to the past"). No page is loaded yet, so
        # the fast-forward fires nothing; the page starts paused at FROZEN exactly as before.
        self.page.clock.install(time=FROZEN_INSTALL)
        self.page.clock.pause_at(FROZEN)
        self.page.add_init_script(f"{SEED_JS}({int(seed)})")
        # The share sheet never opens here: remove it so the save/share preview is used.
        self.page.add_init_script("try{delete Navigator.prototype.share;delete Navigator.prototype.canShare}catch(e){}")
        self.page.add_init_script("document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');"
                                  f"s.textContent={json.dumps(NO_TRANSITIONS)};document.head.appendChild(s)}})")
        self.page.goto(base + url + hash_)
        self.page.wait_for_function("window.Gate0 && Gate0.current()")
        self.tick(200)
        self.results = []

    # ------------------------------------------------------------ driving
    def tick(self, ms):
        step = 250
        while ms > 0:
            self.page.clock.run_for(min(step, ms))
            ms -= step

    def js(self, code, arg=None):
        return self.page.evaluate(code, arg)

    def cur(self):
        return self.js("Gate0.current()")

    def store(self, **kv):
        for k, v in kv.items():
            self.js("([k,v]) => Gate0.store.set(k, v)", [k, v])

    def go(self, sid, session=None, params=None, wait=900):
        self.js("""([s, p, sess]) => { Gate0.newNight(); Object.assign(Gate0.session, sess || {}); Gate0.go(s, p || undefined); }""",
                [sid, params, session])
        self.tick(wait)
        if self.cur() != sid:
            raise Stuck(f"go({sid}) landed on {self.cur()}")

    def click(self, sel, text=None, must=True):
        ok = self.js("""([sel, text]) => {
          const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
          const els = Array.from((sec || document).querySelectorAll(sel)).filter(e => {
            const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.disabled &&
              (!text || e.textContent.trim() === text); });
          if (!els.length) return false;
          els[els.length - 1].click(); return true; }""", [sel, text])
        if must and not ok:
            raise Stuck(f"nothing to click for {sel} {text or ''} on {self.cur()}")
        return ok

    def fill(self, sel, value):
        ok = self.js("""([sel, v]) => {
          const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
          const e = (sec || document).querySelector(sel); if (!e) return false;
          const max = e.maxLength > 0 ? e.maxLength : Infinity;
          e.value = Array.from(v).slice(0, max).join('');   // a field with maxlength keeps what a keyboard could type
          e.dispatchEvent(new Event('input', {bubbles: true})); return e.value.length; }""", [sel, value])
        if not ok and value:
            raise Stuck(f"no field {sel}")
        return ok

    def until(self, cond, limit=40000, step=250):
        t = 0
        while t < limit:
            if self.js(cond):
                return t
            self.tick(step)
            t += step
        raise Stuck(f"timed out waiting for {cond[:60]} on {self.cur()}")

    # ------------------------------------------------------------ checkpoint
    def cp(self, state):
        self.page.wait_for_timeout(self.settle)   # keyframe animations run in real time
        screen = self.cur()
        slug = re.sub(r"[^a-z0-9+_-]+", "_", state.lower())
        shot = self.out / "shots" / f"{slug}__{self.size}.jpg"
        self.page.screenshot(path=str(shot), type="jpeg", quality=72)
        res = self.js(AUDIT_JS, {})
        res["state"], res["size"], res["shot"] = state, self.size, str(shot.relative_to(self.out))
        res["errors"] = list(self.errors)
        if self.size in LANDSCAPE:
            res["findings"] = [f for f in res["findings"] if f["check"] == "unreachable" or
                               (f["check"] == "debug" and f["numbers"].get("kind") == "covers-control")]
        for f in res["findings"]:
            f["state"], f["size"] = state, self.size
            if self.crops:
                f["crop"] = self.crop(f, slug)
        self.results.append(res)
        n = len(res["findings"])
        print(f"  {self.size:8} {state:34} {screen:9} findings {n}", flush=True)
        return res

    def crop(self, f, slug):
        w, h = map(int, self.size.split("x"))
        r = f["rect"]
        m = 24
        x0, y0 = max(0, r["x"] - m), max(0, r["y"] - m)
        x1, y1 = min(w, r["x"] + r["w"] + m), min(h, r["y"] + r["h"] + m)
        if x1 - x0 < 8 or y1 - y0 < 8:      # off the viewport: crop the nearest strip of the edge
            if r["y"] >= h - 1:
                x0, y0, x1, y1 = 0, h - 140, w, h
            elif r["x"] >= w - 1:
                x0, y0, x1, y1 = w - 140, max(0, r["y"] - m), w, min(h, max(r["y"], 0) + 140)
            else:
                x0, y0, x1, y1 = 0, 0, w, min(h, 140)
        key = hashlib.md5(f"{slug}{self.size}{f['check']}{f['selector']}{r}".encode()).hexdigest()[:10]
        path = self.out / "crops" / f"{slug}__{self.size}__{f['check']}__{key}.png"
        try:
            self.page.screenshot(path=str(path), clip={"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0})
        except Exception:
            return None
        return str(path.relative_to(self.out))

    def close(self):
        self.ctx.close()


# ---------------------------------------------------------------- scenarios
# Each takes a fresh Run (the app has just opened on s1) and checkpoints its states.

def sc_s1(r):
    r.cp("s1 first-frame")
    r.tick(9000)
    if r.cur() != "s1":
        raise Stuck("s1 left early")
    r.cp("s1 mid-monologue")
    r.until("!document.querySelector('.s1 .g0-pending')")
    r.tick(300)
    if r.cur() != "s1":
        raise Stuck("s1 left before all lines were shown")
    r.cp("s1 all-lines")


def sc_s2(r):
    for k in range(3):
        # choose greeting k: Math.random is pinned only while s2 mounts, then the seeded one comes back
        r.js(f"() => {{ window.__mr = Math.random; Math.random = () => {k}/3 + 0.01; }}")
        r.go("s2")
        r.js("() => { Math.random = window.__mr; }")
        r.cp(f"s2 greeting-{k + 1}")


def sc_s3(r):
    r.go("s3", wait=300)
    r.tick(700)         # tiles flipping (500 ms + 120 ms per tile)
    r.cp("s3 sign-mid-flap")
    r.until("document.querySelector('.s3[data-s3=ready]')")
    r.tick(300)
    r.cp("s3 ready")


def sc_s4(r):
    r.go("s4")
    r.tick(600)
    r.cp("s4 unchosen")
    r.click("[data-night=heavy]")
    r.tick(60)          # inside the 380 ms beat: the lit card is on screen
    if r.cur() != "s4":
        raise Stuck("s4 left before the chosen state was measured")
    r.cp("s4 chosen")


def sc_debug(r):
    r.go("s4")
    r.tick(600)
    r.cp("debug overlay-on-s4")


def sc_debug_s7(r):
    """#debug strip with a bottom button on screen: s7 revealed card, [탑승하기] at the bottom."""
    r.go("s7", params={"ride": RIDES[0]})
    r.tick(1400)
    r.click(".s7-card[role=button], [role=button]")
    r.until("(() => { const b = Array.from(document.querySelectorAll('.s7 button')).find(x => x.textContent.trim() === '탑승하기'); return b && !b.disabled; })()",
            limit=9000)
    r.tick(800)
    r.cp("debug overlay-on-s7-revealed")


def sc_s5_plain(r):
    r.go("s5", {"night": "plain"}, wait=300)
    r.tick(500)
    r.cp("s5 plain-beat")


def _s5_after(r, label):
    r.click(".s5-go")
    r.until("document.querySelector('.s5-after .g0-line') && !document.querySelector('.s5-after .g0-line:not(.g0-shown)')")
    r.tick(400)
    if r.cur() != "s5":
        raise Stuck("s5 left before its closing lines were measured")
    r.cp(label)


def sc_s5_heavy(r):
    r.go("s5", {"night": "heavy"})
    r.cp("s5 heavy-empty")
    r.click(".s5-go")
    r.tick(300)
    r.cp("s5 heavy-nudge")
    r.fill(".s5-field", "오늘 회의에서 했던 말이 계속 마음에 걸려요. 그래도 괜찮아요.")
    r.tick(100)
    _s5_after(r, "s5 heavy-after-lines")


def sc_s5_heavy_long(r):
    r.go("s5", {"night": "heavy"})
    r.fill(".s5-field", LONG_ANSWER)
    r.tick(100)
    r.cp("s5 heavy-long-entry+long")
    _s5_after(r, "s5 heavy-after-lines+long")


def sc_s5_wish(r, long=False):
    sfx = "+long" if long else ""
    r.go("s5", {"night": "wish"})
    if not long:
        r.cp("s5 wish-categories")
    for c in CATS:
        r.click(f".s5-cat[data-cat={c}]")
        r.tick(300)
        if long:
            r.fill(".s5-field", LONG_ANSWER)
        r.cp(f"s5 wish-write-{c}{sfx}")
        if c != CATS[-1]:
            r.click(".s5-chip")     # back to the categories (keeps the draft)
            r.tick(300)
    if not long:
        r.fill(".s5-field", "그 사람과 다시 편하게 웃으며 이야기하고 싶어요.")
    _s5_after(r, f"s5 wish-after-line{sfx}")


def sc_s6(r, long=False):
    sfx = "+long" if long else ""
    r.store(profile=None, journal=[])
    r.go("s6")
    for i in range(5):
        if long:
            r.fill("textarea", LONG_ANSWER)
        else:
            r.fill("textarea", "")
        r.tick(100)
        r.cp(f"s6 question-{i + 1}{sfx}")
        r.click(".g0-btn--primary")
        r.tick(300)
    if long:
        r.fill("#g0r-s6-name", LONG_NAME)
        r.fill("#g0r-s6-year", "2031")
        r.fill("#g0r-s6-identity", LONG_IDENTITY)
    else:
        r.cp("s6 three-fields")
        r.fill("#g0r-s6-name", "하늘")
        r.fill("#g0r-s6-year", "2031")
        r.fill("#g0r-s6-identity", "별을 세는 사람")
    r.tick(100)
    if long:
        r.cp("s6 three-fields+long")
    r.click(".g0-btn--primary")
    r.tick(400)
    r.cp(f"s6 saved-card{sfx}")


def sc_s6_card_stored_long(r):
    # The name field caps typing at 20 characters; a stored 60-character name still has to fit the card.
    r.store(profile={"name": LONG_NAME, "year": "2031", "identity": LONG_IDENTITY, "answers": [LONG_ANSWER] * 5,
                     "createdAt": "2026-11-01T00:00:00Z"}, journal=[])
    r.go("s6")
    r.click(".g0-btn--primary")    # through the five questions with the stored answers
    for _ in range(4):
        r.tick(200)
        r.click(".g0-btn--primary")
    r.tick(200)
    r.cp("s6 three-fields-stored-60+long")
    r.click(".g0-btn--primary")
    r.tick(400)
    r.cp("s6 saved-card-stored-60+long")


def sc_s7(r):
    for i, ride in enumerate(RIDES):
        r.go("s7", params={"ride": ride})
        r.tick(1400)
        if i == 0:
            r.cp("s7 face-down")
        r.click(".s7-card[role=button], [role=button]")
        r.until("(() => { const b = Array.from(document.querySelectorAll('.s7 button')).find(x => x.textContent.trim() === '탑승하기'); return b && !b.disabled; })()",
                limit=9000)
        r.tick(800)
        r.cp(f"s7 revealed-{ride}")
        r.js("() => Gate0.go('home')")
        r.tick(600)


def sc_s8(r):
    r.go("s8", {"night": "plain", "ride": "train"}, wait=300)
    for i in range(4):
        r.until(f"(() => {{ const l = document.querySelectorAll('.s8-line')[{i}]; return l && parseFloat(l.style.opacity || 0) >= 0.99; }})()",
                limit=30000, step=200)
        r.cp(f"s8 loading-line-{i + 1}")


def _s9_to(r, step, session=None):
    sess = {"night": "heavy", "ride": "train", "text": "오늘 회의에서 했던 말이"}
    sess.update(session or {})
    r.go("s9", sess)
    for k in range(1, step):
        r.until(f"document.querySelector('.s9-step--{k}.is-in .s9-next.is-in button')", limit=15000)
        r.click(f".s9-step--{k} .s9-next button")
        r.tick(900)
    r.until(f"document.querySelector('.s9-step--{step}.is-in')", limit=5000)


def sc_s9(r, long=False):
    sfx = "+long" if long else ""
    if long:
        r.store(profile={"name": LONG_NAME, "year": "2031", "identity": LONG_IDENTITY, "answers": [LONG_ANSWER] * 5,
                         "createdAt": "2026-11-01T00:00:00Z"}, journal=[], email="")
    else:
        r.store(profile=None, journal=[], email="")
    _s9_to(r, 1)
    names = {1: "arrival", 2: "affirmation", 3: "future-self", 4: "small-move", 5: "email", 6: "closing"}
    for k in range(1, 7):
        if k == 6:
            r.until("document.querySelector('.s9-step--6 .s9-next.is-in button')", limit=20000)
        else:
            r.until(f"document.querySelector('.s9-step--{k} .s9-next.is-in button') || "
                    f"document.querySelector('.s9-step--{k} .s9-form-row button')", limit=15000)
        r.tick(600)
        if long and k == 5:
            r.fill(".s9-email", LONG_EMAIL)
        if not long or k in (3, 5):
            r.cp(f"s9 step-{k}-{names[k]}{sfx}")
        if k == 2 and not long:
            r.tick(2000)
            r.click(".s9-tools button", "카드 저장·공유")
            r.until("document.querySelector('.s9-preview.is-in')", limit=4000)
            r.tick(200)
            r.cp("s9 preview-share")
            r.click(".s9-preview button", "닫기")
            r.click(".s9-tools button", "배경화면 받기")
            r.until("document.querySelector('.s9-preview.is-in')", limit=4000)
            r.tick(200)
            r.cp("s9 preview-wallpaper")
            r.click(".s9-preview button", "닫기")
        if k == 5:
            r.click(".s9-form-row button", "건너뛰기")
        elif k < 6:
            r.click(f".s9-step--{k} .s9-next button")
        if k < 6:
            r.until(f"document.querySelector('.s9-step--{k + 1}.is-in')", limit=5000)


MAIL_STUB = {
    "sent": "() => { Gate0.mail.subscribe = () => Promise.resolve({status: 'sent'}); }",
    "error": "() => { Gate0.mail.subscribe = () => Promise.resolve({status: 'error'}); }",
    "pending": "() => {}",   # no Mailchimp settings: the real code answers pending
}


def sc_s9_notes(r, long=False):
    sfx = "+long" if long else ""
    email = LONG_EMAIL if long else "star@example.com"
    for note in ("invalid", "sent", "pending", "error"):
        r.store(profile=None, journal=[], email="")
        _s9_to(r, 5)
        r.until("document.querySelector('.s9-step--5 .s9-form-row button')", limit=5000)
        if note in MAIL_STUB:
            r.js(MAIL_STUB[note])
        r.fill(".s9-email", "별@" if note == "invalid" else email)
        r.click(".s9-form-row button", "받기")
        r.tick(400)
        if note != "invalid":
            r.until("document.querySelector('.s9-step--5 .s9-next.is-in button')", limit=5000)
            r.tick(300)
        r.cp(f"s9 email-note-{note}{sfx}")
        r.js("() => Gate0.go('home')")
        r.tick(600)


def sc_home(r):
    r.go("home")
    r.cp("home")


def _entry(date, night="heavy", cat=None, ride="train", summary="오늘 회의에서 했던 말이 계속 마음에",
           action="내일, 하고 싶었던 일 하나를 5분만 시작해보세요", done=False):
    return {"date": date, "night": night, "wishCategory": cat, "ride": ride, "summary": summary, "action": action,
            "actionDone": done, "affirmation": "오늘 밤, 충분히 잘 해냈어요."}


def sc_universe(r, long=False):
    nights = ["plain", "hopeful", "heavy", "wish"]
    if long:
        nospace = "그사람과다시편하게웃으며이야기하고싶어요정말로"[:20]
        month = [_entry(f"2026-11-{d:02d}", nights[d % 4], CATS[d % 4] if d % 4 == 3 else None, RIDES[d % 6],
                        nospace, action=LONG_ANSWER[:80]) for d in range(1, 13)]
        r.store(journal=month)
        r.go("universe")
        r.cp("universe month+long")
        return
    r.store(journal=[])
    r.go("universe")
    r.cp("universe empty")
    r.store(journal=[_entry("2026-11-12", "wish", "love", "comet", "그 사람과 다시 편하게 웃으며 이야기")])
    r.go("universe")
    r.cp("universe one-entry")
    month = [_entry(f"2026-{m:02d}-{d:02d}", nights[(d + m) % 4], CATS[d % 4] if (d + m) % 4 == 3 else None,
                    RIDES[d % 6], "" if (d + m) % 4 < 2 else "오늘 회의에서 했던 말이 계속 마음에", done=d % 3 == 0)
             for m, d in [(10, x) for x in range(20, 32)] + [(11, x) for x in range(1, 13)]]
    r.store(journal=month)
    r.go("universe")
    r.cp("universe month")
    # a night closed before the closing step: s9 writes the entry from step 1, without affirmation/action yet
    partial = [{"date": "2026-11-12", "night": "heavy", "wishCategory": None, "ride": "mist", "summary": "",
                "action": "", "actionDone": False, "affirmation": ""},
               {"date": "2026-11-11", "night": None, "ride": None}]
    r.store(journal=partial)
    r.go("universe")
    r.cp("universe abandoned-partial")


def sc_profile(r, long=False):
    sfx = "+long" if long else ""
    if long:
        p = {"name": LONG_NAME, "year": "2031", "identity": LONG_IDENTITY, "answers": [LONG_ANSWER] * 5,
             "createdAt": "2026-11-01T00:00:00Z"}
    else:
        r.store(profile=None)
        r.go("profile")
        r.cp("profile empty")
        p = {"name": "하늘", "year": "2031", "identity": "별을 세는 사람",
             "answers": ["매일 아침 산책해요", "", "작은 책방을 열었어요", "", "편안해요"], "createdAt": "2026-11-01T00:00:00Z"}
    r.store(profile=p)
    r.go("profile")
    r.cp(f"profile saved{sfx}")
    r.click(".g0-btn--primary", "고치기")
    r.tick(300)
    r.cp(f"profile editing{sfx}")


SCENARIOS = [
    ("s1", sc_s1, ""), ("s2", sc_s2, ""), ("s3", sc_s3, ""), ("s4", sc_s4, ""), ("debug", sc_debug, "#debug"), ("debug", sc_debug_s7, "#debug"),
    ("s5", sc_s5_plain, ""), ("s5", sc_s5_heavy, ""), ("s5", sc_s5_heavy_long, ""),
    ("s5", sc_s5_wish, ""), ("s5", lambda r: sc_s5_wish(r, True), ""),
    ("s6", sc_s6, ""), ("s6", lambda r: sc_s6(r, True), ""), ("s6", sc_s6_card_stored_long, ""),
    ("s7", sc_s7, ""), ("s8", sc_s8, ""),
    ("s9", sc_s9, ""), ("s9", lambda r: sc_s9(r, True), ""),
    ("s9", sc_s9_notes, ""), ("s9", lambda r: sc_s9_notes(r, True), ""),
    ("home", sc_home, ""), ("universe", sc_universe, ""), ("universe", lambda r: sc_universe(r, True), ""),
    ("profile", sc_profile, ""), ("profile", lambda r: sc_profile(r, True), ""),
]


# ---------------------------------------------------------------- owners and ranking
def css_index():
    idx = {}
    for f in sorted((APP / "src").rglob("*.css")):
        for c in set(re.findall(r"\.([A-Za-z_][\w-]*)", re.sub(r"/\*.*?\*/", "", f.read_text(), flags=re.S))):
            idx.setdefault(c, []).append(str(f.relative_to(APP)))
    return idx


SHARED = {"s6": ["src/screens/s6.css", "src/screens/profile.css"], "universe": ["src/screens/universe.css", "src/screens/profile.css"],
          "profile": ["src/screens/profile.css"], "debug": ["src/core/core.css"]}


def owner_of(f, screen, idx):
    """The CSS file a fix most likely belongs in: the nearest element (self, then ancestors) with a class that
    the current screen's own stylesheet styles; else a shared stylesheet of that screen; else core.css."""
    own = SHARED.get(screen, [f"src/screens/{screen}.css"])
    levels = f.get("classes") or []
    for files_ok in (own[:1], own[1:]):
        for level in levels:
            for c in level:
                hit = [x for x in idx.get(c, []) if x in files_ok]
                if hit:
                    return hit[0]
    for level in levels:
        for c in level:
            if "src/core/core.css" in idx.get(c, []):
                return "src/core/core.css"
    return own[0]


def norm_sel(s):
    """Selector without per-render ids or indices: a trailing number in an id (#g0r-p-a3, #s6-q-12) -> N,
    a :nth-child(...) index -> (N). Text is never part of a selector."""
    s = re.sub(r"(#[A-Za-z_][\w-]*?)-?\d+(?=[.\s>:#\[]|$)", r"\1N", s)
    return re.sub(r":nth-(child|of-type)\([^)]*\)", r":nth-\1(N)", s)


def rank(results, idx):
    groups = {}
    for res in results:
        state, size = res["state"], res["size"]
        scr = state.split()[0]
        for f in res["findings"]:
            kind = f["numbers"].get("kind", "") if isinstance(f.get("numbers"), dict) else ""
            own = owner_of(f, "debug" if (f["selector"].startswith("div.g0-debug") or str(f["numbers"].get("with", "")).startswith("div.g0-debug")) else (res.get("screen") or scr), idx)
            key = (own, f["check"], kind, norm_sel(f["selector"]))
            g = groups.setdefault(key, {"owner": own, "check": f["check"], "kind": kind, "selector": norm_sel(f["selector"]),
                                         "text": f["text"], "where": [], "crops": [], "worst": None, "score": 0})
            g["where"].append((state, size))
            if f.get("crop") and len(g["crops"]) < 8:
                g["crops"].append(f["crop"])
            g["worst"] = worse(f, g["worst"])
    out = []
    for g in groups.values():
        sev = SEVERITY[g["check"]]
        if g["check"] == "overlap":
            sev = {"text-text": 60, "text-control": 55, "control-control": 50}.get(g["kind"], 60)
        if g["check"] == "target" and min(g["worst"]["numbers"]["width"], g["worst"]["numbers"]["height"]) < 36:
            sev += 8
        states = sorted({s for s, _ in g["where"]})
        sizes = sorted({z for _, z in g["where"]}, key=SIZES.index)
        freq = max(FREQ.get(s.split()[0], 0.5) * (0.7 if "+long" in s else 1.0) for s in states)
        g["score"] = round(sev * max(VIEW_W[z] for z in sizes) * freq + 2 * min(len(states), 10) + 3 * len(sizes), 1)
        g["states"], g["sizes"] = states, sizes
        out.append(g)
    out.sort(key=lambda g: -g["score"])
    return out


def worse(f, g):
    if g is None:
        return f
    n, m = f.get("numbers") or {}, g.get("numbers") or {}
    a = n.get("pastBy") or n.get("overlapH") or n.get("pct") or (-min(n.get("width", 99), n.get("height", 99)) if "width" in n else 0)
    b = m.get("pastBy") or m.get("overlapH") or m.get("pct") or (-min(m.get("width", 99), m.get("height", 99)) if "width" in m else 0)
    return f if (a or 0) > (b or 0) else g


def where_text(g):
    by_state = {}
    for s, z in g["where"]:
        by_state.setdefault(s, set()).add(z)
    parts = [f"{s} @ {','.join(sorted(zs, key=SIZES.index))}" for s, zs in sorted(by_state.items())]
    return "; ".join(parts[:6]) + (f"; (+{len(parts) - 6} more states)" if len(parts) > 6 else "")


def write_reports(out, results, groups, failures, meta):
    (out / "report.json").write_text(json.dumps({"meta": meta, "failures": failures, "issues": groups,
                                                 "states": results}, ensure_ascii=False, indent=1))
    L = [f"Gate 0 layout audit  {meta['page']}  seed {meta['seed']}  {meta['when']}",
         f"states measured: {len(results)} ({len({r['state'] for r in results})} states x sizes {', '.join(meta['sizes'])})",
         f"issues: {len(groups)} (from {sum(len(r['findings']) for r in results)} findings); scenarios not driven: {len(failures)}",
         "Ranking: severity x size weight (320 counts 0.6, landscape only unreachable) x how often a user meets "
         "the state (+long 0.7, #debug 0.1), plus spread. Higher = more noticeable.", ""]
    for f in failures:
        L.append(f"NOT DRIVEN: {f}")
    by_owner = {}
    for g in groups:
        by_owner.setdefault(g["owner"], []).append(g)
    owners = sorted(by_owner, key=lambda o: -max(g["score"] for g in by_owner[o]))
    n = 0
    for o in owners:
        L.append(f"== {o}  ({len(by_owner[o])} issues, top score {max(g['score'] for g in by_owner[o])})")
        for g in by_owner[o]:
            n += 1
            w = g["worst"]
            L.append(f" {n:3}. [{g['check']}{'/' + g['kind'] if g['kind'] else ''}] score {g['score']}  {g['selector']}")
            if g["text"]:
                L.append(f"      text: \"{g['text']}\"")
            L.append(f"      worst: {w['state']} @ {w['size']}: {json.dumps(w['numbers'], ensure_ascii=False)}")
            L.append(f"      where ({len(g['states'])} states, sizes {', '.join(g['sizes'])}): {where_text(g)}")
            if g["crops"]:
                L.append(f"      crop: {g['crops'][0]}" + (f"  (+{len(g['crops']) - 1})" if len(g["crops"]) > 1 else ""))
        L.append("")
    L.append("== coverage: every state at every size (screenshot, findings)")
    for res in results:
        L.append(f"  {res['state']:36} {res['size']:8} {len(res['findings']):3}  {res['shot']}"
                 + (f"  page errors: {len(res['errors'])}" if res["errors"] else ""))
    (out / "report.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    # contact sheet
    states = []
    for res in results:
        if res["state"] not in states:
            states.append(res["state"])
    cell = {(r["state"], r["size"]): r for r in results}
    H = ["<!doctype html><meta charset=utf-8><title>Gate 0 layout audit</title><style>body{background:#111;color:#eee;"
         "font:13px system-ui;margin:16px}td{vertical-align:top;padding:4px}img{width:150px;display:block}"
         ".bad{color:#f88}</style><h1>Gate 0 layout audit</h1><p>" + meta["page"] + "</p><table><tr><th>state</th>"
         + "".join(f"<th>{z}</th>" for z in meta["sizes"]) + "</tr>"]
    for s in states:
        H.append(f"<tr><td>{s}</td>")
        for z in meta["sizes"]:
            r = cell.get((s, z))
            if not r:
                H.append("<td>-</td>")
                continue
            k = len(r["findings"])
            H.append(f"<td><a href='{r['shot']}'><img src='{r['shot']}' loading=lazy></a>"
                     f"<span class={'bad' if k else ''}>{k} finding(s)</span></td>")
        H.append("</tr>")
    H.append("</table>")
    (out / "index.html").write_text("".join(H), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Gate 0 layout audit (test only)")
    ap.add_argument("--page", required=True, help="built fragment or standalone page (build.py --out ...)")
    ap.add_argument("--out", required=True, help="report folder")
    ap.add_argument("--sizes", default=",".join(SIZES))
    ap.add_argument("--only", default="", help="comma list of scenario screens (s1..s9,home,universe,profile,debug)")
    ap.add_argument("--seed", type=int, default=20261112)
    ap.add_argument("--settle", type=int, default=700, help="real ms before each measurement (keyframe animations)")
    ap.add_argument("--no-crops", action="store_true")
    ap.add_argument("--rerank", action="store_true", help="only rebuild the reports from --out/report.json")
    ap.add_argument("--merge", action="store_true", help="replace only the measured states in an existing --out/report.json")
    ap.add_argument("--jobs", type=int, default=1, help="measure the sizes in N parallel processes (default 1)")
    ap.add_argument("--part", default=None, help=argparse.SUPPRESS)  # internal: a --jobs worker writes raw results here
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if a.rerank:
        old = json.loads((out / "report.json").read_text())
        write_reports(out, old["states"], rank(old["states"], css_index()), old["failures"], old["meta"])
        print("re-ranked", out / "report.txt")
        return
    prev = json.loads((out / "report.json").read_text()) if a.merge and (out / "report.json").is_file() else None
    for d in ("shots", "crops"):
        (out / d).mkdir(parents=True, exist_ok=True)
        if not prev and not a.part:
            for f in (out / d).glob("*"):
                f.unlink()
    if any(p in out.parts for p in ("dist", "site")) and out.is_relative_to(APP):
        sys.exit("refusing to write into dist/ or site/")
    sizes = [s.strip() for s in a.sizes.split(",") if s.strip()]
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    t0 = time.time()
    if a.jobs > 1 and len(sizes) > 1 and not a.part:
        results, failures = measure_parallel(a, sizes, out)
    else:
        results, failures = measure(a, sizes, only, out)
    if a.part:
        Path(a.part).write_text(json.dumps({"results": results, "failures": failures}, ensure_ascii=False))
        return
    finish(a, out, prev, results, failures, sizes, t0)


def measure_parallel(a, sizes, out):
    """--jobs: one child process per size (at most a.jobs at once); results come back in size order."""
    import subprocess
    parts = out / "_parts"
    parts.mkdir(exist_ok=True)
    todo, running, done = list(sizes), [], {}
    while todo or running:
        while todo and len(running) < a.jobs:
            size = todo.pop(0)
            pf, log = parts / f"{size}.json", open(parts / f"{size}.log", "w")
            pf.unlink(missing_ok=True)
            cmd = [sys.executable, str(Path(__file__).resolve()), "--page", a.page, "--out", str(out), "--sizes", size,
                   "--seed", str(a.seed), "--settle", str(a.settle), "--part", str(pf)]
            cmd += ["--only", a.only] if a.only else []
            cmd += ["--no-crops"] if a.no_crops else []
            running.append((size, pf, log, subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)))
            print(f"[{size}] started in a worker process", flush=True)
        for item in list(running):
            size, pf, log, proc = item
            if proc.poll() is None:
                continue
            log.close()
            running.remove(item)
            try:
                done[size] = json.loads(pf.read_text())
            except Exception as e:
                done[size] = {"results": [], "failures": [f"{size}: worker exit {proc.returncode}, no results ({e}); see {log.name}"]}
            print(f"[{size}] done: {len(done[size]['results'])} measurements, {len(done[size]['failures'])} not driven", flush=True)
        time.sleep(0.5)
    results, failures = [], []
    for size in sizes:
        results += done[size]["results"]
        failures += done[size]["failures"]
    return results, failures


def measure(a, sizes, only, out):
    root, url, data, _ = page_for(a.page)
    httpd = serve(root, (url, data))
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    results, failures = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for size in sizes:
            print(f"[{size}]", flush=True)
            for name, fn, hash_ in SCENARIOS:
                if only and name not in only:
                    continue
                r = None
                try:
                    r = Run(browser, base, url, size, out, a.settle, not a.no_crops, a.seed, hash_)
                    fn(r)
                except Stuck as e:
                    failures.append(f"{size} {name} {getattr(fn, '__name__', '')}: {e}")
                    print(f"  NOT DRIVEN {size} {name}: {e}", flush=True)
                except Exception as e:  # a harness error must not stop the other states
                    failures.append(f"{size} {name}: {type(e).__name__}: {str(e)[:200]}")
                    print(f"  ERROR {size} {name}: {e}", flush=True)
                finally:
                    if r:
                        results.extend(r.results)
                        r.close()
        browser.close()
    httpd.shutdown()
    return results, failures


def finish(a, out, prev, results, failures, sizes, t0):
    if prev:
        new = {(x["state"], x["size"]): x for x in results}
        merged = [new.pop((x["state"], x["size"]), x) for x in prev["states"]]
        results = merged + list(new.values())
        failures = prev["failures"] + failures
        sizes = prev["meta"]["sizes"]
    groups = rank(results, css_index())
    meta = {"page": str(Path(a.page).resolve()), "seed": a.seed, "sizes": sizes,
            "when": time.strftime("%Y-%m-%d %H:%M"), "seconds": round(time.time() - t0)}
    write_reports(out, results, groups, failures, meta)
    print(f"\n{len(results)} state measurements, {len(groups)} issues, {len(failures)} scenario(s) not driven, "
          f"{meta['seconds']} s -> {out / 'report.txt'}")
    sys.exit(2 if failures else 0)


if __name__ == "__main__":
    main()
