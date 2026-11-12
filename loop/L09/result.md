# L09 result: PASS

## Change: src/screens/s5.js only (s5.css unchanged; previous version in loop/L09/s5.before.js)
- New `ShownClock` inside s5 (one per mount). All timed beats now go through it: the plain/hopeful night-name beat
  (is-out at 1700, next at 2500), the wait before, between and after her closing lines, the auto-advance (3200 heavy /
  4200 wish), and the reduced-motion timers (field clear, star, lines). Core `ui.later({pausable})` is not used.
- Hide signals (visibilitychange→hidden, pagehide, freeze) stop the clock. Return signals start it again:
  visibilitychange→visible, pageshow, focus, resume, and as a last resort the first touch. A touch that brings
  the page back is not also treated as a tap to skip (`eatTap`, 700 ms).
- Halt with no signal (debugger, frozen tab): while a beat is pending the clock wakes up at least every 250 ms. If a
  wake-up comes more than 400 ms late, the time since the last wake-up does not count.
- On every return the next beat is at least 1000 ms away (500 ms with reduced motion). The whole clock shifts, so
  the order and spacing of the beats stay the same. This is our own timing (QUESTIONS.md candidate, like s4's 200 ms).
- Her lines are now shown by s5's own `revealLines` (same markup as `ui.reveal`: g0-text > g0-stanza >
  g0-line g0-pending/g0-shown, gap 2600, then 900). This is because `ui.reveal` uses timers that keep running while hidden.
- The night-name beat now counts from the first frame where the name appears. A 250 ms timer stands in if no frame
  comes. Before, the name was on screen about 20 ms less than 1700.
- Effect (heavy scatter, wish star): its loop checks `held()` (the clock is paused). While paused it does not move
  `t` and it resets `last`, so the dust and star stay in place and the first frame after return is a normal 16 ms step.
- Each timer runs at most once (`ran` flag). `showLines` keeps its `linesShown` guard and `finish` its `done` guard.
  Listeners are removed through `s.cleanups`, and the clock is stopped on unmount.
- No wording changed.

## Evidence
- `node --check src/screens/s5.js` OK.
- `flock /tmp/gate0.lock python3 loop/L09/check.py`: **171 checks, 0 failed** (check_output.txt, check_results.json).
  - Setup: Playwright `page.clock` installed and paused, so timers, rAF and performance.now move only when the test
    steps them. Each case spends 30 s hidden.
  - 21 hide moments across the four nights, using six mechanisms (vis, bfcache, pageshow-only, focus-only,
    touch-only, freeze). Also every mechanism at heavy line0+1200, two reduced-motion cases and one real-clock
    debugger case.
  - On-screen time, not counting hidden spans:

    | item | measured | needed |
    |---|---|---|
    | name | 1699–1700 ms | 1700 |
    | name fade to next() | 800–1158 ms | 800 |
    | heavy line 1 | 2600–3511 ms | 2600 |
    | heavy line 2 | 4100–5011 ms | 900+3200 |
    | wish line | 5100–5804 ms | 900+4200 |

  - Nothing new appeared while hidden in any case. Effect `t` held exactly in all 16 effect cases (e.g. 2.512 → 2.512)
    and moved +0.048 s in 48 ms after return.
  - First clock beat after return came 1000–5200 ms later. When the effect drives line 1, it followed the held
    timeline: 1144–4994 ms.
  - `next()` ran exactly once in every case, and 5 s of extra stepping after it gave no second call. No page errors.
  - Debugger: 5006 ms JS halt during heavy line 1, no signal. Line 1 was live on screen for 2691 ms (needed 2600).
- The check catches the old code: the same check on pre-L09 s5 (`loop/L09/before.html`) gives **158 checks, 43
  failed** (check_before_output.txt). 25 cases had lines/name-out/next() fire while hidden. For example, name
  on screen 350 ms and name-out 0 ms with plain hidden at 100 ms.
- `flock /tmp/gate0.lock python3 test/mind/run.py`: **126 checks, 0 failed** (mind_run.txt).
- `python3 test/copy_check.py` OK. Build: loop/L09/index.html.
- Screenshots:
  - s5_heavy_returned_390.png: line 1 with held dust, 400 ms after return.
  - s5_wish_returned_390.png: the wish case after return.

## Not exercised
- No real device, iOS Safari, real tab hiding or real bfcache: hiding was signals plus a paused clock (same limits as L07).
- Real Three.js and the 3D dust path were blocked. Only the 2D effect ran.
- Not run, per rule 4: full_flow, and the core changes another worker is making to `ui.later` pausable.

## Follow-ups
- QUESTIONS.md candidate: the 1000 ms (500 reduced) "hold still on return" is our own timing.
- Once core's pausable `ui.later` gains pageshow/focus/halt handling, s5's ShownClock could be swapped for it (core.js, not mine).
- `ui.reveal` itself is not pausable. Other screens that reveal lines (s7/s8?) can skip lines on return.
- The `settled()` IME poll (30 ms, max 600 ms) and the category focus (50 ms) are still plain `ui.later`. These are not beats.
