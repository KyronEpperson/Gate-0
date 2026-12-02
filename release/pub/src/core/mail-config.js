/* Gate 0: Mailchimp settings (Records worker). Only this file holds them.
   How to fill: docs/mailchimp_setup.md, steps 12 to 16. Paste the values between the quotes below.

   Route: the audience's hosted signup form, called as JSONP at /subscribe/post-json (u + id + EMAIL +
   merge fields + c=callback). This needs no API key. The Mailchimp Marketing API key must NEVER be put
   here or anywhere in the page: anyone who opens the page can read it, and Mailchimp does not accept
   browser (CORS) calls to that API anyway.

   Gate0.config.mailSend(email, merge) -> Promise<{status:"sent"|"pending"|"error", ...}>
     - empty settings: resolves {status:"pending"} at once, without touching the network
     - never throws, never rejects, gives up after 8 seconds of time the page is shown (the clock
       stops while the phone is locked or the tab is hidden; a reply that arrives meanwhile still wins)
     - an address already on the list resolves {status:"sent", already:true}; Mailchimp's form does
       NOT update that person's STATE / VEHICLE / ACTION (see docs/mailchimp_setup.md, "한계") */
(function () {
  "use strict";
  var G = (window.Gate0 = window.Gate0 || {});
  G.config = G.config || {};

  // ---------- paste here ----------
  G.config.mailchimp = {
    formAction: "",   // e.g. "https://gmail.us21.list-manage.com/subscribe/post?u=abc123&id=def456&f_id=00a1b2"
    userId: "",       // the u=... value (only needed if formAction has no u=)
    audienceId: "",   // the id=... value (only needed if formAction has no id=)
    fields: { STATE: "STATE", VEHICLE: "VEHICLE", ACTION: "ACTION" }  // app key -> merge tag in Mailchimp
  };
  // --------------------------------

  var TIMEOUT_MS = 8000;
  var MAX_FIELD = 255; // Mailchimp text merge fields hold up to 255 characters
  var seq = 0;

  function str(v) { return v == null ? "" : String(v).trim(); }

  // Build the post-json URL, or return null when the settings are empty or not a Mailchimp form.
  function endpoint(cfg) {
    // The embed code writes "&amp;" inside the action attribute; accept it pasted as is.
    var action = str(cfg.formAction).replace(/&amp;/g, "&");
    if (!action) return null;
    var url;
    try { url = new URL(action); } catch (e) { return null; }
    // Only ever load a script from Mailchimp's own form host.
    if (url.protocol !== "https:" && url.protocol !== "http:") return null;
    if (!/(^|\.)list-manage\.com$/i.test(url.hostname)) return null;
    url.protocol = "https:";
    url.pathname = url.pathname.replace(/\/subscribe\/post(-json)?\/?$/, "/subscribe/post-json");
    if (!/\/subscribe\/post-json$/.test(url.pathname)) url.pathname = "/subscribe/post-json";
    var u = url.searchParams.get("u") || str(cfg.userId);
    var id = url.searchParams.get("id") || str(cfg.audienceId);
    if (!u || !id) return null;
    url.searchParams.set("u", u);
    url.searchParams.set("id", id);
    url.searchParams.delete("c");
    return { url: url, u: u, id: id };
  }

  // The give-up clock. It counts only while the page is shown: Gate0.ui.later(..., {pausable:true})
  // when the core has it, else a plain timer. The core clears a screen's timers when that screen
  // leaves; if that happens mid-request (nobody is waiting on this screen any more), a plain timer
  // with the full time takes over so the request still ends. Returns stop().
  function giveUpClock(fn, ms) {
    var ui = G.ui, h = null, watch = null, stopped = false, scope = null, screen = null;
    function plain() { h = setTimeout(fn, ms); }
    if (ui && typeof ui.later === "function") {
      try {
        scope = typeof G._scope === "function" ? G._scope() : null;
        screen = typeof G.current === "function" ? G.current() : null;
        h = ui.later(fn, ms, { pausable: true });
      } catch (e) { h = null; }
    }
    if (h == null) plain();
    else {
      var gone = function () {
        if (scope && typeof scope === "object" && "dead" in scope) return !!scope.dead;
        return typeof G.current === "function" && G.current() !== screen;
      };
      var check = function () {
        watch = null;
        if (stopped) return;
        if (gone()) { h = null; plain(); return; }
        watch = setTimeout(check, 1000);
      };
      watch = setTimeout(check, 1000);
    }
    return function stop() {
      stopped = true;
      if (watch) { clearTimeout(watch); watch = null; }
      if (h == null) return;
      if (typeof h === "object") { try { if (ui && ui.cancel) ui.cancel(h); else if (h.cancel) h.cancel(); } catch (e) {} }
      else clearTimeout(h);
      h = null;
    };
  }

  function cleanMsg(m) {
    return str(m).replace(/<[^>]*>/g, "").replace(/^\d+\s*-\s*/, "").slice(0, 200);
  }

  G.config.mailSend = function (email, merge) {
    return new Promise(function (resolve) {
      var done = false, timer = null, script = null, cb = null;
      function finish(res) {
        if (done) return;
        done = true;
        if (timer) { timer(); timer = null; }
        if (cb) { try { delete window[cb]; } catch (e) { window[cb] = undefined; } }
        if (script && script.parentNode) { try { script.parentNode.removeChild(script); } catch (e) {} }
        resolve(res);
      }
      try {
        var cfg = G.config.mailchimp || {};
        var ep = endpoint(cfg);
        if (!ep) { finish({ status: "pending" }); return; }
        email = str(email);
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { finish({ status: "error", reason: "email" }); return; }
        if (typeof document === "undefined" || !document.createElement) {
          finish({ status: "error", reason: "no-document" }); return;
        }

        var map = cfg.fields || {};
        var url = ep.url;
        url.searchParams.set("EMAIL", email);
        merge = merge || {};
        ["STATE", "VEHICLE", "ACTION"].forEach(function (k) {
          var tag = str(map[k]) || k;
          var v = str(merge[k]);
          if (v) url.searchParams.set(tag, v.slice(0, MAX_FIELD));
        });
        url.searchParams.set("b_" + ep.u + "_" + ep.id, ""); // the form's own bot trap; must stay empty

        cb = "gate0_mc_" + Date.now().toString(36) + "_" + (seq++);
        window[cb] = function (data) {
          var msg = data && data.msg;
          if (data && data.result === "success") finish({ status: "sent" });
          else if (/already subscribed/i.test(str(msg))) finish({ status: "sent", already: true });
          else finish({ status: "error", reason: cleanMsg(msg) || "mailchimp" });
        };
        url.searchParams.set("c", cb);

        timer = giveUpClock(function () { finish({ status: "error", reason: "timeout" }); }, TIMEOUT_MS);
        script = document.createElement("script");
        script.async = true;
        script.onerror = function () { finish({ status: "error", reason: "network" }); };
        script.src = url.toString();
        (document.head || document.documentElement).appendChild(script);
      } catch (e) {
        finish({ status: "error", reason: "exception" });
      }
    });
  };
})();
