# Gate 0 tests

## One command

```
bash test/run_all.sh            # everything: 17 runners (about 50 minutes here; several runners play in real time)
bash test/run_all.sh --list     # print the runners a mode would run (name and command); runs nothing (also --quick --list)
bash test/run_all.sh --quick    # copy check, node --check on every src JS file, full flow (1 to 11 minutes, depending on load)
bash test/run_all.sh --quick --min   # the same, plus the full flow on a build.py --min page (runner full_flow_min)
```

- Takes the shared lock `/tmp/gate0.lock` once for the whole run. Do not wrap it in `flock` yourself.
- Runs every runner in turn. A runner that fails, crashes or hangs (time limit `GATE0_RUNNER_TIMEOUT`,
  default 1500 s) does not stop the others.
- Starts `python3 -m http.server 8765` in the app folder for the arrival runner and stops it afterwards
  (an existing server on 8765 that already serves this folder is reused and left running).
- Prints a short table, then the first error lines of each failed runner.
- Writes `test/summary.json`: per runner `name`, `command`, `status` (pass/fail), `exit_code`, `seconds`,
  `counts` (only numbers the runner itself prints), `log`, and `first_error_lines` when it failed.
- Exits 1 if any runner failed, 0 otherwise. Full logs: one file per runner in the folder printed at the
  start (`GATE0_LOG_DIR` to choose it).

Other workers edit `src/` while tests run, so a failure can come from someone else's half-finished change.
Read the first error lines before assuming it is yours.

## What each runner covers

All browser runners use headless Chrome (Playwright) with the network blocked: Three.js and Google Fonts
never load, so they test the 2D / fallback paths with system fonts.

| name in table | command | what it checks, in plain words | pass/fail from |
|---|---|---|---|
| copy_check | `python3 test/copy_check.py` | Every string in `src/core/copy.js` appears word for word in her handoff. | exit code |
| node_check | `node --check` on every `src/**/*.js` | Every JS file parses (no syntax errors). | exit code |
| full_flow | `python3 test/full_flow.py` | Builds the app and plays the whole thing at 390x844: first visit, four nights, reload, My Universe, profile. Twice (normal and reduced motion). No script errors, no sideways scroll, one journal entry per night. | exit code |
| full_flow_min | `python3 build.py --min --out LOGS/index.min.html`, then `python3 test/full_flow.py --page LOGS/index.min.html` | Only with `--min`: the same full flow on the publishing (`--min`) build. The min page and its screenshots stay in the log folder. | exit code |
| probe_built | `python3 test/ride/probe_built.py runall` | In the built page from full_flow: S7 and S8 never stick out sideways at 390 and 360 wide, and the wormhole pauses while the tab is hidden. | exit code |
| core | `python3 test/core/run_core.py` | The core shell on its own (placeholder screens to home): Three.js blocked, reduced motion, desktop frame, and a Three.js stand-in for the GL hand-over code. | exit code |
| entrance | `python3 test/entrance/run_all.py` | Builds the working tree into a temp folder (never dist/; `--page PAGE` uses a build instead). S1 to S4 in real time at 390 and 360 wide, three motion modes: the monologue timing, the skip button, one screen at a time, her copy, no off-palette colours. | its `results/summary.json` (the runner itself always exits 0) |
| mind | `python3 test/mind/run.py` | S5 (writing your mind) on heavy and wish nights (all four wish categories): typing, Korean IME, empty-input nudge, the scatter effect, reduced motion, 360 wide, unmounting halfway, shader compile. | exit code |
| ride | `python3 test/ride/run_ride.py` | S7 (all six rides) and S8 (wormhole, normal and heavy night) in blocked, reduced, GL stand-in and test-image modes. | exit code |
| ride_copy | `python3 test/ride/compare_copy.py` | Every ride name, quote and loading line the ride runner saw matches her table row for row. Needs `ride` first. | exit code |
| records | `python3 test/records/run.py` | S6 (Future Self), profile and My Universe, including storage switched off, plus colour and wording rules. | exit code |
| records_mail | `node test/records/mail_test.js` | The Mailchimp sign-up code against a fake Mailchimp reply: success, already subscribed, error, timeout. | exit code |
| arrival | `python3 test/arrival/run.py` | S9 arrival, all six steps: copy, card and wallpaper image making, email notes, 360 wide, reduced motion. Needs the 8765 server. | exit code |
| s8direct | `python3 test/core/s8direct/run.py` | The real `src/screens/s8.js` (until L29 a private copy) borrows the shared GL canvas directly and hands it back, on the stand-in, plain and heavy night. Prints only. `--src DIR` loads another src/ folder. | exit code, and fails if it prints page errors |
| layout_probe | `python3 test/core/layout_probe.py OUT.json` | Records where every element of S5, S7, S8 sits, for before/after comparison of a `core.css` change (`--diff A.json B.json`). It has no pass/fail of its own; here it only proves it still runs. | exit code |
| layout | `python3 test/layout/run_layout.py --out LOGS/layout` | Full mode only. Builds the working tree into the log folder and runs the layout audit (every screen and state at 5 sizes; `--jobs 2`, no crops). Fails only on findings not in `test/layout/known_issues.json` (matched on screen, state, size, kind, selector), on a known one that got clearly worse, on page errors or an undriven scenario; prints how many baseline issues are gone. Rewrite the baseline with `--page PAGE --write-baseline` after a fix is accepted. | exit code |
| regress | `python3 build.py --out LOGS/regress_page.html`, then `python3 test/regress/run.py --page LOGS/regress_page.html --logs LOGS/regress` | Full mode only. The loop's per-iteration checks (L07, L09, L11, L12, L13, L15, L16, L17, L19, L23, L24, L26, L27; copies in `test/regress/checks/<ID>/`) against one build of the working tree, 2 at a time. Each must print exactly the pass/fail count recorded when its iteration was accepted (`test/regress/manifest.json`). Harness checks get a src tree cut from the page itself (`test/regress/pagetree.py`), so nothing reads the working tree twice and a fault in the page reaches every check. Writes only to temp folders. | its table: a check fails on a non-zero exit, a timeout, no count line, or a count that differs from the manifest |
| art | `python3 test/art/run_art.py --out LOGS/art` | Full mode only. Builds the working tree and runs the picture-slot audit (`test/art/audit.py --page --work`: 14 picture variants cut from that build, every screen with a picture slot at 320x568 and 390x844). Fails only on findings not in `test/art/known_issues.json` (matched on variant, screen, state, size, check, owner, selector; never text or numbers) or a scenario not driven; prints the baseline findings that are gone. | exit code |

## Regress tiers

Every unit in `test/regress/manifest.json` has `"tier": "gate"` or `"tier": "deep"`. `python3 test/regress/run.py`
(what `run_all.sh` calls) runs the gate units only and finishes in under 8 minutes here; `--all` runs gate and
deep (about 40 minutes); `--only X` runs X whatever its tier. The last line names the tier and the deep units
skipped, for example `regress gate: 6/6 units match (12 deep skipped, use --all)`. `--list` shows every unit with
its tier. The lead runs `--all` before each publish. New units need a tier; put a unit in deep when it takes
more than 3 minutes alone.

## Baselines: how to refresh each one

Refresh a baseline only after the change that moved it was accepted, and say why in the commit.

- **layout** (`test/layout/known_issues.json`): `python3 test/layout/run_layout.py --page PAGE --write-baseline`
  (full run: all sizes, no `--only`).
- **art** (`test/art/known_issues.json`): `python3 test/art/run_art.py --page PAGE --write-baseline` (every
  scenario must be driven). Run it on a build of the last commit (`git archive HEAD src build.py assets | tar -x
  -C DIR`, then `python3 build.py --out PAGE` in DIR), not on a working tree with half-finished edits.
- **regress** (`test/regress/manifest.json`): when an accepted change alters a check's count on purpose, edit
  that entry's `expect` and add a `note` saying why (example: L12 507 since L18). When a check's expectation
  itself becomes wrong by design (example: L24's leave-fade group after L25), correct the copy in
  `test/regress/checks/<ID>/` and its loop original together. L26 and L27 compare the page with older copies of
  a few files swapped in (`checks/L26/s7.before.*`, `checks/L27/before/*`): if a later accepted change alters
  the no-picture look of s7, s3, s9, home or core.css on purpose, replace those fixtures with the accepted files.
  `python3 test/regress/run.py --list` prints the checks and their expected counts.

## full_flow options

```
python3 test/full_flow.py                          # build dist/index.html and drive it (as always)
python3 test/full_flow.py --page loop/X/index.html # drive a page that is already built; nothing is built
python3 test/full_flow.py --seed 7                 # another Math.random seed (default 20261112)
python3 test/full_flow.py --shots DIR              # screenshots somewhere other than test/full_flow_shots/
```

- `--page` takes a fragment (what `build.py --out` writes) or a standalone page (`site/index.html`, starts
  with `<!doctype`). It is served from memory beside the file, so `test/full_flow_page.html` is not written.
- Math.random is seeded in the page before any app script runs, with one stream per call site. The same
  build and seed give the same rides, greetings, affirmations and actions every run, so journals can be
  compared run to run. The normal and `--min` builds put code on different lines, so the same seed draws
  differently in the two. The printed summary and the exit code are as before.
- The stream continues across the mid-run reload: each page load in the tab draws from its own derived
  seed (first load: the seed; k-th reload: "seed:k"), so nights 3 and 4 are new draws, not repeats of
  nights 1 and 2. A `draws:` note lists the ride and greeting of each night (nights entered from home skip
  S2, so they have no greeting).

## Harness shells

`test/ride/harness.html`, `test/mind/index.html` and `test/arrival/index.html` load src files one by one, so
they carry the markup shell themselves. That block is generated from `src/core/shell.html` by
`python3 test/make_harness.py` (between `g0-shell` marker comments; `--check` only compares), and the ride,
mind and arrival runners regenerate it before they run. `test/entrance/preview.html` is written from the
build, so its shell is shell.html already (entrance/run_all.py checks it). test/core harnesses are not
generated yet.

## What none of them can cover here

- Real Three.js rendering: cdnjs is blocked, so every 3D path runs on a stand-in (test/mind's draws s5's dust as flat 2D squares; the others draw nothing).
  Nothing here shows what the 3D scenes look like.
- Real fonts: Google Fonts is blocked; Gowun Batang and Josefin Sans are replaced by system fonts, so line
  breaks and text widths may differ on a real device.
- Real phones: only desktop Chrome with a phone-sized window. No iOS Safari, no Android Chrome, no touch,
  no notch or address-bar behaviour, no real performance or battery numbers.
- The share sheet: `navigator.share` is faked or removed; the real system share sheet never opens.
- A real Mailchimp account: no sign-up ever reaches Mailchimp; replies are faked.
- Her images and sound: the image and audio slots are empty unless a runner puts in abstract test images.
