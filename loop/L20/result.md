# L20 result: PASS

Test only. Nothing in src/, build.py, test/core/ or test/records/ was touched. Every run used the HEAD
build: `git archive HEAD src build.py assets` into `loop/L20/head/`, built to `loop/L20/index.html`. Area
runners ran from `loop/L20/head/test/`, a copy of the edited test/ tree made by `sync_head.sh`, so their
`../../src` is the HEAD src and not the other workers' in-progress edits.

## Change (files)
1. **full_flow random stream** (`test/full_flow.py`; old copy at `loop/L20/full_flow.before.py`).
   - `SEED_JS` now gives every page load in the tab its own seed. Load 0 uses the seed itself, so it draws
     exactly what the old code drew; this keeps the layout audit and other single-load users unchanged.
     The k-th reload uses `"seed:k"`.
   - The load count is kept in sessionStorage, and only the top frame counts a load. `window.__g0Seed`
     reports `{seed, load}`.
   - full_flow records the ride (from the journal) and the S2 greeting for each night, and prints them as
     a `draws:` note. It also adds a note if nights 3–4 ever repeat nights 1–2.
   - Exit code and summary lines are unchanged.
2. **Harness shells** (new `test/make_harness.py`).
   - It writes `src/core/shell.html` verbatim between `g0-shell` marker comments in three pages:
     `test/ride/harness.html`, `test/mind/index.html` and `test/arrival/index.html`.
   - `--check` only compares. Each page's first run converted its old hand copy.
   - Drift removed:
     - ride and mind had `aria-live` on `[data-g0-screens]` and no `[data-g0-announce]`.
     - All three lacked `data-plain data-current="s1"` (core sets or clears these on `go()`).
   - Wired in: `mind/run.py`, `ride/run_ride.py` and `arrival/run.py` call `make_harness.ensure(<page>)`
     before they run.
   - `test/entrance/preview.html` is not hand-written: `entrance/run_all.py` writes it from the build,
     which inlines shell.html. `run_all.py` now checks that with `make_harness.check_built()` and stops if
     the shell is missing.
3. **Mind stand-in** (`test/mind/three-mock.js`): replaced with `loop/L06/three_raster.js`.
   - The new stand-in has fx's r128 surface (`info.programs`, `getContext`, `compile`) and draws s5's dust.
   - I added the `window.__threeMock` counters that `mind/run.py` reads: `render`, plus `disposed` for
     geometry and material.
   - The old stand-in is in `loop/L20/before/test/mind/`.
4. **Layout runner**.
   - `test/layout/audit.py` gets `--jobs N`: one child process per size, merged into one report. Same
     scenarios, seed and settle time. The default is still 1, so the default behaviour is unchanged.
     `--sizes` and `--only` already existed.
   - New `test/layout/run_layout.py`:
     - Without `--page` it builds the working tree into `--out`. It then runs the audit with `--jobs 2
       --no-crops` and compares the result with `test/layout/known_issues.json`.
     - Findings match on (screen, state, size, kind = check[/sub-kind], normalised selector) and are
       counted per key.
     - Numbers are kept only for a WORSE check: a matched finding fails when it gets worse by more than
       max(the check's absolute step, 50%). The steps are offscreen, hscroll and overlap 8px; target 4px;
       edge 4px; small 1px; measure 5 percentage points.
     - It fails on new or worse findings, page errors, or a scenario it could not drive, and prints `gone N`.
     - `--write-baseline` rewrites the baseline, and only from a full run.
   - Baseline: written from the HEAD page, 459 findings from 420 measurements. By kind: fold 214, clipped
     124, measure 55, offscreen 53, overlap 8, edge 5.
   - `test/run_all.sh`: runner `layout` added in full mode only, after layout_probe:
     `python3 test/layout/run_layout.py --out "$LOGS/layout"`. The summary parser reads its counts, the
     header comment is updated, and `--help` still prints the header.
   - `test/README.md`: rows for the layout runner, the harness shells and the stream note.

## Evidence
- **full_flow on loop/L20/index.html** (`ff_default_1.txt`, `ff_default_2.txt`, `ff_seed7.txt`,
  `ff_seed4242.txt`):
  - Every run: blocked and reduced both PASS, 0 failures, 0 script errors, exit 0.
  - Default seed, run 2 is identical to run 1 after removing the seconds (`diff` shows nothing).

  | seed | plain (load 0) | hopeful (load 0) | heavy (load 1) | wish (load 1) |
  |---|---|---|---|---|
  | 20261112 | comet, "여행자님, 오늘 밤도 무사히 도착하셨네요." | comet, no S2 | ferry, "여행자님, …" | elevator, no S2 |
  | 7 | comet, "여행자님, …" | train | liner, "어서 오세요. 오늘 밤도 문이 열렸어요." | train |
  | 4242 | mist, "여행자님, …" | ferry | elevator, "좋은 밤이에요. 오늘 밤도 여행할 준비 되셨나요?" | ferry |

  - Nights 3 and 4 no longer copy nights 1 and 2. With the default seed the four (ride, greeting) draws
    are all different, but the rides are not: plain and hopeful are both comet. That is two draws from
    the same stream in load 0, and nothing in the app prevents a repeated ride. The same greeting on
    nights 1 and 3 is also chance (1 in 3). I checked the hash offline: its first-draw distribution over
    3000 seeds is 1012/967/1021.
  - Nights 2 and 4 start from home, so they have no S2 and no greeting.
- **`loop/L20/check_seed.py`**: 0 failures (`check_seed.txt`), seeds 20261112, 7 and 4242.
  - The old SEED_JS repeats the same values after a reload (default seed: 0.906314 before and after).
  - The new one differs after the reload (0.906314 then 0.254960) and repeats exactly in a fresh tab.
  - Load 0 equals the old SEED_JS.
- **Area runners from loop/L20/head (HEAD src):**
  - mind: **126 checks, 0 failed** with the new stand-in. "GL path: points rendered … each frame :: 372"
    and "disposes geometry and material :: 2" both pass (`area_mind.txt`).
  - ride: **0 failure(s)**, exit 0 (`area_ride.txt`).
  - arrival: **265/265 checks passed**, run with my own `http.server 8765` in loop/L20/head, stopped
    afterwards (`area_arrival.txt`).
  - entrance: all 11 case exit codes are 0. Under run_all.sh's verdict rules, results/summary.json shows
    0 problems and copy ok on 159 strings (`area_entrance.txt`).
  - Each log starts with the `make_harness` line ("same" or "shell present").
- **Layout runner:**
  - HEAD page against the baseline (a second, independent audit run): **420 measurements, 459 findings,
    matched 459; new 0, worse 0, gone 0; PASS**, exit 0, 526 s (`layout_head.txt`). The audit is
    deterministic here.
  - Seeded-fault pages, `--only s2`:
    - `loop/L14/fault/index.html`: **new 47, FAIL**, exit 1 (`layout_l14fault.txt`).
    - The same fault CSS on the HEAD page (`loop/L20/fault/index.html`): **new 47, FAIL**, exit 1.
    - The 47 are offscreen, clipped and target (180x30) on all 3 greetings at the 4 portrait sizes, plus
      11 measure.
    - The clean HEAD page with `--only s2`: 0 findings, PASS (`layout_headS2.txt`).
  - `loop/L20/check_layout_compare.py`, offline on the real report: 0 failures.
    - Identical report: 0/0/0. One issue removed: gone 1. Offscreen +2px: tolerated.
    - Offscreen ×1.6 +40px: worse 1. A duplicate finding: new 1.
  - `bash -n test/run_all.sh` is OK and `--help` prints the header. I did not run the full run_all.sh.
- `node --check test/mind/three-mock.js` OK. `python3 test/copy_check.py` OK. Every edited .py parses.
  `python3 test/make_harness.py --check` reports all three pages "same".

## Not tested
- The full `bash test/run_all.sh` (as instructed). The `layout` runner's summary-parser regex was checked
  only against the printed line format, not inside a run.
- The runner's no-`--page` path (build the working tree) was not run. Every run used `--page`.
- I have no serial timing to compare with `--jobs 2`. Here a full audit took 525–529 s with 2 jobs on 2
  CPUs, against 853 s serial in L14 under other load.
- test/core harnesses (fragment.html, preview.html, preview_full.html, s8direct/harness.html) were not
  touched. preview_full.html still has `aria-live` on the screens container and no announcer.
- Real Three.js, real fonts and real phones: same limits as before.

## Requests / follow-ups
- Follow-up for test/core: generate their shell from shell.html too. preview_full.html and
  s8direct/harness.html are hand copies; fragment.html and preview.html look build-derived.
  `make_harness.PAGES` needs only new entries.
- audit.js treats the visually hidden `div.s9-sr > p` (1px clip box) as real text. Those false positives
  make up 233 of the 459 baseline findings (offscreen with pastBy up to 6245, clipped, measure, edge), plus
  the s9 overlap. Skipping clip-hidden text in audit.js would shrink the baseline. The baseline must be
  rewritten after that change.
- `loop/L13/check.py` used the old ride harness, which had `aria-live` on the screens container. Re-check
  it against the regenerated harness if it is still used.
