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

      var slot = ui.imageSlot("home");
      if (slot) root.appendChild(slot);

      var top = ui.el("header", "home__top");
      top.appendChild(ui.el("p", "g0-sign home__sign", copy.brand.app));
      root.appendChild(top);

      var nav = ui.el("nav", "home__ways");
      nav.setAttribute("aria-label", copy.brand.app);

      var trip = ui.button(NEW_TRIP, function () {
        G.newNight();
        G.next(); // home -> s4
      }, "primary");
      trip.classList.add("home__trip");
      nav.appendChild(trip);

      var more = ui.el("div", "home__more");
      var uni = ui.button(copy.universe.title, function () { G.go("universe"); }, "text");
      var prof = ui.button(copy.futureSelf.title, function () { G.go("profile"); }, "text");
      more.appendChild(uni);
      more.appendChild(ui.el("span", "home__dot", "·"));
      more.lastChild.setAttribute("aria-hidden", "true");
      more.appendChild(prof);
      nav.appendChild(more);

      root.appendChild(nav);
    },
    unmount: function () {}
  });
})();
