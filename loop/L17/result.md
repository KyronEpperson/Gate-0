# L17 result: PASS

## Change
Files: src/screens/s9.js, src/screens/s9.css, test/arrival/index.html. Earlier versions are kept in loop/L17/s9.before.js/.css and arrival_index.before.html.

**Hold while hidden.** Every visible beat now uses core `ui.later(fn, ms, {pausable:true})`, with the same numbers as before:
- the step transition (700)
- each "계속" (cont)
- the tools row (2200)
- the arrival line's second part (1400, counted from is-in)
- the "홈으로" button after the closing reveal (1400; the reveal itself was already pausable in core)
- the 8 s mail timeout

The core cannot hold two things, so s9 holds them itself, on the core's own signals (hide: visibilitychange→hidden, pagehide, freeze; return: visible, pageshow, focus, resume):
- **Running CSS transitions** are paused with `root.getAnimations({subtree:true})` and played again on return. This covers the step fades, the arrival line's per-part transition-delay, the backdrop fade, the button fades and the closing line fades. A `.s9-held` class is the fallback for CSS animations.
- **Visual changes that fall due while away** wait for the return. These are the double-rAF `is-in` and the mail result.
- A trusted pointerdown or keydown while away sends the core's return signal (window focus), as s7 does.

**Not delayed by hiding.** The 400 ms card pre-render and the journal update both stay on the wall clock. The journal update now runs on its own plain 700 ms timer, at the same moment as before.

**Mail.** Only the timeout clock pauses. A real reply that comes while hidden wins the race, its words are shown on return, and "계속" appears 900 shown ms later.

**Screen readers.**
- The stage is no longer `aria-live`. Instead, s9 has its own visually hidden region (`.s9-sr`, polite, additions only), emptied at each step. It receives each step's words once, in reading order, when the step visibly comes in:
  - arrival: sentence 1 at is-in, sentence 2 at +1400
  - label, then the text (for step 3, also the signature)
  - for step 5: the label, then the consent notice
- Controls are never announced.
- Parts not yet shown are kept out of the reading order:
  - "계속" and tools rows have `aria-hidden` and `inert` until they appear.
  - The arrival line is `aria-hidden` until it is whole. This also means the core's entry "first line" finds nothing, so it logs `enter-none` and does not say the line a second time.
- Closing lines: these are `.g0-line` reveals. Now that the stage is not live, the core says each one once as it appears.
- The ✦ ornament is `aria-hidden`.

**Repeat input.** The existing disabled-guards were already correct, and I kept them. I added:
- a per-step once-guard, and `show(i)` ignoring any step already reached
- a guard so "홈으로" goes home once
- the mail result no longer adds a "계속" if she already pressed 건너뛰기

**Harness (test/arrival/index.html).**
- The shell markup now matches the current shell.html: no aria-live on the screens container, plus the core announcer.
- New fixture `mail=manual`: the reply comes only when the test calls `Gate0.mailReply({status})`.
- Test hook: `section.__s9`.

No wording, step order or visible timing changed. CSS added: `.s9-sr` and `.s9-held` only.

## Evidence
- `node --check src/screens/s9.js` OK.
- `python3 test/copy_check.py` OK.
- Build: loop/L17/index.html.
- `flock /tmp/gate0.lock python3 loop/L17/check.py`: **223 checks, 0 failed**, 28 hide cases (check_output.txt, check_results.json). Setup:
  - Playwright `page.clock` installed and paused.
  - Each hide is 30 s of clock plus 400 ms of real time.
  - The hide mechanism is rotated: vis, pagehide/pageshow, blur+hidden/focus-only, freeze/resume, and touch-only.
  - **A. Hold.** 16 normal and 12 reduced-motion cases, covering all 6 steps, with 2–3 moments each: mid-transition, and before tools / cont / closing line 2 / "홈으로".
    - In all 28 cases, nothing appears or is announced while hidden, and every running transition is paused and does not move.
    - Shown-time offsets equal the no-hide baseline for the hidden step and the next one (timer beats within 3 ms, frame-tied beats within 40 ms).
    - Normal baseline (ms from the tap):
      - step 1 (from mount): whole line at is-in+1400, cont 4000
      - step 2: build 700, tools 2900, cont 3300
      - step 3: cont 3100
      - step 4: cont 2500
      - step 5: note at submit, cont +900
      - step 6: closing lines 701 and 3301, "홈으로" 5601
    - Reduced motion: all of these halved, matching.
    - While hidden, the journal is still updated at wall-clock 700 (affirmation and action cases), and the card pre-render still runs at 400 (step 2 hide@800).
  - **B. Mail.**
    - Reply at 1000 with no hide: note at 1000, cont at 1900.
    - No reply (vis / freeze / blur): "준비 중" at exactly 8000 shown ms, cont at 8900.
    - Reply while hidden (sent via vis, error via page, sent via touch): nothing shown while hidden; on return the note comes 0 ms after return with the reply's own words, and cont 900 ms later.
  - **C. Announcements**, in normal and reduced motion:
    - Steps 1–4 and 6: each text once, in order — [sentence 1, sentence 2], [label, affirmation], [label, letter], [label, action], [closing, foreshadow] (closing lines via the core announcer, line by line).
    - Step 5: label then notice, plus the status note once.
    - No control text is ever announced and no text is announced twice.
    - Core entry gives `enter-none`.
    - aria state is right before and after rows appear.
  - **D. Repeat input**, all once:
    - double click on "계속" at each step
    - double click on 받기 plus two more submits: 1 mail call
    - double click on 건너뛰기
    - double click on "홈으로", and Enter twice on it: `go('home')` called once
    - Enter, Enter, Space on "계속"
    - 건너뛰기 pressed during a pending reply, then the reply arrives
- **The check catches the old s9.** `--before` (loop/L17/harness_before.html with s9.before.*) gives **219 checks, 125 failed** (check_before_output.txt):
  - 26 of 28 hide cases had something appear or be announced while hidden.
  - 27 cases had transitions still running.
  - 24 cases had offsets that did not match the baseline.
  - All 6 mail-while-hidden cases failed.
  - Every announcement check failed: whole steps were read including "계속" and the tool buttons, and the closing was read twice.
  - The repeat checks pass on the old code too, so those guards were kept rather than fixed.
  - The "card pre-render" fail on the old code is only the missing `__s9` hook.
- `flock /tmp/gate0.lock python3 test/arrival/run.py`: **265/265** (arrival_run.txt).
- `loop/L11/check.py`: **79/79** (l11_check.txt).
- Screenshots:
  - s9_step2_held_390.png: step 2 held while hidden.
  - s9_step2_after_return_390.png: tools fading in about 1.2 s of shown time after return.

## Not exercised
- No real device, iOS Safari, real tab hiding or bfcache. Hiding was simulated with signals plus a paused clock, as in L09/L13.
- No real screen reader. "Announced" means text added to aria-live / role=status regions and the core announcer. A blur on its own is not a hide (it is not one in the core either, and the page is still visible); the blur case is blur+hidden, with return by focus only.
- No `getAnimations` fallback path (the `.s9-held` class only pauses CSS animations; s9 has none).
- full_flow, run_all and L12's check were not run. The L12 tab-order walk may now see no "계속" Tab stop on s9 until the button appears.

## Follow-ups / requests
- **Records owner (src/core/mail-config.js):** its own 8 s give-up is a plain setTimeout. With real Mailchimp settings, a phone locked during sending could resolve at that layer while hidden. s9 honours whatever it resolves to. Should the network layer keep the wall clock?
- **Core:** expose the away state, or a hold helper for CSS transitions. s5, s7 and s9 each now repeat the same `getAnimations` hold.
- **s9 (later):** after a tap on "계속", focus falls to the body when the old step is removed. Focus could move to the new step for keyboard users.
- **Screen readers:** the step words appear twice in browse mode, once visible and once in `.s9-sr` (one step at most, emptied at each step), the same as the core announcer.
