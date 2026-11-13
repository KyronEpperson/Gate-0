"""Headless checks for screen s5 (Mind worker). Run: python3 test/mind/run.py
Chrome at 390x844 (dpr 2). Three.js is blocked unless a scenario says otherwise; Google Fonts are blocked
(the system Noto Serif CJK stands in for Gowun Batang)."""
import json, os, re, sys, time
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "shots")
PAGE = "file://" + os.path.join(HERE, "index.html")
HANDOFF = open("/home/claude/gate0_handoff.txt", encoding="utf-8").read()
sys.path.insert(0, os.path.dirname(HERE))
import make_harness  # noqa: E402
make_harness.ensure("mind")  # shell part of index.html from src/core/shell.html
MOCK = open(os.path.join(HERE, "three-mock.js"), encoding="utf-8").read()
os.makedirs(SHOTS, exist_ok=True)

HEAVY_TEXT = "오늘 회의에서 했던 말이 계속 마음에 걸려요.\n내일 다시 얘기하면 괜찮겠죠. 그냥 좀 지쳤어요."
WISH_TEXT = {
    "love": "그 사람과 다시 편하게 웃으며 이야기하고 싶어요.",
    "career": "올해 안에 나만의 작은 스튜디오를 열고 싶어요.",
    "self": "조급해하지 않고 나를 믿는 사람이 되고 싶어요.",
    "other": "엄마랑 제주도 여행을 꼭 가고 싶어요.",
}
results, failures = [], []


def ok(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    if not cond:
        failures.append(name + (" :: " + detail if detail else ""))
    print(("PASS " if cond else "FAIL ") + name + (" :: " + detail if detail else ""), flush=True)


def summary20(t):
    return "".join(list(re.sub(r"\s+", " ", t).strip())[:20])


class Run:
    def __init__(self, pw, reduced=False, three="block", w=390, h=844):
        self.b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True,
                                    args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-proxy-server"])
        self.ctx = self.b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2,
                                      reduced_motion="reduce" if reduced else "no-preference", locale="ko-KR")
        self.errors, self.dialogs = [], []

        def route(r):
            u = r.request.url
            if "three" in u and three == "mock":
                r.fulfill(status=200, content_type="application/javascript", body=MOCK)
            else:
                r.abort()
        self.ctx.route(re.compile(r"^https?://"), route)
        self.p = self.ctx.new_page()
        self.p.on("pageerror", lambda e: self.errors.append(str(e)))
        self.p.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
        self.p.on("dialog", lambda d: (self.dialogs.append(d.message), d.dismiss()))

    def open(self, night, cat=None):
        q = "?night=" + night + ("&cat=" + cat if cat else "")
        self.p.goto(PAGE + q)
        self.p.wait_for_timeout(900)  # screen cross-fade

    def shot(self, name):
        self.p.screenshot(path=os.path.join(SHOTS, name + ".png"))

    def js(self, expr):
        return self.p.evaluate(expr)

    def close(self):
        self.b.close()


def type_into(r, text):
    r.p.click(".s5-field")
    for i, line in enumerate(text.split("\n")):
        if i:
            r.p.keyboard.press("Enter")
        r.p.keyboard.insert_text(line)


def dom_strings(r):
    return r.js("""() => Array.from(document.querySelectorAll('[data-screen="s5"] *'))
      .filter(n => n.children.length === 0 && n.textContent.trim()).map(n => n.textContent)""")


def copy_check(name, strings, expected):
    for s in strings:
        if s in ("next() called",):
            continue
        ok(f"{name}: handoff text verbatim: {s[:24]}", s in HANDOFF or s == "한 단어만 적어도 괜찮아요.", "")
    for e in expected:
        ok(f"{name}: shows {e[:28]}", e in strings, "")
    ok(f"{name}: no '비우기' anywhere", all("비우기" not in s for s in strings))


with sync_playwright() as pw:
    # ---------------------------------------------------------------- plain / hopeful
    for night, label in (("plain", "평범한 밤"), ("hopeful", "기대되는 밤")):
        r = Run(pw)
        r.open(night)
        r.shot(f"01-{night}-beat")
        ok(f"{night}: no writing step", r.js("() => !document.querySelector('.s5-field')"))
        ok(f"{night}: shows her night name only", dom_strings(r) == [label], str(dom_strings(r)))
        r.p.wait_for_timeout(2200)
        ok(f"{night}: moves on by itself", r.js("() => __s5.next") == 1)
        ok(f"{night}: session.text empty", r.js("() => Gate0.session.text") == "")
        ok(f"{night}: no errors", not r.errors, "; ".join(r.errors))
        r.close()

    # ---------------------------------------------------------------- heavy (2D, Three blocked)
    r = Run(pw)
    r.open("heavy")
    r.shot("02-heavy-input")
    copy_check("heavy input", dom_strings(r), ["오늘 밤, 마음에 있는 걸 적어보세요", "내려놓기"])
    r.p.click(".s5-go")
    r.p.wait_for_timeout(700)
    r.shot("03-heavy-empty-nudge")
    ok("heavy empty: inline nudge shown", r.js("() => document.querySelector('.s5-nudge').textContent") == "한 단어만 적어도 괜찮아요.")
    ok("heavy empty: no popup", not r.dialogs)
    ok("heavy empty: safety not called", r.js("() => __s5.safety.length") == 0)
    type_into(r, HEAVY_TEXT)
    ok("heavy: nudge clears on typing", r.js("() => document.querySelector('.s5-nudge').textContent") == "")
    r.shot("04-heavy-typed")
    t0 = time.time()
    r.p.click(".s5-go")
    r.p.wait_for_timeout(120)
    ok("heavy: waits for safety.check (letters still in field, button disabled)",
       r.js("() => !document.querySelector('.s5-field').classList.contains('s5-field--taken') && document.querySelector('.s5-go').disabled && __s5.safety.length === 1"))
    marks = [(0.62, "05-heavy-gold"), (1.15, "06-heavy-jamo-split"), (1.6, "07-heavy-dust-early"),
             (2.3, "08-heavy-scatter-midflight"), (3.6, "09-heavy-line1"), (6.6, "10-heavy-both-lines")]
    for at, name in marks:
        wait = at - (time.time() - t0)
        if wait > 0:
            r.p.wait_for_timeout(int(wait * 1000))
        r.shot(name)
        if name.endswith("midflight"):
            n = r.js("""() => { const c = document.querySelector('canvas.s5-canvas--fx'); if (!c) return -1;
              const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let k = 0;
              for (let i = 3; i < d.length; i += 4) if (d[i] > 20) k++; return k; }""")
            ok("heavy: dust visible on the canvas mid-flight", n > 500, f"{n} lit pixels")
            ok("heavy: one fx canvas (2D) with Three blocked", r.js("() => document.querySelectorAll('canvas.s5-canvas--fx').length") == 1)
    lines = r.js("() => Array.from(document.querySelectorAll('.s5-after .g0-line')).map(n => n.textContent)")
    ok("heavy: her two lines in order", lines == ["오늘 밤, 해결하지 않아도 되는 것들을 잠시 이곳에 두고 가세요.", "이제 가벼워졌습니다."], str(lines))
    copy_check("heavy after", lines, [])
    ok("heavy: lines are on screen", r.js("() => { const b = document.querySelector('.s5-after').getBoundingClientRect(); return b.top > 0 && b.bottom < innerHeight; }"))
    ok("heavy: session.text is the first 20 characters", r.js("() => Gate0.session.text") == summary20(HEAVY_TEXT), r.js("() => Gate0.session.text"))
    r.p.wait_for_timeout(int(max(0, 12.0 - (time.time() - t0)) * 1000))
    ok("heavy: full text no longer in the field", r.js("() => document.querySelector('.s5-field').value") == "")
    ok("heavy: continues to next screen", r.js("() => __s5.next") == 1)
    ok("heavy: no errors", not r.errors, "; ".join(r.errors))
    r.close()

    # ---------------------------------------------------------------- heavy at 360 wide (text rules)
    r = Run(pw, w=360, h=740)
    r.open("heavy")
    type_into(r, HEAVY_TEXT)
    r.shot("11-heavy-360")
    ok("360: no horizontal scroll", r.js("() => { const s = document.querySelector('[data-screen=s5]'); return s.scrollWidth <= s.clientWidth; }"))
    r.close()

    # ---------------------------------------------------------------- wish (2D)
    r = Run(pw)
    r.open("wish")
    r.shot("12-wish-categories")
    copy_check("wish categories", dom_strings(r), ["사랑", "커리어", "나 자신", "기타"])
    r.close()
    prompts = {"love": "지금 마음에 품고 있는 사람이나 관계에 대해 적어보세요", "career": "이루고 싶은 일이나 목표를 적어보세요",
               "self": "되고 싶은 나의 모습을 적어보세요", "other": "지금 가장 이루고 싶은 걸 적어보세요"}
    for i, cat in enumerate(["love", "career", "self", "other"]):
        r = Run(pw)
        r.open("wish", cat)
        r.shot(f"13-wish-input-{cat}")
        copy_check(f"wish {cat} input", dom_strings(r), ["오늘 밤, 마음속에 품고 있는 것을 이곳에 맡겨주세요", prompts[cat], "여기에 맡겨두기"])
        if cat == "love":
            r.p.click(".s5-go")
            r.p.wait_for_timeout(500)
            r.shot("14-wish-empty-nudge")
            ok("wish empty: inline nudge", r.js("() => document.querySelector('.s5-nudge').textContent") == "한 단어만 적어도 괜찮아요.")
            # Category chip goes back and keeps the draft.
            type_into(r, "임시")
            r.p.click(".s5-chip")
            r.p.click('.s5-cat[data-cat="love"]')
            ok("wish: changing category keeps the draft", r.js("() => document.querySelector('.s5-field').value") == "임시")
            r.p.fill(".s5-field", "")
        type_into(r, WISH_TEXT[cat])
        r.shot(f"15-wish-typed-{cat}") if cat == "love" else None
        t0 = time.time()
        r.p.click(".s5-go")
        marks = [(1.0, "glow"), (2.0, "gathering"), (3.0, "star-forming"), (5.2, "rising"), (8.6, "settled-star"), (11.0, "settled-line")] if cat == "love" else [(9.0, "settled")]
        for at, name in marks:
            wait = at - (time.time() - t0)
            if wait > 0:
                r.p.wait_for_timeout(int(wait * 1000))
            r.shot(f"16-wish-{cat}-{name}")
        ok(f"wish {cat}: star kept (settled)", r.js("() => document.querySelector('[data-screen=s5]').classList.contains('s5--kept')"))
        star_px = r.js("""() => { const c = document.querySelector('canvas.s5-canvas--fx'); const dpr = c.width / c.getBoundingClientRect().width;
            const y = Math.round(c.height * 0.2), x = Math.round(c.width / 2); const d = c.getContext('2d').getImageData(x - 4, y - 4, 9, 9).data;
            let m = 0; for (let i = 3; i < d.length; i += 4) m = Math.max(m, d[i]); return m; }""")
        ok(f"wish {cat}: star visible at the top (canvas alpha at 20% height)", star_px > 150, f"max alpha {star_px}")
        line = r.js("() => Array.from(document.querySelectorAll('.s5-after .g0-line')).map(n => n.textContent)")
        ok(f"wish {cat}: her line", line == ["당신의 바람을 잠시 이곳에 맡겨두었습니다. 오늘 밤에는 결과를 쫓지 않아도 괜찮아요."], str(line))
        ok(f"wish {cat}: line is on screen, below the star", r.js("() => { const b = document.querySelector('.s5-after').getBoundingClientRect(); return b.top > innerHeight * 0.3 && b.bottom < innerHeight; }"))
        ok(f"wish {cat}: session.wishCategory", r.js("() => Gate0.session.wishCategory") == cat)
        ok(f"wish {cat}: session.text summary", r.js("() => Gate0.session.text") == summary20(WISH_TEXT[cat]))
        if cat == "love":
            r.p.wait_for_timeout(int(max(0, 15.0 - (time.time() - t0)) * 1000))
            ok("wish: continues to next screen", r.js("() => __s5.next") == 1)
            ok("wish: star still drawn right before leaving", r.js("""() => { const c = document.querySelector('canvas.s5-canvas--fx');
               const d = c.getContext('2d').getImageData(Math.round(c.width/2)-4, Math.round(c.height*0.2)-4, 9, 9).data;
               let m = 0; for (let i = 3; i < d.length; i += 4) m = Math.max(m, d[i]); return m > 150; }"""))
        ok(f"wish {cat}: no errors", not r.errors, "; ".join(r.errors))
        r.close()

    # ---------------------------------------------------------------- reduced motion
    r = Run(pw, reduced=True)
    r.open("heavy")
    type_into(r, HEAVY_TEXT)
    r.p.click(".s5-go")
    r.p.wait_for_timeout(900)
    r.shot("20-reduced-heavy-fading")
    ok("reduced heavy: no effect canvas", r.js("() => !document.querySelector('canvas.s5-canvas--fx')"))
    r.p.wait_for_timeout(5200)
    r.shot("21-reduced-heavy-lines")
    ok("reduced heavy: both lines", r.js("() => document.querySelectorAll('.s5-after .g0-line.g0-shown').length") == 2)
    ok("reduced heavy: no errors", not r.errors, "; ".join(r.errors))
    r.close()
    r = Run(pw, reduced=True)
    r.open("wish", "self")
    type_into(r, WISH_TEXT["self"])
    r.p.click(".s5-go")
    r.p.wait_for_timeout(1400)
    r.shot("22-reduced-wish-star-fading-in")
    r.p.wait_for_timeout(3600)
    r.shot("23-reduced-wish-settled")
    ok("reduced wish: single star element shown", r.js("() => document.querySelectorAll('.s5-star.is-in').length") == 1)
    ok("reduced wish: no effect canvas", r.js("() => !document.querySelector('canvas.s5-canvas--fx')"))
    ok("reduced wish: line shown", r.js("() => document.querySelectorAll('.s5-after .g0-line.g0-shown').length") == 1)
    ok("reduced wish: no errors", not r.errors, "; ".join(r.errors))
    r.close()

    # ---------------------------------------------------------------- IME composition (CDP)
    r = Run(pw)
    r.open("heavy")
    r.p.click(".s5-field")
    r.p.keyboard.insert_text("오늘은 ")
    cdp = r.ctx.new_cdp_session(r.p)
    cdp.send("Input.imeSetComposition", {"text": "피곤", "selectionStart": 2, "selectionEnd": 2})
    composing = r.js("() => document.querySelector('.s5-field').value")
    r.p.click(".s5-go")
    r.p.wait_for_timeout(1500)
    ok("IME: tapping during composition commits and keeps the composed text", r.js("() => Gate0.session.text") == "오늘은 피곤", f"value during composition={composing!r}; summary={r.js('() => Gate0.session.text')!r}")
    ok("IME: no errors", not r.errors, "; ".join(r.errors))
    r.close()

    # ---------------------------------------------------------------- GL path with the THREE mock
    r = Run(pw, three="mock")
    r.open("heavy")
    ok("mock THREE loaded, core fx upgraded", r.js("() => !!window.THREE && Gate0.fx.mode()") == "gl", r.js("() => Gate0.fx.mode()"))
    type_into(r, HEAVY_TEXT)
    before = r.js("() => __threeMock.render")
    r.p.click(".s5-go")
    r.p.wait_for_timeout(2200)
    ok("GL path: two fx canvases (2D glyphs/star + GL dust)", r.js("() => document.querySelectorAll('canvas.s5-canvas--fx').length") == 2)
    ok("GL path: points rendered through the shared renderer each frame", r.js("() => __threeMock.render") - before > 20, str(r.js("() => __threeMock.render") - before))
    r.p.evaluate("() => Gate0.go('s4')")
    r.p.wait_for_timeout(900)
    ok("GL path: unmount mid-flight disposes geometry and material", r.js("() => __threeMock.disposed") >= 2, str(r.js("() => __threeMock.disposed")))
    ok("GL path: fx canvases removed after unmount", r.js("() => document.querySelectorAll('canvas.s5-canvas--fx').length") == 0)
    ok("GL path: no errors", not r.errors, "; ".join(r.errors))
    r.close()

    # ---------------------------------------------------------------- GLSL compiles in real WebGL (swiftshader)
    src = open(os.path.join(HERE, "../../src/screens/s5.js"), encoding="utf-8").read()
    vs = "".join(re.findall(r'"([^"]*)"', re.search(r"vertexShader:(.*?),\n\s*fragmentShader", src, re.S).group(1)))
    fs = "".join(re.findall(r'"([^"]*)"', re.search(r"fragmentShader:(.*?),\n\s*transparent", src, re.S).group(1)))
    r = Run(pw)
    r.p.goto("about:blank")
    res = r.p.evaluate("""([vs, fs]) => {
      const c = document.createElement('canvas'); const gl = c.getContext('webgl');
      if (!gl) return {gl: false};
      // What THREE.ShaderMaterial prepends (r128, WebGL1 path).
      const pre = 'precision highp float;\\nuniform mat4 modelViewMatrix; uniform mat4 projectionMatrix; attribute vec3 position;\\n';
      const preF = 'precision highp float;\\n';
      const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); return gl.getShaderParameter(o, gl.COMPILE_STATUS) ? '' : gl.getShaderInfoLog(o); };
      const v = sh(gl.VERTEX_SHADER, pre + vs), f = sh(gl.FRAGMENT_SHADER, preF + fs);
      return {gl: true, v, f, renderer: gl.getParameter(gl.RENDERER)};
    }""", [vs, fs])
    ok("GLSL: WebGL context in headless Chrome", res.get("gl"), str(res.get("renderer")))
    ok("GLSL: vertex shader compiles", res.get("gl") and res.get("v") == "", str(res.get("v")))
    ok("GLSL: fragment shader compiles", res.get("gl") and res.get("f") == "", str(res.get("f")))
    r.close()

    # ---------------------------------------------------------------- unmount mid-scatter (2D)
    r = Run(pw)
    r.open("heavy")
    type_into(r, HEAVY_TEXT)
    r.p.click(".s5-go")
    r.p.wait_for_timeout(1800)
    r.p.evaluate("() => Gate0.go('s4')")
    r.p.wait_for_timeout(1500)
    ok("unmount mid-scatter: canvas gone, no next() from s5", r.js("() => !document.querySelector('canvas.s5-canvas--fx') && __s5.next === 0"))
    ok("unmount mid-scatter: no errors", not r.errors, "; ".join(r.errors))
    r.close()

print("\n%d checks, %d failed" % (len(results), len(failures)))
for f in failures:
    print("  FAIL", f)
sys.exit(1 if failures else 0)
