# L29b result: PASS (test only; nothing under src/, test/endurance/ or build files touched)

Build under test: loop/L29/index.html (HEAD cce6e7d build, reused). Edited: test/regress/run.py, manifest.json,
checks/L13/check.py, test/README.md, loop/L29b/*.

## Changes
1. L13: in check_offsets the low margin for mount-anchored beats stays 10 ms except gl path + leadOn, now 20 ms
   (`(20 if (gl and name == "leadOn") else 10)`). Nothing else changed. Manifest count unchanged (1082/0).
2. Tiers: every manifest unit has "tier". run.py: no flag = gate only; `--all` = gate + deep; `--only X` runs X
   whatever its tier; `--list` shows all with tier. Missing tier is an error. Last line e.g.
   `regress gate: 6/6 units match (12 deep skipped, use --all)` (`regress all: ...`, `regress only: ...`).
   The older line `regress: N/M checks match the manifest, ...` is kept (run_all.sh's parser reads it).
3. README: "Regress tiers" paragraph with the line "the lead runs `--all` before each publish".

## Tiers (alone times: L12 161 s, L24 148 s, L16 181 s; others from L29 full run)
- gate (6 units): L11, L12, L15, L19, L24, L27:4
- deep (12 units): L07 (700 s), L09 (363), L13 (657 alone), L16 (181 s alone, just over 3 min), L17 (249),
  L23 (494), L26 (940), L27:merged, L27:3, L27:5, L27:edge, L27:shots
- Loop IDs with a gate unit: L11 L12 L15 L19 L24 L27. Deep only because their one unit is over 3 min alone:
  L07 L09 L13 L16 L17 L23 L26. L16 is one 181 s unit and cannot be split without editing its check.
- L27:merged was in gate in the first two timed runs and gave 5/1 once (home layer opacity 0.9998, the same
  timing flake as L29); moved to deep, L27:4 (29 s, stable) is L27's gate unit.

## Evidence
a. Gate tier (loop/L29b/gate_run3.txt, gate_run4.txt; runs 1-2 are the earlier gate set with L27:merged):
   run 3 real 5m18s, run 4 real 5m16s (wall 318 s / 316 s); 6/6 units equal manifest, 1006 assertions, exit 0.
   (Run 1: 5m59s 7/7 exit 0; run 2: 5m53s, L27:merged 5/1, exit 1 - the reason for the move.)
b. `--all --only L13` on the HEAD build x3: 1082/0, 1082/0, 1082/0, exit 0 each (l13_run1-3.txt, ~655 s each).
c. Seeded fault: s7 tag at 9px (loop/L29/seed/s7tag9.html) is NOT caught by the gate tier (6/6, exit 0,
   seed_gate.txt): only L16 sees it and L16 is deep. Used another fault, s5 focusStep no longer focuses
   (loop/L29b/seed/make_seed.py -> s5nofocus.html): gate exit 1; L15 12/72 FAIL, L12 508 vs 507 FAIL; 4/6 match
   (seed_gate2.txt). The s7 9px fault needs `--all` (or `--only L16`).
d. `bash test/run_all.sh --list`: 17 runners.

## Open
- s7 text-size faults and other L13/L16/L17/L23/L26 areas are only covered by `--all`.
- L27:merged flakes occasionally even when serial (opacity 0.9998 at 1.5 s wait); fix the wait in a later pass.
