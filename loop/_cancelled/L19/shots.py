#!/usr/bin/env python3
"""L19 before/after screenshots + fold numbers: universe (empty, with entries) and profile (saved, editing)
at 320x568 and 390x844. Also records whether the bottom fade (g0r-more) is on and where the primary
action sits. Usage: flock /tmp/gate0.lock python3 loop/L19/shots.py"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

SHOTS = common.HERE / "shots"
SHOTS.mkdir(exist_ok=True)
MEASURE = """(sel) => {
  const sec = document.querySelector('section.g0-screen:not(.g0-leaving)');
  const b = [...sec.querySelectorAll('button.g0-btn')].find(x => x.textContent.trim() === sel);
  const r = b ? b.getBoundingClientRect() : null;
  return { more: sec.classList.contains('g0r-more'), mask: getComputedStyle(sec).maskImage || getComputedStyle(sec).webkitMaskImage,
           scrollH: sec.scrollHeight, clientH: sec.clientHeight,
           btnTop: r && Math.round(r.top), btnBottom: r && Math.round(r.bottom), vh: innerHeight };
}"""


def main():
    month = [common.entry(f"2026-11-{d:02d}", night=["plain", "hopeful", "heavy", "wish"][d % 4],
                          ride=["train", "ferry", "comet", "liner", "mist", "elevator"][d % 6], done=d % 3 == 0)
             for d in range(1, 9)]
    states = [
        ("universe_empty", "universe", {"journal": []}, None, "홈으로"),
        ("universe_entries", "universe", {"journal": month}, None, "홈으로"),
        ("profile_saved", "profile", {"profile": common.PROFILE}, None, "고치기"),
        ("profile_editing", "profile", {"profile": common.PROFILE}, "고치기", "저장하기"),
    ]
    data = {}
    for variant in ("before", "after"):
        out = common.HERE / ("page_" + variant)
        common.build(variant, out)
        srv, base = common.serve(out)
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                for w, h in ((320, 568), (390, 844)):
                    ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2)
                    for name, screen, seed, click, measure in states:
                        page = ctx.new_page()
                        common.open_screen(page, base, screen, seed=seed)
                        if click:
                            page.locator("button.g0-btn", has_text=click).first.click()
                            page.wait_for_timeout(900)
                        page.wait_for_timeout(300)
                        m = page.evaluate(MEASURE, measure)
                        data[f"{variant} {name} {w}x{h}"] = m
                        page.screenshot(path=str(SHOTS / f"{name}__{w}x{h}__{variant}.png"))
                        page.close()
                    ctx.close()
                b.close()
        finally:
            srv.shutdown()
    (common.HERE / "shots.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    for k, v in data.items():
        print(f"{k:38s} primary {v['btnTop']}-{v['btnBottom']} / {v['vh']}  fade={'on' if v['more'] else 'off'}  scroll {v['scrollH']}/{v['clientH']}")


if __name__ == "__main__":
    main()
