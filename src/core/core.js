/* Gate 0 core — the global contract every screen is written against (ARCHITECTURE.md section 4).
   Classic script, no imports. Load order: core.js, copy.js, fx.js, then content and screens, then boot. */
(function () {
  "use strict";
  var G = (window.Gate0 = window.Gate0 || {});

  /* ---------------------------------------------------------------- config */
  // Mailchimp settings live only in src/core/mail-config.js (Records worker; docs/mailchimp_setup.md),
  // which defines Gate0.config.mailchimp and Gate0.config.mailSend. Core never writes them; with no
  // settings, mail.subscribe resolves {status:"pending"}.
  G.config = G.config || {};

  var FLOW = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "home"];
  var FADE_MS = 700;
  var SLOT_WAIT_MS = 4000;  // shown time a picture slot waits for its file before it gives up (L25)
  var SLOT_QUICK_MS = 150;  // a picture loaded within this much shown time appears with the screen, no fade

  /* ---------------------------------------------------------------- store */
  var memory = {};
  var ls = null;
  try {
    ls = window.localStorage;
    var probe = "gate0.__probe";
    ls.setItem(probe, "1");
    ls.removeItem(probe);
  } catch (e) { ls = null; }

  G.store = {
    get: function (key, fallback) {
      var raw = null;
      try { raw = ls ? ls.getItem("gate0." + key) : null; } catch (e) { raw = null; }
      if (raw == null && Object.prototype.hasOwnProperty.call(memory, key)) raw = memory[key];
      if (raw == null) return fallback;
      try { return JSON.parse(raw); } catch (e) { return fallback; }
    },
    set: function (key, value) {
      var raw;
      try { raw = JSON.stringify(value); } catch (e) { return false; }
      memory[key] = raw;
      try { if (ls) { ls.setItem("gate0." + key, raw); return true; } } catch (e) { /* in memory only */ }
      return false;
    }
  };

  /* ---------------------------------------------------------------- session */
  function blankSession() {
    return {
      night: null, wishCategory: null, text: "", ride: null, affirmation: null,
      futureNote: null, action: null, actionAccepted: false, email: null
    };
  }
  G.session = blankSession();
  G.newNight = function () {
    G.session = blankSession();
    return G.session;
  };

  /* ---------------------------------------------------------------- per-screen scope */
  // Everything created for the mounted screen (timers, overlay canvases, looping audio, listeners)
  // is collected here and torn down on unmount.
  var scope = newScope();
  function newScope() { return { timers: [], cleanups: [], dead: false }; }
  function disposeScope(s) {
    s.dead = true;
    s.timers.forEach(function (t) { clearTimeout(t); });
    s.timers.length = 0;
    var fns = s.cleanups.splice(0);
    fns.forEach(function (fn) { try { fn(); } catch (e) { report(e); } });
  }
  G._scope = function () { return scope; }; // internal: fx.js and audio register cleanups here
  G._onUnmount = function (fn) { scope.cleanups.push(fn); };

  // Event listeners guarded for a bare window/document (Node test stand-ins have no addEventListener).
  function on(target, type, fn, opts) {
    try {
      if (target && typeof target.addEventListener === "function") { target.addEventListener(type, fn, opts); return true; }
    } catch (e) { /* no events here */ }
    return false;
  }
  function off(target, type, fn, opts) {
    try { if (target && typeof target.removeEventListener === "function") target.removeEventListener(type, fn, opts); }
    catch (e) { /* ignore */ }
  }
  var doc = typeof document !== "undefined" ? document : null;

  /* ---------------------------------------------------------------- error record */
  // Every error the core catches, plus window errors and unhandled rejections, is recorded here (never
  // alerted). The last few show in the #debug overlay and in Gate0.debug.snapshot().
  var errLog = [];
  var errTotal = 0;
  var ERR_KEEP = 20;
  function errText(e) {
    if (e == null) return "unknown";
    if (typeof e === "string") return e;
    var m = e.message || (e.reason && e.reason.message) || "";
    try { m = m || String(e); } catch (x) { m = "unknown"; }
    return m;
  }
  function record(e, kind, quiet) {
    var item = {
      message: String(errText(e)).slice(0, 240),
      screen: current ? current.id : null,
      kind: kind || "error",
      at: Date.now()
    };
    errLog.push(item);
    errTotal++;
    if (errLog.length > ERR_KEEP) errLog.shift();
    if (!quiet && window.console) { try { console.error("[Gate0]", kind || "", e); } catch (x) { /* ignore */ } }
    if (debugView) debugView.render();
    return item;
  }
  function report(e, kind) { record(e, kind); }

  // Window-level errors: recorded only. The browser already logs them, so no console call here.
  on(window, "error", function (ev) {
    if (!ev || (ev.target && ev.target !== window)) return; // resource load errors (fonts, CDN) are not bugs
    record(ev.error || ev.message, "window", true);
  });
  on(window, "unhandledrejection", function (ev) {
    record(ev && ev.reason != null ? ev.reason : "rejected promise", "rejection", true);
  });

  /* ---------------------------------------------------------------- ui */
  var reducedMQ = null;
  try { reducedMQ = typeof window.matchMedia === "function" ? window.matchMedia("(prefers-reduced-motion: reduce)") : null; }
  catch (e) { reducedMQ = null; }

  var ui = {
    el: function (tag, cls, text) {
      var n = document.createElement(tag || "div");
      if (cls) n.className = cls;
      if (text != null) n.textContent = text;
      return n;
    },

    button: function (label, onTap, kind) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "g0-btn " + (kind === "text" ? "g0-btn--text" : "g0-btn--primary");
      b.textContent = label;
      if (onTap) b.addEventListener("click", function (ev) { onTap(ev); });
      return b;
    },

    // lines: a string, an array of strings, or an array of stanzas (arrays of strings).
    text: function (lines, cls) {
      var box = ui.el("div", "g0-text" + (cls ? " " + cls : ""));
      toStanzas(lines).forEach(function (st) {
        var s = ui.el("div", "g0-stanza");
        st.forEach(function (line) { s.appendChild(ui.el("span", "g0-line", line)); });
        box.appendChild(s);
      });
      return box;
    },

    // Lines appear one by one inside container. "" or a stanza boundary adds stanzaGap.
    // Pausable by default (lines never advance while the page is hidden); opts.pausable === false opts out.
    reveal: function (container, lines, opts) {
      opts = opts || {};
      var timing = opts.pausable === false ? null : { pausable: true };
      var gap = opts.gap != null ? opts.gap : 1400;
      var stanzaGap = opts.stanzaGap != null ? opts.stanzaGap : 2200;
      var stanzas = toStanzas(lines);
      var box = container.classList && container.classList.contains("g0-text")
        ? container : container.appendChild(ui.el("div", "g0-text"));
      var queue = [];
      stanzas.forEach(function (st, si) {
        var s = ui.el("div", "g0-stanza");
        box.appendChild(s);
        st.forEach(function (line, li) {
          var span = ui.el("span", "g0-line g0-pending", line);
          s.appendChild(span);
          queue.push({ node: span, wait: queue.length === 0 ? 0 : (li === 0 && si > 0 ? stanzaGap : gap) });
        });
      });
      return new Promise(function (resolve) {
        var i = 0;
        (function step() {
          if (i >= queue.length) { ui.later(resolve, 900, timing); return; }
          var item = queue[i++];
          ui.later(function () {
            item.node.classList.remove("g0-pending");
            item.node.classList.add("g0-shown");
            step();
          }, item.wait, timing);
        })();
      });
    },

    // Full-bleed image layer with its dark scrim, or null when the slot has no picture file (image
    // slots only: never the sound that shares an id). The caller places it (usually root.prepend(layer)).
    // L25: the picture and its scrim start hidden (inline opacity 0 on the two children; the layer itself
    // is left to the screen) and show only once the file has loaded: at once when it loads within
    // SLOT_QUICK_MS of shown time, else with a fade. On a load error, or SLOT_WAIT_MS of shown time
    // without a load, the layer removes itself, gets data-g0-slot="failed", resolves layer.failed
    // ({reason:"error"|"timeout"}; never rejects) and calls layer.onfail(reason) if the screen set it.
    // A late load after the timeout puts the layer back where it was and fades it in
    // (data-g0-slot="loaded", layer.loaded resolves). Nothing happens after the screen unmounts.
    imageSlot: function (slotId) {
      var url = G.assets.url(slotId, "image");
      if (!url) return null;
      var s = scope;
      var layer = ui.el("div", "g0-slot");
      layer.setAttribute("data-slot", slotId);
      layer.setAttribute("aria-hidden", "true");
      layer.setAttribute("data-g0-slot", "loading");
      var img = ui.el("div", "g0-slot__img");
      img.style.backgroundImage = "url(\"" + String(url).replace(/"/g, "%22") + "\")";
      var scrim = ui.el("div", "g0-slot__scrim");
      var parts = [img, scrim];
      var fadeMs = ui.reduced() ? 250 : FADE_MS;
      parts.forEach(function (n) {
        n.style.opacity = "0";
        n.style.transition = "opacity " + fadeMs + "ms ease";
      });
      layer.appendChild(img);
      layer.appendChild(scrim);

      var state = "loading", failedFired = false, madeAt = shownNow(), timer = null;
      var resolveFailed, resolveLoaded;
      layer.failed = new Promise(function (r) { resolveFailed = r; });
      layer.loaded = new Promise(function (r) { resolveLoaded = r; });
      layer.onfail = null;
      var spot = null; // where the layer was when it removed itself: { parent, next }

      function show(quick) {
        parts.forEach(function (n) {
          if (quick) n.style.transition = "";
          else { try { void n.offsetWidth; if (typeof getComputedStyle === "function") getComputedStyle(n).opacity; } catch (e) { /* ignore */ } }
          n.style.opacity = "";
        });
      }
      function fail(reason) {
        if (state !== "loading" || s.dead) return;
        state = "failed";
        if (timer) { ui.cancel(timer); timer = null; }
        layer.setAttribute("data-g0-slot", "failed");
        try {
          var parent = layer.parentNode;
          if (parent && typeof parent.removeChild === "function") {
            spot = { parent: parent, next: layer.nextSibling || null };
            parent.removeChild(layer);
          }
        } catch (e) { report(e, "slot"); }
        if (!failedFired) {
          failedFired = true;
          resolveFailed({ slot: slotId, reason: reason });
          if (typeof layer.onfail === "function") { try { layer.onfail(reason); } catch (e) { report(e, "slot"); } }
        }
      }
      function loaded() {
        if (s.dead || state === "loaded") return;
        var late = state === "failed";
        state = "loaded";
        if (timer) { ui.cancel(timer); timer = null; }
        layer.setAttribute("data-g0-slot", "loaded");
        if (late && spot && !layer.parentNode) {
          try {
            var p = spot.parent, nx = spot.next && spot.next.parentNode === p ? spot.next : null;
            if (nx) p.insertBefore(layer, nx); else p.appendChild(layer);
          } catch (e) { report(e, "slot"); }
        }
        spot = null;
        show(!late && shownNow() - madeAt <= SLOT_QUICK_MS);
        resolveLoaded({ slot: slotId, late: late });
      }

      var Img = typeof Image === "function" ? Image : null;
      if (!Img) { show(true); state = "loaded"; layer.setAttribute("data-g0-slot", "loaded"); resolveLoaded({ slot: slotId, late: false }); return layer; }
      try {
        var probe = new Img();
        probe.onload = function () { loaded(); };
        probe.onerror = function () { fail("error"); };
        probe.src = url;
      } catch (e) { report(e, "slot"); fail("error"); return layer; }
      timer = ui.later(function () { timer = null; fail("timeout"); }, SLOT_WAIT_MS, { pausable: true });
      return layer;
    },

    // Timer cleared automatically on unmount. opts.pausable: the countdown stops while the page is
    // hidden and resumes with the time that was left. Returns a handle for ui.cancel(handle); a
    // non-pausable handle is also a plain setTimeout id (clearTimeout works on it).
    later: function (fn, ms, opts) {
      var s = scope;
      if (opts && opts.pausable) return pausable(s, fn, ms || 0);
      var t = setTimeout(function () {
        var k = s.timers.indexOf(t);
        if (k >= 0) s.timers.splice(k, 1);
        if (!s.dead) { try { fn(); } catch (e) { report(e); } }
      }, ms || 0);
      s.timers.push(t);
      return t;
    },

    cancel: function (handle) {
      if (handle && typeof handle === "object" && handle.cancel) { handle.cancel(); return; }
      clearTimeout(handle);
      var k = scope.timers.indexOf(handle);
      if (k >= 0) scope.timers.splice(k, 1);
    },

    reduced: function () { return !!(reducedMQ && reducedMQ.matches); }
  };
  G.ui = ui;

  function nowMs() { return window.performance ? performance.now() : Date.now(); }
  // Page lifecycle for pausable timers. Hide signals: visibilitychange (hidden), pagehide, freeze. Return
  // signals: visibilitychange (visible), pageshow, focus, resume (resume only once the document is not
  // hidden). A browser may send any one of them without the others (bfcache, phone lock, tab freeze), so
  // the core keeps its own "away" state: every return signal re-arms all paused timers, and a timer made
  // after a return starts at once even if document.hidden is stale. Listeners are attached once, guarded
  // for a bare window.
  // A trusted pointerdown, touchstart or keydown while away is also a return (some browsers send no
  // visibility event after a lock screen); a synthetic (untrusted) one is not.
  // The same away state drives ui.away(), ui.hold(root) and ui.onAway(fn).
  var win = typeof window !== "undefined" ? window : null;
  var pageAway = !!(doc && doc.hidden);
  var live = [];     // active pausable timers: { away(), back() }
  var holds = [];    // active holds: { away(), back() }
  var awayFns = [];  // onAway callbacks
  function each(list, name) { list.slice().forEach(function (x) { try { x[name](); } catch (e) { report(e, "away"); } }); }
  function tell(list, v) { list.slice().forEach(function (fn) { try { fn(v); } catch (e) { report(e, "away"); } }); }
  function pageHide() {
    var was = pageAway;
    if (!was) shownBase += nowMs() - shownMark;
    pageAway = true;
    each(live, "away");
    each(holds, "away");
    if (!was) tell(awayFns, true);
  }
  function pageBack() {
    var was = pageAway;
    if (was) shownMark = nowMs();
    pageAway = false;
    each(live, "back");
    each(holds, "back");
    if (was) tell(awayFns, false);
  }
  on(doc, "visibilitychange", function () { if (doc.hidden) pageHide(); else pageBack(); });
  on(doc, "freeze", pageHide);
  on(doc, "resume", function () { if (!doc.hidden) pageBack(); });
  on(win, "pagehide", pageHide);
  on(win, "pageshow", pageBack);
  on(win, "focus", pageBack);
  ["pointerdown", "touchstart", "keydown"].forEach(function (t) {
    on(doc, t, function (ev) { if (pageAway && ev && ev.isTrusted === true) pageBack(); }, { capture: true, passive: true });
  });

  // Remove fn from a list and from a scope's cleanups; returned as the "release" of a registration.
  function register(s, list, item, stop) {
    var gone = false;
    var release = function () {
      if (gone) return;
      gone = true;
      var i = list.indexOf(item);
      if (i >= 0) list.splice(i, 1);
      var k = s.cleanups.indexOf(release);
      if (k >= 0) s.cleanups.splice(k, 1);
      if (stop) { try { stop(); } catch (e) { report(e, "away"); } }
    };
    list.push(item);
    s.cleanups.push(release);
    return release;
  }

  ui.away = function () { return pageAway; };

  // Shown time (L25): a clock that runs only while the page is not away. The navigation's leave/enter
  // deadlines are measured on it.
  var shownBase = 0, shownMark = nowMs();
  function shownNow() { return pageAway ? shownBase : shownBase + (nowMs() - shownMark); }

  ui.onAway = function (fn) {
    if (typeof fn !== "function") return function () {};
    return register(scope, awayFns, fn, null);
  };

  // While away, every running CSS animation and transition under root is paused (Web Animations API),
  // including ones that start while away; on return the ones it paused play on from the same point.
  // Without getAnimations, root gets the class g0-held (core.css pauses CSS animations under it).
  ui.hold = function (root) { return makeHold(root, scope, true); };
  // s: the scope that releases it (the screen's for ui.hold; the core's own for navigation fades).
  // subtree false: only root's own animations (the core's hold on an entering section's fade).
  function makeHold(root, s, subtree) {
    var noop = function () {};
    try {
      if (!root || typeof root !== "object" || !root.classList) return noop;
      var useApi = typeof root.getAnimations === "function";
      var paused = [], held = false, mo = null;
      var sweep = function () {
        if (!held || !useApi) return;
        var list;
        try { list = subtree ? root.getAnimations({ subtree: true }) : root.getAnimations(); } catch (e) { return; }
        list.forEach(function (a) {
          if (a.playState === "running" && paused.indexOf(a) < 0) {
            try { a.pause(); paused.push(a); } catch (e) { /* ignore */ }
          }
        });
      };
      var onStart = function () { sweep(); };
      var EVTS = ["transitionrun", "transitionstart", "animationstart"];
      var item = {
        away: function () {
          if (!held) {
            held = true;
            if (!useApi) { try { root.classList.add("g0-held"); } catch (e) { /* ignore */ } return; }
            EVTS.forEach(function (t) { on(root, t, onStart, true); });
            try {
              if (typeof MutationObserver === "function") {
                // A change under root while away (a class, a style, a new node) can start an animation:
                // getAnimations() in the observer's microtask sees it before it moves.
                mo = new MutationObserver(sweep);
                mo.observe(root, subtree ? { subtree: true, childList: true, attributes: true } : { attributes: true });
              }
            } catch (e) { mo = null; }
          }
          sweep();
        },
        back: function () {
          if (!held) return;
          held = false;
          try { root.classList.remove("g0-held"); } catch (e) { /* ignore */ }
          EVTS.forEach(function (t) { off(root, t, onStart, true); });
          if (mo) { try { mo.disconnect(); } catch (e) { /* ignore */ } mo = null; }
          var list = paused;
          paused = [];
          list.forEach(function (a) { try { if (a.playState === "paused") a.play(); } catch (e) { /* ignore */ } });
        }
      };
      var release = register(s, holds, item, item.back);
      if (pageAway) item.away();
      return release;
    } catch (e) { report(e, "hold"); return noop; }
  }

  function pausable(s, fn, ms) {
    var left = ms, startedAt = 0, t = null, done = false;
    var me = { away: away, back: back };
    var h = { cancel: function () { stopIt(); finish(); } };
    function finish() {
      done = true;
      var i = live.indexOf(me);
      if (i >= 0) live.splice(i, 1);
      var k = s.cleanups.indexOf(h.cancel);
      if (k >= 0) s.cleanups.splice(k, 1);
    }
    function stopIt() { if (t != null) { clearTimeout(t); t = null; } }
    function run() {
      startedAt = nowMs();
      t = setTimeout(function () {
        t = null;
        if (done) return;
        finish();
        if (!s.dead) { try { fn(); } catch (e) { report(e); } }
      }, Math.max(0, left));
    }
    function away() {
      if (done || t == null) return;
      stopIt();
      left = Math.max(0, left - (nowMs() - startedAt));
    }
    function back() { if (!done && t == null) run(); }
    live.push(me);
    s.cleanups.push(h.cancel);
    if (!pageAway) run();
    return h;
  }

  function toStanzas(lines) {
    if (lines == null) return [];
    if (typeof lines === "string") return [lines.split("\n")];
    var out = [], cur = [];
    lines.forEach(function (x) {
      if (Array.isArray(x)) {
        if (cur.length) { out.push(cur); cur = []; }
        out.push(x.slice());
      } else if (x === "") {
        if (cur.length) { out.push(cur); cur = []; }
      } else cur.push(String(x));
    });
    if (cur.length) out.push(cur);
    return out;
  }

  /* ---------------------------------------------------------------- assets */
  // build.py inlines assets/manifest.json as window.GATE0_MANIFEST.
  G.assets = {
    manifest: window.GATE0_MANIFEST || { images: {}, audio: {} },
    // kind "image" looks only in manifest.images, "audio" only in manifest.audio (L25: "wormhole" is both).
    // Without kind (the v1 form, kept for existing callers): images first, then audio.
    url: function (slotId, kind) {
      var m = G.assets.manifest || {};
      var pick = function (t) { var v = m[t] && m[t][slotId]; return typeof v === "string" && v ? v : null; };
      if (kind === "image") return pick("images");
      if (kind === "audio") return pick("audio");
      return pick("images") || pick("audio");
    }
  };

  /* ---------------------------------------------------------------- audio */
  var gestured = false;
  function markGesture() { gestured = true; }
  ["pointerdown", "keydown", "touchstart"].forEach(function (t) {
    on(doc, t, markGesture, { capture: true, passive: true });
  });
  var silent = {
    stop: function () {}, pause: function () {}, resume: function () { return undefined; },
    playing: false, paused: false
  };
  try { Object.freeze(silent); } catch (e) { /* ignore */ }

  G.audio = {
    // Returns a handle { stop(), pause(), resume(), playing, paused }. Silent (no-op handle, playing
    // false) without a file or before the first tap. Looping sounds stop automatically when the screen
    // that started them unmounts.
    // L25: pause() holds the sound where it is; resume() plays on from that same point (never rewinds,
    // never makes a new element) and returns the play() promise (rejections swallowed) or undefined; both
    // are no-ops when stopped, not paused / not playing, or silent, and never throw. playing (read-only)
    // is true from the start until stop() or until a one-shot sound ends, including while paused;
    // paused (read-only) is true between pause() and resume().
    play: function (slotId, opts) {
      opts = opts || {};
      var url = G.assets.url(slotId, "audio");
      if (!url || !gestured || typeof Audio === "undefined") return silent;
      var a;
      try {
        a = new Audio(url);
        a.loop = !!opts.loop;
        a.volume = opts.volume != null ? opts.volume : 0.6;
        var p = a.play();
        if (p && p.catch) p.catch(function () { /* stays silent */ });
      } catch (e) { return silent; }
      var playing = true, paused = false;
      var handle = {
        stop: function () {
          if (!playing) return;
          playing = false;
          paused = false;
          try { a.pause(); a.src = ""; } catch (e) { /* ignore */ }
        },
        pause: function () {
          if (!playing || paused) return;
          paused = true;
          try { a.pause(); } catch (e) { /* ignore */ }
        },
        resume: function () {
          if (!playing || !paused) return undefined;
          paused = false;
          try {
            var r = a.play();
            if (r && typeof r.then === "function") return r.then(null, function () { /* stays silent */ });
          } catch (e) { /* stays silent */ }
          return undefined;
        }
      };
      Object.defineProperty(handle, "playing", { enumerable: true, get: function () { return playing; } });
      Object.defineProperty(handle, "paused", { enumerable: true, get: function () { return paused; } });
      if (!a.loop) on(a, "ended", function () { playing = false; paused = false; });
      if (a.loop) G._onUnmount(handle.stop);
      return handle;
    }
  };

  /* ---------------------------------------------------------------- safety */
  // Pass-through hook; off until she decides on a policy.
  G.safety = { check: function (text) { return Promise.resolve({ ok: true }); } };

  /* ---------------------------------------------------------------- mail */
  var jsonpN = 0;
  G.mail = {
    // merge: { STATE, VEHICLE, ACTION }. Never throws, never blocks.
    subscribe: function (email, merge) {
      // The Records worker's src/core/mail-config.js provides Gate0.config.mailSend; prefer it.
      if (G.config && typeof G.config.mailSend === "function") {
        var p;
        try { p = G.config.mailSend(email, merge); } catch (e) { p = null; }
        if (p && typeof p.then === "function") {
          return p.then(function (r) { return r && r.status ? r : { status: "error" }; },
            function () { return { status: "error" }; });
        }
      }
      return new Promise(function (resolve) {
        try {
          var cfg = (G.config && G.config.mailchimp) || {};
          var action = String(cfg.action || cfg.formAction || "").trim();
          if (!action || !/list-manage\.com\/subscribe\/post/.test(action)) {
            resolve({ status: "pending" });
            return;
          }
          if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email))) {
            resolve({ status: "error", reason: "email" });
            return;
          }
          merge = merge || {};
          var cb = "gate0_mc_" + Date.now() + "_" + (jsonpN++);
          var q = ["EMAIL=" + encodeURIComponent(email)];
          ["STATE", "VEHICLE", "ACTION"].forEach(function (k) {
            if (merge[k] != null) q.push(k + "=" + encodeURIComponent(String(merge[k])));
          });
          q.push("c=" + cb);
          var src = action.replace("/subscribe/post?", "/subscribe/post-json?") +
            (action.indexOf("?") >= 0 ? "&" : "?") + q.join("&");
          var script = document.createElement("script");
          var done = false;
          var finish = function (res) {
            if (done) return;
            done = true;
            clearTimeout(timer);
            try { delete window[cb]; } catch (e) { window[cb] = undefined; }
            if (script.parentNode) script.parentNode.removeChild(script);
            resolve(res);
          };
          var timer = setTimeout(function () { finish({ status: "error", reason: "timeout" }); }, 10000);
          window[cb] = function (data) {
            var ok = data && data.result === "success";
            var already = data && typeof data.msg === "string" && /already subscribed/i.test(data.msg);
            finish(ok || already ? { status: "sent" } : { status: "error", reason: data && data.msg });
          };
          script.onerror = function () { finish({ status: "error", reason: "network" }); };
          script.async = true;
          script.src = src;
          document.head.appendChild(script);
        } catch (e) {
          resolve({ status: "error", reason: String(e) });
        }
      });
    }
  };

  /* ---------------------------------------------------------------- screens & navigation */
  var registry = {};
  var current = null; // { id, def, section }
  var container = null;
  var navToken = 0;

  G.screen = function (id, def) {
    registry[id] = def || {};
    return registry[id];
  };

  G.current = function () { return current ? current.id : null; };

  function firstVisit() {
    var j = G.store.get("journal", []);
    return !Array.isArray(j) || j.length === 0;
  }

  function nextOf(id) {
    switch (id) {
      case "s5":
        var hasProfile = !!G.store.get("profile", null);
        return !hasProfile && (firstVisit() || G.session.night === "wish") ? "s6" : "s7";
      case "s6": return "s7";
      case "s9": return "home";
      case "home": return "s4"; // a new night from home goes straight to the night choice (QUESTIONS.md)
      case "universe":
      case "profile": return "home";
      default:
        var i = FLOW.indexOf(id);
        return i >= 0 && i < FLOW.length - 1 ? FLOW[i + 1] : "home";
    }
  }
  G._nextOf = nextOf; // exposed for tests

  G.next = function (params) {
    var to;
    try { to = nextOf(current ? current.id : null); } catch (e) { report(e, "next"); to = "home"; }
    return G.go(to, params);
  };

  // Screens that need the flat navy background with stars only (no glow, no paper grain).
  // S1 is built in: the handoff requires "별만 떠 있는 순수한 다크네이비". Others can pass {plain:true}.
  var PLAIN = { s1: true };
  // L25: every navigation timer below runs on shown time (pausable, in the core's own never-disposed scope),
  // and the core holds the CSS fades of the leaving screen (whole subtree, until it is removed) and of the
  // entering screen (its own opacity fade only, for the length of that fade) while the page is away. So a
  // page hidden mid-transition resumes the fade where it was, and the next screen never mounts unseen.
  var leavingUntil = 0;   // shown time (shownNow) at which every leaving screen has fully faded out
  var pendingMount = null; // pausable timer for a mount waiting on that
  var coreScope = newScope();
  var leaving = [];        // leaving screens: { node, timer, release }
  function navLater(fn, ms) { return pausable(coreScope, fn, ms); }
  function navCancel(h) { if (h && typeof h.cancel === "function") { try { h.cancel(); } catch (e) { /* ignore */ } } }
  function dropLeaving(rec, remove) {
    var i = leaving.indexOf(rec);
    if (i >= 0) leaving.splice(i, 1);
    navCancel(rec.timer);
    rec.timer = null;
    try { rec.release(); } catch (e) { report(e, "hold"); }
    if (remove && rec.node.parentNode) rec.node.parentNode.removeChild(rec.node);
  }
  function dropEnter(entry) {
    if (!entry) return;
    navCancel(entry.enterTimer);
    entry.enterTimer = null;
    if (entry.enterRelease) { var r = entry.enterRelease; entry.enterRelease = null; try { r(); } catch (e) { report(e, "hold"); } }
  }

  function now() { return window.performance ? performance.now() : Date.now(); }

  // How long the old screen's own opacity fade takes (respects a screen that leaves instantly).
  function fadeOutMs(node) {
    try {
      var cs = getComputedStyle(node);
      var names = cs.transitionProperty.split(",").map(function (x) { return x.trim(); });
      var durs = cs.transitionDuration.split(","), dels = cs.transitionDelay.split(",");
      var k = names.indexOf("opacity");
      if (k < 0) k = names.indexOf("all");
      if (k < 0) return 0;
      var sec = function (v) { v = (v || "0s").trim(); return v.indexOf("ms") > 0 ? parseFloat(v) : parseFloat(v) * 1000; };
      return Math.max(0, sec(durs[k % durs.length]) + sec(dels[k % dels.length]));
    } catch (e) { return ui.reduced() ? 250 : FADE_MS; }
  }

  var WATCHDOG_MS = 3000;  // a next screen not mounted after this much shown time is mounted at once
  var watchdog = null;

  function hasWayOut(section) {
    return !!section.querySelector("button:not([disabled]), a[href], input, textarea, select, [role=button]");
  }

  // Leave the user a quiet way on: the placeholder's continue control, added to what is already there.
  function addWayOut(entry) {
    try {
      if (!entry.section.parentNode || hasWayOut(entry.section)) return;
      var holder = document.createElement("div");
      placeholder(entry.id, true).mount(holder);
      var box = holder.firstChild;
      box.classList.add("g0-wayout");
      entry.section.appendChild(box);
    } catch (e) { report(e, "wayout"); }
  }

  // Replace a screen whose mount failed with the placeholder (its timers and cleanups are dropped first).
  function fallBack(entry, ctx) {
    try { if (entry.def && entry.def.unmount) entry.def.unmount(); } catch (e) { record(e, "unmount", true); }
    disposeScope(scope);
    scope = newScope();
    entry.def = placeholder(entry.id, true);
    entry.section.textContent = "";
    entry.section.className = "g0-screen";
    entry.def.mount(entry.section, ctx);
  }

  function goInner(id, params) {
    if (!container) container = document.querySelector("[data-g0-screens]");
    if (!container) { report("screen container missing", "go"); return; }
    var token = ++navToken;
    var prev = current;
    var errCountAtStart = errTotal;
    navCancel(pendingMount); pendingMount = null;
    navCancel(watchdog); watchdog = null;

    // 1. Unmount the old screen now (its timers, canvases and looping sounds go), then fade it fully out.
    //    A throwing unmount is recorded and the navigation carries on.
    if (prev) dropEnter(prev);
    if (prev && prev.mounted) {
      try { if (prev.def && prev.def.unmount) prev.def.unmount(); } catch (e) { report(e, "unmount"); }
      try {
        var old = prev.section;
        old.classList.add("g0-leaving");
        old.setAttribute("aria-hidden", "true");
        old.inert = true;
        // Out of the tab order even where inert is not supported (older Safari).
        if (!("inert" in old)) {
          Array.prototype.forEach.call(old.querySelectorAll("button, a[href], input, textarea, select, [tabindex]"),
            function (n) { n.setAttribute("tabindex", "-1"); });
        }
        var ms = fadeOutMs(old);
        leavingUntil = Math.max(leavingUntil, shownNow() + ms);
        var rec = { node: old, timer: null, release: function () {} };
        rec.release = makeHold(old, coreScope, true);
        rec.timer = navLater(function () { rec.timer = null; dropLeaving(rec, true); }, ms + 20);
        leaving.push(rec);
      } catch (e) { report(e, "unmount"); }
    }
    if (prev) disposeScope(scope);
    scope = newScope();
    if (prev && prev.lineWatch) { try { prev.lineWatch.disconnect(); } catch (e) { /* ignore */ } prev.lineWatch = null; }
    hush();

    // 2. The next screen (or a quiet placeholder when it is not registered yet) is mounted only once
    //    the old one is fully gone, so two screens are never visible together.
    var def = registry[id] || placeholder(id);
    var section = document.createElement("section");
    section.className = "g0-screen" + (prev ? " g0-entering" : "");
    section.setAttribute("data-screen", id);
    var entry = { id: id, def: def, section: section, mounted: false, mountedAt: 0, enterRelease: null, enterTimer: null };
    current = entry;
    var ctx = {
      id: id,
      params: params || {},
      session: G.session,
      copy: G.copy,
      next: G.next,
      go: G.go,
      later: ui.later
    };

    var doMount = function (forced) {
      if (token !== navToken || entry.mounted) return;
      pendingMount = null;
      if (forced) {
        // The old screen is still fading after the deadline: take it away now so only one shows.
        leaving.slice().forEach(function (rec) { dropLeaving(rec, true); });
        Array.prototype.slice.call(container.querySelectorAll(".g0-leaving")).forEach(function (n) {
          if (n.parentNode) n.parentNode.removeChild(n);
        });
        leavingUntil = 0;
      }
      var frame = container.parentNode;
      try {
        frame.setAttribute("data-current", id);
        if (PLAIN[id] || def.plain) frame.setAttribute("data-plain", ""); else frame.removeAttribute("data-plain");
      } catch (e) { /* ignore */ }
      container.appendChild(section);
      entry.mounted = true;
      entry.mountedAt = now();
      // The entering fade is held while away (before the class that starts it is removed).
      if (prev) entry.enterRelease = makeHold(section, coreScope, false);
      try {
        var r = def.mount(section, ctx);
        if (r && typeof r.then === "function") {
          // An async mount that rejects: record it and, if the screen offers no way on, add one.
          r.then(null, function (e) {
            report(e, "mount");
            if (token === navToken) addWayOut(entry);
          });
        }
      } catch (e) {
        report(e, "mount");
        if (token === navToken) {
          try { fallBack(entry, ctx); } catch (e2) { report(e2, "mount"); }
        }
      }
      if (token === navToken) a11yEnter(entry, token, !prev);
      if (prev) {
        // Fade in on the next frame.
        requestAnimationFrame(function () {
          requestAnimationFrame(function () {
            section.classList.remove("g0-entering");
            if (current === entry && entry.enterRelease && !entry.enterTimer) {
              entry.enterTimer = navLater(function () { entry.enterTimer = null; dropEnter(entry); }, fadeOutMs(section) + 50);
            }
          });
        });
      }
      if (debugView) debugView.render();
    };
    var safeMount = function (forced) {
      try { doMount(forced); } catch (e) {
        report(e, "mount");
        try { if (token === navToken) { entry.mounted = true; entry.mountedAt = now(); fallBack(entry, ctx); } }
        catch (e2) { report(e2, "mount"); }
      }
    };

    // 3. Watchdog: about 3 s after go, the screen must be mounted. If it is not, mount it now. If it
    //    mounted but errors have been recorded since and it shows nothing at all, give it a way on.
    watchdog = navLater(function () {
      watchdog = null;
      if (token !== navToken) return;
      if (!entry.mounted) {
        record("screen " + id + " not mounted after " + WATCHDOG_MS + " ms", "watchdog", true);
        navCancel(pendingMount); pendingMount = null;
        safeMount(true);
        return;
      }
      if (errTotal > errCountAtStart && section.parentNode && !hasWayOut(section) && !section.textContent.trim()) addWayOut(entry);
    }, WATCHDOG_MS);

    var wait = leavingUntil - shownNow();
    if (wait > 0) pendingMount = navLater(function () { safeMount(); }, wait);
    else safeMount();
    return section;
  }

  // Last resort when navigation itself throws: show the placeholder for the intended screen.
  function rescue(id) {
    try {
      if (!container) container = document.querySelector("[data-g0-screens]");
      if (!container) return null;
      navCancel(pendingMount); pendingMount = null;
      navCancel(watchdog); watchdog = null;
      leaving.slice().forEach(function (rec) { dropLeaving(rec, false); });
      dropEnter(current);
      Array.prototype.slice.call(container.children).forEach(function (n) { container.removeChild(n); });
      disposeScope(scope);
      scope = newScope();
      navToken++;
      leavingUntil = 0;
      var section = document.createElement("section");
      section.className = "g0-screen";
      section.setAttribute("data-screen", id);
      var entry = { id: id, def: placeholder(id, true), section: section, mounted: true, mountedAt: now() };
      current = entry;
      container.appendChild(section);
      entry.def.mount(section, {});
      return section;
    } catch (e) { record(e, "rescue"); return null; }
  }

  /* ---------------------------------------------------------------- accessibility (L12) */
  // One visually hidden live region in the shell ([data-g0-announce]) replaces aria-live on the screens
  // container, so a screen change never re-reads a whole screen. Each screen change is spoken once:
  //  - focus moves (no scroll, no ring: core.css) to the new screen's heading, which speaks it; or, with
  //    no heading, to the section, and the live region says the screen's first line of her text;
  //  - a screen that focuses its own control (s5 categories, s6 fields) wins; so does a text field the
  //    user is typing in. The live region then says the heading or first line, since focus does not.
  // Lines that a screen reveals one by one (.g0-line: g0-pending -> g0-shown, as in S1) are hidden from
  // screen readers while pending and said once each as they appear, so S1 is read line by line, never all
  // at once and never twice. Lines inside a screen's own aria-live region are left to that region.
  // Every announcement is text already on screen. The app's first screen (boot) gets no focus move.
  var A11Y_SETTLE_MS = 250;
  var a11yLog = [];
  var announcer = null, sayTimer = 0;
  function announcerNode() {
    try {
      if (announcer && announcer.isConnected) return announcer;
      announcer = doc && doc.querySelector ? doc.querySelector("[data-g0-announce]") : null;
    } catch (e) { announcer = null; }
    return announcer;
  }
  function say(text, why) {
    text = String(text == null ? "" : text).replace(/\s+/g, " ").trim();
    if (!text) return;
    a11yLog.push({ screen: current ? current.id : null, text: text, why: why || "", at: Date.now() });
    if (a11yLog.length > 80) a11yLog.shift();
    var n = announcerNode();
    if (!n) return;
    if (sayTimer) clearTimeout(sayTimer);
    n.textContent = "";   // cleared first, so the same words twice in a row are still spoken
    sayTimer = setTimeout(function () { sayTimer = 0; n.textContent = text; }, 60);
  }
  function hush() {
    if (sayTimer) { clearTimeout(sayTimer); sayTimer = 0; }
    var n = announcerNode();
    if (n) n.textContent = "";
  }
  // Hidden from screen readers, or inside a region (a screen's own aria-live, a control) that speaks itself.
  function quietFor(node, section, stopAtLive) {
    for (var n = node; n && n !== section && n.nodeType === 1; n = n.parentNode) {
      if (n.getAttribute("aria-hidden") === "true" && !n.__g0hid) return true;
      if (stopAtLive) {
        var lv = n.getAttribute("aria-live");
        if (lv && lv !== "off") return true;
      }
    }
    return false;
  }
  function headingOf(section) {
    var hs = section.querySelectorAll("h1, h2, h3, [role=heading]");
    for (var i = 0; i < hs.length; i++) if (!quietFor(hs[i], section, false) && hs[i].textContent.trim()) return hs[i];
    return null;
  }
  // The screen's first line of text as it stands: heading, else the first labelled picture, paragraph or
  // shown line (never a control, a pending line, hidden text or a screen's own live region).
  function firstLine(section) {
    var h = headingOf(section);
    if (h) return h.textContent;
    var ns = section.querySelectorAll("[role=img][aria-label], p, .g0-line, label");
    for (var i = 0; i < ns.length; i++) {
      var n = ns[i];
      if (n.classList.contains("g0-pending") || quietFor(n, section, true)) continue;
      if (n.closest && n.closest("button, [role=button], a")) continue;
      var t = n.getAttribute("role") === "img" ? n.getAttribute("aria-label") : n.textContent;
      if (t && t.trim()) return t;
    }
    return "";
  }
  function isTyping(a) {
    if (!a || a.nodeType !== 1) return false;
    if (a.isContentEditable || a.tagName === "TEXTAREA" || a.tagName === "SELECT") return true;
    return a.tagName === "INPUT" && !/^(button|submit|reset|checkbox|radio|range|image|file|color|hidden)$/i.test(a.type || "");
  }
  // Pending lines are silent; a line that was seen pending is said once when it is shown.
  function syncLine(line, section) {
    if (!line.classList || !line.classList.contains("g0-line") || quietFor(line, section, true)) return;
    if (line.classList.contains("g0-pending")) {
      line.__g0pend = true;
      if (!line.hasAttribute("aria-hidden")) { line.__g0hid = true; line.setAttribute("aria-hidden", "true"); }
    } else {
      if (line.__g0hid) { line.__g0hid = false; line.removeAttribute("aria-hidden"); }
      if (line.__g0pend && !line.__g0said && line.classList.contains("g0-shown")) {
        line.__g0said = true;
        say(line.textContent, "line");
      }
    }
  }
  function watchLines(entry) {
    var section = entry.section;
    var scan = function (root) {
      if (!root || root.nodeType !== 1) return;
      if (root.classList.contains("g0-line")) syncLine(root, section);
      var ls = root.querySelectorAll(".g0-line");
      for (var i = 0; i < ls.length; i++) syncLine(ls[i], section);
    };
    scan(section);
    if (typeof MutationObserver !== "function") return;
    var mo = new MutationObserver(function (recs) {
      if (current !== entry) return;
      recs.forEach(function (r) {
        if (r.type === "attributes") syncLine(r.target, section);
        else for (var i = 0; i < r.addedNodes.length; i++) scan(r.addedNodes[i]);
      });
    });
    mo.observe(section, { subtree: true, childList: true, attributes: true, attributeFilter: ["class"] });
    entry.lineWatch = mo;
  }
  // A heading or section the core focuses takes tabindex=-1 only while it holds focus (so a tap on the
  // page never focuses it), and never shows a ring (core.css [data-g0-focus]).
  function focusTarget(node) {
    if (!node.hasAttribute("tabindex")) {
      node.setAttribute("tabindex", "-1");
      node.setAttribute("data-g0-focus", "");
      var drop = function () {
        if (doc.hasFocus && !doc.hasFocus()) return; // window lost focus: keep it so focus comes back here
        node.removeEventListener("blur", drop);
        if (node.getAttribute("data-g0-focus") != null) { node.removeAttribute("tabindex"); node.removeAttribute("data-g0-focus"); }
      };
      node.addEventListener("blur", drop);
    }
    try { node.focus({ preventScroll: true, focusVisible: false }); } catch (e) {
      try { node.focus(); } catch (e2) { /* ignore */ }
    }
    return doc.activeElement === node;
  }
  function a11yEnter(entry, token, isBoot) {
    if (!doc || !entry.section || !entry.section.querySelector) return;
    var section = entry.section;
    try { watchLines(entry); } catch (e) { record(e, "a11y", true); }
    var focused = null;
    try {
      var a = doc.activeElement;
      var screenOwn = a && a !== section && a !== doc.body && section.contains(a);
      var typing = isTyping(a) && !section.contains(a) && !(a.closest && a.closest(".g0-leaving"));
      if (!isBoot && !screenOwn && !typing) {
        var h = headingOf(section);
        var target = h || section;
        if (focusTarget(target)) focused = target;
      }
    } catch (e) { record(e, "a11y", true); }
    entry.a11yFocus = focused;
    setTimeout(function () {
      if (token !== navToken || current !== entry) return;
      try {
        var a = doc.activeElement;
        // Focus on the heading has already spoken it; anything else gets the first line, once.
        if (focused && focused !== section && a === focused) { a11yLog.push({ screen: entry.id, text: "", why: "focus-heading", at: Date.now() }); return; }
        var line = firstLine(section);
        if (line && line.trim()) say(line, "enter");
        else a11yLog.push({ screen: entry.id, text: "", why: "enter-none", at: Date.now() }); // a screen's own live region speaks
      } catch (e) { record(e, "a11y", true); }
    }, A11Y_SETTLE_MS);
  }
  // A ring only for real keyboard use. Tab / Shift+Tab always keeps the :focus-visible ring. Focus that
  // arrives any other way (a screen's own focus(), a tap on a field) while the last input was a touch, a
  // click or nothing yet is marked data-g0-quiet until it leaves, and core.css drops its outline; after a
  // key press it is left to :focus-visible, so a keyboard user sees where a screen put focus. The core's
  // own heading/section moves never show a ring ([data-g0-focus] in core.css).
  var tabbing = false, keyMode = false;
  on(doc, "keydown", function (ev) {
    tabbing = !!ev && ev.key === "Tab";
    if (ev && !/^(Shift|Control|Alt|Meta|CapsLock|Process|Unidentified)$/.test(ev.key || "")) keyMode = true;
  }, true);
  on(doc, "keyup", function () { tabbing = false; }, true);
  ["pointerdown", "mousedown", "touchstart"].forEach(function (t) {
    on(doc, t, function () { keyMode = false; tabbing = false; }, { capture: true, passive: true });
  });
  on(doc, "focusin", function (ev) {
    var t = ev && ev.target;
    if (!t || t.nodeType !== 1 || t === doc.body || !t.setAttribute) return;
    if (tabbing || keyMode) { t.removeAttribute("data-g0-quiet"); return; }
    t.setAttribute("data-g0-quiet", "");
    var drop = function () { t.removeEventListener("blur", drop); t.removeAttribute("data-g0-quiet"); };
    t.addEventListener("blur", drop);
  }, true);
  G._a11y = { log: a11yLog, firstLine: firstLine }; // exposed for tests

  G.go = function (id, params) {
    try { return goInner(id, params); } catch (e) {
      report(e, "go");
      return rescue(id);
    }
  };

  function placeholder(id, failed) {
    return {
      mount: function (root) {
        root.classList.add("g0-placeholder");
        var wrap = ui.el("div", "g0-placeholder__box");
        wrap.appendChild(ui.el("p", "g0-placeholder__id", id));
        if (failed) wrap.appendChild(ui.el("p", "g0-placeholder__note", "…"));
        wrap.appendChild(ui.button("→", function () { G.next(); }, "text"));
        wrap.lastChild.setAttribute("aria-label", "continue");
        root.appendChild(wrap);
      },
      unmount: function () {}
    };
  }

  /* ---------------------------------------------------------------- debug */
  // Field diagnostic. Gate0.debug.snapshot() always works; the overlay shows only when location.hash is
  // exactly "#debug" (no query strings where the app is published).
  function snapshot() {
    var mode = null;
    try { if (G.fx && typeof G.fx.mode === "function") mode = G.fx.mode(); } catch (e) { mode = null; }
    return {
      screen: current ? current.id : null,
      sinceMountMs: current && current.mounted ? Math.max(0, Math.round(now() - current.mountedAt)) : null,
      starfield: mode,
      three: !!window.THREE,
      viewport: { width: window.innerWidth, height: window.innerHeight },
      dpr: window.devicePixelRatio || 1,
      reducedMotion: ui.reduced(),
      errors: errLog.slice(-3).map(function (x) { return { message: x.message, screen: x.screen }; })
    };
  }
  function snapshotText(s) {
    var lines = [
      "screen " + (s.screen || "-") + " · " + (s.sinceMountMs == null ? "-" : (s.sinceMountMs / 1000).toFixed(1) + "s"),
      "stars " + (s.starfield || "-") + " · THREE " + (s.three ? "yes" : "no"),
      s.viewport.width + "×" + s.viewport.height + " @" + s.dpr + " · reduced " + (s.reducedMotion ? "on" : "off")
    ];
    if (!s.errors.length) lines.push("errors none");
    s.errors.forEach(function (x) { lines.push("! " + (x.message.length > 80 ? x.message.slice(0, 79) + "…" : x.message) + " (" + (x.screen || "-") + ")"); });
    return lines.join("\n");
  }
  // The overlay's one visible line (errors first, after the screen); copy gives the full snapshotText.
  function snapshotLine(s) {
    var parts = ["screen " + (s.screen || "-") + " " + (s.sinceMountMs == null ? "-" : (s.sinceMountMs / 1000).toFixed(1) + "s")];
    s.errors.slice().reverse().forEach(function (x) { parts.push("! " + x.message + " (" + (x.screen || "-") + ")"); });
    parts.push("stars " + (s.starfield || "-"), "THREE " + (s.three ? "yes" : "no"),
      s.viewport.width + "×" + s.viewport.height + "@" + s.dpr, "reduced " + (s.reducedMotion ? "on" : "off"));
    if (!s.errors.length) parts.push("errors none");
    return parts.join(" · ").replace(/\s+/g, " ");
  }

  var debugView = null;
  function makeDebugView() {
    var box = ui.el("div", "g0-debug");
    box.setAttribute("data-g0-debug", "");
    box.setAttribute("aria-hidden", "true");
    var pre = ui.el("pre", "g0-debug__text");
    var copyBtn = ui.el("button", "g0-debug__copy", "copy");
    copyBtn.type = "button";
    copyBtn.tabIndex = -1;
    copyBtn.addEventListener("click", function (ev) {
      ev.stopPropagation();
      view.render();
      var full = snapshotText(snapshot());
      try {
        var range = document.createRange();
        range.selectNodeContents(pre);
        var sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
      } catch (e) { /* selection unavailable */ }
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(full).then(null, function () { /* selected only */ });
        }
      } catch (e) { /* selected only */ }
    });
    box.appendChild(pre);
    box.appendChild(copyBtn);
    var timer = 0;
    var view = {
      node: box,
      render: function () {
        var t = snapshotLine(snapshot());
        // Keep a user's selection intact between refreshes.
        if (pre.textContent !== t && !(window.getSelection && String(window.getSelection()).length &&
            box.contains(window.getSelection().anchorNode))) pre.textContent = t;
      },
      show: function () {
        var frame = document.querySelector("[data-g0-frame]") || document.body;
        if (box.parentNode !== frame) frame.appendChild(box);
        view.render();
        if (!timer) timer = setInterval(view.render, 500);
      },
      hide: function () {
        if (timer) { clearInterval(timer); timer = 0; }
        if (box.parentNode) box.parentNode.removeChild(box);
      }
    };
    return view;
  }
  function syncDebug() {
    var want = false;
    try { want = !!window.location && window.location.hash === "#debug"; } catch (e) { want = false; }
    if (want) {
      if (!debugView) debugView = makeDebugView();
      debugView.show();
    } else if (debugView) {
      debugView.hide();
      debugView = null;
    }
  }
  on(window, "hashchange", syncDebug);

  G.debug = {
    snapshot: snapshot
  };

  // Three.js / effects guard: a failure in the shared starfield or an effect canvas is recorded and
  // never stops a screen. three() always resolves (null on any failure); a "gl" canvas that throws
  // falls back to a "2d" one. Applied once at boot, after fx.js has loaded.
  function guardFx() {
    var fx = G.fx;
    if (!fx || fx.__guarded) return;
    var stars = fx.stars, three = fx.three, canvas = fx.canvas;
    if (typeof stars === "function") fx.stars = function (on) {
      try { return stars.apply(fx, arguments); } catch (e) { report(e, "fx"); }
    };
    if (typeof three === "function") fx.three = function () {
      var p;
      try { p = three.apply(fx, arguments); } catch (e) { report(e, "fx"); return Promise.resolve(null); }
      return Promise.resolve(p).then(function (T) { return T || null; },
        function (e) { report(e, "fx"); return null; });
    };
    if (typeof canvas === "function") fx.canvas = function (kind) {
      try { return canvas.apply(fx, arguments); } catch (e) {
        report(e, "fx");
        if (kind === "gl") return canvas.call(fx, "2d");
        throw e;
      }
    };
    fx.__guarded = true;
  }

  /* ---------------------------------------------------------------- boot */
  var booted = false;
  G.boot = function () {
    if (booted) return;
    booted = true;
    var start = function () {
      try { guardFx(); } catch (e) { report(e, "fx"); }
      try { if (G.fx && G.fx.stars) G.fx.stars(true); } catch (e) { report(e, "fx"); }
      try { syncDebug(); } catch (e) { record(e, "debug", true); }
      G.go("s1"); // the app always opens on S1
    };
    if (doc && doc.readyState === "loading" && on(doc, "DOMContentLoaded", start)) return;
    start();
  };
})();
