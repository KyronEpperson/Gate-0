/* Gate 0 — S1, the opening monologue (handoff 4 S1, 11 Stage 1).
   Ported from the approved Stage 1 prototype (/home/claude/gate0_web/index.html): stars only, her lines
   one at a time with no touch, her line breaks and stanza gaps kept, "건너뛰기" from the first frame.
   Every word comes from Gate0.copy.s1. Pacing is the prototype's. Sequences pause while the page is hidden. */
(function () {
  "use strict";
  var G = window.Gate0;

  // Prototype pacing (ms).
  var FIRST_DELAY = 1200, LINE_GAP = 2300, STANZA_GAP = 1500, LINE_FADE = 2200, HOLD_AFTER = 4500;
  var BASE_PX = 17, MIN_PX = 13;

  // Every timer is a core pausable timer: it stops while the page is hidden, resumes with the time left,
  // and is cancelled when the screen unmounts.
  function at(ms, fn) { return G.ui.later(fn, ms, { pausable: true }); }

  /* Keep her line breaks: shrink the type until her longest line fits the 85% box
     (prototype rule: 17px down to 13px; only if it still cannot fit, let lines wrap). */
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

  // A held Enter/Space acts once: key repeats on a control are not new presses.
  function onceKeys(b) {
    b.addEventListener("keydown", function (ev) {
      if (ev.repeat && (ev.key === "Enter" || ev.key === " " || ev.key === "Spacebar")) ev.preventDefault();
    });
  }

  var live = null;

  G.screen("s1", {
    mount: function (root) {
      var ui = G.ui, copy = G.copy.s1;
      var leaving = false;
      // CSS transitions (each line's fade) count only while the page is shown, like the timers.
      ui.hold(root);
      root.classList.add("s1");
      root.setAttribute("aria-label", G.copy.brand.app);

      // Her stanzas, built with the core text block (g0-text > g0-stanza > g0-line).
      var poem = ui.text(copy.monologue, "s1-poem");
      var lines = Array.prototype.slice.call(poem.querySelectorAll(".g0-line"));
      lines.forEach(function (l) { l.classList.add("g0-pending"); });
      root.appendChild(poem);

      var skip = ui.button(copy.skip, function () {
        if (leaving) return;
        leaving = true;
        root.classList.add("s1-skipped"); // s1 vanishes at once, as in the prototype
        G.next();
      }, "text");
      skip.classList.add("s1-skip");
      onceKeys(skip);
      root.appendChild(skip);

      fit(poem);
      var refit = function () { fit(poem); };
      window.addEventListener("resize", refit);
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(refit);

      // Timeline: first line after 1.2 s, 2.3 s between lines, 1.5 s more at each stanza break.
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
      // Hold about 4.5 s after the last line has finished fading in, then go on.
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

  // For tests: the prototype's timeline, in ms from mount.
  G._s1Timing = { FIRST_DELAY: FIRST_DELAY, LINE_GAP: LINE_GAP, STANZA_GAP: STANZA_GAP,
    LINE_FADE: LINE_FADE, HOLD_AFTER: HOLD_AFTER };
})();
