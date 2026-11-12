# L08 result: PASS

`test/full_flow.py` gains `--page PATH` (drive an already-built fragment or standalone page; nothing built,
`test/full_flow_page.html` not written, page served from memory beside PATH), `--seed N` (default 20261112)
and `--shots DIR`. Math.random is replaced by an init script (before any app script) with a seeded
mulberry32 stream per call site (caller line:col from the stack), so the frame-dependent draws of the
particle/flap effects no longer shift the ride/greeting/affirmation/action picks. Without `--page` the runner
builds and wraps exactly as before; it prints one extra `seed N` line after the build output. The summary
block and exit code are unchanged. `build.py --min` keeps the `/* name */` label on every script block and
labels each CSS file in the style block; the normal build is unchanged byte for byte.
`test/run_all.sh --min` (with `--quick` or full) adds runner `full_flow_min`: builds `--min` into the log folder and runs
the flow on it with `--page` (screenshots also go to the log folder). The summary counts it like full_flow.

## Files
- `build.py`, `test/full_flow.py`, `test/run_all.sh`, `test/README.md`
- `loop/L08/check.py` (static checks; `--flow-logs` compares the three flow runs)
- `loop/L08/baseline/` (pre-L08 build.py, full_flow.py, run_all.sh, outputs), `flow_{a,b,c}.log`,
  `flow_journals.json`, `flow_page.min.html` (the page the three runs drove), `shots/a/` (52 PNGs)

## Evidence
- `python3 loop/L08/check.py`: RESULT PASS. Normal fragment (287,908 B) and standalone (288,177 B)
  byte-identical, pre-L08 build.py vs current, same sources. Min: 19/19 script blocks labelled, labels equal
  the normal build's in order, fragment and standalone; `node --check` 19/19 on each; 14/14 CSS labels; min
  output with label lines removed == pre-L08 `--min` output (+690 bytes). page_for detects fragment vs
  standalone; a single (non-flow) Chrome load of the standalone min page boots to s1 with the seed script in
  place, no page errors, draws repeat per seed and differ across seeds.
- Flow runs (3 in total, under `flock /tmp/gate0.lock`, all on `--page loop/L08/flow_page.min.html`):
  a seed 20261112, b seed 20261112, c seed 7. Each: `[blocked] PASS: 0 failure(s), 0 script error(s)` and
  `[reduced] PASS: 0/0`, gaps none, 4 journal entries per pass. `check.py --flow-logs`: a vs b journals
  identical as JSON (both passes, all fields incl. ride/action/affirmation; L03 saw 5-6 drawn fields differ
  run to run). Rides a = b = ferry x4; c = liner, ferry, liner, ferry (differs). No run left going.
- run_all.sh: `bash -n` OK, `--help` shows the new lines, unknown option exits 2; summary parser fed a fake
  TSV with full_flow + full_flow_min rows: both counted (passes 2, failures 0). The `full_flow_min` command
  line was dry-run (build part executed into scratch, flow part echoed).
- `python3 test/copy_check.py`: OK. py_compile OK on build.py, full_flow.py, check.py.

## Not exercised
- `full_flow.py` without `--page` (it writes dist/, which LOOP.md forbids for workers; code path is the old
  one plus the init script). `run_all.sh` itself was not run. `--page` on a standalone page was loaded once,
  not driven through the whole flow. Three.js path blocked as always.

## Follow-ups
- Each page load restarts the per-site streams, so after the flow's reload the rides repeat (pattern x,y,x,y);
  mixing a sessionStorage load counter into the stream seed would vary them. Deterministic either way.
- Same seed draws differently in normal vs min builds (line:col keys differ); normal vs min journals are
  still not comparable entry for entry.
- loop/L03/flow_min.py still works (its own HEAD seed overrides ours) but can now be replaced by `--page`.
