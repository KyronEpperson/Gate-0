# L22 result: PASS (test only; nothing in src/ was fixed)

Files: test/art/audit.py (updated), test/art/cards.py and test/art/collect.js (unchanged from the previous worker,
reviewed), loop/L22/check.py (made stricter). Page built from loop/L22/head = `git archive` of HEAD 7084dd0.
The previous worker's partial outputs are in loop/L22/old/ and were not reused.

## What the audit covers
- Test cards (cards.py): plain patterns, corner tags, a circle and a green centred "subject box" (30% x 30%).
  No scenery, people or places. Sets: bright 1200x1600, dark, white, black (the last two measure the dark layer),
  wide 1800x600, tall 600x1800, small 200x200, large 3000x4000 jpg.
- 14 variants, each a real build.py page with its own manifest: none, bright, dark, white, black, wide, tall,
  small, large, embed (build.py has no embed option, so data: URIs were put in the manifest, which build.py inlines), cors (2nd port with ACAO *), nocors, missing (404), slow (3 s).
- Screens and states at 320x568 and 390x844: s3 ready; s7 face-down plus all 6 rides revealed; s8 lines 1 and 4; s9 arrival, affirmation, share preview and wallpaper preview; home.
  That is 420 states. Screenshots are in loop/L22/shots/<variant>/, crops in shots/crops/.
- Checks:
  - layer: black 40-60%, measured from the white and black picture renders, with ±0.005 tolerance.
  - contrast: 2nd-percentile worst pixel behind each text box, text hidden, same frame. Controls are reported
    separately.
  - Pictures: stretch, subject crop over 10%, cover gap, load, upscale. Covers CSS slots, plus canvas draws
    recorded through drawImage.
  - s9 canvases: arrival picture drawn, toBlob, not tainted (same origin, embed, cors), star fallback without
    CORS.
  - s7: card-back on the back, each ride on the front.
  - missing and slow files: text count, stars, clock delay, page errors. Also records whether each slow file
    was still pending when the screenshot was taken (report section "slow").
- Run: `python3 test/art/audit.py [--refresh-head] [--only <slot|screen>] [--variants ..] [--sizes ..] [--resume] [--analyze] [--fault]`.
  - Raw data is saved per (variant, size, scenario), stamped with a page-build hash and written atomically.
  - The lock is held in batches of at most about 40 s, with 2 browsers running in parallel.
  - Clean full run: 128 jobs plus 12 resumed after a restart of my own run, 194 s of locked work and 502 s
    waiting for the lock (other workers).
  - s7 rides for the 7 geometry-only variants were re-run afterwards: 14 jobs, 51 s locked.
  - The report.txt header shows the timing of the last invocation only.

## Verification
- Seeded fault (`--fault`): the page copy hides `.s3 .g0-slot__scrim` and sets `.home .g0-slot__img` to
  `100% 100%`. The fault CSS was confirmed applied (s3 scrim opacity 0; home background-size "100% 100%").
  Caught: s3 layer 0.0 (3 findings) and home aspect error 0.384. The clean run reports neither.
- `python3 loop/L22/check.py`: PASS. 420 states, 39 grouped issues, 48 s9 canvases, 60 fallback states, 90 text
  boxes over a picture, 0 scenarios not driven.
- `python3 -m py_compile test/art/*.py`: ok. `node --check test/art/collect.js`: ok. `test/copy_check.py`: OK.
- I looked at a sample of screenshots myself: bright s3, s7 comet, the s9 share preview, missing s3, wide home
  and the nocors wallpaper. They match the numbers.

## Ranked findings (loop/L22/report.txt has the numbers, crop and where for each, plus pass-evidence tables for s9 and s7)
1. **s7 revealed ride card text** fails over a bright picture (s7.css / s7.js face).
   - Contrast: name ko 2.12:1, tag 2.32, quote 3.29, en 3.61, desc 4.08. The layer is within the rule (0.50-0.61).
   - The quote layer reaches 0.627, which is over 60%.
2. **Controls over slot pictures** (core.css .g0-btn colours on the scrim): s9 "계속" 1.85, home "나의 여정 기록"
   2.13, home "오늘 밤의 여행" 2.69, s3 "문 열기" 2.66.
3. **Body text over slot pictures**, inside the 40-60% layer but under 4.5:1 on a bright picture (core.css scrim /
   screen colours): home dot 1.65 (also fails on the dark card), s3 sub line 1.86 (also dark), home sign 1.95,
   s9 arrival p 2.61, s9 part 3.33, s3 say 3.42, s8 line 4.14.
   - A 50% black layer over white cannot give cream text 4.5:1, so the design rule and the contrast target
     conflict. The owner or lead needs to decide this (stronger or local scrim, or text shadow/plate).
4. **s9 arrival text layer** 0.392 at 390x844 (s9.css): just under 40%.
5. **Slow arrival file (3 s)** delays the s9 share preview: tap to preview 2966 ms real (s9.js waits for the
   image). This is the only place a slow file holds the user up.
6. **Missing or slow file dims the stars** (behind the scrim, or switched off):
   - s3: 22% of normal star pixels at 390. s3.js switches the stars off 900 ms after mount whenever the slot has
     a URL, even if the file 404s.
   - s9 arrival: 19%. The core slot's 40-60% layer stays over the stars with no picture under it (core.js
     imageSlot / core.css).
   - Text stays and the flow is not blocked.
7. **s9 canvas brand mark** "GATE 0" on the 50% scrim reaches 1.94:1 (s9.js).
8. **nocors: the s7 card back and faces show the star pattern** (all 6 rides) instead of the picture (s7.js crossOrigin).
   - s9 falls back correctly: no throw, not blank, star background.
   - same, embed and cors: toBlob works and the canvas is not tainted.
9. **Crop with odd shapes (3:1 wide)**: cover fit loses 48.7% of the subject box in full-screen slots (core.css)
   and in the s9 wallpaper; s7 card faces lose 26%. Tall, small and large stay within 10%.
10. **Upscale**: 200px pictures are blurry in every slot. **s8 line 4** layer 0.76 (darker than 60%).

No stretched pictures, cover gaps or load failures in the clean run. embed, cors and large all load.

## Not tested
- Real Three.js (CDN blocked; the 2D starfield was used).
- Real devices and DPR above 1.
- The other s9 steps (3-6), and s8 lines 2-3.
- Reduced-motion mode.
- Animation frames run every 100 ms while the fake clock is advanced. An A/B against 16 ms frames (bright 390):
  - s3, home and s9 are identical (mean pixel difference ≤ 0.05); s7 ≤ 0.12.
  - s8 line 4 differs by a mean of 4.5 because the wormhole streaks are random. Its layout, subject box and
    text are the same.
- Slow files: s3, s8, home and s9 step 1-2 were still pending at capture. The s9 previews and some s7 backs had
  already arrived (listed in the report).

## Follow-ups (not done: test-only task)
- s7.css and s7.js: card text contrast; quote layer.
- core.css: button and text colours over a slot.
- s9.js: preview should not wait for the arrival file; brand mark contrast.
- s3.js and s9.js: keep stars when the file 404s.
- Ask the owner about the conflict between the 40-60% rule and the 4.5:1 target (QUESTIONS.md is for the lead).
