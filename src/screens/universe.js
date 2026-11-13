/* Gate 0: screen "universe", My Universe (handoff 9; Verse Archive and My Universe are one screen).
   Records worker. Monthly summary card on top, then every night by date (newest first), then the
   closing line. Reads and writes `journal` through Gate0.store. No counting of days in a row, anywhere. */
(function () {
  "use strict";
  var G = (window.Gate0 = window.Gate0 || {});

  // Wording the handoff does not give (listed in QUESTIONS.md under "From the build").
  var UI = {
    empty: ["아직 기록이 없어요.", "오늘 밤의 여행이 첫 기록이 됩니다."],
    none: "—",
    home: "홈으로",
    profile: "미래의 나"
  };
  var DAYS = ["일", "월", "화", "수", "목", "금", "토"];

  var st = null;

  G.screen("universe", {
    mount: function (root) {
      root.classList.add("g0r", "g0r-universe");
      st = { root: root };
      // Soft fade at the bottom edge while more of the list is below (profile.js helper; L19).
      if (G._records && G._records.watchMore) st.more = G._records.watchMore(root);
      render();
    },
    unmount: function () {
      if (st && st.more) st.more.stop();
      st = null;
    }
  });

  function readJournal() {
    var j = G.store.get("journal", []);
    if (!Array.isArray(j)) return [];
    return j.map(function (e, i) { return { e: e && typeof e === "object" ? e : {}, i: i }; })
      .filter(function (x) { return /^\d{4}-\d{2}-\d{2}$/.test(String(x.e.date || "")); });
  }

  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function monthKey(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1); }

  function summarize(items, now) {
    var key = monthKey(now);
    var month = items.filter(function (x) { return String(x.e.date).slice(0, 7) === key; });
    var counts = {}, latest = {};
    month.forEach(function (x) {
      var n = x.e.night;
      if (!n) return;
      counts[n] = (counts[n] || 0) + 1;
      var stamp = String(x.e.date) + "#" + pad(x.i);
      if (!latest[n] || stamp > latest[n]) latest[n] = stamp;
    });
    var top = null;
    Object.keys(counts).forEach(function (n) {
      // A tie goes to the night chosen most recently.
      if (!top || counts[n] > counts[top] || (counts[n] === counts[top] && latest[n] > latest[top])) top = n;
    });
    return {
      visits: month.length,
      top: top,
      done: month.filter(function (x) { return x.e.actionDone === true; }).length
    };
  }

  function clip(s, n) {
    s = String(s || "").replace(/\s+/g, " ").trim();
    var chars = Array.from(s);
    return chars.length > n ? chars.slice(0, n).join("") + "…" : s;
  }

  function dateLabel(iso) {
    var p = iso.split("-").map(Number);
    var d = new Date(p[0], p[1] - 1, p[2]);
    return p[1] + "월 " + p[2] + "일 (" + DAYS[d.getDay()] + ")";
  }

  function setDone(index, value) {
    var j = G.store.get("journal", []);
    if (!Array.isArray(j) || !j[index]) return;
    j[index].actionDone = !!value;
    G.store.set("journal", j);
  }

  function render() {
    if (!st) return;
    var root = st.root, el = G.ui.el, c = G.copy.universe;
    root.textContent = "";
    var wrap = el("div", "g0r-wrap");
    root.appendChild(wrap);

    var head = el("header", "g0r-head");
    head.appendChild(el("p", "g0r-kicker", c.titleEn));
    head.appendChild(el("h1", "g0r-title", c.title));
    wrap.appendChild(head);

    var now = new Date();
    var items = readJournal();
    var sum = summarize(items, now);

    // Monthly summary card (paper).
    var card = el("section", "g0r-summary");
    var sh = el("div", "g0r-summary__head");
    sh.appendChild(el("h2", "g0r-summary__title", c.summaryTitle));
    sh.appendChild(el("p", "g0r-summary__month", now.getFullYear() + "년 " + (now.getMonth() + 1) + "월"));
    card.appendChild(sh);
    var dl = el("dl", "g0r-stats");
    var topName = sum.top && G.copy.night(sum.top) ? G.copy.night(sum.top).name : UI.none;
    [[c.summary.visits, String(sum.visits)], [c.summary.topNight, topName],
      [c.summary.actionsDone, String(sum.done)]].forEach(function (row) {
      var r = el("div", "g0r-stat");
      r.appendChild(el("dt", "g0r-stat__label", row[0]));
      var v = el("dd", "g0r-stat__value", row[1]);
      r.appendChild(v);
      dl.appendChild(r);
      if (row[0] === c.summary.actionsDone) st.doneNode = v;
    });
    card.appendChild(dl);
    wrap.appendChild(card);

    // The list, newest first. Same date: the later entry first.
    var list = el("ol", "g0r-list");
    var sorted = items.slice().sort(function (a, b) {
      return a.e.date < b.e.date ? 1 : a.e.date > b.e.date ? -1 : b.i - a.i;
    });
    var lastMonth = null;
    if (!sorted.length) {
      var empty = G.ui.text(UI.empty, "g0r-empty-text");
      wrap.appendChild(empty);
    }
    sorted.forEach(function (x) {
      var e = x.e;
      var m = String(e.date).slice(0, 7);
      // A month heading wherever the month changes (the current month is named by the card above).
      if (m !== lastMonth && !(lastMonth === null && m === monthKey(now))) {
        var mp = m.split("-");
        list.appendChild(el("li", "g0r-month", Number(mp[0]) + "년 " + Number(mp[1]) + "월"));
      }
      lastMonth = m;
      list.appendChild(item(x));
    });
    if (sorted.length) wrap.appendChild(list);

    wrap.appendChild(G.ui.text(c.closing, "g0r-closing"));

    var actions = el("div", "g0r-actions");
    actions.appendChild(G.ui.button(UI.home, function () { G.go("home"); }, "primary"));
    wrap.appendChild(actions);
  }

  function item(x) {
    var el = G.ui.el, e = x.e;
    var li = el("li", "g0r-entry");
    var top = el("div", "g0r-entry__top");
    var date = el("time", "g0r-entry__date", dateLabel(e.date));
    date.setAttribute("datetime", e.date);
    top.appendChild(date);
    var night = G.copy.night(e.night);
    var nightText = night ? night.name : UI.none;
    if (e.night === "wish" && e.wishCategory && G.copy.wishCategory(e.wishCategory)) {
      nightText += " · " + G.copy.wishCategory(e.wishCategory).name;
    }
    top.appendChild(el("span", "g0r-entry__night", nightText));
    li.appendChild(top);

    var ride = G.copy.ride(e.ride);
    li.appendChild(el("p", "g0r-entry__ride", ride ? ride.ko : UI.none));

    var summary = clip(e.summary, 20);
    var s = el("p", "g0r-entry__summary", summary ? "“" + summary + "”" : UI.none);
    if (!summary) s.classList.add("is-blank");
    li.appendChild(s);

    if (e.action) {
      var id = "g0r-done-" + x.i;
      var row = el("div", "g0r-move");
      var box = document.createElement("input");
      box.type = "checkbox";
      box.id = id;
      box.className = "g0r-move__box";
      box.checked = e.actionDone === true;
      var lab = el("label", "g0r-move__label");
      lab.setAttribute("for", id);
      lab.appendChild(el("span", "g0r-move__mark"));
      var txt = el("span", "g0r-move__text");
      txt.appendChild(el("span", "g0r-move__title", G.copy.s9.actionLabel));
      txt.appendChild(el("span", "g0r-move__action", clip(e.action, 60)));
      lab.appendChild(txt);
      box.addEventListener("change", function () {
        setDone(x.i, box.checked);
        x.e.actionDone = box.checked;
        // Update the count on the summary card in place (no re-render, no jump).
        if (st && st.doneNode) st.doneNode.textContent = String(summarize(readJournal(), new Date()).done);
        // Focus stays on the box (a tap on its label does not move focus there in every browser).
        if (document.activeElement !== box) {
          if (G._records && G._records.focusQuiet) G._records.focusQuiet(box);
          else { try { box.focus({ preventScroll: true }); } catch (e) {} }
        }
      });
      row.appendChild(box);
      row.appendChild(lab);
      li.appendChild(row);
    }
    return li;
  }

  // Exposed for tests only.
  G._universeSummary = summarize;
})();
