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

  function report(e) { if (window.console) console.error("[Gate0]", e); }

  /* ---------------------------------------------------------------- ui */
  var reducedMQ = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;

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
    reveal: function (container, lines, opts) {
      opts = opts || {};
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
          if (i >= queue.length) { ui.later(resolve, 900); return; }
          var item = queue[i++];
          ui.later(function () {
            item.node.classList.remove("g0-pending");
            item.node.classList.add("g0-shown");
            step();
          }, item.wait);
        })();
      });
    },

    // Full-bleed image layer with its dark scrim, or null when the slot has no file.
    // The caller places it (usually root.prepend(layer)).
    imageSlot: function (slotId) {
      var url = G.assets.url(slotId);
      if (!url) return null;
      var layer = ui.el("div", "g0-slot");
      layer.setAttribute("data-slot", slotId);
      layer.setAttribute("aria-hidden", "true");
      var img = ui.el("div", "g0-slot__img");
      img.style.backgroundImage = "url(\"" + String(url).replace(/"/g, "%22") + "\")";
      layer.appendChild(img);
      layer.appendChild(ui.el("div", "g0-slot__scrim"));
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
  function pausable(s, fn, ms) {
    var left = ms, startedAt = 0, t = null, done = false;
    var h = { cancel: function () { stopIt(); finish(); } };
    function finish() {
      done = true;
      document.removeEventListener("visibilitychange", onVis);
      var k = s.cleanups.indexOf(h.cancel);
      if (k >= 0) s.cleanups.splice(k, 1);
    }
    function stopIt() { if (t != null) { clearTimeout(t); t = null; } }
    function run() {
      startedAt = nowMs();
      t = setTimeout(function () {
        t = null;
        finish();
        if (!s.dead) { try { fn(); } catch (e) { report(e); } }
      }, Math.max(0, left));
    }
    function onVis() {
      if (done) return;
      if (document.hidden) {
        if (t != null) { stopIt(); left -= nowMs() - startedAt; }
      } else if (t == null) run();
    }
    document.addEventListener("visibilitychange", onVis);
    s.cleanups.push(h.cancel);
    if (!document.hidden) run();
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
    url: function (slotId) {
      var m = G.assets.manifest || {};
      var v = (m.images && m.images[slotId]) || (m.audio && m.audio[slotId]) || null;
      return typeof v === "string" && v ? v : null;
    }
  };

  /* ---------------------------------------------------------------- audio */
  var gestured = false;
  function markGesture() { gestured = true; }
  ["pointerdown", "keydown", "touchstart"].forEach(function (t) {
    document.addEventListener(t, markGesture, { capture: true, passive: true });
  });
  var silent = { stop: function () {}, playing: false };

  G.audio = {
    // Returns a handle with stop(). Silent (no-op handle) without a file or before the first tap.
    // Looping sounds stop automatically when the screen that started them unmounts.
    play: function (slotId, opts) {
      opts = opts || {};
      var url = G.assets.manifest && G.assets.manifest.audio && G.assets.manifest.audio[slotId];
      if (!url || !gestured || typeof Audio === "undefined") return silent;
      var a;
      try {
        a = new Audio(url);
        a.loop = !!opts.loop;
        a.volume = opts.volume != null ? opts.volume : 0.6;
        var p = a.play();
        if (p && p.catch) p.catch(function () { /* stays silent */ });
      } catch (e) { return silent; }
      var handle = {
        playing: true,
        stop: function () {
          if (!handle.playing) return;
          handle.playing = false;
          try { a.pause(); a.src = ""; } catch (e) { /* ignore */ }
        }
      };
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
    return G.go(nextOf(current ? current.id : null), params);
  };

  // Screens that need the flat navy background with stars only (no glow, no paper grain).
  // S1 is built in: the handoff requires "별만 떠 있는 순수한 다크네이비". Others can pass {plain:true}.
  var PLAIN = { s1: true };
  var leavingUntil = 0;   // time at which every leaving screen has fully faded out
  var pendingMount = 0;   // timer for a mount waiting on that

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

  G.go = function (id, params) {
    if (!container) container = document.querySelector("[data-g0-screens]");
    if (!container) { report("screen container missing"); return; }
    var token = ++navToken;
    var prev = current;
    if (pendingMount) { clearTimeout(pendingMount); pendingMount = 0; }

    // 1. Unmount the old screen now (its timers, canvases and looping sounds go), then fade it fully out.
    if (prev && prev.mounted) {
      try { if (prev.def && prev.def.unmount) prev.def.unmount(); } catch (e) { report(e); }
      var old = prev.section;
      old.classList.add("g0-leaving");
      old.setAttribute("aria-hidden", "true");
      old.inert = true;
      var ms = fadeOutMs(old);
      leavingUntil = Math.max(leavingUntil, now() + ms);
      setTimeout(function () { if (old.parentNode) old.parentNode.removeChild(old); }, ms + 20);
    }
    if (prev) disposeScope(scope);
    scope = newScope();

    // 2. The next screen (or a quiet placeholder when it is not registered yet) is mounted only once
    //    the old one is fully gone, so two screens are never visible together.
    var def = registry[id] || placeholder(id);
    var section = document.createElement("section");
    section.className = "g0-screen" + (prev ? " g0-entering" : "");
    section.setAttribute("data-screen", id);
    var entry = { id: id, def: def, section: section, mounted: false };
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

    var doMount = function () {
      pendingMount = 0;
      if (token !== navToken) return;
      var frame = container.parentNode;
      try {
        frame.setAttribute("data-current", id);
        if (PLAIN[id] || def.plain) frame.setAttribute("data-plain", ""); else frame.removeAttribute("data-plain");
      } catch (e) { /* ignore */ }
      container.appendChild(section);
      entry.mounted = true;
      try {
        def.mount(section, ctx);
      } catch (e) {
        report(e);
        if (token === navToken) {
          section.textContent = "";
          placeholder(id, true).mount(section, ctx);
        }
      }
      if (prev) {
        // Fade in on the next frame.
        requestAnimationFrame(function () {
          requestAnimationFrame(function () { section.classList.remove("g0-entering"); });
        });
      }
    };
    var wait = leavingUntil - now();
    if (wait > 0) pendingMount = setTimeout(doMount, wait);
    else doMount();
    return section;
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

  /* ---------------------------------------------------------------- boot */
  var booted = false;
  G.boot = function () {
    if (booted) return;
    booted = true;
    var start = function () {
      try { if (G.fx && G.fx.stars) G.fx.stars(true); } catch (e) { report(e); }
      G.go("s1"); // the app always opens on S1
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
  };
})();
