# L19 result: PASS

## What changed
- `src/screens/profile.js`
  - New shared helpers on `Gate0._records`: `inputMode()` ("key" / "touch" / "mouse", from the last keydown /
    pointerdown / touchstart, coarse pointer counts as touch), `focusQuiet(node)` (preventScroll, tabindex=-1 only
    while it holds focus, `data-g0r-focus` so no ring), `watchMore(root)` (toggles `.g0r-more` on the screen while
    content sits below the visible edge; scroll / resize / animationend / ResizeObserver / MutationObserver; stopped on unmount).
  - Profile re-renders: after 고치기, the first field (`#g0r-p-name`) only for a keyboard activation; touch and mouse
    get the form heading (h1), so no on-screen keyboard. After 저장하기 and 취소, the card. Each re-render starts the
    new view at scrollTop 0 (the focused heading/card is at its top).
- `src/screens/s6.js`: first mount unchanged (field after 60 ms on a fine pointer). Each re-render (다음 / 이전 /
  save) focuses at once: keyboard or mouse, the step's field; touch, the question (step 5: the "미래의 나" kicker).
  After saving, the card (or 계속 if no card). Bottom fade via watchMore.
- `src/screens/universe.js`: after a tick, if focus is not on the checkbox, it is put there (`focusQuiet`; Safari/iOS do
  not move focus on a label tap). Bottom fade via watchMore.
- `src/core/mail-config.js`: the 8 s give-up clock now uses `Gate0.ui.later(fn, 8000, {pausable:true})` when the core
  has it, else a plain setTimeout. A reply while hidden still wins (the clock cannot fire while hidden). If the
  sending screen leaves mid-request (the core clears its timers), a 1 s watchdog sees the dead scope and starts a
  plain 8 s timer so the promise still resolves. Header comment updated.
- CSS: `profile.css` adds `.g0r.g0r-more` (a mask-image fade over the bottom 56px, black alpha only, no bar, nothing
  covers text; gone at the end), `[data-g0r-focus]` no outline, and a `max-width:359px` block (tighter card/QA spacing,
  고치기/홈으로 side by side, 44px buttons). `universe.css` and `s6.css` get `max-width:359px` spacing blocks. Nothing
  at 360+ changes except the fade where content really continues below.
- Tests: new `test/records/mail_pause_test.js` (virtual clock, real visibilitychange/pagehide listeners).
  `loop/L19/check.py`, `loop/L19/shots.py`, `*.before` copies, `index_before.html` (same build with the old screen files).

## Evidence
- `loop/L19/check.py` (under flock): **147 passed, 0 failed** (`check_output.txt`). Against `index_before.html`:
  **53 failed**, exit 1 (`check_against_before.log`): s6 focus fell to body after every step (touch: all frames;
  key/mouse: 3-5 frames before the 60 ms focus) and after saving; profile fell to body after 고치기/저장하기/취소
  (all three modes); 320x568 [홈으로] at 641, [고치기] 833, [홈으로] 889; no fade.
  Focus sampled every animation frame for 700 ms after each action; touch = has_touch/is_mobile context (pointer: coarse) with real taps.
- 320x568 after: universe empty [홈으로] 483-531; profile saved [고치기]/[홈으로] 511-559 (one row). 390x844 element
  positions identical before/after (universe empty 홈으로 567-615; profile saved 고치기 745-793).
- `mail_pause_test.js`: **20/20 ok** (hidden 30 s then reply while hidden -> sent; hidden 30 s, back, reply -> sent;
  no reply -> gives up at exactly 8 s shown, 68 000 ms wall with 60 s hidden; pagehide/pageshow; late reply ignored;
  empty settings pending with no timer; screen leaves mid-request -> still resolves; bare env without Gate0.ui ->
  plain 8 s). Against `mail-config.js.before`: 11 FAIL.
- `node test/records/mail_test.js`: ALL PASSED (32 ok). `python3 test/records/run.py`: ALL PASSED (74 ok; one earlier
  run failed on `#000` in the mask -> changed to `rgba(0,0,0,1)`, rerun passes). `python3 test/copy_check.py`: OK.
  `node --check` OK on s6.js, universe.js, profile.js, mail-config.js, mail_pause_test.js.
- Layout audit `--only s6,universe,profile` (`loop/L19/audit/report.txt`): 6 issues vs 7 for these files in
  loop/L14; no new selector. Gone: "universe empty @320" (홈으로), "profile saved @320" (고치기 and 홈으로), s6
  [건너뛰기] three-fields @320. s6 card [계속]+long 612 -> 575. Remaining are the long-list/editing folds (scroll, now with the fade).
- Screenshots (viewed): `loop/L19/shots/{before,after}_{universe-empty,universe-entries,profile-saved,profile-editing}_{320x568,390x844}.png`.

## Not exercised
- Real phones, iOS Safari (the universe focus fix targets it; in Chromium a label click already focused the box, so
  that check passes on the old files too), real screen readers, real on-screen keyboard.
- Real fonts (Gowun Batang blocked): profile saved at 320 has 9 px to spare; a taller real font could push 홈으로 a few px down.
- Real Mailchimp / real phone lock: the paused clock is tested with a virtual clock and fake visibility events.
- full_flow / run_all (lead).

## Follow-ups
- Profile editing at 320/360 and universe long lists still need scrolling (by design); the fade shows it.
- s6 `UI` wording (다음/이전/저장하기/계속) unchanged; no new wording added.
