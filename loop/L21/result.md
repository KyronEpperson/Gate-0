# L21 result: PASS

## Change
Files: src/screens/s4.js, s7.js, s7.css, s9.js, s9.css. The originals are in loop/L21/before/. No wording, order or visible timing changed. Core and tests were not touched.

- **s4.js.** The six private lifecycle listeners (visibilitychange, resume, freeze, pagehide, pageshow, focus) and the extra pointerdown "last resort" are gone. So are the overdue/re-arm checks.
  - The beat is still a plain `ui.later` that s4 arms and disarms itself, now driven by `ui.onAway`: hide → disarm and keep what is left; return → `arm(min(HOLD, max(left, BACK)))`. A choice made while away waits for `ui.away()` to be false.
  - Why not a plain pausable timer: it would resume with only what is left, and the "seen again for at least 200 ms (100 ms reduced) on return" rule would be lost.
- **s7.js.**
  - Removed: the private getAnimations pause/play, the `s7-held` class, the six lifecycle listeners and the fake `window.dispatchEvent(new Event("focus"))`.
  - CSS is now held by `ui.hold(root)`. The rAF flip timeline (count shown time up to the hide; restart the count on return) uses `ui.onAway`.
  - `st.away` starts from `ui.away()` and follows onAway, so the test hook `root.__s7.{away,keys,tl}` is unchanged. The keydown/pointerdown capture listeners stay, only for `st.keys` (input mode).
- **s9.js.**
  - Removed: the private hold/release, the `s9-held` class, the six lifecycle listeners, the fake focus, and the now-unused `on()`/`offs`/`held` plumbing.
  - CSS is now held by `ui.hold(root)`. `whenShown` (is-in and the mail result wait for the return) uses `ui.onAway`. `st.away` starts from `ui.away()`. The test hook `root.__s9.cards` is unchanged.
- **CSS.**
  - s9.css: the `.s9-held` rule is removed. The core's `.g0-held, .g0-held *` is identical.
  - s7.css: the `.s7-held *` rule is removed.

## Kept private (and why)
- **s7.css:** `.g0-screen.s7.g0-held *::before, *::after { animation-play-state: paused }`.
  - The core's no-getAnimations fallback (`.g0-held, .g0-held *`) does not reach pseudo-elements, and s7's card-back breathing glow is on `.s7-back::after`.
  - The old `.s7-held` rule covered it. This one keys on the core's class, so there is no private JS.
  - It only matters in browsers without `element.getAnimations`.
- **s4:** its own disarm/arm around a plain `ui.later` (the 200 ms return minimum), as described above.

## Small differences (not visible in any check)
- s4: the old code re-armed a timer that was overdue with no hide signal when any focus or pointerdown arrived (a debugger-paused page). Now that timer just fires as soon as JS runs. L07 saw the same visible result: S4 left -8 to 0 ms after resume (L07: -12 to 0).
- s4: an untrusted pointerdown no longer counts as a return. The core only accepts trusted input (L18 contract). The touch-only case uses a real mouse press and passes.
- s9: `st.away` now starts from `ui.away()` instead of `false`. This only matters if s9 mounts while the page is already away. The core hold was already pausing CSS there, and now the is-in step waits for the return too, consistent with s7.

## Evidence (all under `flock /tmp/gate0.lock`; logs in loop/L21/)
- Build: `python3 build.py --out loop/L21/index.html` exit 0.
- `node --check` src/screens/s4.js, s7.js and s9.js: OK. `python3 test/copy_check.py`: OK.
- **L07** (`test/entrance/s4_choice.py --frag loop/L21/index.html`, the check.sh body on this build): **96/96**. Lifecycle cases: **40/40**.
  - S4 left after return: 381–384 ms when hidden at 0 ms, 281–285 ms at 100 ms, 201–202 ms at 300 ms (the 200 ms minimum), 103 ms reduced. L07 had 381–387 / ~281 / 201–206 / 101–111.
  - Log: s4_choice.log.
  - A first attempt was cut off by my own 590 s `timeout` at 90/90 ok. It was re-run in full.
- **L13** (copy loop/L21/l13/check.py of loop/L16/l13; APP depth only): **1082 checks, 0 failed** (l13.log).
- **L16** (copy loop/L21/l16/check.py; APP depth changed so it reads loop/L21/l16/index.html = this build): **1733 checks, 0 failed** (l16.log).
- **L17** (copy loop/L21/l17/check.py; APP depth only): **223 checks, 0 failed**, 28 hide cases (l17.log).
- **L11** (copy loop/L21/l11/check.py, unchanged; own http.server 8765, started and stopped): **79/79** (l11.log).
- `test/arrival/run.py` (same server): **265/265** (arrival.log).
- `test/ride/run_ride.py`: **0 failure(s)**, exit 0 (ride.log).
- `test/entrance/run_all.py`: exit 0. handoff_ok is true in every case, errors are empty, copy is 159 strings with 0 mismatches, and no colours fall outside the tokens (entrance.log).
- The L13/L16/L17/L11 copies live under loop/L21 so earlier evidence files are not overwritten. `diff` shows only the APP line changed.
- **Listener count** (visibilitychange/pagehide/pageshow/freeze/resume/focus registrations): before s4 6, s7 6, s9 6 = **18**, plus 2 fake focus dispatches and s4's pointerdown return. After: **0**, no fake focus (`loop/L21/count.sh`).
- **Lines:**

  | File | Removed | Added | Lines before → after |
  |---|---|---|---|
  | s4.js | 26 | 13 | 110 → 97 |
  | s7.js | 43 | 18 | 795 → 770 |
  | s9.js | 46 | 12 | 697 → 663 |
  | s9.css | 3 | 0 | |
  | s7.css | 4 | 4 | (rule re-keyed) |

  Net −74 lines in total.
- No check asserted on `s7-held`/`s9-held`, so nothing failed for a removed private detail.

## Not tested
- No real device, iOS Safari, real lock screen or bfcache. Signals were dispatched and the clock paused, as in L07/L13/L17.
- The no-getAnimations fallback (g0-held plus the s7 pseudo-element rule) was not exercised in a browser.
- test/full_flow.py and run_all.sh were not run (rule 4).
