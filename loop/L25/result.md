# L25 result: PASS (with one expected L24 deviation: see Evidence, L24)

## Change
Files: src/core/core.js (original loop/L25/core.js.before); tests: test/core/l25_test.js (new, node),
test/core/l25_browser.py (new, Chromium), test/core/run_core.py (now also runs l25_browser, timers_test.js,
l25_test.js); loop/L25/check.py, run_regress.sh, copies l12/ l17/ l23/ of other checks (only APP depth changed,
so their own folders are untouched). No wording, no screen file, no CSS changed.

1. **Audio handle**: `pause()`, `resume()`, read-only `playing` and `paused` getters. `playing` stays true while
   paused (s8 skips resume when `playing === false`). resume plays the same element (no new element, no seek) and
   returns the play() promise with rejections swallowed, or undefined; never throws. Silent handle has the same
   methods as no-ops. s8 already prefers `h.pause/h.resume`, so its `window.Audio` capture is now unused (the
   swap still happens; s8 owner can delete `startSound`'s Spy).
2. **Kind-aware slots**: `assets.url(id, "image"|"audio")`; one-argument form unchanged (images, then audio).
   `ui.imageSlot` asks "image", `audio.play` asks "audio".
3. **Transitions**: leave removal, mount-after-leave and the 3 s watchdog are pausable timers in a core scope
   that is never disposed; `leavingUntil` is on a shown-time clock. The core holds the leaving section (whole
   subtree) until it is removed, and the entering section's **own** opacity fade (not its subtree: the screen's
   own `ui.hold(root)` covers that) from mount until fade + 50 ms of shown time. Forced mount / rescue release
   those holds and cancel the timers.
4. **imageSlot**: children (picture + scrim) start at inline opacity 0; the layer element itself is untouched
   (s9 fades it out with `.is-gone`). Load within 150 ms of shown time: shown at once with the screen (inline
   styles cleared); later: 700 ms fade (250 ms reduced). Error or 4 s of shown time: layer removes itself,
   `data-g0-slot="failed"`, `layer.failed` resolves `{slot, reason}` (never rejects), `layer.onfail(reason)`
   once. Late load: back at its old place, fades in, `data-g0-slot="loaded"`, `layer.loaded` resolves
   `{slot, late:true}`. Nothing after unmount.

## Block for ARCHITECTURE.md section 4 ("Additions since v1")
```
Gate0.assets.url(slotId, kind)   kind "image" -> manifest.images only, "audio" -> manifest.audio only;
                            without kind (v1): images, then audio. ui.imageSlot uses "image", audio.play "audio".
Gate0.audio.play(...)       handle { stop(), pause(), resume(), playing, paused }. pause() holds the sound
                            where it is; resume() plays on from that point and returns a promise (never
                            rejects) or undefined; both no-ops when stopped, silent or already in that state;
                            never throw. playing (read-only): true from start until stop() or a one-shot
                            ends, also while paused. paused (read-only).
Gate0.ui.imageSlot(slotId)  null when no picture file. The layer's picture and scrim stay hidden until the
                            file loads (at once if within 150 ms, else a fade). data-g0-slot =
                            "loading" | "loaded" | "failed". On error or after 4 s of shown time the layer
                            removes itself; layer.failed (promise -> {slot, reason:"error"|"timeout"}, never
                            rejects) and layer.onfail(reason) (set by the screen) tell the screen, e.g. to
                            keep the stars on. A late load puts it back in place and fades it in;
                            layer.loaded (promise -> {slot, late}) resolves on any load. Inert after unmount.
Navigation                  leave fade, mount-after-leave and the 3 s watchdog count only shown time; the
                            core holds the leaving screen's CSS (subtree) and the entering screen's own fade
                            while away, so a transition hidden mid-way resumes where it was and the next
                            screen never mounts unseen.
```

## Evidence (all browser runs under flock /tmp/gate0.lock; logs in loop/L25/)
- Build `python3 build.py --out loop/L25/index.html`: exit 0. `node --check src/core/core.js`: OK.
  `python3 test/copy_check.py`: OK. `node test/records/mail_test.js`: ALL PASSED.
- **loop/L25/check.py: PASS** (check.log): l25_test 56/0, timers_test 340/0, l25_browser 20/20.
- **Against the old core** (proof the new tests bite): `node test/core/l25_test.js loop/L25/core.js.before`:
  16 passed, 40 failed (l25_test_before.log): no pause/resume (sound ran 1000 -> 31000 ms while "paused"),
  url('wormhole','image') returned w.mp3, leave fade finished and B mounted while hidden, watchdog fired while
  hidden, imageSlot had no hidden/failed state. l25_browser.py on index_before.html (same build, core text
  swapped): 4/20 (l25_browser_before.log).
- Node cases: audio pause at 1000 ms, 30 s later same currentTime, resume +100 ms -> 1100, 0 rewinds, 1 element;
  s8's own soundHold code run with no captured element pauses/resumes through h.pause/h.resume; silent handle
  no-ops; play() reject/throw on resume -> resolves / undefined. Transition hidden 30 s at 200 ms of the leave
  fade: held at 200, old screen kept, B not mounted, watchdog quiet; B mounts 350 ms after return, old removed
  at 570; enter fade hidden at 300 ms stays at 300, then 400 after 100 ms; enter hold released after the fade.
  Stuck nav (10 s fade): no watchdog during 30 s hidden, rescue at exactly 3000 ms of shown time.
  imageSlot: fast (10 ms) shown at once; 404 removed + failed{error} + onfail once; slow 3 s hidden then fades
  in, no timeout; slow 6 s fails at 4000 ms (not 3999), late load at 6 s re-inserted at index 0 before its
  sibling, fades in, loaded{late:true}; never-loading file hidden 30 s at 1 s fails at 1+30+3 s; unmount ->
  inert.
- Browser (l25_browser.py, real CSS + real image requests): leave fade held over 30 s clock + 400 ms real,
  next not mounted, watchdog quiet; after return mounts at 550 ms of shown time; enter fade held likewise;
  stuck nav rescued at 3 s shown; ok/404/slow3/slow6+late with computed opacities 0 -> 1.
  Screenshot: loop/L25/shots/slot_late_load_390.png (test screen, picture faded in after the late load).
- Regression on loop/L25/index.html:
  - `python3 test/core/run_core.py`: exit 0 (run_core.log): blocked, blocked_reduced, desktop, three_mock flows
    PASS; hold 66/66; l25 20/20; timers_test 340/0; l25_test 56/0.
  - `python3 test/core/hold_test.py --page loop/L25/index.html`: 66/66 (hold.log).
  - loop/L12/check.py (copy loop/L25/l12/, APP depth only): **507 passed, 0 failed** (l12.log).
  - loop/L23/check.py (copy loop/L25/l23/, so L23's screenshots are not overwritten): hide 69x4 = 276/276,
    a11y/fail/layout 78/78 -> **354/354**. The fake-Audio pause/resume at the same currentTime now goes through
    the core handle (s8 picks h.pause when it exists), so s8's window.Audio capture is no longer needed.
  - loop/L17/check.py (copy loop/L25/l17/; it loads src/core/core.js through test/arrival): **223/0** (l17.log).
  - loop/L24/check.py: **173 passed, 3 failed** (l24.log; 176 of its 181 ran: the crash on `st["s3"]` skipped
    the rest of the leavehide group). All 3 are its "leavehide" group, which asserts the
    pre-L25 behaviour that L24 itself reported as a core bug: "[1] hidden during the leave fade: the next screen
    mounts while away" (loop/L24/check.py lines 669-717: `check(st is not None ...)` "mounted while away", then
    "fade plays from the start", then a crash on `st["s3"]` with st None). With L25 the next screen is not
    mounted while away, by design. An adapted copy with the new expectation (loop/L25/l24/check.py, only
    test_leave_hide replaced, run `--only leavehide`): **16 passed, 0 failed** (l24_leavehide_new.log): for
    입장하기->s3, go('home'), 문 열기->s4 and 오늘 밤의 여행->s4: leave fade held at the same progress over 30 s,
    next screen not mounted while away, mounts 150-600 ms (clock) after the return, s3's sign at its baseline
    offset from mount (±100 ms), no page errors. Every other L24 group passes unchanged.

## Not exercised
- No real device, real tab hide, iOS Safari or bfcache for the new paths (dispatched visibilitychange on a
  paused page.clock, as L18/L23/L24). rAF fires on the fake/page clock while "hidden"; a real hidden tab would
  not (then the enter fade simply starts after the return).
- Star pixels on s3/s9 were not measured; s3 still turns stars off at 900 ms whenever a slot URL exists, so the
  L22 dimmed-stars finding is fixed only once s3/s9 use `layer.failed` / `layer.loaded`.
- Reduced motion for the new slot fade (250 ms) not exercised. test/art/audit.py not rerun.
- No real audio file (fake Audio). No real Three.js. The no-getAnimations fallback of the core's nav holds.
- Visible timing: unchanged when the page stays shown (leave 550 ms, mount after it, enter fade, watchdog 3 s).
  New visible behaviour only for picture slots: a picture loading after 150 ms now fades in (700 ms) instead of
  popping in under an already-dark scrim; a failed picture leaves no dark layer.
- test/full_flow.py and run_all.sh not run (rule 4).

## Follow-ups / requests
- Lead: update loop/L24/check.py test_leave_hide to the new expectation (loop/L25/l24/check.py has one).
- s8 owner: startSound's window.Audio swap can go; G.assets.url("wormhole","image") replaces the manifest check.
- s3 owner: switch the stars off only after `slot.loaded`, and keep them on on `slot.failed` (L22 finding 6).
- s9 owner: same for the arrival backdrop; s9.js `loadImage(G.assets.url("arrival"))` can pass "image".
- s7: `G.assets.url(slotId)` -> `G.assets.url(slotId, "image")`.
- ARCHITECTURE.md: paste the block above into section 4 "Additions since v1".
