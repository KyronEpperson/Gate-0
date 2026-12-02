#!/usr/bin/env python3
"""L11 check: S9 writes tonight's journal entry as soon as arrival begins and updates that same entry.
Expects `python3 -m http.server 8765` in /home/claude/gate0_app. Exits 1 on any failure.

A. Abandon at each of the six steps (context closed mid-step): exactly one entry, the exact eight keys in
   schema order, fields known so far (affirmation from step 2, action from step 4, empty forms before),
   actionDone false. The stored journal is then rendered by the real My Universe screen (universe.js):
   one entry, visits 1, a checkbox only when the move was shown, summary/night/ride shown.
B. Ticking/unticking at step 4 adds no entry and changes no field.
C. After an abandoned night, a reload is a new night: no new entry until that night reaches arrival,
   then exactly one more.
D. A normally completed night: one entry, identical to the pre-L11 rule (action = session.action,
   affirmation = session.affirmation, actionDone false), unchanged by the closing step."""
import os as _os  # regress: page/tree/output come from test/regress/run.py
G0_ROOT = _os.environ.get('G0_ROOT', '')
G0_OUT = _os.environ.get('G0_OUT') or __import__('tempfile').mkdtemp(prefix='g0_regress_')
import json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SHOTS = Path(G0_OUT) / "shots"; SHOTS.mkdir(parents=True, exist_ok=True)
import functools, http.server, shutil, threading
(Path(G0_ROOT) / "fix" / "L11").mkdir(parents=True, exist_ok=True)
shutil.copy(HERE / "universe.html", Path(G0_ROOT) / "fix" / "L11" / "universe.html")
class _Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass
_SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Q, directory=G0_ROOT))
threading.Thread(target=_SRV.serve_forever, daemon=True).start()
ARR = f"http://localhost:{_SRV.server_address[1]}/test/arrival/index.html?"
UNI = f"http://localhost:{_SRV.server_address[1]}/fix/L11/universe.html"
KEYS = ["date", "night", "wishCategory", "ride", "summary", "action", "actionDone", "affirmation"]
TEXT = "오늘은 회의가 길어서 조금 지쳤지만 저녁은 맛있었다"

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + (("  -- " + str(detail)) if detail and not ok else ""), flush=True)

def new_page(browser, state=None):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, storage_state=state)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort())
    page.add_init_script("try { delete Navigator.prototype.share; delete Navigator.prototype.canShare; } catch (e) {}")
    return ctx, page, errs

def sel(k): return f'[data-screen="s9"] .s9-step--{k}.is-in'
def journal(page): return page.evaluate("Gate0.store.get('journal', [])")

def advance_to(page, target, tick_toggles=0):
    """Walk s9 up to step `target` (shown). Returns snapshots of the journal after each step was shown."""
    snaps = {}
    for k in range(1, target + 1):
        page.wait_for_selector(sel(k), timeout=20000)
        snaps[k] = journal(page)
        if k == 4 and tick_toggles:
            for _ in range(tick_toggles):
                page.click(sel(4) + " .s9-check")
            snaps["tick"] = journal(page)
        if k == target:
            break
        if k == 5:
            page.click(sel(5) + ' button:has-text("건너뛰기")')
        else:
            page.wait_for_selector(sel(k) + " .s9-next.is-in button", timeout=20000)
            page.click(sel(k) + " .s9-next button")
    return snaps

def expected(step, s):
    return {"affirmation": s["affirmation"] if step >= 2 else "", "action": s["action"] if step >= 4 else ""}

def check_entry(tag, e, step, s, night, ride, cat=None, text=TEXT):
    check(f"{tag}: keys are exactly the schema, in order", list(e.keys()) == KEYS, list(e.keys()))
    want = expected(step, s)
    summ = "".join(list(re.sub(r"\s+", " ", text).strip())[:20])
    ok = (re.fullmatch(r"\d{4}-\d{2}-\d{2}", e["date"]) and e["night"] == night and e["ride"] == ride
          and e["wishCategory"] == (cat if night == "wish" else None) and e["summary"] == summ
          and e["actionDone"] is False and e["affirmation"] == want["affirmation"] and e["action"] == want["action"])
    check(f"{tag}: fields known so far (affirmation {'set' if want['affirmation'] else 'empty'}, "
          f"action {'set' if want['action'] else 'empty'})", ok, json.dumps(e, ensure_ascii=False))

def universe_view(browser, state, tag, entry):
    ctx, page, errs = new_page(browser, state)
    page.goto(UNI)
    page.wait_for_selector(".g0r-universe .g0r-entry", timeout=10000)
    page.wait_for_timeout(400)
    info = page.evaluate("""() => ({
        n: document.querySelectorAll('.g0r-entry').length,
        boxes: document.querySelectorAll('.g0r-entry .g0r-move__box').length,
        visits: document.querySelectorAll('.g0r-stat__value')[0].textContent,
        night: document.querySelector('.g0r-entry__night').textContent,
        ride: document.querySelector('.g0r-entry__ride').textContent,
        summary: document.querySelector('.g0r-entry__summary').textContent,
        action: (document.querySelector('.g0r-move__action') || {}).textContent || '',
        hs: document.documentElement.scrollWidth - innerWidth })""")
    page.screenshot(path=str(SHOTS / f"universe-{tag}.png"), full_page=True)
    check(f"{tag}: My Universe shows one entry, visits 1", info["n"] == 1 and info["visits"] == "1", info)
    check(f"{tag}: My Universe checkbox only when the move was shown",
          info["boxes"] == (1 if entry["action"] else 0) and info["action"] == entry["action"], info)
    check(f"{tag}: My Universe shows night, ride, summary (no blank/undefined)",
          info["night"] not in ("", "—") and info["ride"] not in ("", "—") and info["summary"].startswith("“")
          and "undefined" not in json.dumps(info, ensure_ascii=False) and info["hs"] <= 0, info)
    check(f"{tag}: My Universe no page errors", not errs, errs)
    ctx.close()

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        cases = [(1, "plain", "train", None), (2, "hopeful", "comet", None), (3, "heavy", "mist", None),
                 (4, "wish", "elevator", "career"), (5, "plain", "ferry", None), (6, "heavy", "liner", None)]
        # A + B + C
        for step, night, ride, cat in cases:
            tag = f"abandon@{step}"
            q = f"clear=1&night={night}&ride={ride}" + (f"&cat={cat}" if cat else "")
            ctx, page, errs = new_page(browser)
            page.goto(ARR + q)
            snaps = advance_to(page, step, tick_toggles=(3 if step == 4 else 0))
            s = page.evaluate("Gate0.session")
            for k in range(1, step + 1):
                check(f"{tag}: after step {k} shown, exactly one entry", len(snaps[k]) == 1, len(snaps[k]))
            if "tick" in snaps:
                check(f"{tag}: ticking 3x adds no entry, changes nothing", snaps["tick"] == snaps[4], snaps["tick"])
            state = ctx.storage_state()  # what is on disk when the app is closed now
            check(f"{tag}: no page errors", not errs, errs)
            ctx.close()
            stored = json.loads(next((o["value"] for org in state["origins"] for o in org["localStorage"]
                                      if o["name"] == "gate0.journal"), "[]"))
            check(f"{tag}: stored journal after close has exactly one entry", len(stored) == 1, len(stored))
            if stored:
                check_entry(tag, stored[0], step, s, night, ride, cat)
                universe_view(browser, state, f"step{step}", stored[0])
            if step in (1, 3):
                # C: reload = a new night. No entry until it reaches arrival; then exactly one more.
                ctx, page, errs = new_page(browser, state)
                page.goto(ARR + "night=hopeful&ride=ferry")
                page.wait_for_selector(sel(1), timeout=20000)
                j = journal(page)
                check(f"{tag}: reload -> arrival of the next night adds exactly one entry", len(j) == 2, len(j))
                check(f"{tag}: previous night's partial entry left untouched", j[0] == stored[0], j[0] if j else None)
                ctx.close()
        # D: a normal night
        ctx, page, errs = new_page(browser)
        page.goto(ARR + "clear=1&night=wish&cat=love&ride=elevator")
        advance_to(page, 6, tick_toggles=1)
        page.wait_for_selector(sel(6) + " .s9-next.is-in button", timeout=20000)
        before_home = journal(page)
        page.click(sel(6) + " .s9-next button")
        page.wait_for_timeout(300)
        s = page.evaluate("Gate0.session"); j = journal(page)
        check("complete: home reached", page.evaluate("Gate0.current()") == "home")
        check("complete: exactly one entry", len(j) == 1, len(j))
        if j:
            e = j[0]
            old_rule = {"date": e["date"], "night": "wish", "wishCategory": "love", "ride": "elevator",
                        "summary": "".join(list(TEXT)[:20]), "action": s["action"] or "", "actionDone": False,
                        "affirmation": s["affirmation"] or ""}
            check("complete: entry identical to the pre-L11 rule", list(e.items()) == list(old_rule.items()),
                  json.dumps(e, ensure_ascii=False))
            check("complete: entry unchanged between closing and home", before_home == j)
        check("complete: no page errors", not errs, errs)
        ctx.close()
        browser.close()
    bad = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(bad)}/{len(results)} checks passed")
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
