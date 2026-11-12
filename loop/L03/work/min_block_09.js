
(function () {
"use strict";
var G = window.Gate0;
var HOLD_MS = 380;
var HOLD_REDUCED_MS = 150;
G.screen("s4", {
mount: function (root) {
var ui = G.ui, copy = G.copy.s4;
var chosen = false;
root.classList.add("s4");
function choose(b, id) {
if (chosen) return;
chosen = true;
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
if (G.current() === "s4") G.go("s5");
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
