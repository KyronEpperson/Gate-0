# Gate 0: instructions for Claude

Gate 0 is Valerie's nightly bedtime-ritual web app (brand: Moonbrew Studio). Valerie owns the idea, the
wording and the look. Kii is the engineer. You are helping one of them. Read this file fully before any work.

## Who decides what
- **Valerie decides:** every word on screen, the order of screens, colours, art, sound, what ships.
- **Kii decides:** architecture, tests, which model does which task.
- **You never decide** wording, screen order or look. If her handoff is silent, make the smallest sensible
  choice and add one line to `QUESTIONS.md`, phrased so she can answer in a line.

## Her rules (these override everything else in this repo)
1. Korean only. Her wording is used character for character, from `src/core/copy.js`. Never retype,
   reword, add or drop copy. `python3 test/copy_check.py` must pass.
2. Screen order is fixed: S1 monologue (plain navy and stars, "건너뛰기" always visible) → S2 greeting
   → S3 GATE 0 TERMINAL → S4 night choice (평범한 밤 / 기대되는 밤 / 무거운 밤 / 간절한 밤) → S5 mind input
   → S6 Future Self (first visit, or wish night with no profile) → S7 ride card → S8 wormhole
   → S9 six arrival steps → home. Plus My Universe and the profile. The app always opens on S1.
3. Only these colours (plus black or white with alpha): `#1B1A3A #26254D #C9B6E4 #F4C95D #FBF9F6`.
4. Mood: night, hand-drawn, old SF illustration, small lights, paper. Never a slick 3D app.
5. Illustrations are her uploaded files only, placed through image slots. Never draw scenery in code and
   never put text inside an image. Text over a picture sits on a 40–60% black layer.
6. Not now (do not build, even if asked casually): AI-written text, login, payments, push notifications,
   life chapters, multiple future selves, a native app. If she asks for one, confirm she means to change
   the plan, then record it in `QUESTIONS.md` before building.
7. Mobile web app opened by link, no login, data in the browser (localStorage), morning email through
   Mailchimp. No server.

Her full handoff is the authority. If `docs/handoff.txt` exists, read it; if it does not, ask her for it
before changing any screen's content.

## How the code is laid out
Plain HTML, CSS and JavaScript. No framework, no bundler, no npm. Read `ARCHITECTURE.md` for the contract.
- `src/core/` shared core (`Gate0` global, copy, effects, tokens). `src/screens/<id>.js|.css` one pair per screen.
- `assets/manifest.json` image and sound slots (empty until she supplies files).
- `build.py` builds one page: `python3 build.py --out <file>` (`--min` for the published build).
- `test/` all checks. `loop/` the improvement log (`loop/iterations.md`) and per-change evidence.
- `QUESTIONS.md` open questions for Valerie. `docs/mailchimp_setup.md` email setup steps.

## Before you say a change is done
1. `node --check` on each JS file you touched.
2. `python3 test/copy_check.py`
3. `bash test/run_all.sh --quick` (copy, syntax, full night flow). Before merging to `main`: `bash test/run_all.sh`.
4. `python3 test/smoke_walk.py <built page>`: all four nights must reach S5.
5. Say plainly what you did not test. Real phones, real Three.js, real fonts, the share sheet and real
   Mailchimp have never been tested here; do not claim them.

## Git rules
- `main` only holds work that passed the full suite. Work on a branch and open a pull request.
- One improvement loop at a time. Check `loop/iterations.md` for the current count before starting.
- Never commit secrets. The Mailchimp API key never goes in this repo or the page.

## If Valerie is the one talking to you
- Speak plainly, no jargon. Show her the result (a built page or screenshot), not the code.
- When she gives a file (picture or sound): put it in `assets/`, add it to `assets/manifest.json`, build,
  and show her each screen that uses it. Check text stays readable over it.
- When she changes wording: change `src/core/copy.js` only, run the copy check (it compares against the
  handoff, so the handoff text must be updated to match first), and show her the screen.
- When she answers something in `QUESTIONS.md`: record the answer next to the question, then act on it.
- Anything that changes architecture, tests or the loop: tell her it is Kii's call and leave a note for him.

## If Kii is the one talking to you
Use `prompts/conductor.md`: you plan and review, workers on cheaper models do the edits, and nothing
counts until the full suite passes.
