# L15 result: PASS

## What changed
- `src/screens/s5.css`: `.s5 { justify-content: center }` -> `flex-start`. Each step's block (`.s5-write`,
  `.s5-cats`, `.s5-beat`) already centres itself with `margin:auto`, so it looks the same when it fits; when it is
  taller than the view (844x390) it now starts at the top and the section's own scroll reaches every control
  (centring pushed the chip above the scroll origin: top -28px).
- `src/screens/s5.js` (focus after in-screen step changes; nothing visible, no wording or timing change):
  - s5 tracks the last input itself (`s.keyed`: key press vs pointerdown/mousedown/touchstart, listeners cleaned on unmount).
  - New `focusStep(s, node)`: focus with `preventScroll`; a non-control (h1, div) gets `tabindex=-1` + `data-s5-focus`
    only while it holds focus (removed on blur, like the core's L12 rule). Ring: core's rule (none after a tap via
    `data-g0-quiet`, `:focus-visible` after a key press).
  - wish, category chosen -> writing step: focus the title `h1.s5-title`; if the category was chosen by keyboard,
    the textarea instead. A tap never focuses the textarea, so the on-screen keyboard does not open (as before).
  - wish, chip -> back to categories: first category button focused at once (was: body for 50 ms, then first category).
    The 50 ms focus on screen entry is unchanged.
  - heavy/wish, after 내려놓기 / 여기에 맡겨두기: the field is blurred as before, then focus goes to the `.s5-after`
    box (her lines; was body). No keyboard pops: it is a div.
  - On each in-screen re-render `root.scrollTop = 0` (so the new step starts at its top in landscape).
- New in `loop/L15/`: `check.py`, `s5.before.js`, `s5.before.css`, `index.html` (build), `index_before.html`
  (build with the old s5), `audit/`, `audit_before/`, logs, screenshots.

## Evidence
- Layout (`test/layout/audit.py --only s5`, 17 s5 states x 320x568, 360x740, 390x844, 414x896, 844x390 = 85
  measurements, plain/heavy/heavy+long/wish all 4 categories short+long, nudge, after-lines):
  - after: **0 issues, 0 findings, 0 not driven** (`audit/report.txt`).
  - before (same tool, old s5, `audit_before/report.txt`): 1 issue, 2 findings = the L14 issue 1 exactly
    (`button.s5-chip` "사랑" unreachable at 844x390, top -28.4 / bottom 15.6).
  - vs `loop/L14/audit/report.txt`: its only s5 issue is gone; no new s5 issue of any kind.
- Portrait unchanged: pixel diff of the 68 portrait audit shots (frozen clock, same seed) before vs after: 65 identical,
  3 at 414x896 differ by 1, 4 and 264 scattered pixels (starfield twinkle, checked side by side; no layout shift).
  Landscape: the 8 wish writing states differ (content now top-aligned, chip visible); wish-after-line+long by
  230 scattered pixels (twinkle); the other 8 landscape states identical.
  Screenshots: `before_wish_write_390x844.png` / `after_wish_write_390x844.png` (identical layout),
  `before_wish_write_844x390.png` (chip cut off at top) / `after_wish_write_844x390.png` (chip visible; button reached by scroll).
- Focus (`check.py`, 390x844 and 844x390, pointer and keyboard passes, every night and step, probed at 0 ms and 400 ms):
  **84 passed, 0 failed** (`check_output.txt`). Pointer choice -> `h1.s5-title`, no ring; key choice -> textarea;
  chip -> `button.s5-cat`; after submit -> `div.s5-after`. Against the old s5 (`--page index_before.html`):
  **exit 1, 24 passed, 60 failed** (`check_against_before.log`, all failures `active=body`).
- `python3 test/mind/run.py`: **126 checks, 0 failed** (`mind_run.log`). `python3 test/copy_check.py`: OK.
  `node --check src/screens/s5.js`: OK.

## Not exercised
- Real touch devices / real on-screen keyboards (keyboard-not-opening is inferred: the textarea is only focused after
  a key press); real screen readers. Three.js (blocked). Reduced-motion path for focus not in check.py (same code
  path: `focusStep` runs before the reduced/non-reduced split). full_flow (lead).
- If the section is scrolled down in landscape when 여기에 맡겨두기 is pressed, the absolute `.s5-after` box and the
  fallback canvas are offset by that scroll (pre-existing behaviour, not made worse; audit shows no issue).

## Follow-ups
- After a key press, the focused `.s5-after` box / `h1` may show the `:focus-visible` ring (allowed by the task). If the
  lead wants it ring-free for keyboard too, add `[data-s5-focus]:focus-visible{outline:none}` to s5.css (one line).
