# Gate 0 tests

## One command

```
bash test/run_all.sh            # everything (about 35 minutes here; several runners play in real time)
bash test/run_all.sh --quick    # copy check, node --check on every src JS file, full flow (1 to 11 minutes, depending on load)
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
| probe_built | `python3 test/ride/probe_built.py runall` | In the built page from full_flow: S7 and S8 never stick out sideways at 390 and 360 wide, and the wormhole pauses while the tab is hidden. | exit code |
| core | `python3 test/core/run_core.py` | The core shell on its own (placeholder screens to home): Three.js blocked, reduced motion, desktop frame, and a Three.js stand-in for the GL hand-over code. | exit code |
| entrance | `python3 test/entrance/run_all.py` | S1 to S4 in real time at 390 and 360 wide, three motion modes: the monologue timing, the skip button, one screen at a time, her copy, no off-palette colours. | its `results/summary.json` (the runner itself always exits 0) |
| mind | `python3 test/mind/run.py` | S5 (writing your mind) on heavy and wish nights (all four wish categories): typing, Korean IME, empty-input nudge, the scatter effect, reduced motion, 360 wide, unmounting halfway, shader compile. | exit code |
| ride | `python3 test/ride/run_ride.py` | S7 (all six rides) and S8 (wormhole, normal and heavy night) in blocked, reduced, GL stand-in and test-image modes. | exit code |
| ride_copy | `python3 test/ride/compare_copy.py` | Every ride name, quote and loading line the ride runner saw matches her table row for row. Needs `ride` first. | exit code |
| records | `python3 test/records/run.py` | S6 (Future Self), profile and My Universe, including storage switched off, plus colour and wording rules. | exit code |
| records_mail | `node test/records/mail_test.js` | The Mailchimp sign-up code against a fake Mailchimp reply: success, already subscribed, error, timeout. | exit code |
| arrival | `python3 test/arrival/run.py` | S9 arrival, all six steps: copy, card and wallpaper image making, email notes, 360 wide, reduced motion. Needs the 8765 server. | exit code |
| s8direct | `python3 test/core/s8direct/run.py` | Scratch check that S8 can borrow the shared GL canvas and hand it back (on the stand-in). Prints only. | exit code, and fails if it prints page errors |
| layout_probe | `python3 test/core/layout_probe.py OUT.json` | Records where every element of S5, S7, S8 sits, for before/after comparison of a `core.css` change (`--diff A.json B.json`). It has no pass/fail of its own; here it only proves it still runs. | exit code |

## What none of them can cover here

- Real Three.js rendering: cdnjs is blocked, so every 3D path runs on a stand-in that draws nothing.
  Nothing here shows what the 3D scenes look like.
- Real fonts: Google Fonts is blocked; Gowun Batang and Josefin Sans are replaced by system fonts, so line
  breaks and text widths may differ on a real device.
- Real phones: only desktop Chrome with a phone-sized window. No iOS Safari, no Android Chrome, no touch,
  no notch or address-bar behaviour, no real performance or battery numbers.
- The share sheet: `navigator.share` is faked or removed; the real system share sheet never opens.
- A real Mailchimp account: no sign-up ever reaches Mailchimp; replies are faked.
- Her images and sound: the image and audio slots are empty unless a runner puts in abstract test images.
