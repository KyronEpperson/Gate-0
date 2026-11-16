# L26 result: PASS

## Change (files: src/screens/s7.js, src/screens/s7.css; old versions in loop/L26/s7.before.*)
No wording, order or timing changed. Everything below only applies when her picture is on the face (`.has-art` / an image in the slot). With no picture, nothing changes, and the screenshots are pixel-identical (see below).

- **Words layer** (`.s7-words::before`):
  - One even layer of black **0.58**, from 5px above the first line box down to the card's bottom edge and out to both sides.
  - Above it, an eased soft fade (`--s7-fade` = max(28px, cw*0.14)). That is the same height as the old layer, so the picture keeps the same clear area above the words.
  - Before, the layer ran 0 → 0.50 → 0.58 with the canvas vignette on top of it, which gave 0.50–0.63.
- **Vignette**: the canvas no longer draws a vignette on the revealed face when her picture is there (s7.js `finishFace(..., noVignette)`). The CSS layer is now the only darkening behind the words, and her corners stay as she drew them. The grain is unchanged.
- **Tag plate**: black 0.58 over its whole box. Radius 9px, so the corners of a two-line tag are covered; the old 999px pill left them uncovered (contrastMin was 1.01). The plate has a soft blurred rim outside the box.
- **Colours over a picture**: tag, Korean name and quote are now cream. None of the lines reaches 24px at these sizes, so gold and lavender cannot stay. The gold star mark stays as thin decoration. Card back, border light and the no-picture colours are untouched.
- **No CORS (s7.js `loadSlot`)**:
  - A file on another origin is tried with CORS first. If that fails, it is loaded again as a plain image and flagged `__g0tainted`.
  - The 2D canvas still shows a tainted image. A card with a tainted face skips WebGL and takes the CSS flip.
  - A tainted picture that arrives during a GL flip never calls `refreshFront`.
  - If both loads fail, the face keeps its stars. Nothing throws.
- **Crop (s7.js `drawCover`)**: still `cover`, never stretched.
  - When the picture is taller than the face, it moves (within cover) so its middle 30% box sits in the clear part above the words layer. If the box does not fit there, it starts at the top edge, so none of it is cut off.
  - The face is repainted once the words exist, at the tap and before any flip.
  - The back face stays centred.

## Evidence
- **Art audit** on s7 (all 6 rides, 320x568 and 390x844, variants none/bright/dark/white/black/wide/tall/nocors). It runs on the snapshot loop/L26/head (git archive HEAD 0c9c37d) with only s7 swapped, through `loop/L26/art_audit.py`, a wrapper that repoints the audit's path globals; test/art was not edited.
  - Before: 10 s7 issues (loop/L26/audit_before/report.txt).
  - After: **2** (loop/L26/audit_after/report.txt), both the wide 3:1 crop explained below. Re-run over all 14 variants (adds cors, embed, missing, slow, small, large): still 2; no s7-no-art, page-error or fallback finding.
  - **0 contrast, 0 layer, 0 cors-card** findings. Not driven: 0.
- Per line (`loop/L26/lines.py`, the audit's own measure; worst of 12 states):

  | line | colour | layer before → after | bright before → after | dark before → after |
  |---|---|---|---|---|
  | Korean name | lavender → cream | 0.525–0.533 → 0.588–0.592 | **2.12 → 4.71** | 3.84 → 8.11 |
  | tag | gold → cream | 0.518–0.533 → 0.588 | **2.32 → 4.78** | 7.82 → 13.27 |
  | quote | gold → cream | 0.612–0.627 → 0.588–0.592 | **3.29 → 4.71** | 11.01 → 15.94 |
  | English name | cream | 0.518–0.522 → 0.588 | **3.61 → 4.78** | 6.63 → 8.13 |
  | description | cream | 0.557–0.596 → 0.588 | **4.08 → 4.71** | 7.58 → 8.64 |

  CSS alpha is 0.58. The measured 0.588–0.592 includes the canvas grain (median about 0.05 × 0.42).
- **`loop/L26/check.py`: 560 checks, 0 failed** (check_output.txt, check_results.json). It covers:
  - colours with and without a picture;
  - CSS layer 0.58 and tag plate 0.58;
  - the layer reaching full alpha above the first line box, and reaching the bottom edge and sides (effective ≥ 0.58);
  - every tag line box inside its rounded plate;
  - effective layer 0.58–0.605 and contrast ≥ 4.5 over the bright and the dark card, for every line, ride and size.
- **No picture, before vs after page** (same tree, only s7 swapped), all 6 rides × 2 sizes, face-down and revealed: **0 px differ inside the card**.
  - 0–4 px differ in the corner squares outside the rounded face, and about 340–730 px outside the card. That is star twinkle, and it is reported, not failed.
- **No CORS** (second origin, no CORS headers):
  - Both faces are drawn.
  - The revealed card matches the same-origin render (mean difference 0.0).
  - The card never asks for a GL canvas (spy, THREE stubbed); the same-origin control does ask.
  - No page errors.
- **Wide 3:1**: 74% of the subject box is visible before and after (26% lost).
  - Cover with a centred box cannot do better without stretching, so this finding stays.
  - Clear of the words: 0% → 0% at 320 and 32.4% → 32.4% at 390. A wide picture has no vertical room to move.
- **Tall 1:3**: 100% visible before and after.
  - Clear of the words: **16.8% → 50.3%** at 320 and **46.9% → 80.2%** at 390. Aspect error 0, cover gap 0.
- **Card back**: no live text over the back face, in the audit's face-down record or in check.py; her line sits below the card. Nothing to fix.
- **Unchanged**:
  - L13 copy (loop/L26/l13): **1082/0**.
  - L16 check copy on the L26 build (loop/L26/l16): **1733/0**.
  - `test/ride/run_ride.py`: 0 failures.
  - `compare_copy.py`: OK.
  - `run_layout.py --page loop/L26/index.html --only s7`: PASS, 0 findings, new 0.
  - `copy_check.py`: OK.
  - `node --check src/screens/s7.js`: OK.
- **Screenshots** (loop/L26/shots/); I viewed all 24 bright/dark shots as tiled sheets, plus samples of the rest:
  - `s7_<ride>_{bright,dark}_{320x568,390x844}.png` (24)
  - `_none_` (12)
  - `_nocors_` (12)
  - `{train,mist}_{wide,tall}` (8)

  It still reads as a soft tarot card: the fade is gentle, the tag plate is a soft smudge rather than a pill, and the art above the words is clear. At 320x568 the words fill the lower ~70% of the card, the same as before, so most of the picture sits under the layer there. At 390 it is about half.

## Not exercised
- Real Three.js (CDN blocked). The tainted → CSS-flip choice was checked with a stub and a spy, not a real renderer.
- Real devices and DPR 2 for the contrast numbers (dpr 1 was used).
- The anchor's "centre box fits in the clear part" branch (e.g. a 9:16 picture); only the "does not fit" branch (1:3) ran.
- Real fonts.
- Her real pictures.

## Follow-ups
- The vertical anchor is my addition beyond the audit's metric (lead may veto): any picture taller than 2:3 now slides up and loses more of its top; in the tall test the centre box sits at the top edge, partly under the tag plate.
- At 320x568 the words cover most of the face, so her art shows mainly in the top third. That is a design call for the owner (smaller text floors or fewer lines).
- Other workers can reuse loop/L26/art_audit.py (a wrapper that points test/art/audit.py at a snapshot folder) until audit.py gets a real `--head/--out` flag.
