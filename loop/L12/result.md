# L12 result: PASS

## What changed
- `src/core/shell.html`: `aria-live="polite"` removed from `[data-g0-screens]`. Added one visually hidden announcer
  `<p class="g0-sr" data-g0-announce aria-live="polite" aria-atomic="true">` inside a frame layer
  (`.g0-layer.g0-announce`) after the screens container (not inside it, so `section:last-child` selectors still work).
- `src/core/core.js` (new "accessibility (L12)" block + 3 hooks in `goInner`):
  - On every screen change, right after mount: focus moves (`preventScroll`, `focusVisible:false`) to the screen's
    heading (h1-h3/[role=heading]) or, with none, the section. tabindex=-1 is added only while it holds focus (removed
    on blur unless the window lost focus), so a tap never focuses it. No focus move on boot (s1) and none when
    the new screen already holds focus or a text field outside a leaving screen is focused. A screen's own later
    focus (s5 categories 50 ms, s6 fields 60 ms) wins because the core moves only once, at mount.
  - Spoken once per change: a focused heading speaks for itself (live region says nothing). Otherwise, 250 ms after
    mount, the live region says the heading text, or else the first on-screen line (labelled picture, paragraph,
    shown line, label), never a control, a pending line, hidden text or anything inside a screen's own aria-live.
    Same-text repeats work (cleared, then set 60 ms later). Cleared on every screen change.
  - Revealed lines (`.g0-line` g0-pending -> g0-shown, outside any screen-owned live region): aria-hidden while
    pending, said once each when shown (MutationObserver, disconnected on leave). S1 is therefore read line by
    line, never all at once, never twice.
  - Leaving screen: already `inert` + `aria-hidden`; added a fallback (tabindex=-1 on its focusables) where `inert`
    is unsupported.
  - Focus ring: Tab/Shift+Tab always keep `:focus-visible`. Focus arriving any other way while the last input was a
    tap/click/nothing gets `data-g0-quiet` (no outline) until blur; after a key press it is left to `:focus-visible`.
  - `Gate0._a11y = {log, firstLine}` for tests. Everything guarded for a bare window.
- `src/core/core.css`: `[data-g0-focus]` and `[data-g0-quiet]` focus without outline; `.g0-sr` gets the full
  clip pattern (margin -1px, clip-path).
- New: `loop/L12/check.py`, `walk.json`, logs, `shots/`, `*.before` copies, `index_before.html`.

## Evidence
- `node --check src/core/core.js` OK. `node test/records/mail_test.js` ALL PASSED. `node test/core/timers_test.js`
  281 passed, 0 failed.
- `loop/L12/check.py`: **508 passed, 0 failed** (`check_output.txt`). Against the pre-L12 core: exit 1
  (`check_against_before.log`).
- `flock … test/core/run_core.py`: every case PASS, no FAIL (`run_core.log`).
- `flock … test/entrance/run_all.py`: exit 0. All 8 app cases have 0 errors, `foreign_visible_elements_over_s1 = []`,
  only s1 mounted, skip shown on the first frame, monologue pacing OK, never two screens, handoff OK, first frame
  99.5 % exact #1B1A3A. Copy 159/159, no mismatches (`entrance_run_all.log`).
- `python3 test/copy_check.py`: OK.

## Keyboard walk (real Tab/Shift+Tab/Enter/Space/typing, 4 nights, each from a fresh load; walk.json)
| screen | focus after it appears | tab order (Tab from there) | live region said |
|---|---|---|---|
| s1 (boot) | body (not moved) | 건너뛰기 → body → 건너뛰기 | night 1: the 10 monologue lines, once each, in order; nights 2-4 (skipped): nothing |
| s2 | s2 section | 입장하기 → body | the greeting shown (e.g. "어서 오세요. 오늘 밤도 문이 열렸어요.") |
| s3 | s3 section | before the door: nothing (body); once ready: 문 열기 → body | "GATE 0 TERMINAL" (the sign's label) |
| s4 | h1 "오늘 밤은 어떤 여행인가요?" | 4 night cards → body | nothing (the focused heading speaks) |
| s5 plain/hopeful | s5 section | nothing (short beat, goes on by itself) | "평범한 밤" / "기대되는 밤" |
| s5 heavy | h1 (s5-title) | textarea → 내려놓기 → body | nothing on entry; after 내려놓기 her two lines, once each |
| s5 wish | first category "사랑" (s5's own focus wins) | 커리어 → 나 자신 → 기타 → body → 사랑 | "간절한 밤"; after sending, her wish line once |
| s6 (nights 1, 4) | textarea q1 (s6's own focus wins) | 다음 → 건너뛰기 → body → textarea | "미래의 나" |
| s7 | s7 section | card [role=button] → body; after the flip: body → 탑승하기 | nothing (its lead sits in s7's own live region) |
| s8 | s8 section | nothing | nothing (s8's own live region) |
| s9 | s9 section | per step: 계속 / 카드 저장·공유, 배경화면 받기, 계속 / checkbox, 계속 / email, 받기, 건너뛰기 / 홈으로 | nothing from core (s9's own live stage) |
| home | home section | 오늘 밤의 여행 → 나의 여정 기록 → 미래의 나 → body | "Gate 0" |
Shift+Tab from the last stop always went back one stop or to body. No tab stop was ever outside the current
screen; every leaving screen was inert + aria-hidden; no scroll (page and section scrollTop 0); no pending line
visible to screen readers. Every announcement was text on the screen at that moment.
- Core focus moves: 0 outlines (night 4: 9 moves, 0 with focus-visible). Pointer pass (mouse only, plain night and
  wish to categories): 12+ focus events, 0 outlines (s6 textarea and s5 category focus included).
- No-steal: a text field typed in during home → (universe/profile) kept focus.

## Not exercised
- Real screen readers (VoiceOver/TalkBack/NVDA): speech order is inferred from focus + live-region DOM changes.
- Real touch devices; `inert`-unsupported fallback path; Three.js (blocked). full_flow (lead).

## Follow-ups
- Ring choice for the lead: after a key press, a screen's own focus (s5 first category, s7 board) shows the
  `:focus-visible` ring; after a tap it shows none. The core's heading/section moves never ring. If even the
  keyboard case must be ring-free, drop the `keyMode` test in core.js focusin (one line).
- s5 wish: choosing a category re-renders and removes the focused button, so focus falls to body (s5 owner:
  focus the textarea or title after buildWrite).
- s6: after 저장하기 the card step re-renders and focus falls to body (s6 owner).
- s7: lead text is inside s7's own aria-live, which is created with it, so it is probably never announced; the
  card's label carries it when tabbed to (L13 owner).
- s9: its stage aria-live gets every step's lines when they are appended (pending, all at once); class reveals are
  not announced (s9 owner).
- Entrance `shell_layers` now lists 5 frame layers (announcer added); the s1 checks are unaffected.
