# L23 result: PASS

## Change
Files: src/screens/s8.js, src/screens/s8.css (originals: loop/L23/s8.before.js, s8.before.css), loop/L23/*.
No wording, order or visible timing changed. Before and after, the no-hide line and advance offsets are the same within 2 ms (old 1450/5626/9818/13994 → 22538; new 1452/5628/9820/13996 → 22540, measured from go(), plain/normal).

- **One journey clock, gated by the core.** The rAF-accumulated clock is kept (same maths, same 50 ms clamp). Every line, fade, the tunnel sim and the advance are still functions of it.
  - `frame` now returns at once when `ui.away()` is true.
  - `ui.onAway` cancels the rAF on hide and starts it again on return, with `last` reset.
  - Mount starts the loop only when the page is not away.
  - The private `visibilitychange` listener, `document.hidden` and the `st.listeners` plumbing are gone. s8 now has 0 addEventListener calls.
- **Next once and helpers.** `finish()` guards `Gate0.next()` so it runs once. `ui.hold(root)` holds CSS (the screen's fade-in). The 800 ms stars-off timer is now `{pausable:true}`.
- **Sound.**
  - Paused on hide only if it was playing, and played on from the same point on return. It is never rewound, never restarted and never touched after done.
  - The core handle only has `stop()`. So s8 prefers `handle.pause/resume` if they ever exist; until then it captures the element the core makes by swapping `window.Audio` only for the one synchronous `G.audio.play` call (restored in `finally`). **This is a workaround** (see requests).
- **Failure paths.**
  - The 3D failure at any frame already fell back to 2D from the same sim and clock. Kept, and it now draws the 2D frame in the same tick.
  - New: when no canvas can be made (at mount, or when the 2D fallback also fails), the screen gets `is-bare`. Its background goes transparent, the shared stars are left on (or turned back on), and `data-renderer=none` is set. Before this, the stars were turned off at 800 ms and the lines ran over plain dark.
  - The stars-off timer now fires only if a renderer exists.
- **Screen readers.**
  - Lines use the core's line route (`g0-line g0-pending` → `g0-shown` when the line's window starts). The core's one live region says each line once, in order.
  - A line that has faded out gets `aria-hidden="true"`, so it is never re-read.
  - `aria-live` was removed from `.s8-lines`, and s8 no longer toggles aria-hidden on pending lines.
  - s8.css turns off the core's line transition and transform for `.s8-line`, so the per-frame opacity is unchanged.
  - The canvases s8 adds are set aria-hidden, and they sit inside the aria-hidden `.s8-fx`. No control and no skip.
- **Image slot fix.** `assets.url("wormhole")` also returns the *audio* file, because the slot ids are shared. Once she adds the sound, s8 would have put the mp3 in its image slot. s8 now opens the slot only when `manifest.images.wormhole` is set.
- **Test hook.** `root.__s8` is a frozen object of read-only getters: t, D, u, done, raf, simTime, shown, renderer, soundHeld.

## Evidence (all under flock; logs in loop/L23/)
- Build: `python3 build.py --out loop/L23/index.html` exit 0. `node --check src/screens/s8.js` OK. `python3 test/copy_check.py` OK (copy_check.log).
- **loop/L23/check.py on the new build: 354 checks, 0 failed.** This is the sum of 5 shards, each run alone under flock:
  - `--group hide --only <config>`, one run per config: 69 each, 276 in all (hide_<config>.log).
  - `--group a11y,fail,layout`: 78 (a11y_fail_layout.log).
  - Later assertions added to every run:
    - The s8 entries in `Gate0._a11y.log` that have text are exactly the 4 lines, so there is no "enter" duplicate.
    - A shown line has a computed transition-duration of 0s and transform none, also with reduced motion.
    - No `.g0-slot` appears on s8 when only the sound file is set.
  - hide: 4 configs (plain/heavy × normal/reduced), each a baseline plus 5 hides of 30 s. The hides fall before line 1, between each pair of lines, and 200 ms before the end. The signal rotates through visibilitychange, pagehide/pageshow and freeze/resume. **276/276** (hide_*.log).
    - While hidden, data-u, `__s8.t`, sim time, line opacities, the line count, the next count and the current screen are all unchanged, both at 10 s and at 30 s.
    - The fake audio stays paused at the same currentTime. It plays on after return (+100 ms after 100 ms), with 0 rewinds and 1 element made.
    - Worst diff from baseline in shown-time offsets: lines **12 / 8 / 11 / 10 ms**, advance **12 / 8 / 11 / 10 ms** (plain-normal / plain-reduced / heavy-normal / heavy-reduced; tolerance 34 ms). next() ran once and the screen is s9 in all 20 runs.
    - Announcements are the 4 lines once each, in order, in all 24 runs.
  - fail (a11y_fail.log), 3D stand-in `test/ride/three_mock.js`:
    - On gl first, then a failure at render 30 (cv.render returns false), render 200 (renderer throws) or render 500 (context lost).
    - Each switched to 2D, and t and sim time continued from the failure point (for example t 4000 → 4608 ms).
    - One canvas after the switch. Lines and advance are within 14 ms of the baseline, said once each, and the screen reaches s9.
    - No canvas (fx.canvas returns null or throws): data-renderer none, background transparent, frame data-stars=2d (stars on). Lines and advance within 14 ms. **28/28**.
  - a11y: in both 2D and gl, the canvases are aria-hidden and there are 0 focusables or buttons. Pending lines are hidden. Mid-journey, only the current line is readable. Six Tabs find nothing inside s8. **24/24** (2D, gl, and 2D with reduced motion).
  - layout (layout_check.log): 320x568, 360x740, 390x844, 414x896 and 844x390, each with and without a slot. All 4 lines are 17px, the glyph box is at most 85% of the width and inside the screen, and with a slot the scrim (alpha 0.53–0.55 at the line) covers them. **20/20**. Screenshots: shot_320x568[_slot]_line3.png, shot_844x390[_slot]_line3.png.
- **Against the old s8** (index_before.html, built from s8.before.*):
  - hide plain-normal: **17 of 63 failed** (before_hide.log). On pagehide and freeze the old screen ran on to s9 while hidden (lines 1→4, next 0→1). The sound ran on while hidden (for example 600 → 30600 ms). The core log said 0 lines.
  - a11y/fail/layout: **14 of 47 failed** (before_a11y_fail_layout.log). Failures: the slot opens with the mp3, lines sit in a live region, faded lines stay readable, no line CSS override. The fail group crashed because the old s8 has no `__s8` hook.
  - The strongest proof against the old s8 is that it advanced and played sound while hidden on pagehide and freeze. The "0 lines said" result only shows that the check cannot see the old s8's own aria-live region.
- `python3 test/core/s8direct/run.py`: pass. plain and heavy both reach s9, with gl lent then given back and no errors (s8direct.log). **Note:** that runner loads its own copy `s8_direct.js`, so it only exercises the new s8.css, not the new s8.js.
- `python3 test/ride/run_ride.py` (the ride/s8 harness loads src/screens/s8.js): **0 failure(s)** (ride.log).
- `python3 test/layout/run_layout.py --page loop/L23/index.html --only s8`: 20 measurements, **0 findings**, new 0, PASS. That is the same as before the change (layout_before.log / layout_after.log).

## Not tested
- No real device, iOS Safari, real lock screen, bfcache or tab freeze. Signals were dispatched with page.clock paused, as in L18 and L21. No real Three.js: the stand-in renders nothing.
- No real audio file. A fake `Audio` was used, with a real Shift key press as the gesture.
- The announcements were checked through `Gate0._a11y.log`, not with a real screen reader. The old s8 used its own aria-live region, which that log cannot see.
- The no-getAnimations fallback of ui.hold was not exercised. s8 has no CSS animations of its own beyond the screen fade.
- A journey whose rAF stops with no hide signal is not covered. Shown time is clamped to 50 ms per frame, as before.
- The full flow and run_all were not run (rule 4).

## Requests / follow-ups
- Core: give the `Gate0.audio.play` handle `pause()`/`resume()`, or have the core pause looping sounds while away. s8 already prefers those, and the `window.Audio` capture could then go.
- Core: `assets.url(id)` merges image and audio ids, and "wormhole" is both. `imageSlot` should look only at `images`. s8 works around it.
- test/core/s8direct uses a stale copy of s8 (`s8_direct.js`, with different star constants). It should load src/screens/s8.js, or be retired.
- ARCHITECTURE.md section 4: s8 now uses ui.onAway/ui.hold with no private listeners. Only s5 is still listed as carrying its own hold code.
