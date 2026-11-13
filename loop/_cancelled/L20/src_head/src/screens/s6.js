/* Gate 0: screen "s6", making the Future Self (handoff 8). Records worker.
   Five questions, one per step, then 이름 / 연도 / 한 줄 정체성, then the card. Every answer may stay
   blank; "건너뛰기" leaves quietly without saving. No AI.
   params.returnTo: screen to go to afterwards instead of Gate0.next() (used from the profile screen). */
(function () {
  "use strict";
  var G = (window.Gate0 = window.Gate0 || {});

  // Wording the handoff does not give (listed in QUESTIONS.md under "From the build").
  var UI = { next: "다음", back: "이전", save: "저장하기", go: "계속" };

  var st = null;

  G.screen("s6", {
    mount: function (root, ctx) {
      root.classList.add("g0r", "g0r-s6");
      var existing = G._records.loadProfile();
      st = {
        root: root,
        ctx: ctx,
        step: 0, // 0..4 questions, 5 = name/year/identity, 6 = card
        answers: existing ? existing.answers.slice() : ["", "", "", "", ""],
        name: existing ? existing.name : "",
        year: existing ? existing.year : "",
        identity: existing ? existing.identity : "",
        createdAt: existing ? existing.createdAt : null,
        returnTo: ctx && ctx.params && ctx.params.returnTo
      };
      render(true);
    },
    unmount: function () { st = null; }
  });

  function leave() {
    if (!st) return;
    if (st.returnTo) G.go(st.returnTo);
    else G.next();
  }

  // Read whatever is on screen into the state before moving.
  var collect = function () {};

  function go(step) {
    collect();
    st.step = step;
    render(false);
  }

  function render(first) {
    if (!st) return;
    var R = G._records, c = G.copy.futureSelf, el = R.el;
    var root = st.root;
    root.textContent = "";
    collect = function () {};

    var wrap = el("div", "g0r-wrap g0r-step");
    if (!first) wrap.classList.add("g0r-fade");
    root.appendChild(wrap);

    var top = el("div", "g0r-top");
    top.appendChild(el("p", "g0r-kicker", c.title));
    if (st.step < 6) top.appendChild(el("p", "g0r-count", Math.min(st.step + 1, 6) + " / 6"));
    wrap.appendChild(top);

    var body = el("div", "g0r-body");
    wrap.appendChild(body);
    var actions = el("div", "g0r-actions");

    if (st.step <= 4) {
      var i = st.step;
      var id = "g0r-s6-q" + i;
      var q = el("label", "g0r-question", c.questions[i]);
      q.setAttribute("for", id);
      var t = R.field({ id: id, multiline: true, rows: 5, value: st.answers[i], maxLength: 500 });
      body.appendChild(q);
      body.appendChild(t);
      collect = function () { if (st) st.answers[i] = t.value; };
      actions.appendChild(G.ui.button(UI.next, function () { go(i + 1); }, "primary"));
      if (i > 0) actions.appendChild(G.ui.button(UI.back, function () { go(i - 1); }, "text"));
      focusLater(t);
    } else if (st.step === 5) {
      var inputs = {};
      var order = [["name", 20, null], ["year", 12, "numeric"], ["identity", 60, null]];
      order.forEach(function (f, k) {
        var fid = "g0r-s6-" + f[0];
        var lab = el("label", "g0r-label", c.fields[f[0]]);
        lab.setAttribute("for", fid);
        inputs[f[0]] = R.field({
          id: fid, value: st[f[0]], maxLength: f[1], inputmode: f[2],
          onEnter: function () {
            var nextKey = order[k + 1] && order[k + 1][0];
            if (nextKey) inputs[nextKey].focus(); else save();
          }
        });
        body.appendChild(lab);
        body.appendChild(inputs[f[0]]);
      });
      collect = function () {
        if (!st) return;
        st.name = inputs.name.value; st.year = inputs.year.value; st.identity = inputs.identity.value;
      };
      actions.appendChild(G.ui.button(UI.save, save, "primary"));
      actions.appendChild(G.ui.button(UI.back, function () { go(4); }, "text"));
      focusLater(inputs.name);
    } else {
      var p = R.loadProfile();
      if (p) body.appendChild(R.card(p));
      actions.appendChild(G.ui.button(UI.go, leave, "primary"));
    }
    wrap.appendChild(actions);

    // Quiet way out of the whole step, on every page before the card.
    if (st.step < 6) {
      var skip = G.ui.button(G.copy.s1.skip, leave, "text");
      skip.classList.add("g0r-skip");
      wrap.appendChild(skip);
    }
  }

  function save() {
    collect();
    var R = G._records;
    var p = {
      name: st.name, year: st.year, identity: st.identity,
      answers: st.answers, createdAt: st.createdAt
    };
    var clean = {
      name: R.str(p.name), year: R.str(p.year), identity: R.str(p.identity),
      answers: p.answers.map(R.str)
    };
    if (R.isEmptyProfile(clean)) { leave(); return; } // nothing written: same as skipping
    R.saveProfile(p);
    st.step = 6;
    render(false);
  }

  function focusLater(node) {
    // No autofocus on touch screens: the keyboard would cover the question before it is read.
    if (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) return;
    G.ui.later(function () { try { node.focus({ preventScroll: true }); } catch (e) {} }, 60);
  }
})();
