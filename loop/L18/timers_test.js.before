/* Core timers: ui.later (plain and pausable) and ui.reveal under a controllable clock.
   A fake clock replaces setTimeout/clearTimeout/performance.now before core.js loads; fake window and
   document event targets deliver each hide signal (visibilitychange hidden, pagehide, freeze) and each
   return signal (visibilitychange visible, pageshow, focus, resume).
   Usage: node test/core/timers_test.js [path/to/core.js]   (exit 1 on any failure) */
"use strict";
const path = require("path");
const ROOT = path.resolve(__dirname, "../..");
const CORE = path.resolve(process.argv[2] || path.join(ROOT, "src/core/core.js"));
let fails = 0, passes = 0;
const ok = (c, m) => { if (c) passes++; else { fails++; console.log("  FAIL " + m); } };

/* ---- fake clock */
let NOW = 0, seq = 0;
const timers = new Map();
function fakeSet(fn, ms) { const id = ++seq; timers.set(id, { at: NOW + Math.max(0, +ms || 0), fn }); return id; }
function fakeClear(id) { timers.delete(id); }
function advance(ms) {
  const end = NOW + ms;
  for (;;) {
    let best = null;
    for (const [id, t] of timers) if (t.at <= end && (!best || t.at < best[1].at || (t.at === best[1].at && id < best[0]))) best = [id, t];
    if (!best) break;
    timers.delete(best[0]);
    NOW = best[1].at;
    best[1].fn();
  }
  NOW = end;
}
// "Truly paused" JS (frozen tab, debugger): wall time moves, nothing runs. Timers become overdue.
function freezeWall(ms) { NOW += ms; }

/* ---- fake event targets */
function target() {
  const L = {};
  return {
    addEventListener(t, f) { (L[t] = L[t] || []).push(f); },
    removeEventListener(t, f) { if (L[t]) L[t] = L[t].filter((x) => x !== f); },
    fire(t) { (L[t] || []).slice().forEach((f) => f({ type: t, persisted: true })); },
    count(t) { return (L[t] || []).length; }
  };
}
function el(tag) {
  const cls = new Set();
  const n = {
    tagName: tag, children: [], textContent: "", parentNode: null,
    classList: { add: (c) => { cls.add(c); if (c === "g0-shown" && n.shownTime == null) n.shownTime = NOW; }, remove: (c) => cls.delete(c), contains: (c) => cls.has(c) },
    appendChild(c) { c.parentNode = n; n.children.push(c); return c; },
    setAttribute() {}, addEventListener() {}, style: {}
  };
  Object.defineProperty(n, "className", {
    get: () => [...cls].join(" "),
    set: (v) => { cls.clear(); String(v).split(/\s+/).filter(Boolean).forEach((c) => cls.add(c)); }
  });
  return n;
}

const W = target(), D = target();
global.window = global;
global.addEventListener = W.addEventListener; global.removeEventListener = W.removeEventListener;
let HIDDEN = false;
D.readyState = "complete";
Object.defineProperty(D, "hidden", { get: () => HIDDEN });
D.createElement = el; D.querySelector = () => null; D.head = el("head"); D.body = el("body");
global.document = D;
global.matchMedia = () => ({ matches: false });
global.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
global.setTimeout = fakeSet; global.clearTimeout = fakeClear;
Object.defineProperty(global, "performance", { value: { now: () => NOW }, configurable: true, writable: true });

require(CORE);
const G = window.Gate0, ui = G.ui;

function hide(sig) {
  if (sig === "visibilitychange") { HIDDEN = true; D.fire("visibilitychange"); }
  else if (sig === "pagehide") { HIDDEN = true; W.fire("pagehide"); }
  else if (sig === "freeze") { D.fire("freeze"); } // freeze arrives with visibility possibly still "visible"
}
function show(sig) {
  if (sig === "visibilitychange") { HIDDEN = false; D.fire("visibilitychange"); }
  else if (sig === "pageshow") { W.fire("pageshow"); }   // a browser may not update/fire visibility first
  else if (sig === "focus") { W.fire("focus"); }
  else if (sig === "resume") { HIDDEN = false; D.fire("resume"); }
}
function reset() { show("visibilitychange"); advance(100000); }
const listeners = () => ["visibilitychange", "freeze", "resume"].reduce((a, t) => a + D.count(t), 0)
  + ["pagehide", "pageshow", "focus"].reduce((a, t) => a + W.count(t), 0);

const HIDES = ["visibilitychange", "pagehide", "freeze"];
const SHOWS = ["visibilitychange", "pageshow", "focus", "resume"];

/* 1. plain ui.later unchanged */
(function () {
  reset();
  let n = 0; const t0 = NOW;
  let at = -1;
  const h = ui.later(() => { n++; at = NOW - t0; }, 1000);
  ok(typeof h === "number", "plain later returns a setTimeout id");
  hide("visibilitychange"); advance(5000); show("visibilitychange");
  ok(n === 1 && at === 1000, "plain later keeps running while hidden (fired at " + at + ")");
  const h2 = ui.later(() => n++, 500); clearTimeout(h2); advance(1000);
  ok(n === 1, "plain later: clearTimeout cancels");
  const h3 = ui.later(() => n++, 500); ui.cancel(h3); advance(1000);
  ok(n === 1, "plain later: ui.cancel cancels");
  ok(listeners() === 6, "lifecycle listeners attached once at load (6), plain later adds none (" + listeners() + ")");
})();

/* 2. pausable: every hide x every return x several moments */
for (const hs of HIDES) for (const ss of SHOWS) for (const into of [0, 1, 400, 999]) {
  reset();
  const base = listeners(), cl0 = G._scope().cleanups.length;
  let n = 0, firedAt = -1;
  const t0 = NOW;
  ui.later(() => { n++; firedAt = NOW - t0; }, 1000, { pausable: true });
  advance(into);
  hide(hs);
  advance(30000);
  const heldWhileAway = n === 0;
  const tBack = NOW;
  show(ss);
  if (ss === "resume" && hs !== "freeze") { /* resume after pagehide/vis: visibility made visible in show() */ }
  advance(5000);
  const tag = `${hs} at ${into} ms -> ${ss}`;
  ok(heldWhileAway, tag + ": did not fire while away");
  ok(n === 1, tag + ": fired exactly once (n=" + n + ")");
  ok(firedAt - (tBack - t0) === 1000 - into, tag + ": fired with the time left (" + (firedAt - (tBack - t0)) + " vs " + (1000 - into) + ")");
  ok(listeners() === base && G._scope().cleanups.length === cl0, tag + ": no listener added, scope cleanup removed after firing");
  // extra return signals after firing change nothing
  SHOWS.forEach(show); advance(5000);
  ok(n === 1, tag + ": later return signals do not fire it again");
}

/* 3. several return signals in a row fire once with the right time; repeated hides do not double-count */
(function () {
  reset();
  let n = 0, firedAt = -1; const t0 = NOW;
  ui.later(() => { n++; firedAt = NOW - t0; }, 1000, { pausable: true });
  advance(300);
  hide("visibilitychange"); hide("pagehide"); hide("freeze");
  advance(10000);
  const back = NOW;
  show("resume"); show("pageshow"); show("visibilitychange"); show("focus");
  advance(100); hide("pagehide"); advance(10000); show("focus");
  advance(5000);
  ok(n === 1, "burst of signals: fired once");
  ok(firedAt === (back - t0) + 10100 + 600, "burst of signals: total shown time 1000 ms (" + firedAt + ")");
})();

/* 4. created while hidden: starts only on return */
for (const ss of SHOWS) {
  reset();
  hide("visibilitychange");
  let n = 0, firedAt = -1; const t0 = NOW;
  ui.later(() => { n++; firedAt = NOW - t0; }, 700, { pausable: true });
  advance(20000);
  ok(n === 0, "created hidden (" + ss + "): waits while hidden");
  show(ss); advance(5000);
  ok(n === 1 && firedAt === 20700, "created hidden (" + ss + "): fires 700 ms after return (" + firedAt + ")");
}

/* 5. resume while visibility still says hidden does not start it; focus/pageshow do */
(function () {
  reset();
  let n = 0;
  ui.later(() => n++, 500, { pausable: true });
  hide("visibilitychange");
  D.fire("resume"); advance(5000);
  ok(n === 0, "resume with document still hidden: stays paused");
  show("visibilitychange"); advance(500);
  ok(n === 1, "then visible: fires");
})();

/* 5b. a return signal while document.hidden is stale: timers made afterwards start at once */
for (const ss of ["pageshow", "focus"]) {
  reset();
  hide("pagehide");           // HIDDEN true
  show(ss);                   // HIDDEN still true (stale)
  let n = 0;
  ui.later(() => n++, 300, { pausable: true });
  advance(300);
  ok(n === 1, "after " + ss + " with stale hidden: a new timer starts at once");
  HIDDEN = false;
}

/* 6. frozen JS with no signal: an overdue timer fires once when JS runs again */
(function () {
  reset();
  let n = 0;
  ui.later(() => n++, 500, { pausable: true });
  freezeWall(20000); advance(0);
  ok(n === 1, "frozen without signals: overdue timer fires once when JS runs");
  show("pageshow"); show("focus"); advance(2000);
  ok(n === 1, "frozen without signals: later return signals do not fire it again");
})();

/* 7. cancel: while running, while paused; removes listeners and scope cleanup */
(function () {
  reset();
  const base = listeners(), cl = G._scope().cleanups.length;
  let n = 0;
  const a = ui.later(() => n++, 500, { pausable: true });
  ok(listeners() === base && G._scope().cleanups.length === cl + 1, "pausable adds no listeners and one scope cleanup");
  ui.cancel(a); advance(2000);
  const b = ui.later(() => n++, 500, { pausable: true });
  hide("pagehide"); ui.cancel(b); show("pageshow"); show("focus"); HIDDEN = false; advance(2000);
  ok(n === 0, "cancel (running or paused): never fires");
  ok(listeners() === base && G._scope().cleanups.length === cl, "cancel removes listeners and scope cleanup");
  const c = ui.later(() => { throw new Error("boom"); }, 10, { pausable: true });
  const origErr = console.error; console.error = () => {};
  advance(20);
  console.error = origErr;
  ok(listeners() === base && G._scope().cleanups.length === cl, "a throwing callback still cleans up");
})();

/* 8. ui.reveal: same gaps as before, pausable by default, opt-out with pausable:false */
function revealRun(lines, opts, during) {
  reset();
  const box = el("div");
  const shownAt = [];
  const t0 = NOW;
  let resolvedAt = -1;
  ui.reveal(box, lines, opts).then(() => { resolvedAt = NOW - t0; });
  const spans = [];
  (function walk(n) { n.children.forEach((c) => { if (/g0-line/.test(c.className)) spans.push(c); walk(c); }); })(box);
  const seen = new Set();
  const poll = () => spans.forEach((s, i) => { if (!seen.has(i) && s.shownTime != null) { seen.add(i); shownAt[i] = s.shownTime - t0; } });
  poll();
  for (let k = 0; k < 40000; k += 10) {
    if (during) during(NOW - t0, spans, shownAt);
    advance(10); poll();
  }
  return { shownAt, spans, resolvedAt: () => resolvedAt };
}
(async function () {
  const lines = [["a", "b"], ["c", "d"]];
  // defaults: first 0, gap 1400, stanzaGap 2200, resolve +900
  let r = revealRun(lines, {});
  await Promise.resolve(); await Promise.resolve();
  ok(JSON.stringify(r.shownAt) === JSON.stringify([0, 1400, 3600, 5000]), "reveal defaults: lines at 0/1400/3600/5000 (" + r.shownAt + ")");
  r = revealRun(lines, { gap: 2600, stanzaGap: 3000 });
  ok(JSON.stringify(r.shownAt) === JSON.stringify([0, 2600, 5600, 8200]), "reveal custom gaps: 0/2600/5600/8200 (" + r.shownAt + ")");

  // hidden for 20 s right after line b: nothing advances, then the same gaps continue
  for (const hs of HIDES) for (const ss of SHOWS) {
    let state = 0;
    r = revealRun(lines, {}, (t) => {
      if (state === 0 && t === 2000) { hide(hs); state = 1; }
      else if (state === 1 && t === 22000) { show(ss); state = 2; }
    });
    const exp = [0, 1400, 3600 + 20000, 5000 + 20000];
    ok(JSON.stringify(r.shownAt) === JSON.stringify(exp), `reveal ${hs} -> ${ss}: lines at ${r.shownAt} (want ${exp})`);
  }
  // opt-out keeps the old plain timing
  {
    let state = 0;
    r = revealRun(lines, { pausable: false }, (t) => { if (state === 0 && t === 2000) { hide("visibilitychange"); state = 1; } });
    ok(JSON.stringify(r.shownAt) === JSON.stringify([0, 1400, 3600, 5000]), "reveal pausable:false: runs while hidden (" + r.shownAt + ")");
    HIDDEN = false;
  }
  // resolve time (900 ms after last line) and pause during the final 900
  {
    reset();
    const box = el("div"); const t0 = NOW; let res = -1;
    ui.reveal(box, ["x"], {}).then(() => { res = NOW - t0; });
    advance(500); hide("freeze"); advance(10000); show("focus");
    for (let k = 0; k < 2000 && res < 0; k += 10) { advance(10); await Promise.resolve(); await Promise.resolve(); }
    ok(res === 10900 || res === 10910, "reveal resolve: 900 ms of shown time after the last line (" + res + ")");
  }

  console.log(`timers_test: ${passes} passed, ${fails} failed`);
  process.exit(fails ? 1 : 0);
})();
