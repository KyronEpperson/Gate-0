# L10 result: PASS

## Change: src/core/core.js only (plus test/core/timers_test.js, loop/L10/*)
- Pausable timers now follow a core-level page state instead of listening to visibilitychange alone.
  - Hide signals: visibilitychange to hidden, pagehide, freeze. Return signals: visibilitychange to visible, pageshow,
    focus, and resume (resume counts only once document.hidden is false; same rule as s4).
  - Six listeners are attached once at load through the guarded `on()` helper. They are not attached per timer, and
    the bare-window load still works. Active pausable timers sit in a `live` list. A hide stops every running timer and
    keeps the time that was left. Any return signal re-arms every paused timer with that time.
  - Each timer fires exactly once. Repeated hides do not count the time twice, and repeated return signals do not
    restart a running timer. A `done` guard covers a late callback. A timer that is cancelled, has fired, or is in a
    disposed scope leaves `live` and the scope cleanups.
  - A timer made after a return signal starts at once, even if document.hidden still reads true. This stops the
    "stuck after pageshow/focus" case from L07 for sequences that create the next timer after a return.
  - If JS was frozen with no signal, the timer is overdue and fires once when JS runs again.
- `ui.reveal` passes `{pausable:true}` for every line step and for the final 900 ms resolve. The gaps are unchanged
  (first line 0, gap 1400, stanzaGap 2200, +900 to resolve, or the caller's gap and stanzaGap). `opts.pausable === false`
  gives the old plain timing.
- `ui.later(fn, ms)` without options is untouched: it is a plain setTimeout id, works with clearTimeout, and adds no
  listeners.

## Evidence
- `node --check src/core/core.js`, `node --check test/core/timers_test.js`: OK.
- `loop/L10/check.sh` exit 0. It runs `node test/core/timers_test.js` and gets **281 passed, 0 failed**
  (timers_test.log). The test uses a fake clock and fake window/document targets:
  - Plain later is unchanged: it fires at 1000 while hidden, and clearTimeout and ui.cancel both work.
  - 3 hide signals × 4 return signals × moments 0/1/400/999 ms (48 cases). Nothing fires during 30 s away. Each fires
    exactly once, with exactly `1000 - into` ms after the return. Return signals after it has fired do nothing.
  - A burst of every signal fires once, with 1000 ms of shown time in total.
  - A timer created while hidden waits, then fires 700 ms after each kind of return.
  - resume while still hidden stays paused. After pageshow/focus with a stale hidden flag, a new timer starts.
  - Frozen JS with no signal: the overdue timer fires once.
  - Cancel works while running and while paused. A throwing callback still cleans up.
  - Reveal: the defaults give 0/1400/3600/5000 and custom gaps give 0/2600/5600/8200. Hiding for 20 s after line 2,
    for all 12 hide×return pairs, shows lines at 0/1400/23600/25000. `pausable:false` runs while hidden. The resolve
    comes after 900 ms of shown time.
  - The same test against the old core (loop/L10/core_before.js): **160 passed, 121 failed**. It never resumed on
    pageshow/focus/resume, ignored pagehide/freeze, and reveal advanced while hidden.
- `node test/records/mail_test.js`: ALL PASSED (bare window still loads, mail_test.log).
- `flock /tmp/gate0.lock python3 test/entrance/run_all.py` exit 0 (entrance.log, entrance_summary.json):
  - Hand-off from s1 to s2 is 33110–33177 ms in all 6 app cases (target 33100). monologue_pacing_ok, handoff_ok, 0 errors.
  - hidden_pause.ok is true in both extras cases: 1 line at 8 s while hidden since 2 s, 1 line at 9.1 s, 2 lines at 9.9 s.
  - Copy: 159 strings, 0 mismatches. No colours outside the tokens.
- `flock /tmp/gate0.lock python3 test/core/run_core.py` exit 0. All runs PASS, including blocked, blocked_reduced,
  desktop and three_mock. The pausable check gives pausedFor 900/910 and timers-cleared=True (run_core.log).
- `python3 test/copy_check.py`: OK.
- No visible change, so there is no screenshot.

## Not exercised
- The new return signals were tested only in Node with fake targets and a fake clock. Real Chrome checked only the
  visibilitychange paths (entrance hidden_pause, run_core). There was no real bfcache, phone lock or tab freeze (headless
  refuses them, see L07), and no iOS Safari. Real Three.js was blocked.
- The full flow was not run (rule 4).

## Follow-ups
- s5 (line 766, `{gap:2600}`) and s9 (`ui.reveal` with slow gaps) now pause their reveals while hidden. Their own
  runners (s5 for L09, the arrival runner) should confirm. Their gaps are unchanged.
- s4 keeps its own lifecycle timer (because of the 200 ms minimum look on return). It could move to core pausable
  timers later, but only if a minimum-on-return option is wanted.
- ARCHITECTURE.md section 4 could list the hide and return signals for `{pausable:true}`, and reveal's default and
  opt-out (`pausable:false`).
