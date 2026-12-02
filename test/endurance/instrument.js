/* L30 endurance instrumentation (test-only, never part of the app). Installed as an init script before
   any app script runs. Config comes from window.__L30CFG = { k, frozenMs, ranges: [[startLine, endLine,
   label], ...] } where the line ranges are those of each <script>/* label *\/ in the served page.

   1. Time warp ("fast virtual clock"): performance.now, Date, setTimeout/setInterval delays and the
      requestAnimationFrame timestamp all run k times faster than real time (k = 1 is real time). Frames
      stay real browser frames. CSS animations are sped up by the driver (CDP Animation.setPlaybackRate).
   2. Wrappers that record, with the script label of the caller (from the stack), every listener add/remove,
      timer, interval, animation frame, canvas context, observer, object URL and Audio element. Targets and
      callbacks are held by WeakRef only, so the instrument itself retains nothing.
   3. Frame windows: a native rAF sampler plus per-frame time spent inside app rAF callbacks.
   Everything the harness itself needs goes through the saved natives and is never counted. */
(function () {
  "use strict";
  var CFG = window.__L30CFG || {};
  var N = {
    now: performance.now.bind(performance), Date: Date,
    st: window.setTimeout, ct: window.clearTimeout, si: window.setInterval, ci: window.clearInterval,
    raf: window.requestAnimationFrame, caf: window.cancelAnimationFrame,
    add: EventTarget.prototype.addEventListener, remove: EventTarget.prototype.removeEventListener,
    getContext: HTMLCanvasElement.prototype.getContext, createElement: Document.prototype.createElement
  };
  var PAGE = String(location.href).split("#")[0].split("?")[0];

  /* ------------------------------------------------------------ time warp */
  var k = CFG.k || 1, baseReal = N.now(), baseVirt = baseReal;
  function vnow() { return baseVirt + (N.now() - baseReal) * k; }
  function setK(x) { baseVirt = vnow(); baseReal = N.now(); k = x > 0 ? x : 1; return k; }
  var dateOff = (CFG.frozenMs != null ? CFG.frozenMs : N.Date.now()) - vnow();
  function wnow() { return Math.floor(dateOff + vnow()); }
  performance.now = function now() { return vnow(); };
  var D0 = N.Date;
  function WDate() {
    if (!new.target) return new D0(wnow()).toString();
    if (!arguments.length) return new D0(wnow());
    var a = [null]; for (var i = 0; i < arguments.length; i++) a.push(arguments[i]);
    return new (Function.prototype.bind.apply(D0, a))();
  }
  WDate.prototype = D0.prototype;
  WDate.now = wnow; WDate.parse = D0.parse; WDate.UTC = D0.UTC;
  window.Date = WDate;

  /* ------------------------------------------------------------ labels from the stack */
  var RANGES = (CFG.ranges || []).slice().sort(function (a, b) { return a[0] - b[0]; });
  function rangeAt(line) {
    for (var i = RANGES.length - 1; i >= 0; i--) if (line >= RANGES[i][0]) return line <= RANGES[i][1] ? RANGES[i] : null;
    return null;
  }
  function cur() { try { return window.Gate0 && Gate0.current ? Gate0.current() : null; } catch (e) { return null; } }
  function lab() {
    var lim = Error.stackTraceLimit;
    Error.stackTraceLimit = 40;
    var s = String(new Error().stack || "");
    Error.stackTraceLimit = lim;
    var names = [], lines = [];
    s.split("\n").forEach(function (ln) {
      if (ln.indexOf(PAGE) < 0) return;
      var m = /:(\d+):(\d+)\)?\s*$/.exec(ln);
      if (!m) return;
      var r = rangeAt(+m[1]);
      if (!r) return;
      if (names[names.length - 1] !== r[2]) { names.push(r[2]); lines.push(r[2] + ":" + (+m[1] - r[0])); }
    });
    var first = names[0] || "(no app frame)", owner = null;
    for (var i = 0; i < names.length; i++) if (!/^core\//.test(names[i]) && names[i] !== "boot") { owner = names[i]; break; }
    owner = owner || first;
    var at = lines[Math.max(0, names.indexOf(owner))] || "";
    return { owner: owner, first: first, key: owner + (first !== owner ? " via " + first : ""), at: at, scr: cur() };
  }
  var labCache = new WeakMap();
  function labFn(fn) {
    if (fn && (typeof fn === "function" || typeof fn === "object")) {
      var c = labCache.get(fn);
      if (!c) { c = lab(); labCache.set(fn, c); }
      return c;
    }
    return lab();
  }

  /* ------------------------------------------------------------ timers */
  var pendT = new Map(), ivals = new Map(), timerAdds = 0;
  window.setTimeout = function setTimeout(fn, ms) {
    var args = Array.prototype.slice.call(arguments, 2), id;
    var rec = { L: labFn(fn), ms: +ms || 0 };
    timerAdds++;
    id = N.st.call(window, function () {
      pendT.delete(id);
      if (typeof fn === "function") return fn.apply(this, args);
      (0, eval)(String(fn));
    }, Math.max(0, +ms || 0) / k);
    pendT.set(id, rec);
    return id;
  };
  window.setInterval = function setInterval(fn, ms) {
    var args = Array.prototype.slice.call(arguments, 2);
    var id = N.si.call(window, function () { if (typeof fn === "function") return fn.apply(this, args); }, Math.max(0, +ms || 0) / k);
    ivals.set(id, { L: labFn(fn), ms: +ms || 0 });
    return id;
  };
  window.clearTimeout = function clearTimeout(id) { pendT.delete(id); ivals.delete(id); return N.ct.call(window, id); };
  window.clearInterval = function clearInterval(id) { pendT.delete(id); ivals.delete(id); return N.ci.call(window, id); };

  /* ------------------------------------------------------------ animation frames */
  var pendR = new Map(), rafCount = {}, frameV = { n: -1, v: 0 };
  var W = { on: false, last: null, samples: [], script: {}, cb: {} };      // frame window
  var S8 = { t: 0, last: 0 };                                             // replica of s8's journey clock
  window.requestAnimationFrame = function requestAnimationFrame(cb) {
    var L = labFn(cb), id;
    id = N.raf.call(window, function (ts) {
      pendR.delete(id);
      if (frameV.n !== ts) { frameV.n = ts; frameV.v = vnow(); }
      rafCount[L.owner] = (rafCount[L.owner] || 0) + 1;
      if (L.owner === "screens/s8.js") {
        S8.t += S8.last ? Math.min(50, Math.max(0, frameV.v - S8.last)) : 16;
        S8.last = frameV.v;
      }
      var t0 = W.on ? N.now() : 0;
      try { return cb(frameV.v); } finally {
        if (W.on) {
          var d = N.now() - t0;
          W.script[ts] = (W.script[ts] || 0) + d;
          var c = W.cb[L.owner] || (W.cb[L.owner] = { n: 0, total: 0, max: 0 });
          c.n++; c.total += d; if (d > c.max) c.max = d;
        }
      }
    });
    pendR.set(id, L);
    return id;
  };
  window.cancelAnimationFrame = function cancelAnimationFrame(id) { pendR.delete(id); return N.caf.call(window, id); };

  /* ------------------------------------------------------------ event listeners */
  var recs = new Set(), byTarget = new WeakMap(), addCount = {};
  function capOf(o) { return typeof o === "boolean" ? o : !!(o && o.capture); }
  function kindOf(t) {
    if (t === window) return "window";
    if (t === document) return "document";
    if (typeof Node === "function" && t instanceof Node) return "node";
    return (t && t.constructor && t.constructor.name) || "other";
  }
  function find(list, type, fn, cap) {
    for (var i = 0; i < list.length; i++) {
      var r = list[i];
      if (r.type === type && r.cap === cap && r.f.deref() === fn) return i;
    }
    return -1;
  }
  function drop(t, r) {
    recs.delete(r);
    var list = byTarget.get(t);
    if (list) { var i = list.indexOf(r); if (i >= 0) list.splice(i, 1); }
  }
  EventTarget.prototype.addEventListener = function addEventListener(type, fn, opts) {
    var res = N.add.apply(this, arguments);
    try {
      if (fn && (typeof fn === "function" || typeof fn === "object")) {
        var cap = capOf(opts), list = byTarget.get(this);
        if (!list) { list = []; byTarget.set(this, list); }
        if (find(list, String(type), fn, cap) < 0) {
          var L = lab(), self = this;
          var r = { t: new WeakRef(this), f: new WeakRef(fn), type: String(type), cap: cap, L: L, kind: kindOf(this) };
          recs.add(r); list.push(r);
          addCount[L.owner] = (addCount[L.owner] || 0) + 1;
          var tw = r.t;
          if (opts && typeof opts === "object" && opts.once) {
            N.add.call(this, type, function () { var t = tw.deref(); if (t) drop(t, r); }, { once: true, capture: cap });
          }
          if (opts && typeof opts === "object" && opts.signal && typeof opts.signal.addEventListener === "function") {
            N.add.call(opts.signal, "abort", function () { var t = tw.deref(); if (t) drop(t, r); }, { once: true });
          }
        }
      }
    } catch (e) { /* the instrument never breaks the app */ }
    return res;
  };
  EventTarget.prototype.removeEventListener = function removeEventListener(type, fn, opts) {
    try {
      var list = byTarget.get(this);
      if (list) { var i = find(list, String(type), fn, capOf(opts)); if (i >= 0) { recs.delete(list[i]); list.splice(i, 1); } }
    } catch (e) { /* ignore */ }
    return N.remove.apply(this, arguments);
  };

  /* ------------------------------------------------------------ canvases and contexts */
  var ctxRecs = [], ctxMade = {}, canvasMade = 0, audioRecs = [], audioMade = 0;
  HTMLCanvasElement.prototype.getContext = function getContext(type) {
    var c = N.getContext.apply(this, arguments);
    try {
      if (c && !this.__l30ctx) {
        this.__l30ctx = 1;
        var r = { c: new WeakRef(this), type: String(type), L: lab(), lost: false };
        ctxRecs.push(r);
        ctxMade[r.type] = (ctxMade[r.type] || 0) + 1;
        if (/webgl/.test(r.type)) N.add.call(this, "webglcontextlost", function () { r.lost = true; });
      }
    } catch (e) { /* ignore */ }
    return c;
  };
  Document.prototype.createElement = function createElement(tag) {
    var el = N.createElement.apply(this, arguments);
    try {
      var t = String(tag).toLowerCase();
      if (t === "canvas") canvasMade++;
      else if (t === "audio" || t === "video") { audioMade++; audioRecs.push({ a: new WeakRef(el), L: lab() }); }
    } catch (e) { /* ignore */ }
    return el;
  };
  if (typeof window.Audio === "function") {
    var A0 = window.Audio;
    var WA = function Audio(src) {
      var a = arguments.length ? new A0(src) : new A0();
      try { audioMade++; audioRecs.push({ a: new WeakRef(a), L: lab() }); } catch (e) { /* ignore */ }
      return a;
    };
    WA.prototype = A0.prototype;
    window.Audio = WA;
  }

  /* ------------------------------------------------------------ observers */
  var obsRecs = [], obsMap = new WeakMap();
  ["MutationObserver", "ResizeObserver", "IntersectionObserver"].forEach(function (name) {
    var B = window[name];
    if (typeof B !== "function") return;
    var Wr = class extends B {
      constructor(cb, o) {
        super(cb, o);
        var r = { o: new WeakRef(this), kind: name, L: lab(), n: 0 };
        obsRecs.push(r); obsMap.set(this, r);
      }
      observe() { var r = obsMap.get(this); if (r) r.n = name === "MutationObserver" ? 1 : r.n + 1; return super.observe.apply(this, arguments); }
      disconnect() { var r = obsMap.get(this); if (r) r.n = 0; return super.disconnect.apply(this, arguments); }
    };
    if (B.prototype.unobserve) Wr.prototype.unobserve = function () { var r = obsMap.get(this); if (r && r.n > 0) r.n--; return B.prototype.unobserve.apply(this, arguments); };
    Object.defineProperty(Wr, "name", { value: name });
    window[name] = Wr;
  });

  /* ------------------------------------------------------------ object URLs */
  var urls = new Map(), urlMade = 0;
  if (window.URL && URL.createObjectURL) {
    var cou = URL.createObjectURL, rou = URL.revokeObjectURL;
    URL.createObjectURL = function createObjectURL(o) { var u = cou.apply(URL, arguments); urlMade++; urls.set(u, lab()); return u; };
    URL.revokeObjectURL = function revokeObjectURL(u) { urls.delete(u); return rou.apply(URL, arguments); };
  }

  /* ------------------------------------------------------------ long tasks */
  var longTasks = [];
  try {
    new PerformanceObserver(function (list) {
      list.getEntries().forEach(function (e) {
        longTasks.push({ start: Math.round(e.startTime), dur: Math.round(e.duration), scr: cur(), win: W.on ? W.name : null });
      });
    }).observe({ type: "longtask", buffered: true });
  } catch (e) { /* not supported */ }

  /* ------------------------------------------------------------ reports */
  function bump(o, key, n) { o[key] = (o[key] || 0) + (n == null ? 1 : n); }
  function rest() {
    var out = { win: { total: 0, byType: {}, byOwner: {}, keys: {} }, doc: { total: 0, byType: {}, byOwner: {}, keys: {} },
      nodeLive: 0, timers: { total: 0, byOwner: {} }, intervals: { total: 0, byOwner: {} },
      rafPending: { total: 0, byOwner: {} }, anim: { total: 0, byKey: {} }, harness: {} };
    recs.forEach(function (r) {
      var t = r.t.deref();
      if (!t) { recs.delete(r); return; }
      if (r.L.owner === "(no app frame)") { bump(out.harness, r.kind + " " + r.type); return; }
      if (r.kind === "window" || r.kind === "document") {
        var b = r.kind === "window" ? out.win : out.doc;
        b.total++; bump(b.byType, r.type); bump(b.byOwner, r.L.owner); bump(b.keys, r.type + " | " + r.L.key + " @" + r.L.at);
      } else if (r.kind === "node" && t.isConnected) out.nodeLive++;
    });
    pendT.forEach(function (r) { out.timers.total++; bump(out.timers.byOwner, r.L.key + " (" + r.ms + "ms)"); });
    ivals.forEach(function (r) { out.intervals.total++; bump(out.intervals.byOwner, r.L.key + " (" + r.ms + "ms)"); });
    pendR.forEach(function (L) { out.rafPending.total++; bump(out.rafPending.byOwner, L.key); });
    try {
      document.getAnimations().forEach(function (a) {
        if (a.playState !== "running") return;
        out.anim.total++;
        var t = a.effect && a.effect.target, scr = t && t.closest ? t.closest("[data-screen]") : null;
        var nm = a.animationName || a.transitionProperty || a.id || a.constructor.name;
        var who = t ? (scr ? scr.getAttribute("data-screen") : (t.className && typeof t.className === "string" ? "." + t.className.split(/\s+/)[0] : t.tagName.toLowerCase())) : "-";
        bump(out.anim.byKey, nm + " on " + who);
      });
    } catch (e) { out.anim.error = String(e); }
    var cvs = document.querySelectorAll("canvas"), cvKeys = {};
    Array.prototype.forEach.call(cvs, function (c) { bump(cvKeys, c.className || "(no class)"); });
    out.canvasDom = { total: cvs.length, byClass: cvKeys };
    out.domElements = document.getElementsByTagName("*").length;
    var chars = 0;
    try { for (var i = 0; i < localStorage.length; i++) { var key = localStorage.key(i); chars += key.length + (localStorage.getItem(key) || "").length; } } catch (e) { chars = -1; }
    out.storageChars = chars;
    var j = null;
    try { j = window.Gate0 ? Gate0.store.get("journal", []) : null; } catch (e) { j = null; }
    out.journal = j;
    out.urls = { made: urlMade, outstanding: urls.size, byOwner: {} };
    urls.forEach(function (L) { bump(out.urls.byOwner, L.key); });
    out.made = { canvas: canvasMade, contexts: Object.assign({}, ctxMade), audio: audioMade, timers: timerAdds, listenersByOwner: Object.assign({}, addCount) };
    try { out.snapshot = Gate0.debug.snapshot(); } catch (e) { out.snapshot = { error: String(e) }; }
    try { out.three = window.__L30three ? JSON.parse(JSON.stringify(window.__L30three)) : null; } catch (e) { out.three = null; }
    out.screen = cur();
    return out;
  }
  // After a forced GC (the driver runs HeapProfiler.collectGarbage between rest() and this).
  function restWeak() {
    var out = { detached: { total: 0, keys: {} }, other: { total: 0, keys: {} }, ctx: { alive: 0, attached: 0, detached: 0, keys: {}, lostWebgl: 0, webglMade: 0 },
      observers: { total: 0, keys: {} }, audioAlive: 0 };
    recs.forEach(function (r) {
      var t = r.t.deref();
      if (!t) { recs.delete(r); return; }
      if (r.L.owner === "(no app frame)") return;
      if (r.kind === "node" && !t.isConnected) { out.detached.total++; bump(out.detached.keys, r.type + " | " + r.L.key + " @" + r.L.at); }
      else if (r.kind !== "node" && r.kind !== "window" && r.kind !== "document") { out.other.total++; bump(out.other.keys, r.kind + " " + r.type + " | " + r.L.key); }
    });
    ctxRecs = ctxRecs.filter(function (r) {
      var c = r.c.deref();
      if (/webgl/.test(r.type)) { out.ctx.webglMade++; if (r.lost) out.ctx.lostWebgl++; }
      if (!c) return /webgl/.test(r.type); // keep webgl records for the made/lost totals
      out.ctx.alive++;
      if (c.isConnected) out.ctx.attached++; else out.ctx.detached++;
      bump(out.ctx.keys, r.type + (c.isConnected ? " attached" : " detached") + " | " + r.L.key + " @" + r.L.at);
      return true;
    });
    obsRecs = obsRecs.filter(function (r) {
      var o = r.o.deref();
      if (!o) return false;
      if (r.n > 0 && r.L.owner === "(no app frame)") { out.observers.harness = (out.observers.harness || 0) + 1; return true; }
      if (r.n > 0) { out.observers.total++; bump(out.observers.keys, r.kind + " | " + r.L.key + " @" + r.L.at); }
      return true;
    });
    audioRecs = audioRecs.filter(function (r) { if (r.a.deref()) { out.audioAlive++; return true; } return false; });
    return out;
  }
  function rafCounts() { return Object.assign({}, rafCount); }
  function winStart(name) {
    W.on = true; W.name = name; W.last = null; W.samples = []; W.script = {}; W.cb = {};
    W.lt0 = longTasks.length;
    N.raf.call(window, function sample(ts) {
      if (!W.on) return;
      if (W.last != null) W.samples.push(ts - W.last);
      W.last = ts;
      N.raf.call(window, sample);
    });
  }
  function winStop() {
    W.on = false;
    var s = W.samples.slice(1), sc = Object.keys(W.script).map(function (key) { return W.script[key]; });
    var sorted = s.slice().sort(function (a, b) { return b - a; });
    var avg = s.length ? s.reduce(function (a, b) { return a + b; }, 0) / s.length : 0;
    var scAvg = sc.length ? sc.reduce(function (a, b) { return a + b; }, 0) / sc.length : 0;
    return { name: W.name, frames: s.length, avg: +avg.toFixed(1), max: +(sorted[0] || 0).toFixed(1),
      top: sorted.slice(0, 5).map(function (x) { return +x.toFixed(1); }),
      p95: +(sorted[Math.floor(sorted.length * 0.05)] || 0).toFixed(1),
      over50: s.filter(function (x) { return x > 50; }).length,
      scriptAvg: +scAvg.toFixed(1), scriptMax: +Math.max.apply(null, sc.concat([0])).toFixed(1),
      cb: JSON.parse(JSON.stringify(W.cb)), longTasks: longTasks.slice(W.lt0) };
  }
  window.__L30 = {
    setK: setK, k: function () { return k; }, vnow: vnow, rest: rest, restWeak: restWeak, rafCounts: rafCounts,
    winStart: winStart, winStop: winStop, longTasks: function () { return longTasks.slice(); },
    s8: function () { return S8.t; }, s8reset: function () { S8.t = 0; S8.last = 0; },
    session: function () { try { return JSON.parse(JSON.stringify(Gate0.session)); } catch (e) { return null; } },
    nst: function (fn, ms) { return N.st.call(window, fn, ms); }
  };
})();
