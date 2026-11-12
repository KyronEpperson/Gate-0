# L02 result

Status: PASS

## What changed
- `src/core/core.js`
  - Error record: `record()` keeps the last 20 errors `{message, screen, kind, at}`; `report()` now records
    (and still logs with console.error as before). `window` `error` (script errors only, not resource loads)
    and `unhandledrejection` listeners record quietly; nothing ever alerts.
  - Navigation safety net in `Gate0.go` (public signature unchanged):
    - throwing `unmount`: recorded, navigation continues (old screen still fades and is removed).
    - throwing `mount`: the screen's unmount is tried, its timers/cleanups dropped, the core placeholder
      (id, "…", continue "→" which calls `Gate0.next()`) replaces it.
    - `mount` returning a promise that rejects: recorded; if the screen has no control, the placeholder's
      continue box is added (`.g0-wayout`).
    - watchdog ~3 s after `go`: if the next screen is not mounted yet, the stuck leaving screen is removed
      and the next screen is mounted at once; if it mounted, errors were recorded since `go`, and it shows
      no text and no control, the continue box is added.
    - `go` itself throwing: last-resort `rescue()` clears the container and mounts the placeholder.
    - `Gate0.next()`: a failing flow lookup goes home.
  - Effects guard, applied once at boot after fx.js has loaded (fx.js not edited): `fx.stars` never throws;
    `fx.three()` always resolves (null on throw/reject); `fx.canvas("gl")` that throws falls back to
    `fx.canvas("2d")`.
  - `#debug` overlay (hash only, toggles on `hashchange`) and `Gate0.debug.snapshot()`.
- `src/core/core.css`: `.g0-debug`, `.g0-debug__text`, `.g0-debug__copy`, `.g0-wayout`. Tokens and black
  alpha only; top-left; the box is `pointer-events:none`, only "copy" (48px target) takes taps.
- `loop/L02/check.py` (prompt check), `loop/L02/page.html`, `loop/L02/index.html` (own build), screenshots.

## Contract addition (for ARCHITECTURE.md section 4)
```
Gate0.debug.snapshot()   -> { screen, sinceMountMs, starfield ("2d"|"gl"|null from fx.mode()), three (bool:
                            window.THREE exists), viewport:{width,height}, dpr, reducedMotion (bool),
                            errors: last 3 [{message, screen}] }
Opening the page with location.hash "#debug" shows the same data in a small top-left overlay with "copy".
Navigation never strands the user: a throwing mount/unmount, a rejected async mount (mount may return a
promise), or a screen not mounted ~3 s after Gate0.go falls back to the screen or the core placeholder's
continue control; errors are recorded, never alerted.
```

## Evidence
- `node --check src/core/core.js`: OK.
- `python3 loop/L02/check.py`: 36 passed, 0 failed. Cases A sync mount throw, B unmount throw, C async
  rejection, D watchdog (old screen fade injected at 60 s; home mounted at ~3.3 s, one section left),
  E 3D path (fake THREE whose WebGLRenderer throws fired as the CDN load: starfield stays "2d",
  `fx.canvas("gl")` does not throw, a 3D-awaiting mount that throws gets a way on, real s8 still advances
  to s9), F window error + rejection recorded with no dialogs, G overlay (absent without hash, fields,
  copy selects text, overlaps no control on s1 s4 s5 home universe profile, colours are tokens/alpha,
  reduced motion reported). Every failure case ends on home with real content.
- `python3 test/copy_check.py`: OK, every string occurs in the handoff.
- `flock /tmp/gate0.lock python3 test/full_flow.py`: `[blocked] PASS: 0 failure(s), 0 script error(s)` and
  `[reduced] PASS: 0 failure(s), 0 script error(s)`, gaps none, max screens visible at once 1 (log:
  `loop/L02/full_flow.log`).
- Screenshots: `loop/L02/debug_s1.png`, `loop/L02/debug_s4_error.png`.

## Not exercised
- Real Three.js (CDN blocked); the 3D failure path used a fake `THREE` object. No real WebGL context loss.
- Clipboard write (headless has no clipboard permission); the copy control was verified to select the text.
- Real phones / safe-area insets.

## Follow-ups
- The overlay sits over the top of S4's title text (no control covered); fine for a diagnostic.
- The diagnostic labels and "copy" are English developer text, not her wording; lead may want a line in
  QUESTIONS.md noting it is debug-only.
- fx.js could own its own guards; core wraps it at boot for now.

## L02b (bare-window guard)
Status: PASS pending lead's full_flow run (lock was busy for over 3 minutes).
- `src/core/core.js`: every load-time event hookup goes through guarded `on()`/`off()` helpers (window
  error/unhandledrejection/hashchange, document gesture listeners, visibilitychange in pausable timers,
  DOMContentLoaded). `matchMedia` is wrapped in try/catch, `location` is checked before reading `hash`,
  and `document` is read through `doc`, which is null-safe. Behaviour in a browser is unchanged.
- Evidence: `node --check` OK; `node test/records/mail_test.js` ALL PASSED; core loads in a bare window
  (no addEventListener, no location, document without listeners) and `ui.later` plus pausable timers
  fire; `loop/L02/check.py` 36 passed, 0 failed; `copy_check.py` OK.
- Mistaken publish of this file: page titled "result" at https://claude.ai/artifact/Y1EiNQwBQFEjSp3Qvs19Kn
  (private); the owner should delete it.
