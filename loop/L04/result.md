# L04 result: PASS

## Change
`src/core/fx.js`: the 3D starfield has a single, one-way fallback for the whole session.

- `off3d(reason)` runs once. It drops the starfield to 2D immediately: the 2D layer is redrawn and shown without the 1.6 s cross-fade. It also removes and disposes the GL canvas.
- The reason is stored in `Gate0.debug.fx3d` (`{state, reason, revision, at}`) and in the new `Gate0.fx.status()`, and logged with one `console.warn("[Gate0 fx] 3D off ...")`.
- Things that trigger `off3d`:
  - script 404, error or block (the tag is watched from the moment fx.js runs)
  - THREE missing after load
  - load slower than 4000 ms (previously 8 s, and a late load used to upgrade anyway; now ignored)
  - the `WebGLRenderer` constructor throwing
  - a shader compile or link failure, found after a render through `info.programs[].diagnostics.runnable` or `LINK_STATUS`, because r128 only logs it
  - `webglcontextlost` (a later restore stays 2D)
  - any exception while building, resizing, posing or rendering
- The upgrade to 3D happens only after one clean frame, so the 2D stars never fade out in favour of an empty canvas.
- After a failure:
  - `fx.three()` resolves null.
  - `fx.canvas("gl")` has `.gl === false` and `render()` returns false.
  - Direct leases are refused.
  - A lease that is live when 3D fails gets false from `render()`, and its canvas is removed on release.
- Taking a direct lease now snaps to 2D instead of cross-fading through an empty sky.
- Public `fx` calls are wrapped so they never throw into a screen.
- The shader attribute `color` is renamed `aColor` (defensive: r128 declares `color` itself when `vertexColors` is on).

## Evidence
- `node --check src/core/fx.js`: OK.
- `python3 loop/L04/check.py`: **11/11 cases pass** (output in `loop/L04/check_output.txt`). The cases are healthy, healthy-reduced, script-404, script-blocked, script-error, slow-load (THREE arrives at 6 s and is ignored), no-webgl, shader-fail, context-lost (and restored), loop-throw and lost-during-lease.
  - Minimum on-screen starfield is 1.00 in every case. It is sampled every 50 ms as layer opacity × lit pixels, and the check fails below 0.5.
  - Each failure case ends in mode 2d with the expected reason and exactly one warning, and never returns to gl.
- THREE members touched (recorded with a Proxy): every one is in the r128-checked list. `compile` is allowed but not exercised.
- `python3 test/copy_check.py`: OK.
- `flock /tmp/gate0.lock python3 test/full_flow.py`: `[blocked] PASS: 0 failure(s), 0 script error(s)` and `[reduced] PASS: 0 failure(s), 0 script error(s)` (`loop/L04/full_flow.log`).
- Screenshot `loop/L04/shot_shader-fail.png`: the 2D stars after a shader failure. `shot_healthy.png` shows the stand-in's square dots, not real Three.js.
- Audit tables: `loop/L04/audit.md`, part A for fx.js and part B for s5, s7 and s8.

## Not exercised
- Real Three.js r128 never ran. Every 3D path ran against `loop/L04/three_stub.js`, a stand-in that copies r128's API surface and its failure behaviour as I understand it.
- The r128 source could not be read. GitHub raw and API, unpkg and jsdelivr are blocked here, and the request to attach the repo was declined. The audit uses the Migration Guide and release notes; rows marked *(from memory)* are unverified.
- `renderer.compile` path (an upgrade while a lease is active) was not run. Screens s5, s7 and s8 were not driven with the stand-in.

## Follow-ups
- s5: when `cv.gl` is false it builds its own `WebGLRenderer`. That breaks the one-renderer rule, and the constructor always throws on a canvas that already has a 2D context. It should go straight to 2D.
- s5: it ignores `canvas.render()` returning false, so after a mid-effect 3D failure the gold dust stops. It should switch to 2D, as s7 and s8 do.
- s7 and s8: the light and colour maths depend on r128 defaults (legacy lights, no sRGB output). Re-check if the CDN pin moves past r151 or r155.
- `fx.three()` now resolves null for the rest of the session after any failure, which is a contract change. ARCHITECTURE section 4 could say so.
