# Gate 0 web app: plan and architecture (v1, 2026-11-12)

Authority: `/home/claude/gate0_handoff.txt` (Valerie's handoff). Screen order and wording come from it,
character for character. Nobody adds, drops or rewords her screens or copy. Where she is silent, make the
smallest sensible choice and list it in `QUESTIONS.md` (one line each, phrased so she can answer in a line).
Her deferred list (handoff section 12) is out of scope: no AI text, no login, no payments, no push, no
life chapters, no multiple future selves, no native app.

## 1. What we are building
A mobile-first static web app (PWA later), opened by link. No server. No login. Data in the browser.
Korean only. Flow: S1 monologue -> S2 greeting -> S3 GATE 0 TERMINAL -> S4 night choice -> S5 mind input
(by night) -> S6 Future Self (first visit, or wish night with no profile) -> S7 ride reveal -> S8 wormhole
-> S9 arrival sequence (6 steps) -> home. Plus My Universe (journal + monthly summary) and the Future Self
profile, both reachable from the home screen.

Stages (her section 11): 1 entrance, 2 core journey, 3 records and email, 4 images, sound, polish.
All stages are built in parallel by separate workers, then shown to her one stage at a time.

## 2. Shape of the code
Plain HTML, CSS and JavaScript. No framework, no bundler, no npm. Each file is a classic script (an IIFE
that uses the global `Gate0`); there are no `import` statements. `build.py` concatenates everything into
one page fragment, `dist/index.html`, in this order: title, font links, all CSS, markup shell, core JS,
screen JS, boot.

```
gate0_app/
  ARCHITECTURE.md   QUESTIONS.md   build.py
  src/core/   tokens.css  core.css  core.js  copy.js  fx.js  shell.html
  src/screens/<id>.js  <id>.css      (one pair per screen, owner listed in section 6)
  src/content/affirmations.js        (draft pools, section 6 of the handoff)
  assets/manifest.json               (image and audio slots; empty until she uploads files)
  test/                              (each worker's own harness and screenshots)
  dist/index.html                    (build output; never edited by hand)
```

`dist/index.html` is a fragment for publishing: no doctype, html, head or body tags; starts with
`<title>Gate 0</title>`; fonts from Google Fonts only; Three.js r128 from cdnjs
(`https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js`, global `THREE`) loaded async and
always optional; `height:100%` on html and body, never `100vh`; `color-scheme:dark`; no alert, confirm or
prompt.

## 3. Design rules (her section 3)
Tokens (only these colours, plus black/white alpha): `--bg:#1B1A3A; --card:#26254D; --text2:#C9B6E4;
--gold:#F4C95D; --cream:#FBF9F6`. Mood: night, hand-drawn, old SF illustration, small lights, analogue
paper. It must not look like a slick 3D app: motion is soft, grainy, starlit, never glossy.
Text: `word-break:keep-all`; text blocks max-width 85% of the screen; line-height 1.5; any text over an
image sits on a translucent dark layer (black 40 to 60%); text is always live text, never inside images.
Illustrations are her uploaded files, placed through image slots. Nobody draws scenery in code. With no
file in a slot, the screen shows the star background and text only.
Layout: designed at 380px wide; full-bleed on a phone; phone-shaped frame centred on desktop; touch
targets 44px or more; no horizontal scroll; side padding 16px or more.
Motion: respect `prefers-reduced-motion` (simple fades, no particles, no camera movement). Pause when the
page is hidden. One shared WebGL renderer; pixel ratio capped at 2; every Three.js effect has a 2D
fallback and nothing ever waits for Three.js to load.

## 4. The core contract (global `Gate0`)
Screens are written against this and never touch each other.

```
Gate0.screen(id, { mount(root, ctx), unmount() })   register a screen; root is an empty <section>
Gate0.go(id, params)        navigate; unmounts the current screen, clears its timers, mounts the next
Gate0.next()                go to the next screen in the flow for the current session (section 5)
Gate0.session               tonight: { night, wishCategory, text, ride, affirmation, futureNote,
                            action, actionAccepted, email }   (reset by Gate0.newNight())
Gate0.copy                  every string from the handoff, by key (see copy.js); screens take all handoff
                            wording from here and never retype it
Gate0.store.get(key, fallback) / .set(key, value)   localStorage under "gate0.", wrapped in try/catch;
                            works (in memory) when storage is unavailable
Gate0.ui.el(tag, cls, text)            element helper
Gate0.ui.button(label, onTap, kind)    kind: "primary" | "text"
Gate0.ui.text(lines, cls)              text block obeying the text rules
Gate0.ui.reveal(container, lines, {gap, stanzaGap})   lines appear one by one; returns a promise
Gate0.ui.imageSlot(slotId)             full-bleed image layer with scrim, or null when the slot is empty
Gate0.ui.later(fn, ms)                 timer that is cleared automatically on unmount
Gate0.ui.reduced()                     true when motion should be reduced
Gate0.fx.stars(on)                     shared starfield behind every screen (2D, or Three.js when loaded)
Gate0.fx.three()                       promise -> THREE or null (never rejects, never blocks)
Gate0.fx.canvas(kind)                  "2d" or "gl" overlay canvas for a screen's own effect
Gate0.assets.url(slotId)               URL from assets/manifest.json, or null
Gate0.audio.play(slotId, {loop})       plays if a file exists and the user has tapped; otherwise silent
Gate0.safety.check(text)               promise -> {ok:true}; a pass-through hook, off until she decides
Gate0.mail.subscribe(email, {STATE, VEHICLE, ACTION})   promise -> {status:"sent"|"pending"|"error"};
                            "pending" when no Mailchimp settings exist; never throws, never blocks
```

Additions since v1 (loop L01 to L20):
```
Gate0.screen(id, {mount, unmount, plain?})   mount may return a promise; plain:true forces the plain
                            background (s1)
Gate0.ui.later(fn, ms, {pausable:true})   countdown stops while the page is away. Hide: visibilitychange
                            to hidden, pagehide, freeze. Return: visible, pageshow, focus, resume, or a
                            trusted pointerdown / touchstart / keydown while away.
Gate0.ui.reveal(...)        pausable by default ({pausable:false} to opt out)
Gate0.ui.cancel(handle)     cancels a ui.later timer
Gate0.ui.away()             true while away
Gate0.ui.hold(root)         pauses running CSS animations and transitions under root while away; returns
                            release(); released on unmount
Gate0.ui.onAway(fn)         fn(true) on hide, fn(false) on return; removed on unmount
Gate0.fx.canvas("gl", {direct:true})   the shared renderer lent to one screen; fx.lent() says if it is out
Gate0.fx.three()            resolves null after any 3D failure (2D for the rest of the session)
Gate0.fx.status()           what the starfield and 3D are doing
Gate0.debug.snapshot()      state for bug reports; "#debug" in the URL shows a one-line strip at the bottom
Gate0.config.mailSend       set in mail-config.js; Gate0.mail.subscribe delegates to it
```
Screen changes: the core moves focus to the new screen's heading (or the section) and one hidden polite
region (`[data-g0-announce]` in shell.html) speaks once per change. Screens that re-render inside
themselves put focus back on their own content. Every timed beat on every screen counts only while the
page is shown. s5, s7 and s9 still carry their own hold code; they may move to `ui.hold` / `ui.onAway`.
Navigation safety net: one screen at a time, a 3 s watchdog, and a fallback placeholder if a mount fails.
The journal entry is written when arrival begins and updated in place (one entry per night).

Fixed ids. Nights: `plain` (평범한 밤), `hopeful` (기대되는 밤), `heavy` (무거운 밤), `wish` (간절한 밤).
Wish categories: `love`, `career`, `self`, `other`. Rides: `train`, `ferry`, `comet`, `liner`, `mist`,
`elevator`. Screens: `s1 s2 s3 s4 s5 s6 s7 s8 s9 home universe profile`.
Image slots: `terminal`, `ride-<rideId>`, `card-back`, `wormhole`, `arrival`, `home`. Audio: `wormhole`.

Storage keys: `profile` = `{name, year, identity, answers:[5 strings], createdAt}`;
`journal` = array of `{date:"YYYY-MM-DD", night, wishCategory, ride, summary (first ~20 characters of
what was written; empty for none), action, actionDone:false, affirmation}`; `email`.
No streak counts anywhere.

## 5. Flow logic (in core)
s1 -> s2 -> s3 -> s4 -> s5 -> [s6 if no profile and (first visit or night is wish)] -> s7 -> s8 -> s9
-> home. `plain` and `hopeful` nights have a light, short s5 and a short s8; `heavy` has a longer s8.
The app always opens on s1. Home links to `universe` and `profile` and starts a new night.

## 6. Who owns what
| Worker | Owns | Handoff sections |
|---|---|---|
| Core | `src/core/*`, `build.py`, `assets/manifest.json`, screens `home` | 2, 3, 4 (flow), 9 (home entry) |
| Entrance | screens `s1 s2 s3 s4` (ported from the Stage 1 prototype) | 4 (S1 to S4), 11 Stage 1 |
| Mind | screen `s5` | 7 |
| Ride and jump | screens `s7 s8` | 5, 4 (S8) |
| Arrival | screen `s9`, `src/content/affirmations.js` | 4 (S9), 6 |
| Records | screens `s6 universe profile`, `Gate0.mail` settings and docs | 8, 9 |

A worker edits only its own files. If the contract is missing something, write the need in
`QUESTIONS.md` under "Contract requests" and work around it locally; do not edit core.
Until `src/core/core.js` exists, test against your own small stub of this contract in `test/`.

## 7. Review gates (the lead checks these before anything is shown)
1. Copy check: a script proves every handoff string in the page matches the handoff text exactly.
2. Order check: the app opens on S1; S1 shows stars only; "건너뛰기" is visible from the first frame.
3. Each screen works with Three.js blocked and with reduced motion.
4. No colours outside the tokens; text rules hold at 360px and 390px wide.
5. Nothing from her deferred list has crept in.
