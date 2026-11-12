# L03 result: PASS

`build.py --min`: a publishing build with comments, blank lines and indentation removed by Python
tokenizers (JS: both quote types, template literals with nested `${}`, regex literals, line and block
comments; CSS: comments, strings, `url(...)` incl. data URIs; HTML: comments outside script/style/pre/
textarea, tags kept whole). One statement per line, no lines joined, nothing renamed. A block comment that
held a newline leaves a newline (ASI unchanged). If a tokenizer is unsure (unterminated token, or a `/`
after `) ] }` that could also read as a regex holding comment/quote characters) that input is left
untouched and listed by the build ("min: N input(s) left unstripped"; currently 0).

## Files
- `build.py` (--min, strip_js / strip_css / strip_html; normal path unchanged)
- `loop/L03/check_min.py`, `loop/L03/flow_min.py`, `loop/L03/strip_cases.py`
- `loop/L03/baseline/build.py.orig` (pre-L03 build.py, used by the byte-for-byte check)
- outputs: `index.html`, `index.min.html`, `site_min/` (the --min --standalone page), `shots/`, `work/`

## Evidence (sources as of the final run)
- Sizes: original 283,025 bytes / 7,238 lines; min 215,825 bytes / 6,332 lines (-67,200 bytes, -23.7%, -906 lines).
- Normal build byte-for-byte unchanged: pre-L03 build.py vs current, same sources: fragment identical
  (283,025 bytes), --standalone page identical (283,294 bytes).
- `--min --out` and `--min --standalone` both work (site redirected to loop/L03/site_min/ by monkeypatching
  SITE in the check; site/ never written). Standalone min page has the same script/style blocks as the fragment.
- JS, 19 script blocks: `node --check` 19/19; acorn (independent parser, /opt/node-tools, already
  installed) gives identical token streams for all 53,609 tokens incl. the line-break-before flag of each
  token, identical ASTs, and equal ordered lists of 1,840 string literals, 9 template literals (full text),
  27 regex literals.
- CSS: 32 strings/url() equal in order (3 quoted url() with data: URIs); Chrome CSSOM of the stylesheet:
  381 rules, 379 byte-identical, 2 differ only in whitespace inside a custom property value (Chrome keeps
  custom-property text verbatim; whitespace runs are one token).
- HTML: 19 tags outside script/style identical in order; no comment left.
- Edge cases (`strip_cases.py`): 20/20 (12 JS checked with acorn, 3 CSS, 1 HTML, 4 unsure inputs returned unchanged).
- Flow on the min build (`flow_min.py`, reuses test/full_flow.py's run() unchanged, serves the min page at
  its URL; full_flow.py cannot take a path): min blocked PASS 0 failures 0 script errors, min reduced PASS
  0/0, gaps none, 4 journal entries each; normal vs min: results and notes identical; reduced-pass journals
  identical (Math.random seeded in the served page); blocked-pass journals identical except 6 randomly drawn
  fields (ride/action/affirmation). Control run normal vs normal (`--control`) shows the same thing (5 drawn
  fields differ): animated effects consume Math.random a frame-dependent number of times, so this is not a min effect.
- `python3 test/copy_check.py`: OK. `flock /tmp/gate0.lock python3 test/full_flow.py`: [blocked] PASS 0/0,
  [reduced] PASS 0/0, gaps none.
- No JS file touched (build.py is Python; py_compile OK). No visible change, so no new screenshot beyond
  the flow's own (`loop/L03/shots/min/`, 52 PNGs).

## Not exercised
- Three.js path (cdnjs blocked; flow runs with it blocked). Min build not checked on real devices or Safari.

## Follow-ups
- --min drops the per-script `/* name */` labels; if error reports need the file name, keep them as a deliberate exception.
- test/full_flow.py could take `--page <fragment>` so the min build is driven by the shared runner directly.
- Seeding Math.random in test/full_flow.py would make blocked-pass journals comparable run to run.
