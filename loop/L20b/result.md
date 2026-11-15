# L20b result: PASS

This was test-only work. I edited nothing in src/, build.py or the other tests. Every run used the HEAD build:
`git archive HEAD` into `loop/L20b/head/`, built to `loop/L20b/index.html`. The old test/layout is at
`loop/L20b/before_layout/` and the old baseline is at `loop/L20b/known_issues.before.json`.

## Change (files)
- `test/layout/audit.js`
  - **Hidden screen-reader text is no longer measured.** This covers an element or ancestor with class
    `g0-sr` / `s9-sr` or `[data-g0-announce]`, and any box of 2px or less (width and height) clipped by
    clip, clip-path or overflow. Such elements are dropped from the text, control and target lists.
  - **aria-hidden was not a rule before, so I did not add one.** Visible aria-hidden text, such as the s7
    card front and the s8 lines, still affects layout and is still measured.
  - **New #debug rule.** `.g0-debug` / `[data-g0-debug]` is taken out of every user-facing check. It is
    judged only by the new check `debug`:
    - `covers-text`: its box overlaps any screen text by more than 2x2 px.
    - `covers-control`: its box contains the centre of a screen control.
    - If the strip's copy button sits on a control's centre, that is reported by the debug rule, not as
      `unreachable`.
- `test/layout/audit.py`
  - Severity: `debug` = 60.
  - Landscape (844x390) keeps `unreachable` and also keeps `debug/covers-control`.
  - `norm_sel` now turns any trailing id number into N and any `:nth-*(…)` into (N). Existing g0r output is
    unchanged.
  - New scenario `debug overlay-on-s7-revealed`: #debug on s7, with the [탑승하기] button at the bottom.
    "debug overlay-on-s4" is kept.
  - **Fixed a clock race.** Under load, `clock.install(FROZEN)` and then `pause_at(FROZEN)` failed with
    "Cannot fast-forward to the past". It happened once in my 5-job run. The clock now installs at
    21:59:00 and pauses at FROZEN. No page is loaded at that point, so nothing fires.
- `test/layout/run_layout.py`
  - The match key is now the explicit `KEY_FIELDS` = screen, state, size, kind and selector. Text and
    numbers are not in the key; text is kept only for printing.
  - WORSE now has an entry for `debug`.
  - It runs `unit_audit.py` first (exit 2 if that fails; `--no-unit` skips it).
  - **The default is now `--jobs 5`.**
  - run_all.sh needed no change: the summary line format is the same.
- `test/layout/unit_audit.py` (new, about 2 s): 5 hand-made pages:
  - Hidden text is skipped: the two classes, the announce attribute, and a bare 1px clip span.
  - **A visible paragraph off the right edge is still reported as offscreen.**
  - A debug strip with nothing under it gives 0 findings (no small text, target, measure, ellipsis or
    self-overlap).
  - A debug strip over a line of text gives exactly one `debug/covers-text`.
  - A debug strip over a control's centre gives `covers-control` and no `unreachable`.
- `test/layout/known_issues.json`: regenerated from the HEAD build.

## Evidence
- **Unit cases:** new audit.js 5/5 (`unit_new_audit.txt`); old audit.js 0/5 (`unit_old_audit.txt`).
- **Baseline: 206 findings (was 459), all `fold`.**
  - By screen: universe 144, profile 53, s9 4, s6 3, s4 2.
  - By size: 320: 58, 360: 54, 390: 48, 414: 46, landscape: 0.
  - **0 selectors contain s9-sr, g0-sr or g0-debug.**
  - What dropped out of the old 459:
    - 237 s9-sr findings.
    - 8 s4 edge / text-text findings from the old debug box.
    - 8 fold findings that L19 fixed on universe/profile.
- **HEAD page, full runner with defaults (`final.txt`): PASS, exit 0.**
  - Unit cases 5/5.
  - 425 measurements, 206 findings, matched 206.
  - New 0, worse 0, gone 0, page errors 0, not driven 0.
- **Seeded fault `loop/L14/fault/index.html --only s2` (`fault_l14.txt`): FAIL, exit 1, new 47.**
- **Debug strip over screen text, `--only debug` (`fault_debug.txt`): FAIL, exit 1, new 10.**
  - The page is `loop/L20b/debugcover/`, made by `make_debugcover.sh`, which moves the strip to mid-screen.
  - All 10 are `debug/covers-text` on s4 card names and descriptions and on s7 ko/quote lines, plus one
    `covers-control` on an s4 card at 414.
- **Speed (audit time, with other workers' runs on the same 2 CPUs):**
  - 2 jobs: 553 s (`base_j2.txt`; the suite run took 524 s).
  - **5 jobs: 296 s and 303 s.** The 5-job runs gave exactly the same findings as the 2-job baseline
    (matched 206/206, 0 new, worse or gone), so more jobs did not change the results.
  - One size run serially: 161 s.
- `bash -n test/run_all.sh` OK. `py_compile test/layout/*.py` OK. `node --check test/layout/audit.js` OK.
  `copy_check` OK.

## Not tested
- I did not run the full `test/run_all.sh` or full_flow.
- I did not run the runner's no-`--page` path, which builds the working tree. The working tree currently
  holds other workers' s4/s7/s9 edits.
- I ran the clock-race fix once with 5 jobs. The race was intermittent before, so one clean run does not
  prove it is gone.
- I did not run the jobs-5 default on a machine with more than 2 CPUs.

## Follow-ups
- Text on visible elements that is drawn at random (the s9 affirmation and action, the s7 quote) still
  decides whether a measure or edge finding exists. It is stable for one build and seed, but a change in
  how many random draws happen before s9 could make such a finding appear or disappear. No such finding
  exists today.
- test/core preview_full.html still has `aria-live` on the screens container (left over from L20).
