/* screens/s4.js */
(function () {
"use strict";
var G = window.Gate0;
var HOLD_MS = 380;
var HOLD_REDUCED_MS = 150;
var BACK_MS = 200;
var BACK_REDUCED_MS = 100;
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
hold.start();
}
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
if (G.current() === "s4") G.go("s5");
}
function away() { if (chosen && !advanced) disarm(); }
function returned() {
if (!chosen || advanced) return;
if (timer != null && now() - armedAt <= armedFor + 50) return;
if (timer != null) { ui.cancel(timer); timer = null; left = 0; }
arm(Math.min(reduced ? HOLD_REDUCED_MS : HOLD_MS, Math.max(left, back)));
}
function onVis() { if (hidden()) away(); else returned(); }
function onResume() { if (!hidden()) returned(); }
function onHide() { away(); }
var subs = [[document, "visibilitychange", onVis], [document, "resume", onResume],
[document, "freeze", onHide], [window, "pagehide", onHide],
[window, "pageshow", returned], [window, "focus", returned]];
subs.forEach(function (x) { x[0].addEventListener(x[1], x[2]); });
G._onUnmount(function () { subs.forEach(function (x) { x[0].removeEventListener(x[1], x[2]); }); });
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
