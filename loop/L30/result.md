# L30 result: endurance (12 nights, one tab, never reloaded)
Status: PASS (final run 2: 634 s total; loop/L30/check.py PASS; copy_check OK; py_compile OK)

## Files
- test/endurance/run.py (driver, passes, analysis, report), test/endurance/instrument.js (init-script wrappers),
  test/endurance/three_count.js (appended to loop/L06/three_raster.js when served as the Three.js stand-in)
- loop/L30/check.py (exits 1 on failure), loop/L30/run_passes.sh (each pass under its own short flock)
- Page: loop/L30/index.html built from HEAD (git archive -> loop/L30/head, build.py --out ../index.html)
- Output: loop/L30/report.txt, loop/L30/pass_{A,B,seed-listener,seed-canvas}.json, logs. Run 1 archived in loop/L30/run1/.

## What is driven
12 nights in one tab: 3 rounds of plain, hopeful, heavy, wish. Home -> 오늘 밤의 여행 between nights; My
Universe after each hopeful night and the profile after each wish night (back by the 홈으로 button). Night 1
is a first visit (S6 shown, skipped). Night 4 is the first wish night (S6 filled and saved), so later wish
nights skip S6. All input is real clicks and typing, and Math.random is seeded per call site.
- Pass A: fast virtual clock (performance.now, Date, timer delays and rAF timestamps run k times faster;
  real browser frames; CSS animations sped up with CDP Animation.setPlaybackRate). L06 stand-in for Three.js.
- Pass B: CPU 4x (Emulation.setCPUThrottlingRate), Three.js blocked (2D path), dpr 2. Real time (k=1) inside
  the frame windows: s5 dust (heavy), s7 flip, s8 tunnel (45-65% of the journey), rounds 1 and 3.
- Rest point: home, 2 s of app time after arrival. Then 1 s real time for rAF rate, then a forced GC
  (HeapProfiler.collectGarbage x4), then the weak counts, then Runtime.queryObjects(HTMLElement) for detached
  elements (object group released every night).

## Measured (per night, tables in report.txt)
- Listeners on window/document, by type and owning script label (the outermost non-core stack frame; "via"
  names the core helper). Listeners on detached nodes and on other targets. Harness and Playwright listeners
  are excluded.
- Pending timeouts, intervals, rAF pending and callbacks/s at rest, running document.getAnimations().
- Canvases in the DOM, contexts alive after GC (attached / detached), WebGL made/lost, stand-in objects
  made vs disposed.
- DOM element count, detached HTMLElements grouped by detached root, JS heap after GC.
- Object URLs outstanding, Audio made/alive, live Mutation/Resize/IntersectionObservers.
- localStorage size and journal (+1 per night, matching type, no duplicates); session blank at S4 (newNight).
- Console errors/warnings, pageerrors, Gate0.debug.snapshot() errors; frame windows and long tasks (pass B).
- Finding rule: night 12 minus night 2 > max(floor, 2x residual SD of a linear fit over nights 2..12), and
  the slope is positive. Floor: 1 for counts, 20 for element counts, 20/s for rAF rate, 1 MB for heap.
  Journal/localStorage growth is expected and checked separately.

## Seeded-leak proof (check.py)
- seed-listener: the screens/s4.js mount adds a window "orientationchange" listener and never removes it.
  Reported: `listeners on window: orientationchange | screens/s4.js` 1,2,3,4,5, owner src/screens/s4.js. It
  also shows the consequence: the s4 section is retained through the closure (detached elements 7/night).
- seed-canvas: the screens/s9.js mount leaves one canvas in the frame and keeps a second, detached one in a
  closure array. Reported: `canvas in DOM: .l30-seed-left` 1..5, and `canvas context: 2d detached |
  screens/s9.js` grows after GC (with the retained s9 section), owner src/screens/s9.js.
- Clean A and B: neither is reported. Zero findings of any kind.

## Ranked real findings (clean page; numbers from run 1, run 2 in brackets)
No count grows from night 2 to night 12 in either pass: listeners 7 window / 20 document, timers 0-1,
intervals 0, one rAF loop (core/fx.js starfield, about 60/s), animations 0, canvases 1-2, contexts 2-4,
observers 1, object URLs 0, Audio 0, DOM 48-49 elements. Journal 1..12, one entry per night, matching night
type; session blank at every S4; no console errors; snapshot errors 0. Ranked by user impact:
1. Long tasks 200-350 ms on s9 with CPU 4x: 15 in 12 nights (about one per night) in pass B (281, 342, 301,
   319 ms ...). Owner src/screens/s9.js (arrival build / card render). Two more on s4 (230, 269 ms). [run 2: 13 over 200 ms, mostly s9 235-263 ms, one 242 ms on s5 at the dust start]
2. s5 dust start: one frame at 167-183 ms with CPU 4x on each heavy night (script 139-157 ms inside the
   screens/s5.js rAF callback, likely the jamo split/sample at SC.dust). Owner src/screens/s5.js. [run 2: max frame 233 ms]
3. s8 tunnel frame cost with CPU 4x: average frame 40-50 ms (about 20-25 fps), max 67-117 ms, with only
   1.4-2.4 ms of script per frame, so the cost is canvas paint at dpr 2. Owner src/screens/s8.js (2D path). [run 2: avg 34-42 ms, max 67-84 ms]
4. s7 flip with CPU 4x: average 36-48 ms, max 83-133 ms, s7 callback up to 80 ms on the first flip frame.
   Owner src/screens/s7.js. [run 2: avg 28-33 ms, max 67-83 ms]
5. JS heap after GC creeps up: A 3.2 -> 3.8 MB, B 3.4 -> 3.9 MB [run 2 the same] (about +0.05 MB/night, under the 1 MB noise
   floor, so not a finding). Watch item; source not identified (bounded logs and the growing journal are
   likely contributors).
6. Bounded lingering (not growing, one screen's worth): the last s9 section (10 elements, 2 card canvases
   from screens/s9.js:199, one click listener) stays reachable until the next s9 mounts (pass B). The s6
   section from night 4 stays reachable (4 elements, click listener via screens/s6.js:113). s7 keeps one
   grain-tile canvas cached by design (s7.js:55). profile.js adds 3 document listeners once at load (IIFE,
   not per visit). In pass A, one 3000 ms ui.later timer from screens/s9.js is still pending 2 s into home
   (it fires into a dead scope, so it is harmless).
7. Stand-in: one WebGLRenderer, BufferGeometry and ShaderMaterial (the shared starfield) are never disposed,
   constant by design. s5 3D dust geometry/material is built on each heavy night and disposed each time.

## Not tested
- Real Three.js and WebGL. The stand-in has no Mesh, Group, Sprite, LineSegments or CanvasTexture, so s7 and
  s8 took their 2D/CSS paths in both passes. WebGL contexts made = 0. Only fx and s5 3D disposal is covered.
- Audio and pictures: the manifest is empty, so no Audio elements or image slots were made. Object URLs: the
  s9 save/share paths that create them were not tapped (0 created).
- Reduced motion, page hide/return mid-night, a real phone GPU. The CPU-4x frame numbers come from a
  headless SwiftShader compositor at dpr 2, so compare them with each other, not with a phone.
- A full heap snapshot (queryObjects of HTMLElement is used instead). Detached nodes that are not
  HTMLElements (text nodes, SVG) are not counted.

## Timing
Run 1: A 197 s, seed-listener 82 s, seed-canvas 82 s, B 403 s = 764 s (over 720 s; archived in loop/L30/run1/).
Final run 2 (A k=12; B k=8 outside the windows; seeds 4 nights): A 176 s + seed-listener 60 s + seed-canvas 60 s
+ B 338 s = 634 s. Each pass ran under its own flock and is resumable (a pass with a complete JSON is skipped).
Seeded checks in run 2: orientationchange values 1,2,3,4 (s4.js); .l30-seed-left 1,2,3,4; s9 detached
contexts 2,4,6,8. Clean A and B: 0 findings each; journal 1..12; session reset ok.

## Follow-ups (one line each)
- s9: split the 250-350 ms arrival task under CPU 4x (src/screens/s9.js).
- s5: spread the dust-start sampling over frames (src/screens/s5.js).
- s8 2D tunnel: paint cost at dpr 2 holds about 20-25 fps under CPU 4x (src/screens/s8.js).
- Endurance runner could cover real Three.js once it is reachable, and the s9 save/share object URLs.
