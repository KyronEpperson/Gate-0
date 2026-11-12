# L16 result: PASS

## Change (files: src/screens/s7.js, src/screens/s7.css; old versions in loop/L16/s7.before.js / .css)
No wording, screen order or timing changed.

- **Text size (s7.css).** Every line on the revealed face now has a minimum size and still scales with `--cw` above it:
  - tag `max(12px, cw*0.042)`
  - English name `max(17px, cw*0.08)`
  - Korean name `max(13px, cw*0.05)`
  - description and quote `max(12px, cw*0.047)`

  Inner margins `--ix` and `--iy` (17 to 24px) keep every line inside the drawn inner frame. The tag may now use the full inner width and wraps to two lines when it is long ("A HIGHER PERSPECTIVE" at 320). Letter-spacing is a little tighter (tag 0.12em, Korean name 0.08em). `word-break: keep-all` is unchanged. The card's size, aspect ratio, frame, grain and colours are unchanged. Only token colours plus black alpha are used.
- **Text over her picture.** When a picture is on the face, the words now sit on their own dark layer (`.s7-words::before`, black 0 → 50 → 58%), sized to the words, so a longer text block still sits on 50% or more black. The old fixed `.s7-scrim` stays off; the element is still there.
- **Landscape (s7.js + s7.css).** When the screen is wider than tall (W > 1.15H) and shorter than 640px, `layout()` adds `s7--wide`. The card then goes on the left, sized from the height (cw 213 at 844x390), and her line and the button sit beside it. The stage can also scroll as a fallback. Portrait sizing and layout are unchanged: same formula, same cw (205/273/296/300).
- **Screen reader (s7.js).** The visible lead `<p>` now starts empty and gets her line from `Gate0.copy` at the same beat that fades it in (1100 ms, or 500 reduced). That beat falls inside s7's existing polite region (`.s7-below`), so it is announced once as it appears. A region created already holding its text is never announced, and that was the old problem.
  - When the lead fades out (tap+1600) it gets `aria-hidden`. Its text never changes again, so nothing repeats it.
  - The card is still named by her line through `aria-labelledby`, now pointing at a `hidden` copy inside the card. Browse mode never reads that copy, and it is removed at the tap.
  - Core is not touched.
- **Border light (s7.css + one class in s7.js).** The dash animation now hangs off `.is-lit`, which is added at the tap and never removed, instead of `.is-flipping`, which is removed at 1800. It now runs 900 to 3300 ms, the same span as the GL trail.

## Evidence
- Build: `python3 build.py --out loop/L16/index.html`.
- **Layout audit** (`test/layout/audit.py --page loop/L16/index.html --out loop/L16/audit --only s7`): 35 states (7 states × 5 sizes), **0 issues from 0 findings**, 0 not driven (audit_run.log, audit/report.txt). Before this change (L14): 4 s7 issues.
- **`loop/L16/check.py`** (under flock): **1733 checks, 0 failed** (check_output.txt, check_results.json).
  - Coverage: 6 rides × 4 portrait sizes, plus 844x390, plus a variant with her picture (test image) for mist and elevator at 320 and 390. 34 cases in all.
  - Smallest sizes across all rides:

    | size | tag | en | ko | desc | quote |
    |---|---|---|---|---|---|
    | 320x568 | 12.0 | 17.0 | 13.0 | 12.0 | 12.0 |
    | 360x740 | 12.0 | 21.8 | 13.7 | 12.8 | 12.8 |
    | 390x844 | 12.4 | 23.7 | 14.8 | 13.9 | 13.9 |
    | 414x896 | 12.6 | 24.0 | 15.0 | 14.1 | 14.1 |
    | 844x390 | 12.0 | 17.0 | 13.0 | 12.0 | 12.0 |

  - Old sizes at 320x568: tag 7.8, ko 10.2, desc and quote 9.6.
  - Every line box is at least 13px inside the card edge. No line box of one item overlaps another item or the star mark. Nothing is clipped, and the Korean items are keep-all.
  - The card, her line and the button are all in view at every size. At 320x568 the button sits at 489.7–537.8 in a 568 view.
  - Landscape: the button sits at **219.2–267.3** in the 390 view. Old: 356–404.1 (ferry) and 330.5–378.6 (train).
  - Lead line: announced **exactly once**, through a polite region, within 50 ms of its fade-in. It is **never** announced again after the tap in any of the 34 cases. The live-region additions in order are: the lead, her second line, then 탑승하기.
  - Border light at tap+2500: dash opacity 1. Its animation ends at tap+3300.
- **The check fails on the old s7.** `check.py --before` (index_before.html is the same build with s7.before swapped in) gives **1665 checks, 186 failed** (check_before_output.txt):
  - small fonts in 34 cases (tag) and 14 (ko, desc, quote)
  - lead never announced in 34 of 34 cases
  - border light off at 2500 in 30 of 30 cases
  - 844x390: the button, and the card, past the view in 5 of 6 cases
- **L13 check.** It runs on test/ride/harness.html with src s7, the way L13 ran it. I ran a copy at loop/L16/l13/check.py; the only change is the APP path, so L13's own evidence files stay untouched. Result: **1082 checks, 0 failed** (l13/check_output.txt).
- `flock … python3 test/ride/run_ride.py`: **0 failure(s)**, exit 0 (run_ride.txt). `python3 test/ride/compare_copy.py`: OK (compare_copy.txt). `python3 test/copy_check.py`: OK. `node --check src/screens/s7.js`: OK.
- **Screenshots** (I looked at all of them):
  - `s7_<ride>_320x568.png` and `s7_<ride>_390x844.png` for all 6 rides
  - `s7_<ride>_844x390.png`
  - `s7_{mist,elevator}_art_{320x568,390x844}.png` (with the test picture)

## Not exercised
- The real Three.js path. The GL trail's end at 3300 is read from the code (`lt = (t-900)/2400`). The mock-GL run in run_ride and the L13 copy only checks that the path is picked and timed.
- Real screen readers. "Announced" means: text appeared in an aria-live region that already existed, seen by a MutationObserver that tracks readable text (not aria-hidden, not hidden, visibility visible). That is how Chromium's live-region events behave, but VoiceOver and TalkBack were not run.
- Real fonts (Google Fonts is blocked; fallback fonts were measured). Gowun Batang and Josefin Sans have different widths, so the line counts may change; the 12px minimums do not depend on the font.
- CSS animation time does not follow Playwright's stepped clock exactly. So the border light's end is read from the animation's own timing (endTime 3300) and then forced with `finish()`, not watched in real time.
- Landscape heights under about 300px. The card's minimum is 180px wide, and the stage scrolls.

## Follow-ups
- test/ride/harness.html still copies the old shell: `aria-live` on `[data-g0-screens]` and no `[data-g0-announce]`. I did not change it, because the L13 check depends on it. It should follow shell.html (test/ride owner, or the lead).
- The 탑승하기 button sits in s7's polite region, so its label is announced when it appears. That was already the case before this change; it is harmless but could be left out.
- On a picture, a two-line tag gets a capsule-shaped pill. It may look softer with a smaller radius; that is a design call.
