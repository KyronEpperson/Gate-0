# L28 result: PASS

## Change (files: src/screens/s3.js, s4.js, s7.js, s8.js, s9.js, home.js; originals in loop/L28/before/)
No wording, order or visible timing changed. s3.css, s9.css and home.css needed no change (see Dead code).
- s3, home, s9: the private `new Image()` preload and its 4 s timer are gone. Each screen creates the core layer
  with `ui.imageSlot(id)` at mount (same moment the old preload started), keeps it detached, and on
  `layer.loaded` with `late: false` inserts it where the old code did and adds `.g0-onpic` (s3 then rests the
  stars 900 ms later, as before; s9 only while the arrival line is showing, `at === 0`; s3 not after 문 열기).
  - Detached until loaded, so: no `.g0-slot` in the page while loading (L27 check: none at 0.6 s), and s9.css's
    `.s9-backdrop ~ .s9-stage .s9-arrival` shadow still applies only with a loaded picture.
  - A 404 or a load later than the core's 4 s (shown time) leaves the screen exactly as with no file. On a late
    load (`late: true`) the screens deliberately do nothing, as L27 did (L27 check item 3 expects no slot 7 s
    after a 6 s file); the task allowed, but did not require, switching late.
  - A detached layer is first styled when inserted, so the core's own 700 ms child fade never runs; the only
    fade is core.css's `.g0-onpic > .g0-slot` 0.9 s animation, as with L27.
- s8: `startSound` no longer swaps `window.Audio`; it returns the core handle. `soundHold` uses only
  `h.pause()` / `h.resume()` (guarded with `typeof`, since test/ride/harness.html wraps the handle as
  `{playing, stop}`); unmount still calls `stop()`. `st.el` is gone. The manifest peek
  (`G.assets.manifest.images.wormhole`) is gone: `ui.imageSlot("wormhole")` already asks for images only.
- s7: `G.assets.url(slotId)` -> `G.assets.url(slotId, "image")`.
- s4: `ui.hold(root)` in mount (L24's request); nothing else.
- s3: dead class `s3-has-img` removed (no CSS or test used it).

## Kept private, and why
- s9 `loadImage` (one `new Image()` with `crossOrigin = "anonymous"`): the share card and wallpaper draw the
  decoded picture onto a canvas and read it back; the slot layer gives no decoded, CORS-clean image.
- s7 `loadSlot` (one `new Image()`, CORS then plain retry with `__g0tainted`): same reason (2D/WebGL card face).
  Only the kind was added.

## Evidence (logs in loop/L28/logs/, loop/L28/l27/; every browser run under flock /tmp/gate0.lock)
- Build `python3 build.py --out loop/L28/index.html`: ok. `node --check` s3/s4/s7/s8/s9/home: ok. copy_check: OK.
- Counts (loop/L28/counts.txt), before -> after: `new Image(` s3 1->0, home 1->0, s9 2->1, s7 1->1 (CORS loader,
  kept); `window.Audio` s8 3->0. Lines: s3.js 148->135, home.js 78->66, s8.js 628->613, s9.js 739->734, s4.js 97->98
  (removed/added: s3 21/8, home 22/10, s8 26/11, s9 20/15, s7 1/1, s4 0/1). CSS files unchanged.
- s4_choice (L07): 96/96 (+ lifecycle 40/40). L17 copy (loop/L28/l17): 223/0.
- L23 copy (loop/L28/l23): hide 69x4 = 276/276, a11y/fail/layout 78/78 -> 354/354 (sound paused at the same
  currentTime on hide and played on, now only through h.pause/h.resume; stopped on unmount).
- L24 (loop/L24/check.py, as it stands now): **181 passed, 0 failed**. The 3 "mounts while hidden" assertions no
  longer fail because loop/L24/check.py's test_leave_hide has since been updated (Nov 16 12:12) to the L25
  expectation ("mounts only after the return"); leavehide: 0 failed. So no failures to list.
- `python3 test/arrival/run.py`: 265/265; loop/L11 copy: 79/79 (own http.server 8765, started/stopped in the lock).
- L27 copy (loop/L28/l27; check.py with APP depth + ART path changed, plus an optional `L28_MINE_FROM` env so the
  same script could run on the before files; snapshots = git archive HEAD, which already has the L25 core):
  **77/77** on the final run: item 3 (404 / 6 s / 1 s picture on s3, s9, home; star pixels) 21/21, item 4
  (share card redraw) 8/8, item 5 (no-picture pixel comparison, before vs after) 14/14, edge 16/16, merged 6/6,
  shots 12/12 (screenshots in loop/L28/l27/shots/). An earlier merged run gave 5/6 on after (6/6 on before):
  the one miss is "home layer opacity == 1" reading 0.99981, i.e. sampled 17 ms before the end of core.css's
  0.9 s `g0-pic-in` fade. loop/L28/probe_home.py shows before and after identical in timing: picture look at
  568-588 ms (before) vs 570-584 ms (after) from go('home'), the same 0.9 s animation running on both, and the
  same 0.999813 reading on before when sampled at that moment. A sampling race, not a change.
- Picture audit (loop/L28/audit28.py, test/art/audit.py imported unchanged; s3,s7,s8,s9,home x 12 variants x 2
  sizes; snap_before = git archive HEAD, snap_after = HEAD + the nine L28 files): before 18 findings, after 19.
  Only new one: `[load] s9 arrival slot` in the nocors variant (decoded 1200x1600; the card's CORS load fails on
  the no-CORS server, the audit keeps the last status per URL). It is the artefact L27 already reported after L27
  (loop/L27/audit_after/summary.json has the same row); both loads now start at mount, so the order varies.
  No other new finding; none gone.
- `test/entrance/run_all.py`: all 11 runner exit codes 0 (note: it rebuilds dist/ itself, as always).
- `test/ride/run_ride.py`: 0 failure(s) (loads src/screens/s7.js and s8.js). `test/core/s8direct/run.py`: pass,
  plain and heavy reach s9, no errors (it loads its own s8_direct.js, so it does not exercise the new s8.js).
- loop/L26 copy (loop/L28/l26, head = git archive HEAD, s7 from src): **560 checks, 0 failed**.

## Not tested
- No real device, real audio file (fake Audio in L23), real Three.js (CDN blocked; 2D / stand-in only),
  reduced-motion with a picture, real tab hide (dispatched signals on a paused clock).
- A late picture load (after 4 s) is deliberately not shown (as L27); the core's late fade path is unused here.
- s4's new ui.hold was covered by s4_choice (96/96), entrance runners and L24 (181/0); not by a dedicated
  hide-during-entrance test of its own.

## Follow-ups
- test/core/s8direct still loads a stale copy (s8_direct.js); it should load src/screens/s8.js.
- test/art/collect.js keeps the last network status per URL, so the s9 nocors [load] row is noise.
