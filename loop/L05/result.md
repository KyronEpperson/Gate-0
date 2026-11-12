# L05 result: PASS

The test command is built and has run end to end. It fails today because of two runners, and both
failures are findings about src/ or the harness, not about L05 (see Findings).

## What changed
- `test/run_all.sh` (new). Takes `flock /tmp/gate0.lock` once for the whole run by re-running itself
  under flock. Runs each runner with a time limit (`GATE0_RUNNER_TIMEOUT`, default 1500 s), so one failure
  or hang does not stop the rest. Starts and stops `python3 -m http.server 8765` for arrival, and reuses
  a server that already serves this folder. `--quick` runs copy_check, node --check on all 17 src JS
  files and full_flow. Prints a table, exits 1 on any failure, and writes `test/summary.json` (name,
  command, status, exit_code, seconds, counts, log, first_error_lines).
- `test/README.md` (new). What each runner covers in plain words, how each one reports pass or fail, and
  what none of them can cover here.
- `loop/L05/check.py`. Checks that summary.json lists every runner with the required fields.
- Evidence: `loop/L05/full_run.txt` / `summary_full.json` (first full run), `quick_run.txt` /
  `summary_quick.json` (quick run), `full_run2.txt` (second full run, which wrote the current
  `test/summary.json`).

## How each runner was wrapped (14 in total)
- Pass/fail by exit code: copy_check, node_check, full_flow, probe_built, core, mind, ride,
  ride_copy, records, records_mail, arrival, layout_probe.
- entrance: `test/entrance/run_all.py` always exits 0. The wrapper judges it from its
  "runner exit codes" line and from `results/summary.json`: page errors, any check that is false,
  text rules, copy, colours and retyped Hangul.
- s8direct only prints. It fails if it crashes or prints page errors.
- layout_probe has no pass/fail of its own. It is run only to prove it still runs, writing to the log
  folder.
- Order matters for two of them: probe_built uses full_flow's page, and ride_copy uses ride's
  strings.json.

## Evidence: full run, 16:17 to 17:03 (`bash test/run_all.sh`, exit 1, 12/14 passed)
```
runner         status   secs  counts
copy_check     PASS      0.1  strings 118, mismatches 0
node_check     PASS      0.5  files 17, failed 0
full_flow      PASS    628.6  passes 2, passes_ok 2, failures 0, script_errors 0
probe_built    PASS     89.8  failures 0
core           PASS     82.3  runs 4, failed 0
entrance       FAIL    213.1  cases 11, copy_strings 159, problems 7
mind           PASS    123.5  checks 126, failed 0
ride           PASS    343.9  failures 0
ride_copy      PASS      0.1  strings 195, records 29
records        PASS     54.0  checks 74, failed 0
records_mail   FAIL      0.0  -
arrival        PASS    386.2  checks 265, failed 0
s8direct       PASS     25.6  nights 2
layout_probe   PASS     16.8  -
```
`python3 loop/L05/check.py` on that summary: 14 runners listed, 0 problems.
An earlier quick run (16:1x) failed full_flow with `ReferenceError: debugView is not defined` at
core.js (record/report/safeMount). That was a core.js edit still in progress, and full_flow passed in
the full run afterwards.

## Evidence: quick run (`bash test/run_all.sh --quick`, exit 0, 3/3 passed)
```
copy_check     PASS      0.1  strings 118, mismatches 0
node_check     PASS      0.5  files 17, failed 0
full_flow      PASS    420.3  passes 2, passes_ok 2, failures 0, script_errors 0
```
`check.py --quick`: 3 runners listed, 0 problems.

## Evidence: second full run, after the quick run (exit 1, 13/14 passed; this is test/summary.json)
```
copy_check     PASS      0.1  strings 118, mismatches 0
node_check     PASS      0.5  files 17, failed 0
full_flow      PASS    335.6  passes 2, passes_ok 2, failures 0, script_errors 0
probe_built    PASS     37.4  failures 0
core           PASS     72.5  runs 4, failed 0
entrance       FAIL    177.0  cases 11, copy_strings 159, problems 6
mind           PASS    105.5  checks 126, failed 0
ride           PASS    261.3  failures 0
ride_copy      PASS      0.0  strings 195, records 29
records        PASS     47.6  checks 74, failed 0
records_mail   PASS      8.1  checks 32, failed 0
arrival        PASS    378.9  checks 265, failed 0
s8direct       PASS     25.6  nights 2
layout_probe   PASS     16.9  -
```
`check.py`: 14 runners listed, 0 problems.

## Findings (not fixed: src/ and existing runners are off-limits)
1. records_mail fails: `TypeError: window.addEventListener is not a function` at
   src/core/core.js:101, while loading. core.js now registers the error/unhandledrejection capture
   (lines 101 and 105) when it loads. The fake Node `window` in test/records/mail_test.js has no
   addEventListener, so the test dies before any check runs. Fix is either a guard in core.js
   (`if (window.addEventListener)`) or a stub in mail_test.js. Whoever owns those files decides.
   UPDATE: in the second full run (core.js changed at 17:12) records_mail passes, 32 checks, 0 failed.
2. entrance fails 7 checks. `handoff_ok` is false in 5 of 6 app cases: a tap on a night sometimes still
   reads screen `s4` instead of `s5`, and different nights fail in each case. `monologue_pacing_ok` is
   false in app_default_390 (5 lines at 14.45 s, 6 expected). Screenshots ran 1 to 1.5 s late, which
   suggests machine load from parallel workers on a real-time runner. A change to s4 or core
   transitions is not ruled out. Re-run entrance alone on a quiet machine before acting on it.
   UPDATE: in the second full run `handoff_ok` is false in all 6 app cases, and all 24 night taps
   read `s4`, never `s5`. Pacing passed this time. Now that it is consistent, this looks like a real
   regression in the S4 to S5 handoff, or a harness timing assumption broken by it (src/screens/s4.js
   last changed at 16:24). This is for the S4 or entrance owner. full_flow, which also goes from S4 to
   S5, still passes.
3. full_flow took 629 s under load, against about 13 s for a failed early run. That is why the default
   per-runner limit is 1500 s and not 900 s.

## Not exercised
Real Three.js, real fonts, real phones, the share sheet and a real Mailchimp account. None of these are
possible here (see test/README.md). The last tweak (entrance's first_error_lines now lists only its
problems, without the log tail) was made after the second full run. Only `bash -n` and check.py have
run since then.
No screenshot: nothing visible changed.

## Process note
While relaunching my own background quick run, which was still waiting for the lock, I ran
`pkill -f test/full_flow.py`. That could have stopped another worker's full_flow that was holding the
lock at that moment. At 17:03 L02's `flock ... full_flow.py > loop/L02/full_flow.log` was running and
alive. If L02 sees a full_flow killed by a signal around 17:03, that was this pkill, and L02 should
re-run it.

## Follow-ups
- S4 or entrance owner: night tap never reaches s5 in test/entrance (24/24 read s4) (finding 2).
- mail_test.js depends on core.js not touching window APIs at load. Worth a guard so it does not break again.
