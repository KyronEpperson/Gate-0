#!/usr/bin/env python3
"""Records worker tests: s6, profile, universe (+ storage unavailable, reduced motion, copy check).

Builds the real core + the Records screens with build.py, wraps the fragment in a test page, serves it on
localhost and drives it with Playwright (headless Chrome, 390x844). Screenshots go to test/records/shots/.
Usage: python3 test/records/run.py      (exit code 1 on any failure)
"""
import functools
import http.server
import json
import re
import subprocess
import sys
import threading
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = HERE / "out"
SHOTS = HERE / "shots"
HANDOFF = Path("/home/claude/gate0_handoff.txt")
OUT.mkdir(exist_ok=True)
SHOTS.mkdir(exist_ok=True)

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


# ------------------------------------------------------------------ build the test page
frag = OUT / "app.html"
r = subprocess.run([sys.executable, str(ROOT / "build.py"), "--screens", "s6,profile,universe,home",
                    "--out", str(frag)], capture_output=True, text=True)
print(r.stdout.strip() or r.stderr.strip())
if r.returncode != 0:
    sys.exit(1)

PRE = """<script>
(function(){
  var q = new URLSearchParams(location.search);
  if (q.get("storage") === "throw") {
    Object.defineProperty(window, "localStorage", { configurable: true, get: function(){ throw new Error("blocked"); } });
  } else if (q.get("seed")) {
    try { localStorage.clear(); var s = JSON.parse(decodeURIComponent(q.get("seed")));
      Object.keys(s).forEach(function(k){ localStorage.setItem("gate0." + k, JSON.stringify(s[k])); }); } catch(e) {}
  } else { try { localStorage.clear(); } catch(e) {} }
  window.__errors = [];
  window.addEventListener("error", function(e){ window.__errors.push(String(e.message)); });
})();
</script>"""
POST = """<script>
document.addEventListener("DOMContentLoaded", function(){
  setTimeout(function(){
    var q = new URLSearchParams(location.search);
    if (q.get("night")) Gate0.session.night = q.get("night");
    Gate0.go(q.get("screen") || "s6");
    window.__ready = true;
  }, 50);
});
</script>"""
page_html = ("<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\">"
             "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">"
             + PRE + "</head><body>\n" + frag.read_text(encoding="utf-8") + POST + "</body></html>")
(OUT / "page.html").write_text(page_html, encoding="utf-8")

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(OUT))
http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}/page.html"

# ------------------------------------------------------------------ handoff text for comparison
H = re.sub(r"\s+", "", HANDOFF.read_text(encoding="utf-8"))
QUESTIONS_HANDOFF = [
    "당신은 무엇을 믿나요?",
    "당신은 아침을 어떻게 보내나요?",
    "당신은 더 이상 견디지 않는 게 뭔가요?",
    "무서웠을 때 당신은 무엇을 했나요?",
    "당신은 더 이상 기다리지 않기로 한 게 뭔가요?",
]
CLOSING_HANDOFF = "당신의 현실은, 쌓인 선택들로 만들어지고 있습니다."


def in_handoff(s):
    return re.sub(r"\s+", "", s) in H


# ------------------------------------------------------------------ sample journals
today = date.today()
ym = today.strftime("%Y-%m")
prev = date(today.year - (today.month == 1), (today.month - 2) % 12 + 1, 1).strftime("%Y-%m")
ONE = [{"date": today.isoformat(), "night": "heavy", "wishCategory": None, "ride": "mist",
        "summary": "오늘 회의에서 했던 말이 계속 마음에 남아서 잠이 안 와요", "action": "내일, 하고 싶었던 일 하나를 5분만 시작해보세요",
        "actionDone": False, "affirmation": "x"}]
nights = ["plain", "hopeful", "heavy", "wish", "wish", "plain", "wish", "hopeful", "heavy", "wish", "plain", "hopeful"]
rides = ["train", "ferry", "comet", "liner", "mist", "elevator"]
cats = ["love", "career", "self", "other"]
MONTH = []
for i, n in enumerate(nights):
    d = min(1 + i, today.day)
    MONTH.append({"date": f"{ym}-{d:02d}", "night": n, "wishCategory": cats[i % 4] if n == "wish" else None,
                  "ride": rides[i % 6], "summary": "" if i % 5 == 2 else ["면접 결과가 잘 나왔으면 좋겠어요", "그냥 오늘은 조용히",
                  "엄마랑 다툰 게 마음에 걸려", "새 작업실을 열고 싶어"][i % 4],
                  "action": ["내일, 하고 싶었던 일 하나를 5분만 시작해보세요", "물 한 잔 마시고 창문 열기", "책 두 쪽 읽기"][i % 3],
                  "actionDone": i % 3 == 0, "affirmation": "x"})
for i in range(4):
    MONTH.append({"date": f"{prev}-{20 + i:02d}", "night": ["heavy", "plain"][i % 2], "wishCategory": None,
                  "ride": rides[(i + 2) % 6], "summary": "지난달의 기록", "action": "책 두 쪽 읽기",
                  "actionDone": True, "affirmation": "x"})
exp_visits = len(nights)
exp_done = sum(1 for e in MONTH if e["date"].startswith(ym) and e["actionDone"])
# most chosen this month: wish (4) beats plain/hopeful (3 each)
PROFILE = {"name": "김하늘", "year": "2031", "identity": "아침을 사랑하고, 두려움 앞에서도 한 걸음 내딛는 사람",
           "answers": ["나는 천천히 가도 결국 닿는다고 믿어요.", "창문을 열고 따뜻한 차를 마셔요.", "",
                       "작게라도 일단 시작했어요.", "허락을 기다리는 것."], "createdAt": "2026-11-01T12:00:00.000Z"}


def url(screen, seed=None, storage=None, night=None):
    q = [f"screen={screen}"]
    if seed is not None:
        q.append("seed=" + json.dumps(seed, ensure_ascii=False))
    if storage:
        q.append("storage=" + storage)
    if night:
        q.append("night=" + night)
    from urllib.parse import quote
    return BASE + "?" + "&".join(p.split("=", 1)[0] + "=" + quote(p.split("=", 1)[1]) for p in q)


def open_page(browser, u, reduced=False):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              reduced_motion="reduce" if reduced else "no-preference")
    # Block the Three.js CDN and the fonts: nothing here may wait for them.
    ctx.route(re.compile(r"^https?://(?!127\.0\.0\.1).*"), lambda route: route.abort())
    page = ctx.new_page()
    page.goto(u)
    page.wait_for_function("window.__ready === true")
    page.wait_for_timeout(1100)  # cross-fade + entrance
    return ctx, page


def shot(page, name, scroll_bottom=False):
    if scroll_bottom:
        page.evaluate("var s=document.querySelector('.g0-screen:not(.g0-leaving)'); s.scrollTop = s.scrollHeight")
        page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / f"{name}.png"))


def store(page, key):
    return page.evaluate(f"Gate0.store.get({json.dumps(key)}, null)")


def cur(page):
    return page.evaluate("Gate0.current()")


def active(sel):
    return f".g0-screen:not(.g0-leaving) {sel}"


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])

    # ---------------------------------------------------------------- s6, first visit
    print("s6 first visit")
    ctx, page = open_page(browser, url("s6"))
    shown = []
    shot(page, "s6_q1")
    answers = ["나는 천천히 가도 결국 닿는다고 믿어요.", "창문을 열고 따뜻한 차를 마셔요.", "", "작게라도 일단 시작했어요.",
               "허락을 기다리는 것."]
    for i in range(5):
        shown.append(page.inner_text(active(".g0r-question")))
        check(page.is_visible(active(".g0r-skip")), f"q{i + 1}: 건너뛰기 visible")
        if answers[i]:
            page.fill(active("textarea"), answers[i])
        if i == 2:
            shot(page, "s6_q3_blank")
        page.click(active("button:has-text('다음')"))
        page.wait_for_timeout(250)
    check(shown == QUESTIONS_HANDOFF, "five questions shown in order, exactly as in the handoff")
    labels = page.eval_on_selector_all(active(".g0r-label"), "ns => ns.map(n => n.textContent)")
    check(labels == ["이름", "연도", "한 줄 정체성"], f"detail labels {labels}")
    # IME: Enter during composition must not move on; after compositionend it does.
    page.focus("#g0r-s6-name")
    page.fill("#g0r-s6-name", "김하늘")
    page.evaluate("""() => { const n = document.getElementById('g0r-s6-name');
      n.dispatchEvent(new CompositionEvent('compositionstart'));
      n.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', isComposing:true, keyCode:229, bubbles:true})); }""")
    check(page.evaluate("document.activeElement.id") == "g0r-s6-name", "IME: Enter mid-composition stays put")
    page.evaluate("""() => { const n = document.getElementById('g0r-s6-name');
      n.dispatchEvent(new CompositionEvent('compositionend'));
      n.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true})); }""")
    check(page.evaluate("document.activeElement.id") == "g0r-s6-year", "IME: Enter after composition moves to 연도")
    page.fill("#g0r-s6-year", "2031")
    page.fill("#g0r-s6-identity", PROFILE["identity"])
    shot(page, "s6_details")
    page.click(active("button:has-text('저장하기')"))
    page.wait_for_timeout(700)
    shot(page, "s6_card")
    prof = store(page, "profile")
    check(prof is not None and set(prof) == {"name", "year", "identity", "answers", "createdAt"}, "profile saved with schema keys")
    check(prof and prof["answers"] == answers and prof["name"] == "김하늘" and prof["year"] == "2031", "profile values")
    check(page.inner_text(active(".g0r-card__name")) == "김하늘", "card shows the name")
    page.click(active("button:has-text('계속')"))
    page.wait_for_timeout(200)
    check(cur(page) == "s7", f"after the card, Gate0.next() goes on to s7 (got {cur(page)})")
    check(page.evaluate("window.__errors") == [], "no page errors")
    ctx.close()

    # back button keeps answers
    ctx, page = open_page(browser, url("s6"))
    page.fill(active("textarea"), "첫 답")
    page.click(active("button:has-text('다음')"))
    page.wait_for_timeout(200)
    page.click(active("button:has-text('이전')"))
    page.wait_for_timeout(200)
    check(page.input_value(active("textarea")) == "첫 답", "이전 keeps what was written")
    ctx.close()

    # skip the whole step
    print("s6 skip")
    ctx, page = open_page(browser, url("s6", night="wish"))
    page.click(active(".g0r-skip"))
    page.wait_for_timeout(200)
    check(cur(page) == "s7" and store(page, "profile") is None, "건너뛰기 leaves quietly, nothing saved")
    ctx.close()
    # all blank then 저장하기 = same as skip
    ctx, page = open_page(browser, url("s6"))
    for i in range(5):
        page.click(active("button:has-text('다음')"))
        page.wait_for_timeout(150)
    page.click(active("button:has-text('저장하기')"))
    page.wait_for_timeout(200)
    check(cur(page) == "s7" and store(page, "profile") is None, "all blank + 저장하기 saves nothing and moves on")
    ctx.close()

    # ---------------------------------------------------------------- profile
    print("profile")
    ctx, page = open_page(browser, url("profile", seed={"profile": PROFILE}))
    shot(page, "profile_card")
    shot(page, "profile_card_bottom", scroll_bottom=True)
    dts = page.eval_on_selector_all(active(".g0r-qa__q"), "ns => ns.map(n => n.textContent)")
    check(dts == QUESTIONS_HANDOFF, "profile: five questions exactly as in the handoff")
    page.click(active("button:has-text('고치기')"))
    page.wait_for_timeout(300)
    shot(page, "profile_edit")
    page.fill("#g0r-p-a2", "남의 기준에 맞추는 것.")
    page.fill("#g0r-p-identity", "새로운 한 줄")
    page.click(active("button:has-text('저장하기')"))
    page.wait_for_timeout(300)
    prof = store(page, "profile")
    check(prof["answers"][2] == "남의 기준에 맞추는 것." and prof["identity"] == "새로운 한 줄"
          and prof["createdAt"] == PROFILE["createdAt"], "profile edit saved, createdAt kept")
    check("남의 기준에 맞추는 것." in page.inner_text(active(".g0r-qa")), "edited answer readable on the card")
    ctx.close()
    ctx, page = open_page(browser, url("profile"))
    shot(page, "profile_empty")
    page.click(active("button:has-text('만들기')"))
    page.wait_for_timeout(200)
    check(cur(page) == "s6", "profile empty state -> 만들기 opens s6")
    page.click(active(".g0r-skip"))
    page.wait_for_timeout(200)
    check(cur(page) == "profile", "s6 opened from profile returns to profile")
    ctx.close()

    # ---------------------------------------------------------------- universe
    print("universe")
    ctx, page = open_page(browser, url("universe"))
    shot(page, "universe_empty")
    stats = page.eval_on_selector_all(active(".g0r-stat__value"), "ns => ns.map(n => n.textContent)")
    check(stats == ["0", "—", "0"], f"empty: summary {stats}")
    closing = page.inner_text(active(".g0r-closing")).strip()
    check(closing == CLOSING_HANDOFF and in_handoff(closing), "closing line exactly as in the handoff")
    ctx.close()

    ctx, page = open_page(browser, url("universe", seed={"journal": ONE}))
    shot(page, "universe_one")
    stats = page.eval_on_selector_all(active(".g0r-stat__value"), "ns => ns.map(n => n.textContent)")
    check(stats == ["1", "무거운 밤", "0"], f"one entry: summary {stats}")
    summ = page.inner_text(active(".g0r-entry__summary"))
    check(summ == "“오늘 회의에서 했던 말이 계속 마음에…”", f"summary clipped to 20 chars: {summ}")
    page.click(active(".g0r-move__label"))
    page.wait_for_timeout(200)
    check(store(page, "journal")[0]["actionDone"] is True, "tap marks the small move done (saved)")
    check(page.eval_on_selector_all(active(".g0r-stat__value"), "ns => ns[2].textContent") == "1", "done count updates")
    shot(page, "universe_one_done")
    page.click(active(".g0r-move__label"))
    page.wait_for_timeout(200)
    check(store(page, "journal")[0]["actionDone"] is False, "tap again un-marks it")
    ctx.close()

    ctx, page = open_page(browser, url("universe", seed={"journal": MONTH}))
    shot(page, "universe_month")
    shot(page, "universe_month_bottom", scroll_bottom=True)
    stats = page.eval_on_selector_all(active(".g0r-stat__value"), "ns => ns.map(n => n.textContent)")
    check(stats == [str(exp_visits), "간절한 밤", str(exp_done)], f"month: summary {stats} (expected {exp_visits}, 간절한 밤, {exp_done})")
    n_items = page.eval_on_selector_all(active(".g0r-entry"), "ns => ns.length")
    check(n_items == len(MONTH), f"all {len(MONTH)} entries listed ({n_items})")
    dates = page.eval_on_selector_all(active(".g0r-entry__date"), "ns => ns.map(n => n.getAttribute('datetime'))")
    check(dates == sorted(dates, reverse=True), "newest first")
    months = page.eval_on_selector_all(active(".g0r-month"), "ns => ns.map(n => n.textContent)")
    check(len(months) == 1, f"one heading for the previous month: {months}")
    text = page.inner_text(active(".g0r-wrap"))
    check(not re.search(r"연속|스트릭|streak|일째|째 날", text, re.I), "no streak / consecutive-day language")
    check(page.evaluate("document.querySelector('.g0-screen:not(.g0-leaving)').scrollWidth <= 390"), "no horizontal scroll")
    ctx.close()

    # ---------------------------------------------------------------- 360px width
    ctx = browser.new_context(viewport={"width": 360, "height": 740}, device_scale_factor=2)
    ctx.route(re.compile(r"^https?://(?!127\.0\.0\.1).*"), lambda route: route.abort())
    for scr, seed in (("universe", {"journal": MONTH}), ("profile", {"profile": PROFILE}), ("s6", None)):
        page = ctx.new_page()
        page.goto(url(scr, seed=seed))
        page.wait_for_function("window.__ready === true")
        page.wait_for_timeout(900)
        sw = page.evaluate("Math.max(document.documentElement.scrollWidth, document.querySelector('.g0-screen:not(.g0-leaving)').scrollWidth)")
        check(sw <= 360, f"360px: {scr} has no horizontal scroll ({sw})")
        small = page.evaluate("""() => [...document.querySelectorAll('.g0-screen:not(.g0-leaving) button, .g0-screen:not(.g0-leaving) .g0r-move__label')]
            .filter(b => b.offsetParent).map(b => b.getBoundingClientRect()).filter(r => r.height < 44 || r.width < 44).length""")
        check(small == 0, f"360px: {scr} touch targets >= 44px")
        page.close()
    ctx.close()

    # ---------------------------------------------------------------- reduced motion
    print("reduced motion")
    ctx, page = open_page(browser, url("universe", seed={"journal": ONE}), reduced=True)
    anim = page.evaluate("getComputedStyle(document.querySelector('.g0-screen:not(.g0-leaving) .g0r-summary')).animationName")
    check(anim == "g0r-fade", f"reduced motion uses the plain fade ({anim})")
    shot(page, "universe_reduced")
    ctx.close()

    # ---------------------------------------------------------------- storage unavailable
    print("storage throws")
    ctx, page = open_page(browser, url("s6", storage="throw"))
    for i in range(5):
        page.fill(active("textarea"), f"답 {i + 1}")
        page.click(active("button:has-text('다음')"))
        page.wait_for_timeout(150)
    page.fill("#g0r-s6-name", "메모리")
    page.click(active("button:has-text('저장하기')"))
    page.wait_for_timeout(400)
    check(page.inner_text(active(".g0r-card__name")) == "메모리", "storage throwing: card still shown")
    page.evaluate("Gate0.go('profile')")
    page.wait_for_timeout(900)
    check("답 3" in page.inner_text(active(".g0r-qa")), "storage throwing: profile reads from memory")
    page.evaluate("Gate0.store.set('journal', " + json.dumps(ONE, ensure_ascii=False) + "); Gate0.go('universe')")
    page.wait_for_timeout(900)
    page.click(active(".g0r-move__label"))
    page.wait_for_timeout(200)
    check(store(page, "journal")[0]["actionDone"] is True, "storage throwing: mark done works in memory")
    check(page.evaluate("window.__errors") == [], "storage throwing: no page errors")
    shot(page, "universe_memory")
    ctx.close()

    browser.close()

srv.shutdown()

# ------------------------------------------------------------------ static checks on my files
print("static")
mine = [ROOT / "src/screens" / f for f in ("s6.js", "s6.css", "universe.js", "universe.css", "profile.js", "profile.css")]
mine.append(ROOT / "src/core/mail-config.js")
allowed_hex = {"#1b1a3a", "#26254d", "#c9b6e4", "#f4c95d", "#fbf9f6"}
for f in mine:
    s = f.read_text(encoding="utf-8")
    hexes = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", s)} - allowed_hex
    hexes = {h for h in hexes if not re.search(re.escape(h) + r"['\"]?\)", s.lower()) or True}
    hexes -= {"#23n"}  # url-encoded '#' in the SVG grain filter reference
    check(not hexes, f"{f.name}: no colours outside the tokens {sorted(hexes) if hexes else ''}")
    rg = [m for m in re.findall(r"rgba?\(([^)]*)\)", s) if not re.match(r"\s*(0,\s*0,\s*0|255,\s*255,\s*255)\s*,", m)]
    check(not rg, f"{f.name}: rgba only black/white alpha {rg if rg else ''}")
    check(not re.search(r"\b100vh\b|alert\(|confirm\(|prompt\(", s), f"{f.name}: no 100vh / alert / confirm / prompt")
    check(not re.search(r"연속|스트릭|streak", s, re.I), f"{f.name}: no streak wording")

print()
print("FAILED: " + str(len(FAILS)) if FAILS else "ALL PASSED")
sys.exit(1 if FAILS else 0)
