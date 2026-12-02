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
    emit(t, ev) { (L[t] || []).slice().forEach((f) => f(Object.assign({ type: t }, ev))); },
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

/* 9. (L18) ui.away(), return by trusted input, ui.onAway(fn), ui.hold(root), release on unmount.
   Fake Web Animations objects run on the fake clock; a fake screens container lets Gate0.go unmount. */
function fakeAnim(tag) {
  return {
    tag, playState: "running", t: 0, last: NOW,
    pause() { if (this.playState === "running") { this.t += NOW - this.last; this.playState = "paused"; } },
    play() { if (this.playState !== "running") { this.last = NOW; this.playState = "running"; } },
    get currentTime() { return this.playState === "running" ? this.t + NOW - this.last : this.t; }
  };
}
function fakeRoot(withApi) {
  const r = Object.assign(target(), { anims: [] });
  const cls = new Set();
  r.classList = { add: (c) => cls.add(c), remove: (c) => cls.delete(c), contains: (c) => cls.has(c) };
  if (withApi) r.getAnimations = (o) => (o && o.subtree ? r.anims.slice() : []);
  return r;
}
function input(type, trusted) {
  const ev = trusted === undefined ? {} : { isTrusted: trusted };
  D.emit(type, ev);
}
function awayHoldTests() {
  const has = typeof ui.away === "function" && typeof ui.hold === "function" && typeof ui.onAway === "function";
  ok(has, "L18: ui.away, ui.hold and ui.onAway exist");
  if (!has) {
    // Old core: stand-ins (away = document.hidden, hold/onAway do nothing) so each check below reports.
    ui.away = () => !!D.hidden; ui.hold = () => () => {}; ui.onAway = () => () => {};
  }
  const away = () => ui.away();

  // away() across each signal
  for (const hs of HIDES) for (const ss of SHOWS) {
    reset();
    const before = away();
    hide(hs);
    const during = away();
    show(ss);
    ok(before === false && during === true && away() === false, `away(): ${hs} -> ${ss} gives false/true/false (${before}/${during}/${away()})`);
  }
  reset(); hide("visibilitychange"); D.fire("resume");
  ok(away() === true, "away(): resume while document still hidden stays away");
  reset();

  // return by trusted input; untrusted input does not count
  for (const t of ["pointerdown", "touchstart", "keydown"]) for (const hs of HIDES) {
    reset();
    let n = 0, firedAt = -1; const t0 = NOW;
    ui.later(() => { n++; firedAt = NOW - t0; }, 1000, { pausable: true });
    advance(400);
    hide(hs);
    advance(30000);
    input(t, false); input(t); D.emit(t, { isTrusted: "true" });
    advance(5000);
    const stillAway = away() === true && n === 0;
    ok(stillAway, `untrusted ${t} after ${hs}: still away, timer held (away=${away()}, n=${n})`);
    const back = NOW;
    input(t, true);
    const returned = away() === false;
    advance(5000);
    ok(returned && n === 1 && firedAt - (back - t0) === 600, `trusted ${t} after ${hs}: returns, timer fires with 600 left (${firedAt - (back - t0)})`);
    HIDDEN = false;
  }
  // a trusted input while shown changes nothing; s7's synthetic window focus still returns
  reset();
  let calls = [];
  let rel = ui.onAway((v) => calls.push(v));
  input("pointerdown", true); input("keydown", true);
  ok(calls.length === 0 && away() === false, "trusted input while shown: no onAway call");
  hide("pagehide"); W.fire("focus");
  ok(away() === false && JSON.stringify(calls) === "[true,false]", "s7 compat: synthetic window focus still returns (" + calls + ")");
  rel();

  // onAway: once per transition, release stops it
  reset();
  calls = [];
  rel = ui.onAway((v) => calls.push(v));
  const cl0 = G._scope().cleanups.length;
  hide("visibilitychange"); hide("pagehide"); hide("freeze");
  show("pageshow"); show("focus"); show("visibilitychange");
  ok(JSON.stringify(calls) === "[true,false]", "onAway: fn(true) once on hide, fn(false) once on return (" + calls + ")");
  hide("freeze"); input("touchstart", true);
  ok(JSON.stringify(calls) === "[true,false,true,false]", "onAway: freeze then trusted touch (" + calls + ")");
  rel(); rel();
  hide("pagehide"); show("pageshow");
  ok(calls.length === 4 && G._scope().cleanups.length === cl0 - 1, "onAway: release removes it and its scope cleanup");
  const origErr = console.error; console.error = () => {};
  const r2 = ui.onAway(() => { throw new Error("cb"); });
  let after = 0; const r3 = ui.onAway(() => after++);
  hide("pagehide"); show("pageshow");
  console.error = origErr;
  ok(after === 2, "onAway: a throwing callback does not stop the others");
  r2(); r3();

  // hold: running animations pause for 30 s at the same progress, resume from it
  reset();
  const root = fakeRoot(true);
  const css = fakeAnim("css"), tr = fakeAnim("transition"), mine = fakeAnim("screen-paused");
  root.anims.push(css, tr, mine);
  advance(250);
  mine.pause();                         // a screen's own paused animation is left alone
  const release = ui.hold(root);
  ok(typeof release === "function", "hold returns a release function");
  advance(250);
  ok(css.playState === "running" && css.currentTime === 500, "hold: nothing paused while shown");
  hide("visibilitychange");
  const atHide = [css.currentTime, tr.currentTime];
  const late = fakeAnim("started-away"); root.anims.push(late);   // starts while away
  root.emit("transitionrun", {});
  advance(30000);
  ok(css.playState === "paused" && tr.playState === "paused" && css.currentTime === atHide[0] && tr.currentTime === atHide[1],
    "hold: CSS animation and transition paused 30 s at the same progress (" + css.currentTime + "/" + tr.currentTime + ")");
  ok(late.playState === "paused" && late.currentTime === 0, "hold: an animation that starts while away is paused too");
  show("visibilitychange");
  ok(css.playState === "running" && tr.playState === "running" && late.playState === "running", "hold: resumed on return");
  ok(mine.playState === "paused", "hold: an animation the screen paused itself is not played on return");
  advance(100);
  ok(css.currentTime === atHide[0] + 100 && tr.currentTime === atHide[1] + 100, "hold: progress continues from the held point (" + css.currentTime + ")");
  // each return signal, including trusted input, releases
  for (const ss of SHOWS.concat(["input"])) {
    hide("freeze");
    const c0 = css.currentTime;
    advance(30000);
    const heldOk = css.playState === "paused" && css.currentTime === c0;
    if (ss === "input") input("pointerdown", true); else show(ss);
    advance(10);
    ok(heldOk && css.playState === "running" && css.currentTime === c0 + 10, "hold: freeze -> " + ss + " held and resumed");
  }
  release();
  hide("pagehide"); advance(1000);
  ok(css.playState === "running", "hold: released hold no longer pauses");
  show("pageshow");

  // hold registered while away pauses at once; release while away plays them
  reset();
  const root2 = fakeRoot(true); const a2 = fakeAnim("a2"); root2.anims.push(a2);
  hide("pagehide");
  const rel2 = ui.hold(root2);
  ok(a2.playState === "paused", "hold made while away: pauses at once");
  rel2();
  ok(a2.playState === "running", "hold released while away: plays again");
  show("pageshow");

  // fallback without getAnimations: class g0-held while away
  reset();
  const root3 = fakeRoot(false);
  const rel3 = ui.hold(root3);
  ok(!root3.classList.contains("g0-held"), "fallback: no class while shown");
  hide("visibilitychange");
  const cAway = root3.classList.contains("g0-held");
  show("focus");
  ok(cAway && !root3.classList.contains("g0-held"), "fallback: g0-held while away, removed on return");
  rel3();

  // bare environment: never throws
  let threw = false;
  try {
    const f = [ui.hold(null), ui.hold(undefined), ui.hold({}), ui.hold(el("div")), ui.onAway(null), ui.onAway("x")];
    hide("pagehide"); show("pageshow");
    f.forEach((x) => x());
    threw = !f.every((x) => typeof x === "function");
  } catch (e) { threw = true; }
  ok(!threw, "bare: hold/onAway with no real element never throw and return functions");

  // released automatically on unmount (Gate0.go to another screen)
  reset();
  const frame = el("main"); frame.removeAttribute = () => {};
  const box = el("div"); frame.appendChild(box);
  box.querySelectorAll = () => []; box.removeChild = (c) => { box.children = box.children.filter((x) => x !== c); c.parentNode = null; };
  const origQ = D.querySelector;
  D.querySelector = (sel) => (sel === "[data-g0-screens]" ? box : null);
  global.requestAnimationFrame = (f) => fakeSet(f, 16);
  global.getComputedStyle = () => ({ transitionProperty: "opacity", transitionDuration: "0s", transitionDelay: "0s" });
  const rootU = fakeRoot(true); const aU = fakeAnim("u"); rootU.anims.push(aU);
  let uCalls = [];
  G.screen("l18a", { mount(r) { r.textContent = "a"; ui.hold(rootU); ui.onAway((v) => uCalls.push(v)); } });
  G.screen("l18b", { mount(r) { r.textContent = "b"; } });
  const origE = console.error; const errs = []; console.error = (...a) => errs.push(a.join(" "));
  const mk = (n) => { n.querySelector = () => null; n.querySelectorAll = () => []; n.removeChild = () => {}; n.inert = false; n.contains = () => false; n.hasAttribute = () => true; n.focus = () => {}; return n; };
  const origCreate = D.createElement; D.createElement = (t) => mk(origCreate(t));
  G.go("l18a"); advance(50);
  hide("visibilitychange");
  const mountedHeld = aU.playState === "paused" && JSON.stringify(uCalls) === "[true]";
  show("visibilitychange");
  G.go("l18b"); advance(1000);
  hide("visibilitychange"); advance(1000);
  ok(mountedHeld, "unmount test: hold and onAway work while mounted");
  ok(aU.playState === "running" && JSON.stringify(uCalls) === "[true,false]", "unmount: hold and onAway released automatically (" + aU.playState + ", " + uCalls + ")");
  show("visibilitychange"); advance(5000);
  console.error = origE; D.createElement = origCreate; D.querySelector = origQ;
  ok(errs.length === 0, "unmount test: no core errors (" + errs.slice(0, 2).join(" | ") + JSON.stringify(G.debug.snapshot().errors) + ")");
}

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

  awayHoldTests();
  console.log(`timers_test: ${passes} passed, ${fails} failed`);
  process.exit(fails ? 1 : 0);
})();
