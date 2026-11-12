/* Gate 0 — S4, night choice (handoff 4 S4). Ported from the approved Stage 1 prototype.
   Her title and four nights from Gate0.copy.s4. Choosing one sets Gate0.session.night
   (plain | hopeful | heavy | wish), lights the chosen card at once and goes on with Gate0.next()
   after a short beat (L01: the choice must visibly register and always reach S5). */
(function () {
  "use strict";
  var G = window.Gate0;
  var HOLD_MS = 380;          // the gold light is seen before the screen fades (core fade follows)
  var HOLD_REDUCED_MS = 150;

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
        ui.later(function () {
          try { G.next(); } catch (e) { if (window.console) console.error("[Gate0] s4", e); }
          if (G.current() === "s4") G.go("s5"); // never left on S4 after a choice
        }, ui.reduced() ? HOLD_REDUCED_MS : HOLD_MS);
      }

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
