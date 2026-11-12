/* Gate 0 — S4, night choice (handoff 4 S4). Ported from the approved Stage 1 prototype.
   Her title and four nights from Gate0.copy.s4. Choosing one sets Gate0.session.night
   (plain | hopeful | heavy | wish) and goes on with Gate0.next(). */
(function () {
  "use strict";
  var G = window.Gate0;

  G.screen("s4", {
    mount: function (root) {
      var ui = G.ui, copy = G.copy.s4;
      var chosen = false;
      root.classList.add("s4");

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
        b.addEventListener("click", function () {
          if (chosen) return;
          chosen = true;
          b.setAttribute("aria-pressed", "true");
          G.session.night = n.id;
          G.next();
        });
        list.appendChild(b);
      });
      box.appendChild(list);
      root.appendChild(box);
    },
    unmount: function () {}
  });
})();
