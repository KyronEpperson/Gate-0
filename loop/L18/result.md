# L18 result: PASS

## Change
Files: src/core/core.js, src/core/core.css, test/core/timers_test.js, test/core/run_core.py, test/core/hold_test.py (new),
loop/L18/*. The old versions are in loop/L18/core.js.before, core.css.before, timers_test.js.before and run_core.py.before.
No screen file was touched. No wording changed, and no visible timing changed.

### Contract, to paste into ARCHITECTURE.md section 4
```
Gate0.ui.later(fn, ms, {pausable:true})  countdown stops while the core thinks the page is away
                            Hide signals: visibilitychange->hidden, pagehide, freeze.
                            Return signals: visibilitychange->visible, pageshow, focus, resume (only once not hidden),
                            and a trusted (isTrusted) pointerdown / touchstart / keydown on the document while away.
                            A synthetic (untrusted) input event is not a return.
Gate0.ui.away()             true while away (the same state that pauses pausable timers)
Gate0.ui.hold(root)         while away, pauses every running CSS animation and transition under root
                            (getAnimations({subtree:true}); ones that start while away are paused too) and plays the
                            ones it paused on return, from the same progress. Without getAnimations, root gets the
                            class g0-held while away (core.css pauses CSS animations under it; transitions are not
                            paused in that case). Returns release(). Released on unmount when made during mount.
Gate0.ui.onAway(fn)         fn(true) on hide and fn(false) on return, once per change; returns remove(); removed on unmount
```
- An animation the screen paused itself is left alone on return. Releasing a hold while away plays what it paused.
- A hold made while away pauses at once.
- Callbacks that throw are recorded, and the other callbacks still run.
- `ui.hold` and `ui.onAway` given no element or no function return a no-op function. They never throw in a bare window. The listeners still use the guarded `on()`/`off()` helpers.
- s7 still fakes a window `focus` on a trusted input. That keeps working, and it is now redundant: core returns first, because its document capture listener is attached at load, and the extra focus does nothing.

### #debug overlay (core.css and the debug view in core.js)
- It is now a single 13px strip on the bottom edge, at `bottom: env(safe-area-inset-bottom, 0px)`, with left and right insets of 4px. The text is 9px monospace on one line, cut with an ellipsis.
- `pointer-events: none` applies to the box and the text. Only the small "copy" button takes taps.
- The visible line is `snapshotLine()`, with any errors placed straight after the screen. The copy button still copies the full multi-line `snapshotText`.
- `Gate0.debug.snapshot()` is unchanged.

## Evidence
- `node --check src/core/core.js` OK. `python3 test/copy_check.py` OK. The build (`loop/L18/index.html`) exits 0. Every step ran under flock and its log is in loop/L18/*.log (`verify_summary.txt`).
- `node test/core/timers_test.js`: **340 passed, 0 failed**. That is the 281 earlier tests plus 59 new ones:
  - away() is false/true/false for all 12 hide×return pairs. resume while still hidden stays away.
  - Trusted pointerdown, touchstart or keydown after each of the 3 hides returns the page, and the timer fires with exactly the 600 ms that was left.
  - Untrusted inputs (isTrusted false, missing, or "true") do not return the page: away stays true and the timer stays held.
  - A trusted input while shown calls nothing. s7's synthetic focus still returns the page.
  - onAway calls fn once per change, even after a burst of signals. Release removes its scope cleanup. A throwing callback does not stop the others.
  - hold (fake Web Animations on the fake clock):
    - A CSS animation and a transition stay paused through 30 s at the same currentTime and resume from it (+100 after 100 ms).
    - An animation that starts while away is paused.
    - An animation the screen paused itself stays paused.
    - Each return signal releases the hold, trusted input included.
    - The fallback adds g0-held only while away.
  - In a bare environment hold/onAway do not throw.
  - Gate0.go to another screen releases the hold and onAway made during mount, with 0 core errors.
- **Against the old core** (`loop/L18/core.js.before`, with stand-ins in place of the missing API): **302 passed, 38 failed** (timers_before.log). No trusted-input return, no hold, no onAway.
- `test/core/hold_test.py` in real Chromium. page.clock is paused. Each case is 30 s of clock plus 400 ms of real time. Cases: vis, pagehide/pageshow, freeze/resume, hidden+focus, untrusted then trusted mouse click, hidden+trusted Shift keydown. Result: **66/66** (hold.log):
  - The CSS keyframe animation, the 20 s opacity transition, and a held box outside the screen are all paused with no drift beyond 20 ms.
  - An unheld control box kept running.
  - On return the held items resume from the same point and advance 250 to 700 ms in 300 ms of real time.
  - The untrusted pointerdown/keydown left away() true.
  - onAway was called 12 times over 6 cycles.
  - After `Gate0.go('home')` the outside box runs while hidden (the hold was released) and onAway is no longer called. No page errors.
  - Old-core build (`index_before.html`): **26/66, FAIL** (hold_before.log).
- `python3 test/core/run_core.py`: all PASS (blocked, blocked_reduced, desktop, three_mock). pausedFor is 900/898/900/900. It now also runs hold_test, which passed 66/66 (run_core.log).
- `node test/records/mail_test.js`: ALL PASSED. The bare window still loads.
- #debug overlay, `loop/L18/debug_probe.py`: glyph-line rects of all visible screen text compared with the overlay box.
  - s4 at 320x568, 360x740, 390x844 and 414x896: **0 overlaps**. The strip is 13px tall, 0px from the bottom, with its top at 555/727/831/883.
  - The first state of the other 11 screens at the same 4 sizes also had 0 overlaps (48 of 48 states).
  - The old overlay failed 8 of 8 checks: it covered "오늘 밤은 어떤 여행인가요?" (148x26 at 320) and was an 84px box at the top.
  - Screenshots: `debug_s4_320x568.png`, `debug_s4_390x844.png` (and `*_before.png`).
- Regression:
  - `loop/L12/check.py --page loop/L18/index.html`: **507 passed, 0 failed**. The old core in the same tree (`index_before.html`) also gives **507/0**. The one check fewer than L12's 508 is caused by other screen changes since L12 (likely the s9 Tab-stop change L17 noted), not by this core.
  - `loop/L09/check.py`: 171 checks, 0 failed.
  - L13 check (copied to loop/L18/l13/ so L16's evidence is untouched): 1082 checks, 0 failed.
  - `loop/L17/check.py`: 223 checks, 0 failed.

## Not exercised
- No real device, iOS Safari, real lock screen, bfcache or tab freeze. Signals were dispatched and the clock paused, as in L10/L13.
- The getAnimations fallback (g0-held) was tested only in Node with a fake root, not in a browser without getAnimations.
- The MutationObserver sweep for animations that start while away runs only in the browser. Node covered the transitionrun/animationstart event path. The browser test did not start a new animation while away.
- The #debug overlay was checked on the first state of each screen only, not on every state, the landscape size, or long content. On s4 at 320x568 the clearance is about 1.5px: the text line box ends at 553.5 and the strip starts at 555. The strip covers the edge of the 4th card (a control) but none of its text, so the L14 audit's text-control rule would still list it.
- I did not run the full flow or run_all (rule 4).
- The first verify.sh run was stopped at its 60-min background limit while it waited on the shared lock. L12, L09, L13 and L17 were then run again, one by one, under the lock.

## Follow-ups
- s5, s7 and s9 can drop their own hold code and use `ui.hold(root)` and `ui.onAway(fn)`. s7 can also drop the synthetic window `focus`. That is screen work for other workers.
- ARCHITECTURE.md section 4: paste the contract block above (lead).
