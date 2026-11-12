/* screens/s1.js */
(function () {
"use strict";
var G = window.Gate0;
var FIRST_DELAY = 1200, LINE_GAP = 2300, STANZA_GAP = 1500, LINE_FADE = 2200, HOLD_AFTER = 4500;
var BASE_PX = 17, MIN_PX = 13;
function at(ms, fn) { return G.ui.later(fn, ms, { pausable: true }); }
function fit(box) {
if (!box || !box.isConnected) return;
var lines = box.querySelectorAll(".g0-line"), size = BASE_PX, widest = 0, i;
box.classList.remove("s1-wrap");
box.style.fontSize = size + "px";
var avail = box.clientWidth;
for (i = 0; i < lines.length; i++) widest = Math.max(widest, lines[i].scrollWidth);
if (widest > avail && widest > 0) size = Math.max(MIN_PX, Math.floor(size * avail / widest * 10) / 10);
box.style.fontSize = size + "px";
widest = 0;
for (i = 0; i < lines.length; i++) widest = Math.max(widest, lines[i].scrollWidth);
if (widest > box.clientWidth + 1) box.classList.add("s1-wrap");
}
var live = null;
G.screen("s1", {
mount: function (root) {
var ui = G.ui, copy = G.copy.s1;
var leaving = false;
root.classList.add("s1");
root.setAttribute("aria-label", G.copy.brand.app);
var poem = ui.text(copy.monologue, "s1-poem");
var lines = Array.prototype.slice.call(poem.querySelectorAll(".g0-line"));
lines.forEach(function (l) { l.classList.add("g0-pending"); });
root.appendChild(poem);
var skip = ui.button(copy.skip, function () {
if (leaving) return;
leaving = true;
root.classList.add("s1-skipped");
G.next();
}, "text");
skip.classList.add("s1-skip");
root.appendChild(skip);
fit(poem);
var refit = function () { fit(poem); };
window.addEventListener("resize", refit);
if (document.fonts && document.fonts.ready) document.fonts.ready.then(refit);
var t = FIRST_DELAY;
var stanzas = poem.querySelectorAll(".g0-stanza");
for (var si = 0; si < stanzas.length; si++) {
var ls = stanzas[si].querySelectorAll(".g0-line");
for (var li = 0; li < ls.length; li++) {
if (si > 0 && li === 0) t += STANZA_GAP;
(function (node) {
at(t, function () {
node.classList.remove("g0-pending");
node.classList.add("g0-shown");
});
})(ls[li]);
t += LINE_GAP;
}
}
at(t - LINE_GAP + LINE_FADE + HOLD_AFTER, function () {
if (leaving) return;
leaving = true;
G.next();
});
live = { refit: refit };
},
unmount: function () {
if (!live) return;
window.removeEventListener("resize", live.refit);
live = null;
}
});
G._s1Timing = { FIRST_DELAY: FIRST_DELAY, LINE_GAP: LINE_GAP, STANZA_GAP: STANZA_GAP,
LINE_FADE: LINE_FADE, HOLD_AFTER: HOLD_AFTER };
})();
