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
