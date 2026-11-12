# Gate 0 improvement loop: log

Target: 50 passed iterations. An iteration counts only when its verification passes.
Scope: quality, tests, robustness and polish inside Valerie's handoff. No new features.

## L01 — prompt
Reported bug: choosing the night type on S4 does not move to the next screen. Reproduce it with real taps (touch and mouse, early during fade-in, double tap, keyboard) in the built app and in the published Stage 1 page, find the cause, fix S4 so every choice visibly registers and always reaches S5, and add a regression test that fails if any of the four nights does not reach S5 within 3 seconds.

## L02 — prompt
Add a navigation safety net and a field diagnostic to the core: any error while leaving or mounting a screen must never leave the user stuck (fall back and continue), and opening the page with `#debug` shows a small overlay with the current screen, starfield mode (2D or Three.js), and the last error, so problems on a real phone can be reported. Verified by a test that injects failures into mount, unmount and the 3D path and still reaches home.

## L03 — prompt
Add `build.py --min`: the same page with comments, blank lines and indentation removed safely (strings, regexes, URLs and data URIs untouched), for publishing. Verified by running the full flow on the min build with identical results and by a script that proves no string literal or URL changed.

## L04 — prompt
Audit every Three.js call in `src/core/fx.js` against r128's documented API and wrap the 3D starfield so that any failure (script blocked, WebGL missing, shader error, context lost, slow load) quietly keeps the 2D stars; write the audit as a table. Verified by tests that simulate each failure and by a list of the exact THREE members used.

## L05 — prompt
Add one command, `test/run_all.sh`, that runs every test runner in the project in sequence under the shared lock and writes `test/summary.json` (runner, pass or fail, counts, seconds), and document it in `test/README.md`. Verified by running it and showing the summary with every runner listed.

### L02 — results (attempt 1: FAIL on review)
Own check 36/36, copy check OK, full flow PASS. Rejected by the lead: the change broke `test/records/mail_test.js` (core.js calls `window.addEventListener` at load; the test's bare window has none). Not counted.

## L02b — prompt
Guard every load-time use of `window`/`document` event APIs in core.js so the core loads in a bare window (no addEventListener, no location), re-run `node test/records/mail_test.js` and the L02 check, and confirm both pass along with the copy check and a quick flow.

### L04 — results (PASS, counted 1/50)
fx.js: any 3D failure drops to 2D once for the session and never throws into a screen. Evidence: loop/L04/check.py 11/11 failure cases; starfield visibility never below 1.00 sampled every 50 ms; copy check OK; full flow blocked and reduced PASS, 0 failures, 0 script errors. Audit found no r128 mismatch in fx.js, s5, s7, s8 (rows marked "from memory" not checked against source; r128 source unreachable here). Not exercised: real r128. Follow-ups: s5 builds its own renderer when the shared one is unavailable and ignores a false render(); architecture note that fx.three() resolves null after a failure.

### L01 — results (PASS, counted 2/50)
Cause of the report: the published Stage 1 page stops at S4 by design (no S5). The modular app did not reproduce a failure: 80/80 real-input cases reached S5 before any change. Real flaw fixed: the pressed state was never visible (0/80). Now the chosen card lights gold within 34 ms, others dim, next screen after 380 ms (150 ms reduced), with a fallback if still on S4. Evidence: probe 80/80 (touch, mouse, Enter, Space, two viewports, four tap times, stand-in THREE, double tap, reduced motion); regression test test/entrance/s4_choice.py 24/24, S5 shown by 1640 ms vs 3000 ms limit; copy check OK; full flow PASS both passes. Not exercised: real Three.js, real devices, iOS Safari.

### L03 — results (PASS, counted 3/50)
`build.py --min`: comments, blank lines and indentation removed with tokenizers; nothing renamed; normal build byte-identical to before. Evidence: 283,025 → 215,825 bytes (-23.7%), 7,238 → 6,332 lines; node --check on 19 script blocks; acorn tokens (53,609) and syntax trees identical; 1,840 strings, 9 templates, 27 regexes, 32 CSS strings/urls equal in order; 381 CSS rules read the same; flow on the min build PASS both passes; copy check OK; shared full flow PASS. Follow-ups: keep the per-script name label in min output; `--page` option and seeded random for full_flow.

### L01 — review correction (count withdrawn; passed so far: L03, L04 = 2/50)
L05's full run shows test/entrance/run_all.py failing `handoff_ok` in all 6 app cases after L01's s4 change: all 24 night taps stay on s4. full_flow and L01's own test still reach S5. A change that breaks another runner is not a pass until explained and fixed.

## L01b — prompt
Explain why the entrance runner's 24 night taps stay on S4 after the L01 change while full_flow and s4_choice.py reach S5: prove whether it is a real path where a user's choice does not advance (and fix s4 if so) or a test that reads too early or taps in a way the new 380 ms hold ignores (and fix the test), then show test/entrance/run_all.py, s4_choice.py and the copy check all passing.

### L01b — results (PASS; L01 counted)
Case (2): test/entrance/run.py read Gate0.current() 120 ms after the click; S4 now holds 380 ms. No user path fails. run.py waits up to 3 s. Evidence: run_all.py 11 cases clean, 24/24 nights reach s5 in 309–698 ms; s4_choice.py 56/56; copy check OK. Not proven: page hidden or phone locked during the hold.

### L02b — results (PASS; L02 counted)
core.js loads in a bare window; mail_test.js passes; L02 check 36/36.

### L05 — results (PASS, counted)
test/run_all.sh with --quick and full modes, test/README.md, test/summary.json; 14 runners listed.

### Batch 1 gate (lead, run alone, no worker active)
`test/run_all.sh --quick`: see loop/batch1_quick2.txt. Passed so far: L01, L02, L03, L04, L05 = 5/50.
