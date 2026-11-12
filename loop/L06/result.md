# L06 result: PASS

## Change
Only `src/screens/s5.js` changed (`s5.css` is untouched). The previous version is saved as `loop/L06/s5.before.js`.

- **No private renderer.** `setupGl` no longer builds a `WebGLRenderer`. It uses 3D only when the fx canvas has `render()` and `.gl` is true, and the shared renderer is not lent (`Gate0.fx.lent()`). Otherwise the dust is 2D from its first frame.
- **No 3D canvas when lent.** If the shared renderer is lent, `release` does not ask for a "gl" canvas at all.
- **Switch on failure.** `drawGl` returns false when `render()` returns false, when an exception is thrown, or when the renderer has been lent since. The effect then calls `to2d(reason)` once and for good, and in that same frame it:
  - disposes the geometry and material
  - releases the GL overlay, which still holds the last 3D frame, so no frozen dust is left on screen
  - draws the dust in 2D
- **Particle state carries over.** Both renderers already shared one simulation (`px/py/pz`, `vx/vy/vz`, `alpha`), so the particles keep their positions, velocities and fade, and the timeline `t` keeps running.
- **No jump at the switch.** The 2D projection now uses the GL camera distance after a switch, so particles do not move when the renderer changes.
- **Build errors handled.** An exception while building the 3D scene also ends in `to2d`.
- **Lines unaffected.** The two closing lines are driven by the timeline (`lines` at 2.4 s), not by drawing, so they appear and the screen moves on in every case.
- **New debug record.** `Gate0.debug.s5dust = {dust: "gl"|"2d", reason, at, t}`. Each switch logs one `console.warn("[s5] gold dust continues in 2D: <reason>")`.
- **Unchanged:** the wish star (always 2D) and reduced motion.

## Evidence
- `node --check src/screens/s5.js` and `node --check loop/L06/three_raster.js`: OK.
- `python3 loop/L06/check.py`: **103 checks, 0 failed** (`loop/L06/check_output.txt`).
  - "Lit" means pixels with alpha > 20, counted at full resolution.
  - The scatter is the span from dust start to the last lit frame, measured on the healthy run: 1.05 to 5.30 s.
  - Ratio is lit pixels after the switch divided by lit pixels before it. False-90 compares pixels with any alpha, because dust that late is nearly faded.

  | case | switch t (s) | before (3D overlay) | after (2D canvas, +2 frames) | ratio |
  |---|---|---|---|---|
  | false-10 | 1.499 | 4516 | 5960 | 1.32 |
  | false-50 | 3.199 | 2782 | 2792 | 1.00 |
  | false-90 | 4.899 | 575 | 517 | 0.90 |
  | lost-50 (context lost, so `render()` returns false) | 3.216 | 2939 | 2637 | 0.90 |
  | throw-render-50 | 3.249 | 2602 | 2370 | 0.91 |

  - **Dust in 2D from the start.** Lit pixels on the 2D canvas mid-flight (t = 2.3 s): blocked 4052, nowebgl 4935, dead-before-submit 4856, lent 4677, throw-build 4359. In each of these, s5 never rendered through 3D (dust render calls: 0).
  - **Every heavy case:**
    - The GL overlay is gone right after the switch.
    - The timeline carries on: 0.02 to 0.07 s between the "before" and "after" readings, and it never restarts.
    - No frame between t = 1.35 and 3.8 s is without dust. That is 116 to 141 traced frames per case, with a minimum of 173 lit pixels on the downsampled probe.
    - Both lines appear, in order, and `next()` is called exactly once.
    - Exactly one `WebGLRenderer` is constructed (by fx), or none when three.js is blocked.
    - No script errors.
  - **wish-3d:** one 2D canvas and no GL overlay. The star sits at the top (max alpha 252), her line shows, the screen moves on, and there are 0 dust renders through 3D.
  - **reduced-3d:** no effect canvas, both lines shown.
- **The check catches the old behaviour.** The same check run against the old s5 (`loop/L06/index_before.html`) gives 7 failures out of 44 (`check_before_output.txt`):
  - false-50: the frozen 3D frame stays on screen and the 2D canvas has 0 lit pixels.
  - throw-render-50: the exception escapes as a pageerror and the effect loop stops.
- `flock /tmp/gate0.lock python3 test/mind/run.py`: **126 checks, 0 failed** (`loop/L06/mind_run.txt`).
- `python3 test/copy_check.py`: OK.
- The build to `loop/L06/index.html` succeeded.
- Screenshots:
  - `shot_false-50_after.png`: 2D dust continuing behind line 1 after the switch.
  - `shot_false-10_after.png` and `shot_lent_mid.png`: the switch at 10 % and the lent case.
  - `shot_healthy-3d_mid.png` and `shot_wish-3d.png`. In these two, the square white dots are the stand-in's starfield, not real Three.js.

## Not exercised
- Real Three.js r128 and real WebGL drawing never ran. Every 3D frame came from `loop/L06/three_raster.js`, a stand-in that draws s5's dust with a 2D context using the same camera projection. The before/after ratios therefore compare the stand-in's squares with the 2D dust. Real GL soft discs (`size*2.4`, feathered) will look somewhat different at the switch.
- Failures were injected by replacing the overlay's `render` or by calling the stand-in's context-loss hook. A real GPU reset was not tried.
- `test/full_flow.py` was not run (rule 4).

## Follow-ups
- After a switch, the 2D dust draws the larger particles as specks and the rest as squares, while real 3D draws soft discs, so the change in look on a real device needs checking by eye.
- ARCHITECTURE section 4 does not list `Gate0.fx.lent()` or `fx.status()`, which s5 now relies on (same as the L04 note).
- `test/mind/three-mock.js` lacks fx's r128 surface (`info.programs`, `getContext`); `loop/L06/three_raster.js` could replace it.
