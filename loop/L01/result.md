# L01 result: PASS

## Cause
- **Candidate (a) explains the report.** After a night is chosen, the published Stage 1 page (/home/claude/gate0_web/index.html)
  gold-lights the card, then fades in "여정은 다음 단계에서 이어집니다." and "처음 인사로 돌아가기" under the cards, and
  stays on S4. That page has no S5 at all; its sections are s1 to s4 only. This was checked with real touch taps along the whole path
  (stage1_probe.py → `{"shown":"s4","pressed":[f,f,t,f],"laterOn":true}`, stage1_after_choice.png). To a user, that looks like
  "it does not move on".
- **Candidate (b) was not reproduced.** The modular app reached S5 in 80 of 80 real-input cases before the fix (probe_before.json):
  - touch, mouse, Enter and Space, at 390x844 and 360x740, tapping at 0, 200, 600 and 1500 ms after S4 appeared
  - the Three.js stand-in absent, loaded before S4, arriving at the tap, or arriving 100 ms after it
  - double taps, and reduced motion
  - every card was the top element at its own centre (elementFromPoint), and no overlay ever blocked one
  - no page errors, and S5 mounted exactly once each time
  Nothing outside my files needs fixing.
- **A real weakness that matches the report: no visible feedback.** Before the fix the gold pressed state was never seen
  (0 of 80 cases). The screen started its 550 ms fade on the same frame as the tap, so the screen was at most 48% opaque by the time the
  border turned gold. On a slow-feeling night (plain/hopeful S5 only shows the night name briefly), the user sees the screen just fade.

## Change (src/screens/s4.js, src/screens/s4.css)
- The chosen card lights gold at once (no transition), and the other cards dim to 0.45 and stop taking taps.
- After a 380 ms beat (150 ms with reduced motion), `Gate0.next()` runs. If anything leaves the app on s4, it falls back to `Gate0.go("s5")`.
- A tap during the fade-in shows S4 fully at once, so the light is actually seen.
- A soft gold border shows while the finger is down (:active). `touch-action: manipulation` is set.
- One choice only: double taps and key repeats do nothing.
- No wording changes.

## Evidence
- `node --check src/screens/s4.js` OK.
- Check: `loop/L01/check.sh` → `test/entrance/s4_choice.py`: **24/24 passed (max lit 26 ms, max S5 shown 1640 ms, limit 3000 ms)**.
  It fails if any of the four nights does not reach S5 within 3 s. It covers touch, mouse and Enter, two viewports, and taps during and after the fade-in.
- Probe after the fix (probe_after.json): 80/80. Pressed state visible (gold, screen ≥0.9 opaque) at most 34 ms after input.
  S5 fully shown 661–1765 ms after input. Before the fix, S5 was shown at 527–1602 ms.
- `python3 test/copy_check.py` exit 0.
- `flock /tmp/gate0.lock python3 test/full_flow.py`: [blocked] PASS 0 failures 0 script errors; [reduced] PASS 0 failures 0 script errors
  (rebuilt against current core/s8).
- Screenshots: s4_chosen_390.png, s4_chosen_360.png (150 ms after a touch tap on 무거운 밤), stage1_after_choice.png.

## Not exercised
- Real Three.js was blocked here. A Proxy stand-in for THREE was used (a fake renderer whose canvas sits in the pointer-events:none star layer). No 3D path was rendered.
- No real device, and no iOS Safari. Touch was Chromium touch emulation (hasTouch/isMobile).

## Follow-ups
- The published Stage 1 page is the likely source of the report. Tell the founder that S4 ends there by design, or republish once Stage 2 is shown.
- The 380 ms beat is our own timing, not hers. It could go in QUESTIONS.md if she wants to tune it.

# L01b: PASS, case (2), the test read too early

## Cause
- test/entrance/run.py chose each night with `page.click(...)`, a real mouse click from Playwright. For nights 2 to 4 it re-entered S4 first with
  `Gate0.newNight(); Gate0.go('s4')` and waited 1600 ms. It then read `Gate0.current()` at **+120 ms**. Since L01, S4 holds the lit card
  for 380 ms (150 ms reduced) before `Gate0.next()`, so +120 ms always reads s4.
- I replayed that exact sequence (same click, same re-entry, same waits) against the built app:
  every night read `s4` at +120 ms and `['s5', <night>]` at +1620 ms, for all 4 nights. The choice always advanced. Only the read was early.
- No user path fails to advance. Each of these reaches S5 exactly once with the right night:
  - programmatic `element.click()`
  - a click event dispatched on the card's inner text
  - re-entry through `newNight` + `go('s4')`
  - taps during the fade-in
  - double taps
  - Three.js arriving at any moment
  - a CDP freeze request during the hold. Caveat: headless Chrome did not actually delay timers here (S5 shown at about 1.6 s as normal), so this only proves the request does not cancel the choice.
  No change to s4.

## Change
- test/entrance/run.py: after each night click, it now waits up to 3 s for `Gate0.current() === 's5'` instead of reading at +120 ms.
  It records the time in `handoff[].ms`.
- test/entrance/s4_choice.py: adds the `jsclick`, `dispatch`, `reentry` and `frozen` inputs.

## Evidence
- `flock /tmp/gate0.lock python3 test/entrance/run_all.py` exit 0. `handoff_ok` is True in all 6 app cases and 24/24 nights reach s5.
  Hand-off took 309–698 ms, or 151–193 ms with reduced motion. No false checks and no errors in any of the 11 cases. Copy: 159 strings, 0 mismatches.
- `python3 test/entrance/s4_choice.py`: **56/56 passed (max lit 18 ms, max S5 shown 1606 ms, limit 3000 ms)**.
- `python3 test/copy_check.py` exit 0. `node --check src/screens/s4.js` OK. full_flow was not run, as the lead asked.
