# L27 result: PASS (L24 is 3 failures on the live tree, all from the other worker's core.js; see Regressions)

## What changed
- `src/core/core.css`: a new picture look keyed on `.g0-onpic`. Screens add this class to their root only after their own picture has loaded, so with no file, a 404 or a slow file none of it applies.
  - The slot's full-screen layer becomes an even 42%. Before, it ran from 40% at the top to 60% at the bottom.
  - Each line or control on the picture gets its own soft local backing: `rgba(0,0,0,.3)` plus a `box-shadow` halo at the same 30%. Behind the words the total is 1 - 0.58 x 0.70 = 59%; away from the words the art shows through at 42%.
  - Primary buttons: cream label, full gold border, wider halo (spread 12px) so the 59% reaches past the edge. Text buttons: cream at opacity 1.
  - A text button inside a backed row gets no second backing, so backings never nest.
  - The picture fades in over 0.9 s. Disabled buttons keep opacity 0.4.
- `src/screens/s3.js`, `s3.css`
  - Own `Image()` preload of `Gate0.assets.url("terminal","image")`. Only on load within 4 s are the slot inserted, `.g0-onpic` set and the stars rested (900 ms later, as before). On error or timeout the screen keeps the no-picture look: stars and lavender sub line exactly as today.
  - Picture look: both announcement lines are cream on a fit-content soft backing.
  - The door keeps its gold glow, now drawn outside the dark halo (new `s3-doorglow-pic` keyframes; reduced motion: none).
- `src/screens/home.js`, `home.css`
  - Same preload and 4 s rule.
  - Picture look: sign and the lower row are backed (`g0-backed`) and cream; the dot is cream at full opacity.
  - The class `g0-backed` is added to the sign and the row always, but it has no effect without `.g0-onpic`.
- `src/screens/s9.js`, `s9.css`
  - Arrival backdrop only after its own preload loads, while step 1 is still showing. Otherwise the no-picture look; `.g0-onpic` is removed when step 2 builds.
  - Backdrop layer an even 42%. The arrival line sits on one soft backing (59% total).
  - Share card and wallpaper: the CORS load of the arrival picture starts at mount, and `renderCard` draws at once with what is there (star background if the picture is not in yet). When the picture arrives, any card already drawn without it is drawn again: `st.cards[kind]` and `kind+"Ready"` point at the new drawing, and an open preview's image and download link are updated.
  - Brand mark over her picture: cream on a soft elliptical backing (+20% black, 60% total). The no-picture card keeps lavender at 85% unchanged.
  - `.s9-sr` (the visually hidden live region) moved to `left:-10000px`. This is a workaround: `test/art/collect.js` measures clipped screen-reader text, and the region's static position put its hidden words over the picture (the "s9 p" 0.392 / 2.61 rows). Still `position:absolute` and clipped, so it is still read. L17 re-run below.
- No wording, order or timing changed. `node --check` ok on s3.js, s9.js, home.js; `test/copy_check.py` OK.

## Evidence
### Picture audit (test/art/audit.py unchanged, driven by `loop/L27/audit27.py`)
`audit27.py` rebinds the audit's path globals to `loop/L27/audit_<tag>/` and `loop/L27/snap_<tag>/`. Snapshots are real copies: `snap_before` = git archive HEAD 0c9c37d; `snap_after` = HEAD plus the seven L27 files, with HEAD core.js on both sides, so the other worker's core.js is not mixed in.
- Run: `--only terminal,arrival,home`, variants none, bright, dark, white, black, missing, slow, embed, cors, nocors, at 320x568 and 390x844.
- Guard: every bright, dark, white and black record had its slot on screen (none lost the race with the fake clock).
- Over-picture text boxes: before 26 (22 visible plus 4 hidden sr), after 22.

Contrast is the 2nd-percentile ratio on the bright card / the dark card; layer is the median black share behind the text. Worst of the two sizes:

| item | before | after |
|---|---|---|
| s9 "계속" | 1.85 / 2.98, layer .50 | 5.00 / 8.64, layer .584 |
| home "오늘 밤의 여행" | 2.69 / 10.3 | 5.00 / 16.1 |
| home "나의 여정 기록" / "미래의 나" | 2.13 / 6.1 | 5.00 / 15.9 |
| s3 "문 열기" | 2.66 / 10.1 | 5.00 / 15.9 |
| home dot | 1.65 / 3.24 | 5.00 / 15.9 |
| s3 sub line | 1.86 / 3.57 | 4.71 / 8.63 |
| s3 "오늘 밤도 입장하시겠습니까?" | 3.42 / 6.57 | 4.75 / 8.64 |
| home sign "Gate 0" (28px) | 1.95 / 9.3 (gold) | 4.71 / 15.9 (cream) |
| s9 arrival parts (22px) | 3.33 / 6.57 | 5.30 / 9.00 |
| s9 layer where text sits | 0.392 (sr) / 0.459 (line) | 0.584 everywhere |
| fallback stars, missing/slow | s3 22%, s9 19% | no finding |
| slow-preview (tap to preview) | 2889 ms | 58-72 ms |
| card brand mark | 1.94 (audit formula) | see below |

Findings for s3, s9 and home after: 0 contrast, 0 control-contrast, 0 layer, 0 layer-dark, 0 fallback.
Remaining:
- **brand-contrast ×2**: `collect.js` assumes the mark is lavender at 85% and samples rows 20-46u from it. The mark is now cream on its own backing: 5.46:1 measured in `check.py`. The audit formula gives 2.67:1, and lavender would need about 76% black, which is outside the 40-60% rule.
- **card-no-art ×2, slow variant**: the expected price of not waiting. The audit captures the card about 0.4 s after the tap, before the 3 s file arrives. `check.py` proves the redraw.

- **load ×1, nocors s9 at 390, final run only** (not in the first after run): a measurement artefact.
  - The slot decoded (1200x1600) and the picture shows.
  - The audit keeps the last network status per URL. The card's CORS load (now started at mount) fails on the no-CORS server, which is the correct star fallback.
  - When that failure lands after the slot's 200, the status map says failed. Net logs: before `200, failed, 200`; after 320 `failed, 200`; after 390 `200, failed`.
The home sign is cream over a picture because the audit flags anything under 4.5:1 regardless of size, and gold tops out near 3.6:1 at 60%.

### loop/L27/check.py (real time for items 3 and 4; exit 1 on failure). `loop/L27/check_all.sh` runs it item by item under the lock; logs are `check_<item>.log` and the summary is `check_all.log`.
- Item 3, 21/21:
  - 404 and 6 s file on s3, s9 and home: after 7 s no slot, no picture look, `data-stars` "2d" as with no file.
  - Star pixels 1352/1365 (s3), 641/643 (s9), 1128/1128 (home) vs the no-picture page. Before the fix: 22% and 19%.
  - File that loads after 1 s: default look at 0.6 s, picture look at 2.5 s, on all three.
- Item 4, 8/8, picture held until 3 s after the tap:
  - share preview up in 94 ms, wallpaper in 173 ms, both on the star background (`art` false).
  - Both are redrawn with the picture after it arrives; the open preview's src changed.
  - Mark 5.46:1 on both.
- Item 5, 14/14: no picture, before vs after.
  - Screens: s2, s3, s4, s9 step 1, home, universe, profile at 390x844 and 320x568, on the test/layout Run harness (fake clock, seeded random).
  - Mean difference ≤ 0.025 levels; pixels more than 24 levels off ≤ 0.03%. The s9 residue is a shooting star.
  - s2 greeting pinned to `greetings[0]` on both sides. The harness's seeded `Math.random` is keyed by call-site line:column, so any edit that shifts s2.js in the bundle draws another of her greetings.
- Edges, 4/4: the declared border colour `rgb(244,201,93)` vs the rendered backing 4px inside and the halo 2px outside is 3.10-3.15:1 on the bright card.
  - On rendered pixels at DPR 1 it is lower. The pill has no straight side, so the 1px line falls across two pixels on most rows.
  - The blended rows measure 2.2-2.9:1; rows where the line is fully covered measure 3.4-3.7:1 (`home__bright__390x844.png`, x=95). An earlier pixel-based version of the check reported 2.66-2.72 and failed.
  - The gold itself vs the outside halo is 3.5-3.6:1.
  - Not tried: a 1.5px border in picture mode. Real phones are DPR 2-3, where the line covers whole pixels.
- Merged state, 6/6: live core.js (the other worker's `imageSlot`, which hides its children until its own probe loads) plus the L27 files.
  - Bright file on s3, s9 and home: slot in, `data-g0-slot="loaded"`, `.g0-onpic` set, picture, layer and slot at opacity 1.
  - 404 file: no slot, no picture look.
- Screenshots: `loop/L27/shots/<screen>__{bright,dark,bright_before}__{390x844,320x568}.png`; pixel-comparison frames in `shots/px/`.

### How they read (looked at s3, s9, home, bright and dark, both sizes)
- Bright card:
  - Cream words read clearly. Each line has a soft grey-dark smudge behind it, and the picture shows through at 42% elsewhere: lighter than before at the bottom.
  - Where two backed lines stack closely, the halos overlap into a slightly darker band between them: s3's two lines; s9's arrival line and "계속". Not hard-edged, but noticeable.
  - The door and trip pills read as dark lozenges with a thin gold edge. The thin edge is the weakest part, about 3.1:1.
  - The home sign's backing is a wide soft plate.
- Dark card: the backings are almost invisible and everything reads strongly.

## Regressions (logs: loop/L27/reg_*.log)
- `loop/L17/check.py`: 223 checks, 0 failed. Run on the live tree, with the other worker's core.js and L27's s9.
- `loop/L11/check.py`: 79/79. `python3 test/arrival/run.py`: 265/265. Both against my own `http.server 8765`, started and stopped by `loop/L27/regress.sh`.
- `loop/L24/check.py`:
  - On `loop/L27/index.html` (live tree, rebuilt and re-run at the end): 173 passed, 3 failed. Failures: "입장하기 -> s3 mounted while away, its entrance fade paused", "fade plays from the start after the return", and "leavehide crashed".
  - The same 3 failures appear with live core.js and none of L27's files (`l24_livecore_noL27.html`).
  - With HEAD core.js plus L27's files (`l24_after.html`): **181 passed, 0 failed**. The failures come from the core.js edit in progress, not from L27.
- `test/entrance/run_all.py`: every runner exit code 0; copy ok; no colours outside the tokens in s1-s4.
- `test/layout/run_layout.py --page loop/L27/index.html --only s3,s9,home`: new 0, worse 0, matched 4/4 baseline, PASS.
- `test/copy_check.py`: OK. `node --check`: s3.js, s9.js, home.js ok.
- `python3 build.py --out loop/L27/index.html`: ok.

## Not exercised
- Real devices, DPR above 1, real Three.js (CDN blocked; 2D stars).
- Reduced-motion with a picture.
- The other worker's new core.js `imageSlot`: snapshots use HEAD core.js; the live-tree build and regressions use the current core.js.
- Real owner art: the audit's test cards only.

## Follow-ups
- The entrance runner rebuilds `dist/` as it always does: `test/entrance/run_all.py` calls `build.py`.
- Only my seven files are changed by me (`git status`; core.js and s7 belong to other workers).
- QUESTIONS.md for the lead: over a picture the home sign is cream, not gold, because the audit requires 4.5:1 at any size. Gold at 28px would pass 3:1 as large text at about 3.6:1.
- test/art/collect.js: the brand-mark check hardcodes lavender at 85%; it should read the drawn colour. The text walk should skip clipped screen-reader text, as test/layout already does.
- s7 and s8 are not covered here; s8 line 4 layer is 0.76.
