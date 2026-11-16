# L24 result: PASS

## Change
Files: src/screens/s1.js, s2.js, s3.js, home.js. The CSS files were not changed. The originals are in loop/L24/before/*.before.
No wording, order or visible pacing changed. The s1 constants are untouched. No core file or existing test was changed.

- **Hold while hidden.** All four mounts now call `ui.hold(root)`. Every CSS animation and transition on the screen now pauses while the page is away, including the section's own entrance fade, and plays on from the same point on return. That covers:
  - s1: each line's 2.2 s fade
  - s2: the greeting and button entrance fade
  - s3: the 160 ms flaps, the two line fades, the runway lights, the door fade and its glow
  - home: its entrance fade

  The timers were already core pausable timers; that is unchanged. None of the four files has a lifecycle listener (verified by grep).
- **Single action.**
  - home.js: one acted-once flag now covers all three actions. On the old file, two `click()` calls in one task went home → s4 → s5 and called `newNight()` twice. No real-input case double-acted on the old file: double click, a second tap 300 ms later and held keys all acted once. s1, s2 and s3 already had guards.
  - All six controls: a key-repeat `keydown` (Enter/Space with `ev.repeat`) is `preventDefault`ed. A held key therefore cannot press again, even on a screen that stays put. The repeat check below proves this. I did not use `disabled`, because core.css would dim the button to 0.4.
- **Screen readers.** s3's two lines are `aria-hidden` until they appear, as the door already was. Before, they could be read while still at opacity 0. No aria-live was added and no headings were added, so the core still announces once per screen change.

## Evidence (all runs under `flock /tmp/gate0.lock`; logs in loop/L24/)
- `node --check` passes on s1.js, s2.js, s3.js and home.js (node_check.log).
- Build: `python3 build.py --out loop/L24/index.html` exits 0.
- `python3 test/copy_check.py`: OK.
- **loop/L24/check.py**: **181 passed, 0 failed** in two full runs (check_run1.log, check_run2.log; check.log is run 2).
  - **Old build**, `--page loop/L24/index_before.html --src loop/L24/before`: **152 passed, 29 failed, exit 1** (check_before.log). The 29 failures:
    - No `ui.hold(root)` in any of the four files (4).
    - s1's line-4 fade kept running while hidden: currentTime 150 → 1667 ms in 400 ms real time (1).
    - The s2, s3 and home entrance animations were not held while hidden (9):
      - finished while hidden: the s2 fade, the s3 flaps, the s3 line fade and the home fade
      - kept running: the s3 lights and the door glow
    - A real bfcache round trip of 2 s moved the s1 line fade 250 → 2317 ms (1).
    - Home with two clicks in one task (3): `['s4','s5']`, `['universe','universe']`, `['profile','profile']`.
    - s3 lines at opacity 0 were readable by screen readers (1).
    - Repeat keydown (Enter/Space, `repeat: true`) was not cancelled on any of the six controls (6).
    - Hidden during the leave fade, so the next screen mounts while away (4): the s3 and home fades were not paused.
  - **Passed on the old files too** (behaviour already right):
    - All s1 timing: offsets equal the baseline, +30000 after each hide; hide points 600 ms, 9650 ms (mid-fade of line 4) and 30400 ms (final hold); hand-off to s2 at baseline +30000.
    - s3 timeline: sign +30000 and door ready +60000 after two hides.
    - 건너뛰기 present at mount and visible and tappable on the first frame at 390x844, 320x568 and 844x390, and on pageshow after a real bfcache restore.
    - Double click, a second tap 300 ms later, held Enter and held Space: one navigation for all six controls. The key-repeat guard is defence in depth, since the old code already acted once here.
    - 건너뛰기 never overlaps 입장하기 at any of the five sizes.
    - Tab order and visual order for every screen:

      | Screen | Tab order |
      |---|---|
      | s1 | 건너뛰기 |
      | s2 | 입장하기 |
      | s3 before the door | none |
      | s3 after the door | 문 열기 |
      | home | 오늘 밤의 여행, 나의 여정 기록, 미래의 나 |

    - Focus rings: a ring after Tab, none after a press without a key, back after Shift+Tab, Tab.
    - Announcements: s2's greeting once, "GATE 0 TERMINAL" once, home "Gate 0" once. No screen-owned aria-live. Decorative parts are aria-hidden. Home buttons have names.
    - Returning visitor: reloading twice on the same night and opening on the next night (clock 2026-11-17) both open on s1 only, with a blank session, empty sessionStorage and the journal kept.
    - Home with 0, 1 and 40 journal entries at 320x568, 390x844 and 844x390: the three ways on are on screen at ≥44 px with no sideways scroll, and 나의 여정 기록 opens My Universe once. home.js never reads the journal, so it is the same for every count.
- How the hiding was done:
  - The 30 s clock cases use a dispatched `visibilitychange` with `document.hidden` overridden, as L18/L21 did. Headless Chrome did not change visibility on tab switch, window minimise or `Page.setWebLifecycleState`; I probed all three.
  - The bfcache case is real: Chrome was started without `--disable-back-forward-cache`, and the browser itself sent pagehide(persisted), visibilitychange, freeze, resume and pageshow(persisted).
- **New checks on this build (in the counts above):**
  - Repeat keydown on all six controls: Enter and Space with `repeat: true` are `defaultPrevented`; the first press is not.
  - Hidden 200 ms after 입장하기, so s3 mounts while away. Through 30 s of clock plus 400 ms real time, s3's fade stays paused at 0, there is no `data-s3` and no flap. After the return the fade plays from the start, and the sign lights 3380 ms after the return (baseline mount → sign 3380).
  - The same for `Gate0.go('home')`: home's fade is paused at 0, then plays from the start.
  - The faked clock also fires rAF while "hidden", which a real hidden tab would not.
  - The s3 flap probe steps the clock until a 160 ms flap is caught running, then hides in the same task, so it does not depend on machine speed.
- **test/entrance/run_all.py**: exit 0. In all 9 case records (6 app, 3 prototype), monologue_pacing_ok and skip_visible_all_checkpoints are true. All 6 app cases have handoff_ok true, empty errors and no foreign elements over s1. s1 → s2 took 33474 and 33100 ms. Copy 159/159, no mismatches, all three greetings seen, no colours outside the tokens (entrance_run_all.log).
- **loop/L12/check.py** (copied to loop/L24/l12/ with only the APP depth changed, so L12's evidence is untouched): **507 passed, 0 failed** on this build. The same 507/0 baseline was run today on index_before.html (l12.log, l12_before.log).
- **test/layout/run_layout.py --only s1,s2,s3,home** at all 5 sizes: 45 measurements, 0 findings, new 0, worse 0, page errors 0, PASS. The old build gave the same 0 findings (layout.log, layout_before.log).

## Not tested
- No real device, iOS Safari, real lock screen or real tab hide (headless Chrome cannot hide a tab). No real screen reader: speech is inferred from the core's log, focus and aria-hidden.
- The no-getAnimations fallback (`g0-held`) in a browser.
- The real bfcache round trip ran at 390x844 only. The first-frame skip check ran at 390x844, 320x568 and 844x390.
- test/full_flow.py and run_all.sh were not run (rule 4).
- Note for the lead: `test/entrance/run_all.py` (run as the prompt asked, under the lock) rebuilds `dist/index.html` and `test/entrance/preview.html` itself. LOOP.md says never to write `dist/`.

## Requests / follow-ups
- **Core: the exit fades.** After 문 열기 (and after any `G.next()`), the screen's scope is disposed, so its hold is released. The core's 550 ms leave fade, the `setTimeout` that mounts the next screen, and the 3 s watchdog all run while hidden. Measured (check.log, leavehide):
  - After 입장하기 and after go('home'), the next screen (s3, home) mounts while away. Its own hold keeps its fade at 0 and its timers stopped until the return.
  - After 문 열기 and after 오늘 밤의 여행, s4 (which has no hold) mounted while away and finished its fade there: opacity 1, no animations left at the return.

  So the door-opening transition itself does not "count only while shown". This needs a core change: a pausable leave/mount timer plus a hold on the leaving section. s4 can also add `ui.hold(root)` (s4 owner).
- **Core/lead: a bfcache restore on a later screen** (for example home left open overnight) stays on that screen. The handoff only requires s1 on opening. Restarting at s1 on a persisted pageshow would need a lifecycle listener, which screens may not add.
- Fast double activations on s4's night cards (the screen after 문 열기 and after 오늘 밤의 여행) are s4's to check. I did not test them.
