/* Gate 0 — S4, night choice (handoff 4 S4). Ported from the approved Stage 1 prototype.
   Her title and four nights from Gate0.copy.s4. Choosing one sets Gate0.session.night
   (plain | hopeful | heavy | wish), lights the chosen card at once and goes on with Gate0.next()
   after a short beat (L01: the choice must visibly register and always reach S5).
   L07: the beat only counts while the page is shown. If the page is hidden, the phone locks or the
   page goes into the back/forward cache during the beat, the card stays lit and, on return, the flow
   goes on after the time that was left (at least a short look at the lit card, never more than the
   beat), exactly once. */
(function () {
  "use strict";
  var G = window.Gate0;
  var HOLD_MS = 380;          // the gold light is seen before the screen fades (core fade follows)
  var HOLD_REDUCED_MS = 150;
  var BACK_MS = 200;          // on return from a hidden page: the lit card is seen again this long first
  var BACK_REDUCED_MS = 100;

  G.screen("s4", {
    mount: function (root) {
      var ui = G.ui, copy = G.copy.s4;
      var chosen = false;
      root.classList.add("s4");

      // A choice registers at once: the chosen card lights gold and the others dim and stop taking taps;
      // after a short beat (so the light is seen before the screen fades) the flow goes on to S5.
      // One choice only: a second tap, a double tap or a key repeat does nothing.
      function choose(b, id) {
        if (chosen) return;
        chosen = true;
        // A tap during the fade-in: show the screen fully at once, so the lit card is really seen.
        if (parseFloat(getComputedStyle(root).opacity) < 0.99) {
          root.classList.remove("g0-entering");
          root.style.transition = "none";
          void root.offsetWidth;
          root.style.transition = "";
        }
        b.setAttribute("aria-pressed", "true");
        root.classList.add("s4--chosen");
        G.session.night = id;
        hold.start();
      }

      // The beat after a choice. It runs only while the page is shown: hidden, frozen or cached time
      // does not count. Every way back (visibilitychange, pageshow, focus, resume, a touch) re-arms it, so a
      // browser that misses one of them still moves on; advance() runs at most once.
      var reduced = ui.reduced();
      var hold = (function () {
        var left = reduced ? HOLD_REDUCED_MS : HOLD_MS;
        var back = reduced ? BACK_REDUCED_MS : BACK_MS;
        var timer = null, armedAt = 0, armedFor = 0, advanced = false;
        function now() { return window.performance ? performance.now() : Date.now(); }
        function hidden() { return !!document.hidden; }
        function arm(ms) {
          disarm();
          armedAt = now(); armedFor = ms;
          timer = ui.later(advance, ms);
        }
        function disarm() {
          if (timer == null) return;
          ui.cancel(timer); timer = null;
          left = Math.max(0, left - (now() - armedAt));
        }
        function advance() {
          timer = null;
          if (advanced) return;
          advanced = true;
          try { G.next(); } catch (e) { if (window.console) console.error("[Gate0] s4", e); }
          if (G.current() === "s4") G.go("s5"); // never left on S4 after a choice
        }
        function away() { if (chosen && !advanced) disarm(); }
        function returned() {
          if (!chosen || advanced) return;
          // Overdue (a timer that was frozen and has not fired yet) counts as no timer: re-arm.
          if (timer != null && now() - armedAt <= armedFor + 50) return;
          if (timer != null) { ui.cancel(timer); timer = null; left = 0; }
          arm(Math.min(reduced ? HOLD_REDUCED_MS : HOLD_MS, Math.max(left, back)));
        }
        function onVis() { if (hidden()) away(); else returned(); }
        function onResume() { if (!hidden()) returned(); }
        function onHide() { away(); }
        var subs = [[document, "visibilitychange", onVis], [document, "resume", onResume],
                    [document, "freeze", onHide], [window, "pagehide", onHide],
                    [window, "pageshow", returned], [window, "focus", returned],
                    [document, "pointerdown", returned]];   // last resort: any touch on the page
        subs.forEach(function (x) { x[0].addEventListener(x[1], x[2]); });
        G._onUnmount(function () { subs.forEach(function (x) { x[0].removeEventListener(x[1], x[2]); }); });
        // Chosen while already hidden: the beat starts when the page is shown again.
        return { start: function () { if (!hidden()) arm(left); } };
      })();

      var box = ui.el("div", "s4-box");
      var title = ui.el("h1", "g0-title s4-title", copy.title);
      box.appendChild(title);

      var list = ui.el("div", "s4-choices");
      copy.nights.forEach(function (n) {
        var b = ui.el("button", "g0-card g0-card--choice s4-choice");
        b.type = "button";
        b.setAttribute("data-night", n.id);
        b.setAttribute("aria-pressed", "false");
        b.appendChild(ui.el("span", "s4-name", n.name));
        b.appendChild(ui.el("span", "s4-desc", n.desc));
        b.addEventListener("click", function () { choose(b, n.id); });
        list.appendChild(b);
      });
      box.appendChild(list);
      root.appendChild(box);
    },
    unmount: function () {}
  });
})();
