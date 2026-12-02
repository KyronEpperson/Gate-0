"""Lead's publish check: load a built page, walk skip -> enter -> open -> each night, and confirm the
night choice moves on to s5 with no page errors. Usage: python3 test/smoke_walk.py <page.html>"""
import sys, asyncio
from playwright.async_api import async_playwright

NIGHTS = ["평범한 밤", "기대되는 밤", "무거운 밤", "간절한 밤"]

async def walk(browser, html, night):
    pg = await browser.new_page(viewport={"width": 390, "height": 844})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.set_content("<!doctype html><html><head><meta charset=utf-8></head><body>" + html + "</body></html>",
                         wait_until="domcontentloaded")
    await pg.wait_for_timeout(1500)
    for label, wait in (("건너뛰기", 1500), ("입장하기", 1500), ("문 열기", 1800), (night, 2500)):
        await pg.get_by_text(label).first.click()
        await pg.wait_for_timeout(wait)
    screen = await pg.evaluate("Gate0.current()")
    await pg.close()
    return screen, errs

async def main():
    html = open(sys.argv[1], encoding="utf-8").read()
    bad = 0
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for n in NIGHTS:
            screen, errs = await walk(b, html, n)
            ok = screen == "s5" and not errs
            bad += 0 if ok else 1
            print(("PASS" if ok else "FAIL"), n, "->", screen, errs)
        await b.close()
    sys.exit(1 if bad else 0)

asyncio.run(main())
