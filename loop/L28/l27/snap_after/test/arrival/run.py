#!/usr/bin/env python3
"""S9 arrival test driver. Headless Chrome at 390x844 via Playwright.
Serves nothing itself: expects `python3 -m http.server 8765` running in /home/claude/gate0_app.
Usage: python3 test/arrival/run.py      Screenshots and card PNGs go to test/arrival/shots/."""
import base64, json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SHOTS = HERE / "shots"; SHOTS.mkdir(exist_ok=True)
HANDOFF = Path("/home/claude/gate0_handoff.txt").read_text(encoding="utf-8")
BASE = "http://localhost:8765/test/arrival/index.html"

# Fixed S9 strings as they stand in the handoff (section 4, S9; 8; 12).
FIXED = {
    "arrival": "도착했습니다. 당신은 새로운 Verse에 착륙했습니다.",
    "affirmationLabel": "오늘의 확언",
    "futureLabel": "미래의 나로부터",
    "actionLabel": "내일의 작은 이동",
    "actionCheck": "내일 해볼게요",
    "emailLabel": "아침 도착 리포트 받기",
    "mailPending": "준비 중",
    "closing": "이제 편안히 쉬어도 됩니다. 좋은 밤. 내일 다시 만나요.",
    "foreshadow": "눈을 감으면, 여행은 계속됩니다.",
}
STEP_EXPECT = {1: ["arrival"], 2: ["affirmationLabel"], 3: ["futureLabel"], 4: ["actionLabel", "actionCheck"],
               5: ["emailLabel"], 6: ["closing", "foreshadow"]}
JOURNAL_KEYS = ["date", "night", "wishCategory", "ride", "summary", "action", "actionDone", "affirmation"]

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (("  -- " + detail) if detail and not ok else ""))

def norm(s): return re.sub(r"\s+", " ", s).strip()

def run_scenario(browser, tag, query, *, reduced=False, shots=True, cards=False, share_stub=False,
                 email="traveler@example.com", skip_email=False, keep_storage=False, expect_note=None, size=(390, 844)):
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, device_scale_factor=2,
                              reduced_motion="reduce" if reduced else "no-preference",
                              storage_state=keep_storage or None)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "net::" not in m.text
            and "Failed to load resource" not in m.text else None)
    # no network beyond localhost in this sandbox: fonts and Three.js fail fast (= "Three.js blocked")
    page.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort())
    if share_stub:
        page.add_init_script("""
          window.__shared = [];
          navigator.canShare = function (d) { return !!(d && d.files && d.files.length); };
          navigator.share = function (d) { window.__shared.push({ n: d.files.length, name: d.files[0].name,
            type: d.files[0].type, size: d.files[0].size }); return Promise.resolve(); };
        """)
    else:
        page.add_init_script("try { delete Navigator.prototype.share; delete Navigator.prototype.canShare; } catch (e) {}")
    page.goto(BASE + "?" + query)
    page.wait_for_selector('[data-screen="s9"] .s9-step--1.is-in')
    texts = {}
    for step in range(1, 7):
        sel = f'[data-screen="s9"] .s9-step--{step}.is-in'
        page.wait_for_selector(sel, timeout=15000)
        if step == 6:
            page.wait_for_selector(sel + " .s9-next.is-in button", timeout=20000)
        elif step != 5:
            page.wait_for_selector(sel + " .s9-next.is-in button", timeout=15000)
        if step == 2:
            page.wait_for_selector(sel + " .s9-tools.is-in")
        page.wait_for_timeout(1700)  # let fades settle before the picture
        texts[step] = page.eval_on_selector(sel, "e => e.textContent")
        hs = page.evaluate("""() => { const st = document.querySelector('.s9-stage'), sc = document.querySelector('[data-screen=s9]');
            return [st.scrollWidth - st.clientWidth, sc.scrollWidth - sc.clientWidth, document.documentElement.scrollWidth - innerWidth]; }""")
        check(f"{tag}: step {step} no horizontal scroll at {size[0]}px", max(hs) <= 0, str(hs))
        if shots:
            page.screenshot(path=str(SHOTS / f"{tag}-step{step}.png"))
        if step == 2 and cards:
            for kind in ("share", "wallpaper"):
                label = "카드 저장·공유" if kind == "share" else "배경화면 받기"
                page.click(f'{sel} .s9-tools button:has-text("{label}")')
                if share_stub:
                    page.wait_for_function("window.__shared && window.__shared.length >= %d" % (1 if kind == "share" else 2))
                    continue
                page.wait_for_selector(".s9-preview.is-in img.s9-preview-img")
                page.wait_for_timeout(700)
                info = page.evaluate("""() => { const i = document.querySelector('.s9-preview-img');
                    const a = document.querySelector('.s9-download');
                    return { src: i.src, w: i.naturalWidth, h: i.naturalHeight,
                             href: a && a.href, dl: a && a.download,
                             hint: document.querySelector('.s9-hint').textContent }; }""")
                png = base64.b64decode(info["src"].split(",", 1)[1])
                (SHOTS / f"{tag}-card-{kind}.png").write_bytes(png)
                want = (1080, 1350) if kind == "share" else (1170, 2532)
                check(f"{tag}: {kind} image size {want}", (info["w"], info["h"]) == want, str((info["w"], info["h"])))
                check(f"{tag}: {kind} download link (blob, filename)", (info["href"] or "").startswith("blob:") and info["dl"].endswith(".png"))
                check(f"{tag}: {kind} press-and-hold hint", info["hint"] == "이미지를 길게 눌러 저장하세요.")
                page.screenshot(path=str(SHOTS / f"{tag}-preview-{kind}.png"))
                page.click('.s9-preview button:has-text("닫기")')
            if share_stub:
                shared = page.evaluate("window.__shared")
                check(f"{tag}: Web Share called with PNG files", len(shared) == 2 and all(s["type"] == "image/png" and s["size"] > 10000 for s in shared), json.dumps(shared))
                check(f"{tag}: no fallback preview when share works", page.query_selector(".s9-preview") is None)
        if step == 4:
            page.click(sel + " .s9-check")
            check(f"{tag}: checkbox sets actionAccepted", page.evaluate("Gate0.session.actionAccepted") is True)
        if step == 5:
            prefill = page.eval_on_selector(sel + " input.s9-email", "e => e.value")
            texts["prefill"] = prefill
            if skip_email:
                page.click(sel + ' button:has-text("건너뛰기")')
                continue
            if not prefill:
                page.fill(sel + " input.s9-email", "not-an-email")
                page.click(sel + ' button:has-text("받기")')
                check(f"{tag}: invalid email gets a gentle note, no mail call",
                      page.eval_on_selector(sel + " .s9-note", "e => e.textContent") == "이메일 주소를 한 번 더 확인해 주세요."
                      and page.evaluate("Gate0.mailCalls.length") == 0)
                page.fill(sel + " input.s9-email", email)
            page.click(sel + ' button:has-text("받기")')
            page.wait_for_selector(sel + " .s9-note.is-in")
            page.wait_for_selector(sel + " .s9-next.is-in button", timeout=15000)
            page.wait_for_timeout(1300)
            note = page.eval_on_selector(sel + " .s9-note", "e => e.textContent")
            texts[5] = page.eval_on_selector(sel, "e => e.textContent")
            if shots:
                page.screenshot(path=str(SHOTS / f"{tag}-step5-after.png"))
            if expect_note:
                check(f"{tag}: mail note", expect_note in note, note)
            calls = page.evaluate("Gate0.mailCalls")
            s = page.evaluate("Gate0.session")
            check(f"{tag}: mail.subscribe got STATE/VEHICLE/ACTION", len(calls) == 1 and set(calls[0]["merge"]) == {"STATE", "VEHICLE", "ACTION"}
                  and calls[0]["merge"]["ACTION"] == s["action"] and calls[0]["merge"]["STATE"] and calls[0]["merge"]["VEHICLE"], json.dumps(calls, ensure_ascii=False))
            check(f"{tag}: email remembered", page.evaluate("Gate0.store.get('email')") == (prefill or email))
        page.click(sel + " .s9-next button")
    # after the closing: home
    page.wait_for_timeout(300)
    check(f"{tag}: home button goes to home", page.evaluate("Gate0.current()") == "home")
    data = page.evaluate("""() => ({ s: Gate0.session, j: Gate0.store.get('journal', []),
        A: Gate0.content.affirmations, profile: Gate0.store.get('profile', null) })""")
    state = ctx.storage_state()
    ctx.close()
    check(f"{tag}: no page errors", not errors, "; ".join(errors))
    return texts, data, state

def check_content(tag, data, query):
    q = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
    s, A, j = data["s"], data["A"], data["j"]
    night = q.get("night", "plain")
    pool = A["wish"][q.get("cat", "love")] if night == "wish" else A[night]
    check(f"{tag}: affirmation from the {night}{'/' + q.get('cat', '') if night == 'wish' else ''} pool", s["affirmation"] in pool, s["affirmation"])
    if data["profile"]:
        answers = [a.strip() for a in data["profile"]["answers"] if a.strip()]
        check(f"{tag}: future note is one of her own answers", s["futureNote"] in answers, s["futureNote"])
    else:
        check(f"{tag}: future note from fallback drafts", s["futureNote"] in A["futureFallback"], s["futureNote"])
    check(f"{tag}: action from the small-move pool", s["action"] in A["actions"], s["action"])
    e = j[-1] if j else {}
    ok = (list(e.keys()) == JOURNAL_KEYS and re.fullmatch(r"\d{4}-\d{2}-\d{2}", e["date"])
          and e["night"] == night and e["actionDone"] is False and e["affirmation"] == s["affirmation"]
          and e["action"] == s["action"] and e["ride"] == q.get("ride", "ferry")
          and (e["wishCategory"] == (q.get("cat", "love") if night == "wish" else None))
          and isinstance(e["summary"], str) and len(e["summary"]) <= 20)
    check(f"{tag}: journal entry matches schema", ok, json.dumps(e, ensure_ascii=False))
    return e

def copy_check(tag, texts):
    for key, s in FIXED.items():
        check(f"copy: '{s}' is in the handoff verbatim", s in HANDOFF)
    for step, keys in STEP_EXPECT.items():
        for k in keys:
            check(f"{tag}: step {step} shows '{FIXED[k]}' exactly", FIXED[k] in texts[step], norm(texts[step])[:120])
    check(f"{tag}: '준비 중' shown when mail is pending", FIXED["mailPending"] in texts[5])
    # nothing from section 10 / 12 crept in
    alltext = " ".join(v for v in texts.values() if isinstance(v, str))
    for bad in ["Don't Panic", "Verse Jumping", "비우기", "치료", "우울"]:
        check(f"{tag}: no '{bad}'", bad not in alltext)

def static_colors():
    # only the five tokens, plus black/white alpha
    allowed = {"#1b1a3a", "#26254d", "#c9b6e4", "#f4c95d", "#fbf9f6"}
    for f in ["src/screens/s9.css", "src/screens/s9.js"]:
        txt = (HERE.parent.parent / f).read_text(encoding="utf-8")
        hexes = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", txt)} - {"#n"}
        rgbas = set(re.findall(r"rgba?\(([^)]*)\)", txt))
        bad_rgb = [r for r in rgbas if not re.fullmatch(r"\s*(0\s*,\s*0\s*,\s*0|255\s*,\s*255\s*,\s*255)\s*(,\s*[\d.]+\s*)?", r)]
        check(f"colours: {f} uses tokens only", hexes <= allowed and not bad_rgb, str((hexes - allowed, bad_rgb)))

def main():
    sys.path.insert(0, str(HERE.parent))
    import make_harness
    make_harness.ensure("arrival")  # shell part of index.html from src/core/shell.html
    static_colors()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        # A: plain night, no profile, pending mail, full screenshots + both card images (fallback path)
        q = "clear=1&night=plain&ride=train"
        t, d, state = run_scenario(browser, "plain", q, cards=True, expect_note="준비 중")
        check_content("plain", d, q); copy_check("plain", t)
        # A2: same browser storage, next night: email is prefilled; skip works
        q2 = "night=hopeful&ride=comet"
        t2, d2, _ = run_scenario(browser, "hopeful-return", q2, shots=False, skip_email=True, keep_storage=state)
        check("return visit: email prefilled", t2.get("prefill") == "traveler@example.com", t2.get("prefill"))
        check_content("hopeful-return", d2, q2)
        check("return visit: journal now has 2 entries", len(d2["j"]) == 2)
        check("return visit: skipped email -> no mail call, session.email empty", d2["s"]["email"] in (None, ""))
        # B: heavy night, no profile
        q = "clear=1&night=heavy&ride=mist&text=" + "가" * 40
        t, d, _ = run_scenario(browser, "heavy", q, expect_note="준비 중")
        e = check_content("heavy", d, q)
        check("heavy: summary is the first 20 characters", e.get("summary") == "가" * 20)
        # C: wish nights with a saved profile (each category)
        for cat in ("love", "career", "self", "other"):
            q = f"clear=1&night=wish&cat={cat}&ride=elevator&profile=1"
            t, d, _ = run_scenario(browser, f"wish-{cat}", q, shots=(cat == "love"), cards=(cat == "love"),
                                   share_stub=(cat == "love"), expect_note="준비 중")
            check_content(f"wish-{cat}", d, q)
        # D: reduced motion (and Three.js blocked, as in every run here), with profile and an arrival image
        q = "clear=1&night=plain&ride=liner&profile=1&slot=1&text="
        t, d, _ = run_scenario(browser, "reduced-slot", q, reduced=True, cards=True, expect_note="준비 중")
        e = check_content("reduced-slot", d, q)
        check("reduced-slot: empty text -> empty summary", e.get("summary") == "")
        copy_check("reduced-slot", t)
        # D2: narrow phone, 360px
        q = "clear=1&night=wish&cat=career&ride=comet&profile=1"
        t, d, _ = run_scenario(browser, "w360", q, size=(360, 740), expect_note="준비 중")
        check_content("w360", d, q); copy_check("w360", t)
        # E: mail sent / error notes
        t, d, _ = run_scenario(browser, "mail-sent", "clear=1&night=hopeful&mail=sent", shots=False, expect_note="내일 아침, 이메일로 찾아갈게요.")
        t, d, _ = run_scenario(browser, "mail-error", "clear=1&night=heavy&mail=error", shots=False, expect_note="지금은 연결이 어려워요.")
        browser.close()
    bad = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(bad)}/{len(results)} checks passed")
    for n, _, dtl in bad: print("  FAIL", n, dtl)
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
