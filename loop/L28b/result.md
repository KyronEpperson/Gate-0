# L28b result (in progress)
Step 1 evidence (nocors, s9 step-1-arrival, 390x844, probe.py -> evidence.json, shot_nocors.png / shot_none.png):
- arrival slot layer in DOM: yes; data-g0-slot="loaded"; layer/img/scrim opacity after 2 s: 1/1/1; root class "g0-screen s9 g0-onpic"
- pixels vs none variant: mean abs diff 88.9 (0-255), 99.6% of pixels differ by >16; mean luminance 126.5 vs 42.3
- network for arrival.png: one "failed net::ERR_FAILED" (s9 private CORS load) and one 200 (plain slot load)
Verdict: picture IS shown; hypothesis proven. Going to 2a.

# Status: PASS
## Change (test/art only)
- collect.js: records the slot layer's data-g0-slot.
- audit.py: net log keeps every status per URL; a slot `load` finding now needs the slot's own failure (decode of the plain load false, data-g0-slot not "loaded", or no successful response for its URL). A failed request seen at a checkpoint for an /art/ URL that also loaded fine is a separate `info` row (Findings.infos, report.json "info", report.txt section), never a finding. A failed URL that never loaded is a `load` finding even if the core layer removed itself (this closes a blind spot L28 created: the slot layer self-removes on failure, so a dead arrival URL was otherwise invisible).
- run_art.py: prints INFO rows (not counted), adds --only/--variants/--sizes passthrough (restricted runs list no "gone").
## Evidence
- Step 1: evidence.json, shot_nocors.png, shot_none.png (see top).
- Full art run (loop/L28b/art_full.log): 420 states, 85 findings, baseline 85, matched 85, new 0, gone 0, info 26, exit 0.
- Seeded 404 (loop/L28b/seed_404.html, make_seed.py: core slot URL for arrival -> gone-404.png): --only arrival, bright 390x844 -> NEW load "gone-404 slot" status 404, exit 1; nocors -> 2 NEW load rows, exit 1.
## Not exercised
- Seed only at 390x844; baseline file untouched; no src edits.
