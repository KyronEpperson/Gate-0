/* Gate 0 — home. Reached after a night ends (s9 -> home) or by Gate0.go("home").
   Three quiet ways on: tonight's trip (a new night), My Universe, the Future Self profile.
   The handoff gives no wording for this screen; the one new phrase is listed in QUESTIONS.md. */
(function () {
  "use strict";
  var G = window.Gate0;
  var NEW_TRIP = "오늘 밤의 여행"; // not in the handoff — QUESTIONS.md

  G.screen("home", {
    mount: function (root) {
      var ui = G.ui, copy = G.copy;
      root.classList.add("home");
      ui.hold(root); // its entrance fade counts only while the page is shown

      // One action per visit: a double tap or a held key never starts two things (a second G.next()
      // would go on from s4 to s5).
      var gone = false;
      var act = function (fn) {
        return function () { if (gone) return; gone = true; fn(); };
      };
      var onceKeys = function (b) {
        b.addEventListener("keydown", function (ev) {
          if (ev.repeat && (ev.key === "Enter" || ev.key === " " || ev.key === "Spacebar")) ev.preventDefault();
        });
        return b;
      };

      // Her picture (none yet): the core's slot layer loads it; only once the file has really loaded within
      // the core's 4 s (layer.loaded, not late) does the slot go in under everything, with the picture look.
      // An error or a later load keeps the no-picture look. The layer is inert after unmount.
      var slot = ui.imageSlot("home");
      if (slot) slot.loaded.then(function (r) {
        if (r.late) return;
        root.insertBefore(slot, root.firstChild);
        root.classList.add("g0-onpic");
      });

      var top = ui.el("header", "home__top");
      top.appendChild(ui.el("p", "g0-sign home__sign g0-backed", copy.brand.app));
      root.appendChild(top);

      var nav = ui.el("nav", "home__ways");
      nav.setAttribute("aria-label", copy.brand.app);

      var trip = onceKeys(ui.button(NEW_TRIP, act(function () {
        G.newNight();
        G.next(); // home -> s4
      }), "primary"));
      trip.classList.add("home__trip");
      nav.appendChild(trip);

      var more = ui.el("div", "home__more");
      var uni = onceKeys(ui.button(copy.universe.title, act(function () { G.go("universe"); }), "text"));
      var prof = onceKeys(ui.button(copy.futureSelf.title, act(function () { G.go("profile"); }), "text"));
      more.appendChild(uni);
      more.appendChild(ui.el("span", "home__dot", "·"));
      more.lastChild.setAttribute("aria-hidden", "true");
      more.classList.add("g0-backed"); // one soft backing for the row, only over her picture (core.css)
      more.appendChild(prof);
      nav.appendChild(more);

      root.appendChild(nav);
    },
    unmount: function () {}
  });
})();
