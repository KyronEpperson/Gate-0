# L29 result: FAIL (one check, L13, not stable under load; everything else done) (test only; no src/ or build.py edits)

Build under test: **loop/L29/index.html**, built from loop/L29/head = `git archive HEAD` (cce6e7d), so L28's
in-progress src/screens edits are NOT in it. Every regress/art/s8direct/L24 number below is on that build.

## Status
**FAIL on one verification point**: `regress` matched the manifest on 17 of 18 units on the HEAD build, but L13
never gave 1082/0 here: 1077/5 with jobs 2, and **1080/2 run serial** (other workers' browsers were running on
the same 2 CPUs). Each miss is the gl path's mount-anchored "leadOn at 1100 ms shown" reading 1084-1089, under its
10 ms low tolerance. "mount" is logged while the page clock still runs in real time during load (the check's
own comment), so this is a timing flake in the check, not a product change. I did not widen the tolerance
(the task allowed only porting edits). Lead's choice: loosen that one low bound (for example 20 ms) in
checks/L13, or keep L13 out of the manifest. All other items (2-6) are done and verified.

## Changes (files)
1. **regress runner** (new `test/regress/`):
   - `run.py --page PAGE [--jobs 2] [--only ID|ID:part] [--logs DIR] [--list]`: runs each check, compares its
     printed count with `manifest.json`; fails on non-zero exit, timeout, missing count line or any count
     difference. Prints a table and total wall time; writes only temp folders (`G0_OUT` per check).
   - `pagetree.py`: cuts the page back into its src tree (byte-equal to HEAD src: `--compare` 0 differ) and
     regenerates the mind/ride/arrival harness pages from it, so harness checks (L09, L11, L13, L17) and L24's
     source grep test the page itself, not the working tree. Also `swap()` (replace one inlined file) and
     `set_manifest()` (replace image slots). Refuses `--min` pages.
   - `checks/<ID>/`: copies of L07 (test/entrance/s4_choice.py), L09, L11 (+universe.html), L12, L13 (the
     loop/L16/l13 copy), L15, L16, L17, L19, L23, L24, L26 (+s7.before.js/css), L27 (+before/: the seven
     pre-L27 files). Edits = page/tree/output paths, app-folder depth, L11's fixed port 8765 -> own free port,
     L26's self-taken lock removed, L27's git show / snapshot builds -> page swaps. Edits are scripted in
     loop/L29/port.py, port2.py; per-check diffs in loop/L29/diffs/<ID>.diff. Nothing reads loop/ at run time.
   - Manifest: 13 checks, 18 units (L27 split into its six item runs = 77). L13, L16 and L27:merged run
     serial (real-time waits fail beside another browser, see Evidence). Left out: none.
2. **L24 correction** (loop/L24/check.py and checks/L24 copy; diff loop/L29/L24_check.diff). Only
   test_leave_hide changed: the "mounts while away, fade paused near 0" assertion -> "not mounted while away";
   the "fade plays from the start after the return" assertion -> "mounts only after the return, once, and its
   fade then plays from the start"; the "no sign step/flap while away" assertion now expects no s3 at all; the
   sign timing is measured from the (post-return) mount instead of the return (forced: it cannot pass
   otherwise). Plus header and message wording. So 4 assertion sites, not 3; count stays 181.
3. **s8direct**: harness loads `src/screens/s8.js`; private `s8_direct.js` deleted; `run.py --src DIR`, serves
   from a temp folder. Kept (not retired): L23 never checks the direct canvas borrow / hand-back on the
   stand-in, which is what s8direct prints.
4. **entrance/run_all.py** builds into a temp folder (`--page PAGE` to reuse a build); dist/ never written.
5. **art runner**: `test/art/audit.py` gains `--page PAGE --work DIR` (variants cut from the page, all output
   under DIR), skips its own lock when `GATE0_LOCK_HELD` is set, and lists every finding in report.json.
   New `test/art/run_art.py` (baseline match on variant, screen, state, size, check, owner, normalised
   selector; never text or numbers; prints gone ones). Baseline `test/art/known_issues.json`: 85 findings
   from 420 states of the HEAD build.
6. **run_all.sh**: runners `regress` and `art` in full mode (17 total), `--list` (dry list), `--help` prints
   the header and the list; summary parser counts for both. **README**: rows for regress/art, entrance and
   s8direct updated, "Baselines: how to refresh each one".

## Evidence (HEAD build loop/L29/index.html)
- Full regress, jobs 2 (q3_full1.log): 15/18 match, 5265 assertions, **wall 2517 s (42 min)**. The three
  misses were timing under parallel load: L13 1077/5 (gl leadOn read 1086-1089 for 1100, 10 ms tolerance),
  L16 1710/23 (border light "still lit at tap+2500"), L27:merged 5/1 (home layer opacity 0.9998). Those three
  are now serial; serial reruns: L27:merged **6/0**, L16 **1733/0**, L13 **1080/2**
  (loop/L29/q4.txt). So the HEAD table is: 17 of 18 units equal to the manifest; L13 off by 2.
- Earlier part runs: L09 171/0, L11 79/0 (r2), L19 147/0 (r1). Originals on the same page: L24 181/0,
  L07 96/96, L15 84/0, L19 147/0 (loop/L29/orig/).
- Per-check table (full run): L07 96/0, L09 171/0, L11 79/0, L12 507/0, L15 84/0, L17 223/0, L19 147/0,
  L23 354/0, L24 181/0, L26 560/0, L27 3/4/5/edge/shots 21/8/14/16/12, all equal to the manifest.
- Seeded regressions: caught. s7 tag forced to 9px (loop/L29/seed/s7tag9.html, made by
  seed/make_seeds.py from the HEAD page): regress `--only L16` **FAIL 1699/34** ("tag font >= 12.0px: 9px").
  s9 step beats without `pausable` (seed/s9nopause.html): regress `--only L17` **FAIL 169/54**. Same commands on
  the clean page: L16 1733/0, L17 223/0.
- L24 corrected group on the pre-L25 core page (loop/L25/index_before.html): 2 passed, 6 failed (it bites).
- art: HEAD vs baseline **PASS** (420 states, 85 findings, matched 85, new 0, gone 0). L22 fault CSS on the
  HEAD page (loop/L29/seed/art_fault.html): **FAIL, new 35** (s3 layer 6, s3 contrast, home stretched in 9
  variants) plus 1 unrelated `nocors s9 load` finding (seen only in that run: possible flake, watch it).
- s8direct on HEAD src: plain and heavy `renderer gl, lent, direct`, end on s9, canvas back, errors [].
- entrance (working tree build in a temp folder): all 11 case exits 0, 0 problems, copy ok 159;
  dist/index.html mtime 1794797059, size 366664, sha 92fa6118... identical before and after; git status
  shows dist/ unmodified.
- `bash -n test/run_all.sh` OK; `bash test/run_all.sh --list` prints 17 runners (regress 16, art 17).
- No writes into test/ or loop/L24 by the regress run (find -newer: only other workers' files).

## Not done / caveats
- Under 10 minutes not reached: ~42 min at jobs 2 on 2 CPUs (L07 700 s, L26 940 s, L13 830 s alone).
- `regress` builds the working tree in run_all; it will see L28's in-progress edits when the lead runs it.
- run_all.sh as a whole and full_flow were not run (rule 4). The `regress`/`art` summary regexes were checked
  only against the printed lines.
- L26/L27 "before" fixtures: if s7/s3/s9/home/core.css no-picture look changes on purpose, refresh them.
