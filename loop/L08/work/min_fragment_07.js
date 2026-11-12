/* screens/s2.js */
(function () {
"use strict";
var G = window.Gate0;
G.screen("s2", {
mount: function (root) {
var ui = G.ui, copy = G.copy.s2;
var gone = false;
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
root.appendChild(box);
},
unmount: function () {}
});
})();
