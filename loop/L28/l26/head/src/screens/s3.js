/* Gate 0 — S3, GATE 0 TERMINAL (handoff 4 S3). Ported from the approved Stage 1 prototype:
   the departure-board sign flips in, then "마지막 출발 안내입니다.", then after a moment
   "오늘 밤도 입장하시겠습니까?", then small gold lights lead down to [문 열기].
   Her terminal illustration goes in the "terminal" image slot; with no file, stars and text only.
   Words from Gate0.copy.s3. Sequences pause while the page is hidden. */
(function () {
  "use strict";
  var G = window.Gate0;

  var FLAP_CHARS = "ABCDEGILMNORT0"; // random letters the tiles pass through (decoration, not copy)
  var FLAP_STEP = 170, FLAP_LIFE = 200;

  // Every timer is a core pausable timer: stops while the page is hidden, cancelled on unmount.
  function at(ms, fn) { return G.ui.later(fn, ms, { pausable: true }); }

  var live = null;

  // Calls onLoad once if the slot's file really loads within 4 s; on an error or a later load, never
  // (the screen keeps its no-picture look). Timer started at mount, so it belongs to this screen.
  var PIC_WAIT = 4000;
  function whenPicture(slotId, onLoad) {
    var url = G.assets && G.assets.url ? G.assets.url(slotId, "image") : null;
    if (!url || typeof Image !== "function") return;
    var over = false, img = new Image();
    at(PIC_WAIT, function () { over = true; });
    img.onload = function () { if (over) return; over = true; onLoad(); };
    img.onerror = function () { over = true; };
    img.src = url;
  }

  G.screen("s3", {
    mount: function (root) {
      var ui = G.ui, copy = G.copy.s3;
      var reduced = ui.reduced();
      var state = { starsOff: false, ready: false, gone: false };
      live = state;
      ui.hold(root); // flaps, fades, lights and glow count only while the page is shown
      root.classList.add("s3");

      // Her illustration (none yet): full-bleed under the core scrim. Until her file has really loaded
      // (our own preload; error, or no load within 4 s: never) the screen stays exactly as it is with no
      // file: stars and text at full strength. On load: the slot, the picture look, then the stars rest.
      whenPicture("terminal", function () {
        if (live !== state || state.gone) return;
        var slot = ui.imageSlot("terminal");
        if (!slot) return;
        root.insertBefore(slot, root.firstChild);
        root.classList.add("s3-has-img", "g0-onpic");
        // Once the picture has faded in over them, the stars behind it can rest.
        at(900, function () {
          if (live === state && G.fx && G.fx.stars) { G.fx.stars(false); state.starsOff = true; }
        });
      });

      var box = ui.el("div", "s3-box");

      // The sign: "GATE 0" on the first row, "TERMINAL" on the second, from copy.s3.sign.
      var words = String(copy.sign).split(" ");
      var rows = [[words.slice(0, -1).join(" "), ""], [words[words.length - 1], "s3-row--small"]];
      var sign = ui.el("div", "s3-sign");
      sign.setAttribute("role", "img");
      sign.setAttribute("aria-label", copy.sign);
      rows.forEach(function (r) {
        var row = ui.el("div", "s3-row " + r[1]);
        row.setAttribute("aria-hidden", "true");
        Array.prototype.forEach.call(r[0], function (c) {
          var tile = ui.el("span", "s3-tile" + (c === " " ? " s3-tile--blank" : ""));
          tile.setAttribute("data-c", c);
          tile.appendChild(ui.el("span", "s3-ch"));
          row.appendChild(tile);
        });
        sign.appendChild(row);
      });
      box.appendChild(sign);

      var say1 = ui.el("p", "s3-say s3-say--sub", copy.lines[0]);
      var say2 = ui.el("p", "s3-say", copy.lines[1]);
      // Not read out before they appear (they sit at opacity 0 until then), like the door.
      say1.setAttribute("aria-hidden", "true");
      say2.setAttribute("aria-hidden", "true");
      box.appendChild(say1);
      box.appendChild(say2);

      var lights = ui.el("div", "s3-lights");
      lights.setAttribute("aria-hidden", "true");
      for (var i = 0; i < 5; i++) lights.appendChild(ui.el("i"));
      box.appendChild(lights);

      var door = ui.button(copy.button, function () {
        if (!state.ready || state.gone) return;
        state.gone = true;
        G.next();
      }, "primary");
      door.classList.add("s3-door");
      door.addEventListener("keydown", function (ev) { // a held Enter/Space acts once
        if (ev.repeat && (ev.key === "Enter" || ev.key === " " || ev.key === "Spacebar")) ev.preventDefault();
      });
      door.setAttribute("tabindex", "-1");
      door.setAttribute("aria-hidden", "true");
      box.appendChild(door);
      root.appendChild(box);

      // Flap reveal (prototype timing): each tile flips through a few letters, left to right.
      function setTile(t, c) { t.firstChild.textContent = c; }
      function flipTo(t, c, steps, delay) {
        if (reduced) { setTile(t, c); return; }
        var n = 0, prev = "";
        var step = function () {
          var next = n < steps ? FLAP_CHARS.charAt(Math.floor(Math.random() * FLAP_CHARS.length)) : c;
          var flap = ui.el("span", "s3-flap");
          flap.appendChild(ui.el("span", null, prev));
          t.appendChild(flap);
          setTile(t, next);
          void flap.offsetWidth;
          flap.classList.add("s3-go");
          at(FLAP_LIFE, function () { if (flap.parentNode) flap.parentNode.removeChild(flap); });
          prev = next;
          n++;
          if (n <= steps) at(FLAP_STEP, step);
        };
        at(delay, step);
      }
      var tiles = Array.prototype.slice.call(sign.querySelectorAll(".s3-tile:not(.s3-tile--blank)"));
      tiles.forEach(function (t, k) {
        setTile(t, "");
        flipTo(t, t.getAttribute("data-c"), 3 + (k % 3), 500 + k * 120);
      });

      var signDone = (reduced ? 600 : 500 + tiles.length * 120 + 6 * FLAP_STEP + 300);
      at(signDone, function () { sign.classList.add("s3-glow"); root.setAttribute("data-s3", "sign"); });
      at(signDone + 700, function () { say1.classList.add("s3-on"); say1.removeAttribute("aria-hidden"); });
      at(signDone + 700 + 2600, function () { say2.classList.add("s3-on"); say2.removeAttribute("aria-hidden"); });
      at(signDone + 700 + 2600 + 1800, function () {
        lights.classList.add("s3-on");
        door.classList.add("s3-on");
        door.removeAttribute("tabindex");
        door.removeAttribute("aria-hidden");
        state.ready = true;
        root.setAttribute("data-s3", "ready");
      });
    },
    unmount: function () {
      if (!live) return;
      if (live.starsOff && G.fx && G.fx.stars) G.fx.stars(true);
      live = null;
    }
  });
})();
