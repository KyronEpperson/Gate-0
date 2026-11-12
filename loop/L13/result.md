# L13 result: PASS

## Change (files: src/screens/s7.js, src/screens/s7.css; previous versions in loop/L13/s7.before.js / .css)
- **Every timed beat uses core `ui.later(fn, ms, {pausable:true})`**: card in (60), her lead line (1100 / 500 reduced),
  tap ready (400), CSS flip end (1800), lead out (tap+1600), words (2200), her line (3000), board (4300); reduced
  700/1500/2600. Same numbers as before. There is no private timer clock.
- **Two things the core cannot hold are held in s7, on the same signals the core uses** (hide: visibilitychange→hidden,
  pagehide, freeze; return: visible, pageshow, focus, resume):
  - Running CSS animations and transitions (the flip, sheen, shadow, border run, word/line fades, breathe) are paused
    through `root.getAnimations({subtree:true})` and played again on return. A `.s7-held` CSS class does the same in
    browsers without getAnimations.
  - The rAF flip timeline (GL card and 2D sparkles) uses a shown-time `timeline()`. It counts up to the hide, does not
    move while away, and counts again from the return. So the GL swap at 1800 and the sparkle burst stay in step with
    the paused beats.
- A real (isTrusted) tap or key press while s7 thinks the page is away proves the page is shown. s7 sends a window
  `focus` event, which is the core's own return signal (I could not edit core).
- **Repeat input**: the existing `st.flipped` guard stays. A second tap, a double tap, or Enter/Space repeats all land on
  it. The board ignores `keydown` with `repeat` (an Enter held from the card does not press it). The ride is chosen once
  at mount.
- **Keyboard / screen reader**:
  - The card stays `role=button`, tabindex 0, named by her line, with Enter and Space. After the tap it is no longer a
    button but keeps focus (tabindex -1, so it is not in the tab order).
  - In the DOM, the tag now comes after the words, so the reading order is en, ko, description, quote, tag. The tag is
    absolutely positioned, so nothing moves on screen. `aria-hidden` comes off the face when the words appear (it used
    to come off at the tap).
  - The board takes focus when it appears only if the last input was a key press and focus is still on the card or on
    nothing.
  - CSS: a focus ring on the revealed face (`.is-flipped:focus-visible`).
- No wording changed.

## Evidence
- `node --check src/screens/s7.js` OK. `python3 test/copy_check.py` OK. Build: loop/L13/index.html.
- `flock /tmp/gate0.lock python3 loop/L13/check.py`: **1082 checks, 0 failed** (check_output.txt, check_results.json).
  - Both paths, css (Three.js blocked) and gl (three_mock stand-in), for all 6 rides × 5 moments: before the tap,
    mid-flip, flipped before the words, words before her line, her line before the button. Mechanism rotated over
    vis / bfcache / pageshow-only / focus-only / touch-only / freeze. Each case is 30 s hidden on a paused page.clock,
    plus 400 ms of real time. Also 12 no-hide baselines, 5 reduced-motion cases and 3 keyboard-only runs. 65 hidden cases.
  - Shown-time offsets (hidden spans removed), min–max over 36 cases per path:
    - css: lead out 1600, flipped 1800, words 2200, line 3000, board 4300, all exact.
    - gl: the same, except flipped is 1800–1815 (first frame at or after 1800).
    - reduced: 0/100/700/1500/2600, exact.
    - Lead line in at 1092–1100 (mount anchor logged a few ms late during load).
  - While hidden: no new event in all 65 cases. Flip timeline value unchanged. Every CSS animation paused, at most one
    frame of drift from the pending pause.
  - Exactly one flip, one GL card (gl) or one CSS flip (css), and one ride in every case, including the extra
    click + dblclick + Enter×2 (repeat) + Space×2 sent during the flip and again after return mid-flip.
  - Board focus: yes in all 26 keyboard-last cases, no in all 51 pointer-last cases.
  - Keyboard-only (css/comet, gl/liner, reduced/mist):
    - Tab reaches the card, a button named "오늘 당신을 데리러 올 것은...".
    - Space flips it, then 3 Enter repeats + Space change nothing. Focus stays on the card.
    - The aria snapshot reads en, ko, desc, quote, tag in that order.
    - The board takes focus at 4300. A repeat Enter does not press it. Enter goes on exactly once.
- The check catches the old code: `--before` (loop/L13/harness_before.html with s7.before.*) gives **1034 checks, 390
  failed**:
  - 65/65 cases had beats fire while hidden, and 65/65 had CSS animations still running.
  - Board/line/words came early, measured in shown time.
  - The board never took keyboard focus.
  - Focus was lost after the flip.
  - Reading order failed: tag first.
- `flock /tmp/gate0.lock python3 test/ride/run_ride.py`: **0 failure(s)**, exit 0 (run_ride.txt).
  `python3 test/ride/compare_copy.py`: OK, exit 0 (compare_copy.txt).
- Screenshots:
  - s7_css_held_midflip_390.png: held mid-turn after 30 s away.
  - s7_css_after_return_390.png
  - s7_{css,gl,reduced}_kbd_focus_390.png
  - s7_{css,gl,reduced}_kbd_board_390.png: the board is caught mid-fade.

## Not exercised
- **The 3D path was run only with the test/ride/three_mock.js stand-in.** It renders nothing, so this checks selection,
  timing, swap and hold, not what it looks like. Real Three.js cannot load here.
- No real device, iOS Safari, real tab hiding or bfcache. Hiding was signals plus a paused clock (same limits as L07/L09).
- No real screen reader. Reading order comes from Chromium's aria snapshot.
- full_flow was not run (rule 4).

## Follow-ups
- Core could expose its away state, or treat a trusted pointerdown/keydown as a return. Then s7 would not need to send a
  synthetic window `focus` (core.js, not mine).
- Unlike s4/s5, there is no minimum look on return. Beats resume with exactly the time that was left (spec: full
  on-screen time).
- Existing, unchanged: in the CSS path the 2400 ms border-light run (starts at 900) is cut at 1800, when `is-flipping`
  is removed. The GL trail runs to 3300. The two paths differ in how long the border light shows.
- `ui.reveal`-style fades elsewhere are held by core timers, but their CSS transitions are not paused on hide. The s7
  getAnimations hold could become a core helper.
