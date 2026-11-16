/* Gate 0 — S2, greeting + [입장하기] (handoff 4 S2). One of her three greetings at random on each entry.
   Ported from the approved Stage 1 prototype. Words from Gate0.copy.s2. */
(function () {
  "use strict";
  var G = window.Gate0;

  G.screen("s2", {
    mount: function (root) {
      var ui = G.ui, copy = G.copy.s2;
      var gone = false;
      ui.hold(root); // its entrance fade counts only while the page is shown
      root.classList.add("s2");

      var box = ui.el("div", "s2-box");
      var pick = copy.greetings[Math.floor(Math.random() * copy.greetings.length)];
      box.appendChild(ui.el("p", "s2-greet", pick));
      box.appendChild(ui.button(copy.button, function () {
        if (gone) return;
        gone = true;
        G.next();
      }, "primary"));
      box.lastChild.classList.add("s2-enter");
      box.lastChild.addEventListener("keydown", function (ev) { // a held Enter/Space acts once
        if (ev.repeat && (ev.key === "Enter" || ev.key === " " || ev.key === "Spacebar")) ev.preventDefault();
      });
      root.appendChild(box);
    },
    unmount: function () {}
  });
})();
