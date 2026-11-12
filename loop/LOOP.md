# Gate 0 improvement loop: rules for every iteration worker

You are doing ONE iteration: one small change, verified. The lead (not you) plans and reviews.

Read first: `ARCHITECTURE.md` (contract and design rules), `/home/claude/gate0_handoff.txt` (the founder's
handoff; authority on screens and wording), then your prompt.

Hard rules
- Stay inside her handoff. No new features, screens or wording beyond it; nothing from her "not now" list
  (handoff section 12). Her copy is never changed. Wording she did not specify goes in `QUESTIONS.md`.
- Edit only the files your prompt names. If you need a change elsewhere, say so in your result; do not make it.
- Other workers are editing other files at the same time. Never run `git` commands that change state.
  Build to your own output: `python3 build.py --out loop/<ID>/index.html` (never write `dist/` or `site/`).
  Shared test runners that write to shared paths must be run inside `flock /tmp/gate0.lock <command>`.
- Network: cdnjs, npm and Google Fonts are blocked here. Real Three.js cannot be loaded; never claim a 3D
  path was rendered. Say exactly what was and was not exercised.

Verify (all must pass, or the iteration is FAIL)
1. `node --check` on every JS file you touched.
2. Your prompt's own check, as a script under `loop/<ID>/` that exits non-zero on failure.
3. `python3 test/copy_check.py`.
4. Do NOT run `test/full_flow.py` or `test/run_all.sh`: the lead runs the full flow once per batch, alone.
   Run only your own script and the runner for the area you touched (for example `test/mind/run.py`), under
   `flock /tmp/gate0.lock`. Never kill processes you did not start. Never publish anything.
5. A screenshot under `loop/<ID>/` when the change is visible.

Write `loop/<ID>/result.md`: status PASS or FAIL, what changed (files), evidence (numbers, test output lines),
what was not exercised, follow-ups you noticed (one line each).

Final reply to the lead, at most 8 lines: `<ID> PASS|FAIL`, one line on the change, the evidence numbers,
files touched, and any follow-up or cross-file request. No narration.
