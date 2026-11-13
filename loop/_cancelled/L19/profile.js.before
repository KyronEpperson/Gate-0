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

  G._records = {
    UI: UI, el: el, str: str, field: field, card: card,
    loadProfile: loadProfile, saveProfile: saveProfile, isEmptyProfile: isEmptyProfile
  };

  /* ------------------------------------------------------------ the screen */
  var state = null;

  G.screen("profile", {
    mount: function (root, ctx) {
      root.classList.add("g0r", "g0r-profile");
      state = { root: root, editing: false };
      render();
    },
    unmount: function () { state = null; }
  });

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
      actions.appendChild(G.ui.button(UI.edit, function () { state.editing = true; render(); }, "primary"));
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
    }, "primary"));
    row2.appendChild(G.ui.button(UI.cancel, function () { state.editing = false; render(); }, "text"));
    wrap.appendChild(row2);
  }
})();
