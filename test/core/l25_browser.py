#!/usr/bin/env python3
"""L25 core additions in real Chromium: navigation fades held while away, the watchdog on shown time, and
ui.imageSlot load / 404 / slow 3 s / slow 6 s + late load with real image requests.

page.clock is installed and paused (core timers move only when the test steps them); CSS transitions run on
the real document timeline, so "held" is checked over 30 s of clock plus 400 ms of real time through
Animation.currentTime, as in hold_test.py. Hide/return: visibilitychange with document.hidden overridden.
Picture files are answered by a page.route: ok (at once), missing (404), slow3 / slow6 (held until the
test has stepped the clock 3 s / 6 s past the mount, then answered).
Usage: python3 test/core/l25_browser.py --page <built fragment or page> [--shots DIR] [-v]   (exit 1 on failure)
run_core.py also calls run_l25() on its own preview."""
import argparse
import struct
import sys
import zlib
from pathlib import Path


def png(w=8, h=8, rgb=(200, 220, 255)):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


SETUP = r"""() => {
  const R = window.__l25 = { mounts: {}, slot: null };
  const mk = (id, extra) => Gate0.screen(id, { mount(root) {
    R.mounts[id] = (R.mounts[id] || 0) + 1;
    const p = document.createElement('p'); p.textContent = id; root.appendChild(p);
    const b = document.createElement('button'); b.textContent = '→'; root.appendChild(b);
    if (extra) extra(root);
  }, unmount() {} });
  mk('l25a'); mk('l25b'); mk('l25c');
  mk('l25slow', (root) => { root.style.transitionDuration = '10s'; });
  mk('l25img', (root) => {
    const L = Gate0.ui.imageSlot('pic');
    const stage = document.createElement('div'); stage.className = 'l25-stage';
    R.slot = { L, root, stage, got: [], fl: null, ld: null,
               init: L ? { st: L.getAttribute('data-g0-slot'), kids: Array.from(L.children).map(c => c.style.opacity) } : null };
    if (L) { root.insertBefore(L, root.firstChild); R.slot.next = L.nextSibling; L.onfail = r => R.slot.got.push(r);
             if (L.failed && L.failed.then) L.failed.then(v => { R.slot.fl = v; });
             if (L.loaded && L.loaded.then) L.loaded.then(v => { R.slot.ld = v; }); }
    root.appendChild(stage);
  });
}"""

NAV = r"""() => {
  const secs = Array.from(document.querySelectorAll('[data-g0-screens] > section'));
  const fade = s => { if (!s) return null; const a = s.getAnimations().find(x => x.transitionProperty === 'opacity');
                      return a ? { t: Math.round(a.currentTime), s: a.playState } : null; };
  const one = (id, leaving) => secs.find(s => s.dataset.screen === id && s.classList.contains('g0-leaving') === leaving) || null;
  const errs = (Gate0.debug.snapshot().errors || []).map(e => e.message);
  return { secs: secs.map(s => s.dataset.screen + (s.classList.contains('g0-leaving') ? ':leaving' : '')),
           mounts: Object.assign({}, window.__l25.mounts), away: Gate0.ui.away(), errs,
           leaveA: fade(one('l25a', true)), enterB: fade(one('l25b', false)),
           slowLeaving: !!one('l25slow', true), cur: Gate0.current() };
}"""

SLOT = r"""() => {
  const S = window.__l25.slot; if (!S || !S.L) return null;
  const L = S.L;
  return { st: L.getAttribute('data-g0-slot'), inDom: L.parentNode === S.root, index: Array.from(S.root.children).indexOf(L),
           stageAfter: L.nextSibling === S.next, init: S.init,
           kids: Array.from(L.children).map(c => getComputedStyle(c).opacity), inline: Array.from(L.children).map(c => c.style.opacity),
           got: S.got.slice(), fl: S.fl, ld: S.ld, rootKids: S.root.children.length };
}"""

HIDE = "() => { Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); document.dispatchEvent(new Event('visibilitychange')); }"
SHOW = "() => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); }"


def run_l25(p, url, chrome="/usr/bin/google-chrome", label="l25", shots=None):
    br = p.chromium.launch(executable_path=chrome)
    ctx = br.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.route("https://cdnjs.cloudflare.com/**", lambda r: r.abort())
    pg.route("https://fonts.googleapis.com/**", lambda r: r.abort())
    pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
    held = {"slow3.png": [], "slow6.png": []}
    body = png()

    def pics(route):
        name = route.request.url.rsplit("/", 1)[-1].split("?")[0]
        if name == "ok.png":
            route.fulfill(status=200, body=body, content_type="image/png")
        elif name in held:
            held[name].append(route)
        else:
            route.fulfill(status=404, body=b"no", content_type="text/plain")
    pg.route("**/l25pics/**", pics)

    def release(name):
        rs, held[name] = held[name], []
        for r in rs:
            r.fulfill(status=200, body=body, content_type="image/png", headers={"Cache-Control": "no-store"})
        return len(rs)

    pg.clock.install()
    pg.goto(url)
    pg.clock.pause_at(pg.evaluate("Date.now()") + 1000)
    pg.clock.run_for(3000)
    pg.wait_for_function("window.Gate0 && Gate0.current()")
    pg.evaluate(SETUP)
    fails, lines = [], []

    def check(c, m):
        lines.append(("  ok   " if c else "  FAIL ") + m)
        if not c:
            fails.append(m)
    ev = pg.evaluate

    # ---- 1. leave fade hidden 30 s; next screen not mounted unseen; watchdog quiet
    ev("Gate0.go('l25a')")
    pg.clock.run_for(3000)
    pg.wait_for_timeout(100)
    ev("() => { Gate0.go('l25b'); }")
    ev(HIDE)
    a = ev(NAV)
    pg.clock.run_for(30000)
    pg.wait_for_timeout(400)
    b = ev(NAV)
    check(a["leaveA"] is not None and b["leaveA"] is not None and b["leaveA"]["s"] == "paused" and abs(b["leaveA"]["t"] - a["leaveA"]["t"]) <= 20,
          f"leave fade held 30 s + 400 ms real at the same progress ({a['leaveA']} -> {b['leaveA']})")
    check("l25a:leaving" in b["secs"] and not b["mounts"].get("l25b"), f"while hidden: old screen still there, next not mounted ({b['secs']}, {b['mounts']})")
    check(not any("not mounted" in e for e in b["errs"]), f"watchdog quiet while hidden ({b['errs']})")
    ev(SHOW)
    pg.wait_for_timeout(200)
    c = ev(NAV)
    check(c["leaveA"] is not None and c["leaveA"]["s"] in ("running", "finished") and c["leaveA"]["t"] - b["leaveA"]["t"] >= 120,
          f"after return the leave fade plays on from where it was ({b['leaveA']} -> {c['leaveA']})")
    pg.clock.run_for(540)
    d = ev(NAV)
    pg.clock.run_for(40)
    e = ev(NAV)
    check(not d["mounts"].get("l25b") and e["mounts"].get("l25b") == 1 and e["secs"] == ["l25b"],
          f"next screen mounts after the 550 ms of shown leave time, old one removed ({d['secs']} -> {e['secs']})")
    # ---- 2. enter fade hidden 30 s
    pg.clock.run_for(40)          # two frames: g0-entering removed, the enter transition starts
    ev(HIDE)
    f = ev(NAV)
    pg.clock.run_for(30000)
    pg.wait_for_timeout(400)
    g = ev(NAV)
    check(f["enterB"] is not None and g["enterB"] is not None and g["enterB"]["s"] == "paused" and abs(g["enterB"]["t"] - f["enterB"]["t"]) <= 20,
          f"enter fade held 30 s + 400 ms real at the same progress ({f['enterB']} -> {g['enterB']})")
    ev(SHOW)
    pg.wait_for_timeout(300)
    h = ev(NAV)
    check(h["enterB"] is None or (h["enterB"]["s"] in ("running", "finished") and h["enterB"]["t"] - g["enterB"]["t"] >= 200),
          f"enter fade continues after return ({g['enterB']} -> {h['enterB']})")
    pg.wait_for_timeout(700)
    pg.clock.run_for(1000)
    op = ev("getComputedStyle(document.querySelector('[data-screen=l25b]')).opacity")
    check(op == "1", f"entered screen fully shown afterwards (opacity {op})")

    # ---- 3. watchdog counts shown time, still rescues a stuck navigation
    ev("Gate0.go('l25slow')")
    pg.clock.run_for(2000)
    pg.wait_for_timeout(100)
    ev("Gate0.go('l25c')")
    pg.clock.run_for(1000)
    ev(HIDE)
    pg.clock.run_for(30000)
    i = ev(NAV)
    check(not i["mounts"].get("l25c") and not any("l25c not mounted" in x for x in i["errs"]), f"stuck nav: watchdog does not fire while hidden ({i['mounts']}, {i['errs']})")
    ev(SHOW)
    pg.clock.run_for(1980)
    j = ev(NAV)
    pg.clock.run_for(40)
    k = ev(NAV)
    check(not j["mounts"].get("l25c") and k["mounts"].get("l25c") == 1 and any("l25c not mounted" in x for x in k["errs"]) and k["secs"] == ["l25c"],
          f"stuck nav: rescued at 3 s of shown time ({j['secs']} -> {k['secs']}, {k['errs'][-1:]})")
    pg.clock.run_for(2000)

    # ---- 4. imageSlot
    def slot_case(name):
        ev("(u) => { Gate0.assets.manifest = { images: { pic: u }, audio: {} }; window.__l25.slot = null; Gate0.go('l25img'); }", "l25pics/" + name)
        for _ in range(100):
            pg.clock.run_for(10)
            if ev("!!(window.__l25.slot)"):
                break
        return ev(SLOT)

    s = slot_case("ok.png")
    check(s and s["init"] and s["init"]["st"] == "loading" and s["init"]["kids"] == ["0", "0"], f"load: starts hidden ({s and s['init']})")
    pg.wait_for_timeout(400)
    s = ev(SLOT)
    check(s["st"] == "loaded" and s["inDom"] and s["kids"] == ["1", "1"], f"load: shown once loaded, at once ({s['st']}, {s['kids']})")
    pg.clock.run_for(6000)
    s = ev(SLOT)
    check(s["st"] == "loaded" and s["inDom"] and not s["got"], f"load: no failure later ({s['st']})")

    s = slot_case("missing.png")
    pg.wait_for_timeout(400)
    s = ev(SLOT)
    check(s["st"] == "failed" and not s["inDom"] and s["got"] == ["error"] and s["fl"] and s["fl"]["reason"] == "error",
          f"404: removed, data-g0-slot=failed, failed/onfail with error ({s['st']}, {s['got']}, {s['fl']})")

    s = slot_case("slow3.png")
    pg.clock.run_for(2990)
    pg.wait_for_timeout(100)
    s = ev(SLOT)
    check(s["st"] == "loading" and s["inDom"] and s["kids"] == ["0", "0"], f"slow 3 s: hidden while loading ({s['st']}, {s['kids']})")
    n = release("slow3.png")
    pg.wait_for_timeout(250)
    s1 = ev(SLOT)
    pg.wait_for_timeout(900)
    s2 = ev(SLOT)
    check(n >= 1 and s1["st"] == "loaded" and s2["kids"] == ["1", "1"] and s1["inline"] == ["", ""],
          f"slow 3 s: loaded at 3 s and faded in ({n} request(s); {s1['kids']} -> {s2['kids']})")
    pg.clock.run_for(5000)
    s = ev(SLOT)
    check(s["st"] == "loaded" and s["inDom"] and not s["got"], "slow 3 s: no timeout afterwards")

    s = slot_case("slow6.png")
    pg.clock.run_for(3980)
    s = ev(SLOT)
    pg.clock.run_for(40)
    t = ev(SLOT)
    check(s["st"] == "loading" and t["st"] == "failed" and not t["inDom"] and t["got"] == ["timeout"] and t["fl"]["reason"] == "timeout",
          f"slow 6 s: at 4 s of shown time removed, failed (timeout) ({s['st']} -> {t['st']}, {t['got']})")
    pg.clock.run_for(2000)
    n = release("slow6.png")
    pg.wait_for_timeout(250)
    u1 = ev(SLOT)
    pg.wait_for_timeout(900)
    u2 = ev(SLOT)
    check(u1["st"] == "loaded" and u1["inDom"] and u1["index"] == 0 and u1["stageAfter"] and u2["kids"] == ["1", "1"] and u1["ld"] and u1["ld"]["late"] is True,
          f"slow 6 s: late load put back at its place and faded in ({u1['st']}, index {u1['index']}, {u1['kids']} -> {u2['kids']})")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(Path(shots) / "slot_late_load_390.png"))
    check(not errors, f"no page errors ({errors[:2]})")
    br.close()
    ok = not fails
    print(f"[{label}] {'PASS' if ok else 'FAIL'}  {len(lines) - len(fails)}/{len(lines)} L25 browser checks")
    for ln in lines:
        if "FAIL" in ln or "-v" in sys.argv:
            print("  " + ln)
    return ok


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from full_flow import serve, page_for  # read only
    from playwright.sync_api import sync_playwright
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", required=True)
    ap.add_argument("--shots", default=None)
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    root, url, data, _ = page_for(a.page)
    httpd = serve(root, (url, data))
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    with sync_playwright() as p:
        ok = run_l25(p, base + url, shots=a.shots)
    httpd.shutdown()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
