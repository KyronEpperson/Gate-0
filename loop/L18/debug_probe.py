#!/usr/bin/env python3
"""L18: the #debug overlay must cover no screen text on s4 (and, as information, on the first state of
other screens) at 320x568, 360x740, 390x844, 414x896. Measures glyph rects (Range.getClientRects of
every visible text node under the current screen) against the overlay box. Screenshots of s4 at 320x568
and 390x844 land in loop/L18/. Exit 1 if any s4 overlap, or the overlay is not on the bottom edge, or its
text can take a tap.
Usage: python3 loop/L18/debug_probe.py [--page loop/L18/index.html]"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
sys.path.insert(0, str(APP / "test"))
from full_flow import serve, page_for  # noqa: E402  (read only)
from playwright.sync_api import sync_playwright  # noqa: E402

CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
SIZES = [(320, 568), (360, 740), (390, 844), (414, 896)]
OTHERS = ["s1", "s2", "s3", "s5", "s6", "s7", "s8", "s9", "home", "universe", "profile"]

MEASURE = r"""() => {
  const box = document.querySelector('.g0-debug');
  if (!box) return { missing: true };
  const b = box.getBoundingClientRect();
  const sec = document.querySelector('[data-g0-screens] > section:not(.g0-leaving):last-child');
  const hits = [];
  const walker = document.createTreeWalker(sec, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    if (!n.textContent.trim()) continue;
    const el = n.parentElement, cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || +cs.opacity === 0 || el.closest('[aria-hidden=true].g0-sr, .g0-sr')) continue;
    let o = el, hidden = false;
    for (; o && o !== sec; o = o.parentElement) if (+getComputedStyle(o).opacity === 0) { hidden = true; break; }
    if (hidden) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    for (const q of r.getClientRects()) {
      const w = Math.min(q.right, b.right) - Math.max(q.left, b.left);
      const h = Math.min(q.bottom, b.bottom) - Math.max(q.top, b.top);
      if (w > 0.5 && h > 0.5 && q.bottom <= innerHeight) hits.push({ text: n.textContent.trim().slice(0, 30), w: +w.toFixed(1), h: +h.toFixed(1), top: +q.top.toFixed(1), bottom: +q.bottom.toFixed(1) });
    }
  }
  const pre = box.querySelector('pre'), btn = box.querySelector('button');
  return { box: { l: b.left, t: b.top, r: b.right, b: b.bottom, h: b.height }, vh: innerHeight,
           pePre: getComputedStyle(pre).pointerEvents, peBox: getComputedStyle(box).pointerEvents,
           peBtn: getComputedStyle(btn).pointerEvents, line: pre.textContent, hits };
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default=str(HERE / "index.html"))
    a = ap.parse_args()
    root, url, data, _ = page_for(a.page)
    httpd = serve(root, (url, data))
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    fails, rows = [], []
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for (w, h) in SIZES:
            ctx = br.new_context(viewport={"width": w, "height": h}, device_scale_factor=2)
            pg = ctx.new_page()
            pg.route(CDN, lambda r: r.abort())
            pg.route("https://fonts.googleapis.com/**", lambda r: r.abort())
            pg.route("https://fonts.gstatic.com/**", lambda r: r.abort())
            pg.goto(base + url + "#debug")
            pg.wait_for_function("window.Gate0 && Gate0.current()")
            for sid in ["s4"] + OTHERS:
                pg.evaluate("s => { Gate0.newNight(); Gate0.session.night = 'plain'; Gate0.session.ride = 'train'; Gate0.go(s); }", sid)
                pg.wait_for_timeout(2600 if sid == "s4" else 1800)
                m = pg.evaluate(MEASURE)
                if m.get("missing"):
                    fails.append(f"{sid} {w}x{h}: overlay missing")
                    continue
                bottom_gap = m["vh"] - m["box"]["b"]
                row = f"{sid:8s} {w}x{h}: box top {m['box']['t']:.1f} bottom gap {bottom_gap:.1f} h {m['box']['h']:.0f} overlaps {len(m['hits'])}"
                if m["hits"]:
                    row += " " + json.dumps(m["hits"][:3], ensure_ascii=False)
                rows.append(row)
                if sid == "s4":
                    if m["hits"]:
                        fails.append(f"s4 {w}x{h}: covers text {m['hits']}")
                    if bottom_gap > 40 or m["box"]["h"] > 16:
                        fails.append(f"s4 {w}x{h}: not a small bottom strip ({m['box']})")
                    if m["peBox"] != "none" or m["pePre"] != "none" or m["peBtn"] != "auto":
                        fails.append(f"s4 {w}x{h}: pointer-events box={m['peBox']} pre={m['pePre']} btn={m['peBtn']}")
                    if (w, h) in [(320, 568), (390, 844)]:
                        pg.screenshot(path=str(HERE / f"debug_s4_{w}x{h}{Path(a.page).stem.replace('index', '')}.png"))
                    rows.append("         line: " + m["line"])
            ctx.close()
        br.close()
    httpd.shutdown()
    print("\n".join(rows))
    s4_rows = [r for r in rows if r.startswith("s4 ")]
    print(f"s4 states measured: {len(s4_rows)}, failures: {len(fails)}")
    for f in fails:
        print("FAIL " + f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
