/* Gate 0: screen "profile" (Records worker). The saved Future Self as a keepsake card (handoff 8).
   Also defines Gate0._records: small helpers shared with s6 (card rendering, IME-safe fields, profile
   load/save). Internal to the Records screens; nothing else depends on it. */
(function () {
  "use strict";
  var G = (window.Gate0 = window.Gate0 || {});

  // Wording the handoff does not give (listed in QUESTIONS.md under "From the build").
  var UI = {
    edit: "고치기",
    save: "저장하기",
    cancel: "취소",
    home: "홈으로",
    empty: "아직 미래의 나를 만들지 않았어요.",
    create: "만들기"
  };

  /* ------------------------------------------------------------ shared helpers */
  function el(tag, cls, text) { return G.ui.el(tag, cls, text); }

  function loadProfile() {
    var p = G.store.get("profile", null);
    if (!p || typeof p !== "object") return null;
    var answers = Array.isArray(p.answers) ? p.answers.slice(0, 5) : [];
    while (answers.length < 5) answers.push("");
    return {
      name: str(p.name), year: str(p.year), identity: str(p.identity),
      answers: answers.map(str), createdAt: p.createdAt || null
    };
  }

  function saveProfile(p) {
    var out = {
      name: str(p.name), year: str(p.year), identity: str(p.identity),
      answers: (p.answers || []).slice(0, 5).map(str),
      createdAt: p.createdAt || new Date().toISOString()
    };
    while (out.answers.length < 5) out.answers.push("");
    G.store.set("profile", out);
    return out;
  }

  function isEmptyProfile(p) {
    return !p.name && !p.year && !p.identity && p.answers.every(function (a) { return !a; });
  }

  function str(v) { return v == null ? "" : String(v).trim(); }

  // A text input or textarea that is safe with Korean IME: Enter never fires mid-composition, and the
  // value is only read on demand (no per-keystroke rewriting of the field).
  function field(opts) {
    var multi = !!opts.multiline;
    var n = document.createElement(multi ? "textarea" : "input");
    n.className = "g0r-field" + (multi ? " g0r-field--area" : "");
    if (!multi) n.type = "text";
    if (multi) n.rows = opts.rows || 4;
    n.setAttribute("lang", "ko");
    n.setAttribute("autocomplete", "off");
    n.setAttribute("autocapitalize", "off");
    n.setAttribute("spellcheck", "false");
    if (opts.inputmode) n.setAttribute("inputmode", opts.inputmode);
    if (opts.maxLength) n.maxLength = opts.maxLength;
    if (opts.id) n.id = opts.id;
    if (opts.label) n.setAttribute("aria-label", opts.label);
    n.value = opts.value || "";
    var composing = false;
    n.addEventListener("compositionstart", function () { composing = true; });
    n.addEventListener("compositionend", function () { composing = false; });
    n.addEventListener("keydown", function (ev) {
      if (ev.key !== "Enter" || ev.isComposing || composing || ev.keyCode === 229) return;
      if (!multi && opts.onEnter) { ev.preventDefault(); opts.onEnter(); }
    });
    return n;
  }

  // The keepsake card: 이름 + 연도 + 한 줄 정체성 (handoff 8), on cream paper.
  function card(p) {
    var c = G.copy.futureSelf;
    var box = el("article", "g0r-card");
    box.appendChild(el("p", "g0r-card__kicker", c.title));
    var name = el("h2", "g0r-card__name", p.name || " ");
    if (!p.name) name.classList.add("is-blank");
    box.appendChild(name);
    if (p.year) box.appendChild(el("p", "g0r-card__year", p.year));
    box.appendChild(el("div", "g0r-card__rule"));
    if (p.identity) box.appendChild(el("p", "g0r-card__identity", p.identity));
    box.setAttribute("aria-label", [c.title, p.name, p.year, p.identity].filter(Boolean).join(", "));
    return box;
  }

  /* ---- focus after an in-screen re-render (L19) ----
     The last kind of input: "key", "touch" or "mouse" (null before any). A re-render removes the button
     that held focus, so each screen puts focus back on something inside itself, never on <body>. */
  var lastInput = null;
  (function () {
    var d = typeof document !== "undefined" ? document : null;
    if (!d || !d.addEventListener) return;
    try {
      d.addEventListener("keydown", function (ev) {
        if (ev && !/^(Shift|Control|Alt|Meta|CapsLock)$/.test(ev.key || "")) lastInput = "key";
      }, true);
      d.addEventListener("pointerdown", function (ev) {
        lastInput = ev && (ev.pointerType === "touch" || ev.pointerType === "pen") ? "touch" : "mouse";
      }, { capture: true, passive: true });
      d.addEventListener("touchstart", function () { lastInput = "touch"; }, { capture: true, passive: true });
    } catch (e) {}
  })();

  function coarse() {
    try { return !!(window.matchMedia && window.matchMedia("(pointer: coarse)").matches); } catch (e) { return false; }
  }

  // How the user is moving: "key" (keyboard), "touch" (a tap, or a touch screen) or "mouse".
  function inputMode() {
    if (lastInput === "key") return "key";
    if (lastInput === "touch" || coarse()) return "touch";
    return "mouse";
  }

  // Focus a node without scrolling and without a ring. A node that is not focusable by itself gets
  // tabindex=-1 only while it holds focus, so a later tap never lands on it.
  function focusQuiet(node) {
    if (!node || !node.focus) return false;
    var added = false;
    if (!node.hasAttribute("tabindex") && !/^(BUTTON|INPUT|TEXTAREA|SELECT|A)$/.test(node.tagName)) {
      node.setAttribute("tabindex", "-1");
      node.setAttribute("data-g0r-focus", "");
      added = true;
    }
    if (added) {
      var drop = function () {
        node.removeEventListener("blur", drop);
        if (node.getAttribute("data-g0r-focus") != null) { node.removeAttribute("tabindex"); node.removeAttribute("data-g0r-focus"); }
      };
      node.addEventListener("blur", drop);
    }
    try { node.focus({ preventScroll: true, focusVisible: false }); } catch (e) { try { node.focus(); } catch (e2) {} }
    return document.activeElement === node;
  }

  /* ---- "more below" fade (L19) ----
     A scrolling Records screen gets .g0r-more while some of its content sits below the visible edge;
     profile.css turns that into a soft fade at the bottom edge (a mask: no colour of its own). */
  function watchMore(root) {
    var ro = null, mo = null, raf = 0, dead = false;
    function measure() {
      raf = 0;
      if (dead) return;
      var wrap = root.firstElementChild;
      var more = false;
      if (wrap && root.scrollHeight > root.clientHeight + 1) {
        var edge = root.getBoundingClientRect().bottom;
        var kids = wrap.children, low = -Infinity;
        for (var i = 0; i < kids.length; i++) {
          var r = kids[i].getBoundingClientRect();
          if (r.height > 0 && r.bottom > low) low = r.bottom;
        }
        more = low > edge + 1;
      }
      root.classList.toggle("g0r-more", more);
    }
    function update() {
      if (dead) return;
      if (raf) return;
      raf = window.requestAnimationFrame ? requestAnimationFrame(measure) : (setTimeout(measure, 16), 1);
    }
    function observe() {
      if (!ro) return;
      ro.disconnect();
      ro.observe(root);
      if (root.firstElementChild) ro.observe(root.firstElementChild);
    }
    root.addEventListener("scroll", update, { passive: true });
    root.addEventListener("animationend", update);
    window.addEventListener("resize", update);
    if (window.ResizeObserver) ro = new ResizeObserver(update);
    if (window.MutationObserver) {
      mo = new MutationObserver(function () { observe(); update(); });
      mo.observe(root, { childList: true });
    }
    observe();
    update();
    return {
      update: update,
      stop: function () {
        dead = true;
        root.removeEventListener("scroll", update);
        root.removeEventListener("animationend", update);
        window.removeEventListener("resize", update);
        if (ro) ro.disconnect();
        if (mo) mo.disconnect();
        if (raf && window.cancelAnimationFrame) cancelAnimationFrame(raf);
        root.classList.remove("g0r-more");
      }
    };
  }

  G._records = {
    UI: UI, el: el, str: str, field: field, card: card,
    loadProfile: loadProfile, saveProfile: saveProfile, isEmptyProfile: isEmptyProfile,
    inputMode: inputMode, focusQuiet: focusQuiet, watchMore: watchMore
  };

  /* ------------------------------------------------------------ the screen */
  var state = null;

  G.screen("profile", {
    mount: function (root, ctx) {
      root.classList.add("g0r", "g0r-profile");
      state = { root: root, editing: false, more: watchMore(root) };
      render();
    },
    unmount: function () {
      if (state && state.more) state.more.stop();
      state = null;
    }
  });

  // After an in-screen re-render, where focus goes. how: "edit" (just opened the form) or "card".
  function refocus(how, ev) {
    if (!state) return;
    var root = state.root;
    root.scrollTop = 0; // a new view starts at its top, where the focused heading/card/field is
    if (how === "edit") {
      // The first field only for a keyboard user; a tap (or click) gets the heading, so no on-screen
      // keyboard pops up over the form.
      var byKey = inputMode() === "key" && !(ev && ev.detail > 0);
      var first = root.querySelector("#g0r-p-name");
      if (byKey && first && focusQuiet(first)) return;
      focusQuiet(root.querySelector(".g0r-sheet--edit .g0r-title"));
      return;
    }
    if (!focusQuiet(root.querySelector(".g0r-card"))) focusQuiet(root.querySelector(".g0r-title") || root);
  }

  function render() {
    if (!state) return;
    var root = state.root;
    root.textContent = "";
    var c = G.copy.futureSelf;
    var p = loadProfile();
    var wrap = el("div", "g0r-wrap");
    root.appendChild(wrap);

    if (!p) {
      var empty = el("div", "g0r-empty");
      empty.appendChild(el("h1", "g0r-title", c.title));
      empty.appendChild(G.ui.text(UI.empty, "g0r-muted"));
      var row = el("div", "g0r-actions");
      row.appendChild(G.ui.button(UI.create, function () { G.go("s6", { returnTo: "profile" }); }, "primary"));
      row.appendChild(G.ui.button(UI.home, function () { G.go("home"); }, "text"));
      empty.appendChild(row);
      wrap.appendChild(empty);
      return;
    }

    if (!state.editing) {
      var sheet = el("div", "g0r-sheet");
      sheet.appendChild(card(p));
      var qa = el("dl", "g0r-qa");
      c.questions.forEach(function (q, i) {
        qa.appendChild(el("dt", "g0r-qa__q", q));
        var a = el("dd", "g0r-qa__a", p.answers[i] || "—");
        if (!p.answers[i]) a.classList.add("is-blank");
        qa.appendChild(a);
      });
      sheet.appendChild(qa);
      wrap.appendChild(sheet);
      var actions = el("div", "g0r-actions");
      actions.appendChild(G.ui.button(UI.edit, function (ev) { state.editing = true; render(); refocus("edit", ev); }, "primary"));
      actions.appendChild(G.ui.button(UI.home, function () { G.go("home"); }, "text"));
      wrap.appendChild(actions);
      return;
    }

    // Edit mode: the same sheet with fields in place.
    var form = el("div", "g0r-sheet g0r-sheet--edit");
    form.appendChild(el("h1", "g0r-title g0r-title--ink", c.title));
    var inputs = {};
    [["name", 20, null], ["year", 12, "numeric"], ["identity", 60, null]].forEach(function (f) {
      var id = "g0r-p-" + f[0];
      var lab = el("label", "g0r-label", c.fields[f[0]]);
      lab.setAttribute("for", id);
      inputs[f[0]] = field({ id: id, value: p[f[0]], maxLength: f[1], inputmode: f[2], label: c.fields[f[0]] });
      form.appendChild(lab);
      form.appendChild(inputs[f[0]]);
    });
    var answers = c.questions.map(function (q, i) {
      var id = "g0r-p-a" + i;
      var lab = el("label", "g0r-label g0r-label--q", q);
      lab.setAttribute("for", id);
      var t = field({ id: id, multiline: true, rows: 3, value: p.answers[i], maxLength: 500, label: q });
      form.appendChild(lab);
      form.appendChild(t);
      return t;
    });
    wrap.appendChild(form);
    var row2 = el("div", "g0r-actions");
    row2.appendChild(G.ui.button(UI.save, function () {
      saveProfile({
        name: inputs.name.value, year: inputs.year.value, identity: inputs.identity.value,
        answers: answers.map(function (t) { return t.value; }), createdAt: p.createdAt
      });
      state.editing = false;
      render();
      refocus("card");
    }, "primary"));
    row2.appendChild(G.ui.button(UI.cancel, function () { state.editing = false; render(); refocus("card"); }, "text"));
    wrap.appendChild(row2);
  }
})();
