# L14 result: PASS

Layout audit, test only. Nothing in src/ was changed.

## What changed (files)
- `test/layout/audit.py` (new): drives every screen and state on a page built with `build.py --out`. Runs at 320x568, 360x740, 390x844, 414x896 and 844x390, on a frozen clock with a seeded Math.random. Three.js, Google Fonts and Mailchimp are blocked and the share sheet is removed. It writes `report.json`, `report.txt` (issues grouped by owner CSS file and ranked), `index.html` (a contact sheet: every state at every size), `shots/` and `crops/`. It never builds and never writes to dist/ or site/. Options: `--only`, `--sizes`, `--merge`, `--rerank`.
- `test/layout/audit.js` (new): the in-page measurement. Checks: hscroll, offscreen, clipped, overlap (text on text, text on a control, control on control), target under 44px, measure (text ink wider than 85% of the frame), edge (text closer than 16px to the edge), unreachable (no user scroll brings the control into view, or something covers its centre). It also reports three low-ranked notes:
  - small: text rendered under 12px, transforms included.
  - fold: a control reachable only by scrolling.
  - cut: part of a control is out of view for good, but its centre still takes the tap.
- `loop/L14/check.py` (new): checks coverage, then runs the seeded-fault proof.
- `loop/L14/index.html`: my own build.
- `loop/L14/audit/`: the full report.
- `loop/L14/fault/index.html`, `loop/L14/seeded_fault/`, `loop/L14/seeded_clean/`: the seeded-fault proof.

## Evidence
- Full run: 420 measurements, 84 states x 5 sizes, 0 scenarios not driven, 853 s. The s5 and s7 landscape states were re-measured after the "cut" class was added, using `--merge`. Final count: 16 issues from all findings.
- `check.py`: coverage is 71 required states x 5 sizes. Measured 420; missing 0; without a screenshot 0; issues 16, 88 crops on disk (rerun after the merge).
- Seeded fault: I injected `.s2-greet` pushed 300px right with nowrap, and `.s2-enter` at 30px height. On all three greetings at 390x844 the audit reported:
  - offscreen, past the edge by 358.9 / 273.3 / 305.7px;
  - clipped on the x axis;
  - target 180x30.
  The clean copy reported neither. Result: PASS.
- `node --check test/layout/audit.js`: ok. `python3 test/copy_check.py`: OK.

## Findings, ranked (full detail with crops in loop/L14/audit/report.txt)
Portrait, all four sizes: no horizontal scroll, no clipped text, no touch target under 44px, no text block wider than 85%, and no overlap except the #debug overlay. This held with long content too: a 60-character name, 500-character answers and a 97-character email.

1. **src/screens/s5.css**, landscape 844x390. On the wish writing step (all four categories, normal and long), the category chip `button.s5-chip` ("사랑" and the others) sits at top -28.4 to 15.6. No scroll reaches it, so the way back to the categories cannot be reached. Likely cause: `.s5 { justify-content:center }` on a scrolling flex column, which loses overflow at the top. The title is cut too. Crop: `crops/s5_wish-write-love__844x390__unreachable__*.png`.
2. **src/screens/s7.css**, revealed card, all six rides. Text inside the card is very small:
   - `p.s7-tag` (e.g. "A KINDER TOMORROW") renders at 7.8px at 320, 10.4px at 360, 11.2px at 390 and 11.4px at 414.
   - `p.s7-ko`, `p.s7-desc` and `p.s7-quote` render at 10.3, 9.6 and 9.6px at 320.
   - Crops: `crops/s7_revealed-train__320x568__small__*.png`.
   - At landscape, the s7 [탑승하기] button runs past the bottom (356 to 404 in a 390 view) because `.g0-screen.s7` has overflow:hidden. Its centre still takes the tap, so this is "cut", not unusable. The face-down card top is at -41 and is still tappable.
3. **src/screens/universe.css**, reachable only by scrolling. [홈으로] is at 592 to 640 on the empty universe at 320. The first entry's checkbox label is at 526 to 596 at 320.
4. **src/screens/profile.css**, reachable only by scrolling. On profile saved at 320, [고치기] is at 784 and [홈으로] at 840. On editing, the answer fields start at 594.
5. **src/screens/s9.css**: with a 500-character future-self letter, [계속] on step 3 is at 1526px at 320 (it scrolls).
6. **src/core/core.css**, #debug only:
   - The debug box covers the s4 title (overlap 47.8x19 at 360).
   - The debug text is 15px from the left edge.
7. **src/screens/s6.css**, reachable only by scrolling at 320:
   - [건너뛰기] on the three-field page is at 532 to 576 in a 568 view.
   - The card [계속] with long content is at 612.
8. **src/screens/s4.css**: the 4th night card ends 3px below the fold at 320 (488 to 571).

## Not exercised
- Real fonts. Gowun Batang and Josefin Sans are blocked, so Noto CJK fallbacks are measured and line breaks may differ on a phone.
- Real Three.js, real phones, touch input or a coarse pointer, the on-screen keyboard, the iOS address bar and safe areas, and the real share sheet.
- Layout is measured with CSS transitions switched off, so the settled layout is measured; keyframe animations still run.
- The name field caps typing at 20 characters, so the 60-character name reaches the card only through a stored profile (`s6 *-stored-60+long`, `profile *+long`, s9 signature).
- Long content was not run on every s9 step. It covers steps 3 and 5 plus every email note, and s5 wish long covers all four categories.

## Follow-ups
- s5.css: use `margin:auto` on the child (safe centring) instead of `justify-content:center` on the screen, so a tall form scrolls from the top (lead decides).
- s7.css: set a floor of about 12px for the card text at 320 to 360.
- At 390 and up, s4 content sits at the top with empty space below. This is a visual note, not a rule breach.
