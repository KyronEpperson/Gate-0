# L07 result: PASS

## What a person experiences (decision)
- They choose a night and the card lights gold. If the page is hidden, the phone locks or the page goes into the back/forward
  cache during the 380 ms beat, **the hidden time does not count**. Nothing moves on while they are away, and the card stays lit.
- When they come back, the lit card is still there. The flow moves on after the rest of the beat, never more than 380 ms (150 ms
  with reduced motion), and the card stays in view for at least 200 ms (100 ms reduced). It moves on exactly once, with
  `Gate0.session.night` set.
- Why pause instead of letting the timer run: before this change, the hold and S5 kept running while the page was hidden. S5 for
  plain/hopeful shows the night name for 2.5 s and then moves on by itself. With 30 s away, a person came back already on **S6**
  for plain/hopeful, or in the middle of S5, and never saw S5's opening (lifecycle_before.log: 32 of 36 FAIL, `away.cur` = s5/s6).

## Change: src/screens/s4.js only (s4.css unchanged)
- The hold is now a small timer inside s4 that runs only while the page is shown. A hide signal (visibilitychange→hidden, pagehide,
  freeze) disarms it and keeps the time that was left. Any return signal re-arms it with `min(HOLD, max(left, BACK))`:
  visibilitychange→visible, pageshow (including persisted), focus, resume, and as a last resort a pointerdown anywhere on the page.
  If the timer was frozen and is overdue, it is re-armed too.
- `advance()` runs at most once (an `advanced` flag), then the existing `G.next()` with a fallback to `G.go("s5")`. If the tap comes
  while the page is already hidden, the beat starts on return. Listeners are removed through `G._onUnmount`, and the timer goes
  through `ui.later`/`ui.cancel`, so it is cleared on unmount.
- I did not use `ui.later(fn, ms, {pausable:true})`. It only resumes on visibilitychange, so a browser that sends pagehide/pageshow
  or focus without a visible event would leave a lit card on S4 forever. It also has no minimum look at the card on return.
- No wording changes.

## Test mechanisms (probed: loop/L07/probe_mech.py → probe_mech.json, Chromium 153 headless shell)
- **Truly paused timers:** Playwright `page.clock` (installed before load, paused at the tap). In the page it stops setTimeout,
  requestAnimationFrame and performance.now. Every case checks this: 0.5 s of real time after the tap, with the clock paused, is
  longer than the hold, and the page is still on s4 (`heldWhilePaused: true`). The 30 s away are stepped with `clock.run_for(30000)`,
  which fires every due timer of the page. CSS transitions are not affected.
- **Truly paused, no signal:** CDP `Debugger.pause` for 5 s. Real time keeps going, so the timer is overdue when the page runs again.
  S5 mounted 5.70–5.73 s after the tap (`trulyPaused: true`).
- **Signal only:** I overrode `Document.prototype.hidden`/`visibilityState` and dispatched visibilitychange, pagehide/pageshow
  (`PageTransitionEvent`, `persisted: true`), freeze/resume and focus.
- **Did nothing here:** `Page.setWebLifecycleState` frozen (a 200 ms timer fired on time, no freeze event; same as L01b) and
  bringing a second tab to the front (the page stayed "visible"). Real bfcache was refused even with `--disable-back-forward-cache`
  removed (`BackForwardCacheDisabledForDelegate`, `BrowsingInstanceNotSwapped`). So bfcache is covered by signals plus the paused
  clock only. I did not use Emulation.setFocusEmulationEnabled: focus is covered by a dispatched focus event.

## Evidence
- `node --check src/screens/s4.js` OK.
- `flock /tmp/gate0.lock loop/L07/check.sh` → s4_choice.py exit 0 (s4_choice.log):
  - **96/96 passed**: the 56 L01/L01b input cases (max lit 18 ms) plus **40/40 lifecycle cases**. All four nights each for: vis at 0, 100 and
    300 ms into the hold; vis with reduced motion; bfcache; pageshow-only; focus-only; touch-only; freeze; debugger. 30 s away (5 s for debugger).
  - Every clocked case: while away, on s4 with the card lit and 0 S5 mounts. On return, still s4 and lit. S5 mounted exactly once with
    the right night, and S5 fully shown 628–1622 ms after return (limit 3000).
  - S4 started leaving 381–387 ms after return when hidden at 0 ms, about 281 ms at 100 ms, 201–206 ms at 300 ms (the 200 ms minimum),
    and 101–111 ms reduced. In the debugger case the overdue timer fired as soon as JS ran (-12 to 0 ms).
- Before (pre-L07 s4.js built in scratch, `--frag`): 4/36 lifecycle cases passed. Only debugger passed; every clocked case had S5 or
  S6 mounted while away (lifecycle_before.log).
- `flock /tmp/gate0.lock python3 test/entrance/run_all.py` exit 0. handoff_ok is true in all 6 app cases, hand-off took 323–736 ms
  (168–192 ms reduced), and hidden_pause.ok is true in both extras cases. Copy: 159 strings, 0 mismatches. No errors, no colours
  outside the tokens.
- `python3 test/copy_check.py` exit 0.
- Screenshot: s4_returned_390.png. 무거운 밤 is lit after 30 s away (JS clock still paused), and the others are dimmed.
- Own build: loop/L07/index.html.

## Not exercised
- No real device, no iOS Safari, no real bfcache or real tab hiding: headless Chrome refuses both. Real Three.js was blocked.
- lifecycle_after.log is an earlier run of 36 cases (before touch-only was added). The 40-case run is in s4_choice.log.

## Follow-ups
- S5 (and later timed screens) still use non-pausable `ui.later`. Hiding during S5's 2.5 s night-name beat skips it on return. Should
  S5 use `{pausable:true}`? (s5.js, not mine)
- The core `pausable()` resumes only on visibilitychange. It could also listen to pageshow/focus, as s4 now does (core.js, not mine).
- The 200 ms minimum look on return is our own timing (QUESTIONS.md candidate, along with the 380 ms beat).
