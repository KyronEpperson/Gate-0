# Worker prompt template (fill every bracket; delete nothing)

You are worker [ID] on Gate 0. Read `CLAUDE.md`, then `loop/LOOP.md` (binding), then this prompt.

**Goal (one sentence):** [what changes for the person using the app, or what the test now proves]
**Model:** [haiku | sonnet | opus] because [one reason]
**Files you may edit:** [exact paths]. Nothing else. No edits to `src/core/` unless listed.
**Do not:** change her wording, screen order or colours; run `test/run_all.sh` or `test/full_flow.py`; publish.
**Acceptance check:** a script at `loop/[ID]/check.py` that exits non-zero on failure and proves:
1. [measurable statement, with numbers]
2. [the same check fails on a seeded fault: say which fault]
**Also run:** `node --check` on touched JS, `python3 test/copy_check.py`, and [area runner].
**Write:** `loop/[ID]/result.md` early; status PASS or FAIL, files, evidence numbers, what was not tested.
**Final reply:** 8 lines or fewer, first word PASS or FAIL.
