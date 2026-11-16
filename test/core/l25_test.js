/* L25 core additions under a controllable clock and a small fake DOM:
   1. Gate0.audio.play handle: pause() / resume() / read-only playing (fake Audio, as in loop/L23/check.py).
   2. Kind-aware slots: Gate0.assets.url(slotId, "image" | "audio"); imageSlot never gets a sound, audio.play
      never gets a picture.
   3. Navigation: the leave fade, the mount after it, the entering fade and the 3 s watchdog count only shown
      time; a transition hidden for 30 s resumes at the same progress; a stuck navigation is still rescued.
   4. ui.imageSlot: hidden until loaded; load, 404, slow 3 s, slow 6 s (timeout at 4 s of shown time, then a
      late load fades it back in at the same place).
   CSS transitions are simulated by fake Web Animations objects on the fake clock (a leave fade of 550 ms when
   g0-leaving is added, an enter fade of 700 ms when g0-entering is removed). rAF fires on the fake clock even
   while "hidden" (as page.clock does), which a real hidden tab would not.
   Usage: node test/core/l25_test.js [path/to/core.js]   (exit 1 on any failure) */
"use strict";
const path = require("path");
const ROOT = path.resolve(__dirname, "../..");
const CORE = path.resolve(process.argv[2] || path.join(ROOT, "src/core/core.js"));
let fails = 0, passes = 0;
const ok = (c, m) => { if (c) passes++; else { fails++; console.log("  FAIL " + m); } if (process.argv.includes("-v") && c) console.log("  ok   " + m); };
const flush = async () => { for (let i = 0; i < 6; i++) await Promise.resolve(); };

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

/* ---- fake animations (CSS transitions) */
function fakeAnim(name, dur) {
  return {
    name, dur, state: "running", t: 0, last: NOW,
    get playState() { if (this.state === "running" && this.currentTime >= this.dur) return "finished"; return this.state; },
    pause() { if (this.state === "running") { this.t = this.currentTime; this.state = "paused"; } },
    play() { if (this.state !== "running") { this.last = NOW; this.state = "running"; } },
    get currentTime() { return this.state === "running" ? Math.min(this.dur, this.t + NOW - this.last) : this.t; }
  };
}

/* ---- fake DOM */
function parseSimple(sel) {
  sel = sel.replace(/:not\([^)]*\)/g, "").trim();
  const m = { tag: null, cls: [], attrs: [] };
  const re = /^([a-zA-Z0-9]+)|\.([\w-]+)|\[([\w-]+)(?:=([^\]]+))?\]/g;
  let x;
  while ((x = re.exec(sel))) {
    if (x[1]) m.tag = x[1].toUpperCase();
    else if (x[2]) m.cls.push(x[2]);
    else m.attrs.push([x[3], x[4] == null ? null : x[4].replace(/^["']|["']$/g, "")]);
  }
  return m;
}
function matches(n, sel) {
  return sel.split(",").some((part) => {
    const m = parseSimple(part);
    if (m.tag && n.tagName !== m.tag) return false;
    if (!m.cls.every((c) => n.classList.contains(c))) return false;
    return m.attrs.every(([a, v]) => (v == null ? n.hasAttribute(a) : n.getAttribute(a) === v));
  });
}
class El {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase(); this.nodeType = 1; this.children = []; this.parentNode = null;
    this._cls = new Set(); this._attrs = new Map(); this.style = {}; this._L = {}; this.anims = []; this.textContent = "";
    const self = this;
    this.classList = {
      add(...cs) { cs.forEach((c) => { if (!self._cls.has(c)) { self._cls.add(c); self._classChanged(c, true); } }); },
      remove(...cs) { cs.forEach((c) => { if (self._cls.has(c)) { self._cls.delete(c); self._classChanged(c, false); } }); },
      contains(c) { return self._cls.has(c); },
      toggle(c, on) { if (on === undefined) on = !self._cls.has(c); if (on) this.add(c); else this.remove(c); return on; }
    };
  }
  get className() { return [...this._cls].join(" "); }
  set className(v) { this._cls = new Set(String(v).split(/\s+/).filter(Boolean)); }
  _classChanged(c, added) {
    let a = null;
    if (c === "g0-leaving" && added) a = fakeAnim("leave", LEAVE_DUR());
    if (c === "g0-entering" && !added) a = fakeAnim("enter", 700);
    if (a) { this.anims.push(a); this.dispatch("transitionrun"); }
  }
  get firstChild() { return this.children[0] || null; }
  get lastChild() { return this.children[this.children.length - 1] || null; }
  get nextSibling() { const p = this.parentNode; if (!p) return null; const i = p.children.indexOf(this); return p.children[i + 1] || null; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === D.body || n === D.documentElement; }
  appendChild(c) { return this.insertBefore(c, null); }
  insertBefore(c, ref) {
    if (c.parentNode) c.parentNode.removeChild(c);
    const i = ref ? this.children.indexOf(ref) : -1;
    if (i >= 0) this.children.splice(i, 0, c); else this.children.push(c);
    c.parentNode = this; return c;
  }
  prepend(c) { return this.insertBefore(c, this.firstChild); }
  removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); c.parentNode = null; return c; }
  setAttribute(k, v) { this._attrs.set(k, String(v)); }
  getAttribute(k) { return this._attrs.has(k) ? this._attrs.get(k) : null; }
  hasAttribute(k) { return this._attrs.has(k); }
  removeAttribute(k) { this._attrs.delete(k); }
  addEventListener(t, f) { (this._L[t] = this._L[t] || []).push(f); }
  removeEventListener(t, f) { if (this._L[t]) this._L[t] = this._L[t].filter((x) => x !== f); }
  dispatch(t) { for (let n = this; n; n = n.parentNode) (n._L[t] || []).slice().forEach((f) => f({ type: t, target: this })); }
  all() { const out = []; (function walk(n) { n.children.forEach((c) => { out.push(c); walk(c); }); })(this); return out; }
  querySelectorAll(sel) { return this.all().filter((n) => matches(n, sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
  closest(sel) { for (let n = this; n && n.nodeType === 1; n = n.parentNode) if (matches(n, sel)) return n; return null; }
  focus() { D.activeElement = this; }
  getAnimations(o) {
    const own = this.anims.filter((a) => a.playState !== "finished");
    if (!(o && o.subtree)) return own;
    return own.concat(...this.all().map((n) => n.anims.filter((a) => a.playState !== "finished")));
  }
  get offsetWidth() { return 100; }
}
function target() {
  const L = {};
  return {
    addEventListener(t, f) { (L[t] = L[t] || []).push(f); },
    removeEventListener(t, f) { if (L[t]) L[t] = L[t].filter((x) => x !== f); },
    fire(t, ev) { (L[t] || []).slice().forEach((f) => f(Object.assign({ type: t, persisted: true }, ev))); }
  };
}
let LEAVE_MS = 550;
const LEAVE_DUR = () => LEAVE_MS;
const W = target(), D = target();
global.window = global;
global.addEventListener = W.addEventListener; global.removeEventListener = W.removeEventListener;
let HIDDEN = false;
D.readyState = "complete";
Object.defineProperty(D, "hidden", { get: () => HIDDEN });
D.createElement = (t) => new El(t);
D.body = new El("body"); D.documentElement = new El("html"); D.head = new El("head");
D.activeElement = D.body; D.hasFocus = () => true;
const frame = new El("main"); frame.setAttribute("data-g0-frame", "");
const box = new El("div"); box.setAttribute("data-g0-screens", "");
frame.appendChild(box); D.body.appendChild(frame);
D.querySelector = (sel) => D.body.querySelector(sel);
global.document = D;
global.matchMedia = () => ({ matches: false });
global.localStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
global.setTimeout = fakeSet; global.clearTimeout = fakeClear;
global.requestAnimationFrame = (f) => fakeSet(f, 16);
global.getComputedStyle = (n) => ({
  transitionProperty: "opacity",
  transitionDuration: n.classList && n.classList.contains("g0-leaving") ? LEAVE_MS + "ms" : "700ms",
  transitionDelay: "0s", opacity: "1"
});
Object.defineProperty(global, "performance", { value: { now: () => NOW }, configurable: true, writable: true });

/* fake Audio (loop/L23/check.py's, on the fake clock) */
const AU = { made: 0, last: null, playThrows: false, playRejects: false };
class FakeAudio {
  constructor(u) { this.src = u; this.loop = false; this.volume = 1; this.paused = true; this._ct = 0; this._at = 0;
    this.plays = 0; this.pauses = 0; this.rewinds = 0; AU.made++; AU.last = this; }
  get currentTime() { return this.paused ? this._ct : this._ct + (NOW - this._at); }
  set currentTime(v) { if (v < this.currentTime) this.rewinds++; this._ct = v; this._at = NOW; }
  play() {
    if (AU.playThrows) throw new Error("NotAllowedError");
    if (this.paused) { this.paused = false; this._at = NOW; this.plays++; }
    return AU.playRejects ? Promise.reject(new Error("NotAllowedError")) : Promise.resolve();
  }
  pause() { if (!this.paused) { this._ct = this.currentTime; this.paused = true; this.pauses++; } }
}
global.Audio = FakeAudio;

/* fake Image: each URL loads or fails after a set wall time (the network goes on while hidden) */
const NET = { "fast.png": [10, true], "slow3.png": [3000, true], "slow6.png": [6000, true], "missing.png": [30, false],
  "never.png": [1e9, true], "a.png": [5, true], "w.png": [5, true], "t.png": [5, true] };
global.Image = class {
  constructor() { this.onload = null; this.onerror = null; this._src = ""; }
  set src(u) { this._src = u; const n = NET[u] || [5, true]; fakeSet(() => { const f = n[1] ? this.onload : this.onerror; if (f) f({}); }, n[0]); }
  get src() { return this._src; }
};

global.GATE0_MANIFEST = { images: {}, audio: {} };
require(CORE);
const G = window.Gate0, ui = G.ui;
const errs = []; const origErr = console.error; console.error = (...a) => errs.push(a.map(String).join(" "));

function hide() { HIDDEN = true; D.fire("visibilitychange"); }
function show() { HIDDEN = false; D.fire("visibilitychange"); }
const errMsgs = () => (G.debug.snapshot().errors || []).map((e) => e.message);
const sectionOf = (id) => box.children.find((s) => s.getAttribute("data-screen") === id && !s.classList.contains("g0-leaving")) || null;
const leavingOf = (id) => box.children.find((s) => s.getAttribute("data-screen") === id && s.classList.contains("g0-leaving")) || null;
const anim = (n, name) => n && n.anims.filter((a) => a.name === name).slice(-1)[0];
const mounts = {};
["A", "B", "C", "S"].forEach((id) => G.screen(id, { mount(root) { mounts[id] = (mounts[id] || 0) + 1; root.textContent = id; const b = new El("button"); root.appendChild(b); } }));

async function section(name, fn) {
  try { await fn(); } catch (e) { fails++; console.log("  FAIL " + name + ": crashed: " + (e && e.message || e)); }
}
(async function main() {
  /* ---------------------------------------------------------------- 1. audio */
  await section("audio", async () => {
    D.fire("pointerdown", { isTrusted: true }); // the first tap (gesture)
    G.assets.manifest = { images: {}, audio: { loopy: "loop.mp3", once: "once.mp3" } };
    const h = G.audio.play("loopy", { loop: true });
    const el = AU.last;
    ok(typeof h.pause === "function" && typeof h.resume === "function" && typeof h.stop === "function", "audio: handle has stop/pause/resume");
    const d = Object.getOwnPropertyDescriptor(h, "playing");
    ok(d && typeof d.get === "function" && d.set === undefined && h.playing === true, "audio: playing is a read-only getter, true while playing");
    advance(1000);
    let threw = false, r;
    try { h.pause(); } catch (e) { threw = true; }
    const ctPaused = el.currentTime;
    ok(!threw && el.paused === true && ctPaused === 1000, "audio: pause() pauses the element at 1000 ms (" + ctPaused + ")");
    ok(h.playing === true, "audio: playing stays true while paused (s8 resumes only when playing !== false)");
    advance(30000);
    ok(el.currentTime === ctPaused, "audio: 30 s later still at the same currentTime (" + el.currentTime + ")");
    try { r = h.resume(); } catch (e) { threw = true; }
    ok(!threw && (r === undefined || typeof r.then === "function"), "audio: resume() returns a promise or undefined, no throw");
    advance(100);
    ok(el.paused === false && el.currentTime === ctPaused + 100 && el.rewinds === 0 && AU.made === 1,
      "audio: resume plays on from the same point (" + el.currentTime + ", rewinds " + el.rewinds + ", made " + AU.made + ")");
    try { h.resume(); h.resume(); h.pause(); h.pause(); h.resume(); } catch (e) { threw = true; }
    ok(!threw && el.plays === 3 && el.pauses === 2, "audio: repeated pause/resume are no-ops (plays " + el.plays + ", pauses " + el.pauses + ")");
    h.stop();
    let r2;
    try { h.pause(); r2 = h.resume(); } catch (e) { threw = true; }
    ok(!threw && h.playing === false && r2 === undefined && el.plays === 3, "audio: after stop(), playing false and pause/resume are no-ops");
    // s8's own soundHold logic (src/screens/s8.js), with no captured element: the workaround path is not needed
    const h2 = G.audio.play("loopy", { loop: true }); const el2 = AU.last; const st = { soundHeld: false, done: false };
    const soundHold = (on, elCap) => {
      const hh = h2; if (!hh || hh.playing === false) return;
      if (on) { if (st.soundHeld) return; if (typeof hh.pause === "function") { hh.pause(); st.soundHeld = true; } else if (elCap && !elCap.paused) { elCap.pause(); st.soundHeld = true; } }
      else if (st.soundHeld) { st.soundHeld = false; if (st.done) return; const p = typeof hh.resume === "function" ? hh.resume() : elCap ? elCap.play() : null; if (p && p.catch) p.catch(() => {}); }
    };
    advance(600); soundHold(true, null); const c0 = el2.currentTime; advance(30000);
    const heldS8 = el2.paused && el2.currentTime === c0 && st.soundHeld;
    soundHold(false, null); advance(100);
    ok(heldS8 && el2.paused === false && el2.currentTime === c0 + 100 && el2.rewinds === 0,
      "audio: s8's soundHold works through h.pause/h.resume with no captured element (" + c0 + " -> " + el2.currentTime + ")");
    h2.stop();
    // no file / silent handle: no-ops, never throw
    const s1 = G.audio.play("nothing", {});
    let r3 = "x";
    try { s1.pause(); r3 = s1.resume(); s1.stop(); } catch (e) { threw = true; }
    ok(!threw && typeof s1.pause === "function" && typeof s1.resume === "function" && r3 === undefined && s1.playing === false,
      "audio: no file -> silent handle, pause/resume exist, are no-ops, resume returns undefined");
    // play() throwing or rejecting on resume: never throws, never an unhandled rejection
    const h3 = G.audio.play("loopy", { loop: true });
    h3.pause();
    AU.playRejects = true;
    let r4; try { r4 = h3.resume(); } catch (e) { threw = true; }
    let settled = "pending"; if (r4 && r4.then) r4.then(() => { settled = "resolved"; }, () => { settled = "rejected"; });
    await flush();
    AU.playRejects = false;
    h3.pause(); AU.playThrows = true;
    let r5 = "x"; try { r5 = h3.resume(); } catch (e) { threw = true; }
    AU.playThrows = false;
    ok(!threw && settled === "resolved" && r5 === undefined, "audio: resume never throws and never rejects (" + settled + ", " + r5 + ")");
    h3.stop();
  });

  /* ---------------------------------------------------------------- 2. kind-aware slots */
  await section("slots", async () => {
    G.assets.manifest = { images: { terminal: "t.png", chime: "c.png" }, audio: { wormhole: "w.mp3" } };
    ok(G.assets.url("wormhole", "image") === null, "slots: url('wormhole','image') is null when only the sound exists (" + G.assets.url("wormhole", "image") + ")");
    ok(G.assets.url("wormhole", "audio") === "w.mp3", "slots: url('wormhole','audio') is the sound");
    ok(G.assets.url("wormhole") === "w.mp3" && G.assets.url("terminal") === "t.png", "slots: one-argument form unchanged for existing callers");
    ok(G.assets.url("terminal", "audio") === null, "slots: url('terminal','audio') is null");
    ok(ui.imageSlot("wormhole") === null, "slots: imageSlot('wormhole') is null with only an mp3 (never a sound in a picture slot)");
    D.fire("pointerdown", { isTrusted: true });
    const n0 = AU.made;
    const hc = G.audio.play("chime", {});
    ok(AU.made === n0 && hc.playing === false, "slots: audio.play('chime') stays silent when only a picture exists");
    G.assets.manifest = { images: { wormhole: "w.png" }, audio: { wormhole: "w.mp3" } };
    const L = ui.imageSlot("wormhole");
    const bg = L && L.children[0] && L.children[0].style.backgroundImage;
    ok(L && /w\.png/.test(bg) && !/mp3/.test(bg), "slots: imageSlot('wormhole') uses the picture when both exist (" + bg + ")");
    const ha = G.audio.play("wormhole", { loop: true });
    ok(AU.last.src === "w.mp3", "slots: audio.play('wormhole') uses the sound when both exist (" + AU.last.src + ")");
    ha.stop();
    G.assets.manifest = { images: {}, audio: {} };
    ok(ui.imageSlot("terminal") === null, "slots: no URL -> imageSlot returns null");
  });

  /* ---------------------------------------------------------------- 3. transitions */
  await section("nav", async () => {
    G.go("A"); advance(3000);
    ok(sectionOf("A") && mounts.A === 1, "nav: A mounted");
    const tGo = NOW;
    G.go("B");
    const a = leavingOf("A");
    ok(a && anim(a, "leave"), "nav: A is leaving with its 550 ms fade");
    advance(200);
    hide();
    advance(30000);
    const la = anim(a, "leave");
    ok(la.playState === "paused" && la.currentTime === 200, "nav: hidden 30 s at 200 ms: leave fade held at 200 ms (" + la.playState + " " + la.currentTime + ")");
    ok(a.parentNode === box, "nav: the leaving screen is still there while hidden");
    ok(!sectionOf("B") && !mounts.B, "nav: B not mounted while hidden (mounted " + (mounts.B || 0) + ")");
    ok(!errMsgs().some((m) => /watchdog|not mounted/.test(m)), "nav: watchdog did not fire while hidden (" + errMsgs() + ")");
    show();
    const back = NOW;
    ok(la.playState === "running", "nav: on return the leave fade plays on");
    advance(349);
    const notYet = !mounts.B;
    advance(1);
    ok(notYet && mounts.B === 1, "nav: B mounts after the 350 ms of fade left (" + (NOW - back) + " ms after return)");
    advance(20);
    ok(!a.parentNode, "nav: the old screen is removed at 550 + 20 ms of shown time");
    const b = sectionOf("B");
    advance(12 + 300);   // the enter fade starts 32 ms (two frames) after the mount
    const eb = anim(b, "enter");
    ok(eb && Math.round(eb.currentTime) === 300, "nav: B's enter fade has run 300 ms (" + (eb && eb.currentTime) + ")");
    hide();
    advance(30000);
    ok(eb.playState === "paused" && eb.currentTime === 300, "nav: hidden 30 s mid-enter: fade held at 300 ms (" + eb.playState + " " + eb.currentTime + ")");
    show();
    advance(100);
    ok(eb.currentTime === 400, "nav: enter fade continues from where it was (" + eb.currentTime + ")");
    advance(1000);
    // after the fade (+50 ms) the core no longer holds the entered screen
    const later = fakeAnim("own", 5000); b.anims.push(later);
    hide(); advance(1000);
    ok(later.playState === "running", "nav: the core's enter hold is released after the fade");
    show();
    ok(G.current() === "B" && box.children.length === 1, "nav: one screen at the end (" + box.children.length + ")");
    void tGo;

    // stuck: the old screen's fade says 10 s, so the mount would wait; the watchdog rescues at 3 s of shown time
    LEAVE_MS = 10000;
    G.go("C");
    advance(1000);
    hide();
    advance(30000);
    ok(!mounts.C && !errMsgs().some((m) => /not mounted/.test(m)), "watchdog: does not fire during 30 s hidden (C mounted " + (mounts.C || 0) + ")");
    show();
    advance(1999);
    const notYet2 = !mounts.C;
    advance(1);
    ok(notYet2 && mounts.C === 1 && errMsgs().some((m) => /screen C not mounted/.test(m)), "watchdog: rescues the stuck navigation at 3 s of shown time (" + errMsgs() + ")");
    ok(!leavingOf("B") && box.children.length === 1, "watchdog: the stuck old screen is taken away (" + box.children.length + ")");
    LEAVE_MS = 550;
    advance(5000);
  });

  /* ---------------------------------------------------------------- 4. imageSlot */
  // Mount screen S whose mount makes the slot (stage after it), and step the clock until it has mounted.
  // Returns { L, root, stage, init, got (onfail calls), fl (failed value), ld (loaded value) }; times below are
  // from the mount, which is when the picture starts loading.
  function slotScreen(url) {
    G.assets.manifest = { images: { pic: url }, audio: {} };
    const o = { got: [], fl: null, ld: null };
    G.screen("S", { mount(root) {
      const L = ui.imageSlot("pic"); const stage = new El("div"); stage.className = "stage";
      o.L = L; o.root = root; o.stage = stage;
      o.init = L ? { st: st(L), kids: kids(L) } : null;
      if (L) root.appendChild(L);
      root.appendChild(stage);
      if (L) {
        L.onfail = (r) => o.got.push(r);
        if (L.failed && L.failed.then) L.failed.then((v) => { o.fl = v; });
        if (L.loaded && L.loaded.then) L.loaded.then((v) => { o.ld = v; });
      }
    } });
    const n = mounts.S || 0;
    G.go("S");
    for (let k = 0; k < 5000 && !o.root; k++) advance(1);
    mounts.S = n + 1;
    return o;
  }
  const kids = (L) => L ? L.children.map((c) => c.style.opacity) : [];
  const st = (L) => L && L.getAttribute("data-g0-slot");
  const hiddenInit = (o) => o.init && o.init.st === "loading" && o.init.kids.length === 2 && o.init.kids.every((x) => x === "0");
  await section("slot load", async () => {
    const o = slotScreen("fast.png");
    ok(hiddenInit(o), "slot load: starts hidden, data-g0-slot=loading (" + JSON.stringify(o.init) + ")");
    advance(10); await flush();
    ok(st(o.L) === "loaded" && kids(o.L).every((x) => x === "") && o.L.children.every((c) => !c.style.transition) && o.L.parentNode === o.root,
      "slot load: shown once loaded at 10 ms, at once (no fade when within 150 ms) (" + st(o.L) + ", " + kids(o.L) + ")");
    ok(o.ld && o.ld.late === false, "slot load: layer.loaded resolves");
    advance(6000); await flush();
    ok(st(o.L) === "loaded" && o.L.parentNode === o.root && o.fl === null && o.got.length === 0, "slot load: no failure later");
  });
  await section("slot 404", async () => {
    const o = slotScreen("missing.png");
    ok(hiddenInit(o), "slot 404: starts hidden");
    advance(29); await flush();
    const before = st(o.L) === "loading" && o.L.parentNode === o.root;
    advance(1); await flush();
    ok(before && st(o.L) === "failed" && !o.L.parentNode, "slot 404: on the error it removes itself, data-g0-slot=failed (" + st(o.L) + ")");
    ok(o.fl && o.fl.reason === "error" && JSON.stringify(o.got) === '["error"]', "slot 404: failed resolves {reason:error}, onfail('error') once (" + JSON.stringify(o.fl) + JSON.stringify(o.got) + ")");
    ok(o.root.children.length === 1 && o.root.children[0] === o.stage, "slot 404: nothing of the layer is left on the screen");
  });
  await section("slot slow 3 s", async () => {
    const o = slotScreen("slow3.png");
    advance(2999); await flush();
    const before = st(o.L) === "loading" && kids(o.L).every((x) => x === "0") && o.L.parentNode === o.root;
    advance(1); await flush();
    ok(before && st(o.L) === "loaded" && kids(o.L).every((x) => x === "") && o.L.children.every((c) => /opacity/.test(c.style.transition || "")) && o.L.parentNode === o.root,
      "slot slow 3 s: hidden until 3 s, then fades in (" + st(o.L) + ", " + kids(o.L) + ")");
    advance(5000); await flush();
    ok(st(o.L) === "loaded" && o.L.parentNode === o.root && o.fl === null && o.got.length === 0, "slot slow 3 s: no timeout afterwards");
  });
  await section("slot slow 6 s", async () => {
    const o = slotScreen("slow6.png");
    advance(3999); await flush();
    const at3999 = st(o.L) === "loading" && o.L.parentNode === o.root;
    advance(1); await flush();
    ok(at3999 && st(o.L) === "failed" && !o.L.parentNode && JSON.stringify(o.got) === '["timeout"]' && o.fl && o.fl.reason === "timeout",
      "slot slow 6 s: at 4 s removed, failed {reason:timeout}, onfail once (" + st(o.L) + ", " + JSON.stringify(o.got) + ")");
    advance(2000); await flush();
    ok(st(o.L) === "loaded" && o.L.parentNode === o.root && o.root.children.indexOf(o.L) === 0 && o.root.children[1] === o.stage && o.ld && o.ld.late === true,
      "slot slow 6 s: late load at 6 s puts it back at its place, data-g0-slot=loaded (" + st(o.L) + ", index " + (o.root ? o.root.children.indexOf(o.L) : "-") + ")");
    ok(kids(o.L).every((x) => x === "") && o.L.children.every((c) => /opacity/.test(c.style.transition || "")), "slot slow 6 s: the late load fades in");
    ok(JSON.stringify(o.got) === '["timeout"]', "slot slow 6 s: onfail not called again");
  });
  await section("slot shown time", async () => {
    const o = slotScreen("never.png");
    advance(1000);
    hide(); advance(30000); await flush();
    const heldOk = st(o.L) === "loading" && o.L.parentNode === o.root;
    show();
    advance(2999); await flush();
    const still = st(o.L) === "loading";
    advance(1); await flush();
    ok(heldOk && still && st(o.L) === "failed", "slot: the 4 s limit counts shown time only (30 s hidden did not count)");
  });
  await section("slot unmount", async () => {
    const o = slotScreen("slow3.png");
    advance(1000);
    G.go("A"); advance(10000); await flush();
    ok(st(o.L) === "loading" && o.fl === null && o.got.length === 0, "slot: after unmount, no load/fail handling (" + st(o.L) + ")");
  });
  await section("slot none", async () => {
    G.assets.manifest = { images: {}, audio: {} };
    ok(ui.imageSlot("pic") === null, "slot: no URL -> null");
  });

  console.error = origErr;
  const real = errs.filter((e) => !/not mounted/.test(e));
  ok(real.length === 0, "no core errors (" + real.slice(0, 3).join(" | ") + ")");
  console.log(`l25_test: ${passes} passed, ${fails} failed`);
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error = origErr; console.log("  CRASH " + (e && e.stack || e)); console.log(`l25_test: ${passes} passed, ${fails + 1} failed`); process.exit(1); });
