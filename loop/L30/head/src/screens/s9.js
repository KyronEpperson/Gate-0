/* Gate 0 — S9 arrival sequence (handoff section 4, S9; sections 6, 8, 10).
   Six steps, one at a time, in this order:
   1 arrival line  2 tonight's affirmation  3 from my future self  4 tomorrow's small move
   5 morning-report email  6 closing  -> journal entry -> home.
   Handoff wording comes from Gate0.copy.s9. Wording below in UI is NOT from the handoff (she was silent);
   every such line is listed in QUESTIONS.md under "From the build". */
(function () {
  "use strict";
  var G = window.Gate0;

  // Build-chosen wording (not in the handoff). Listed in QUESTIONS.md.
  var UI = {
    next: "계속",
    share: "카드 저장·공유",
    wallpaper: "배경화면 받기",
    holdToSave: "이미지를 길게 눌러 저장하세요.",
    download: "파일로 저장",
    close: "닫기",
    emailPlaceholder: "이메일 주소",
    emailSubmit: "받기",
    emailInvalid: "이메일 주소를 한 번 더 확인해 주세요.",
    // consent notice next to the field (Records worker's legal draft, docs/mailchimp_setup.md "법 기본" 1, plus 14+)
    consent: "이메일과 오늘 밤의 종류·탈것·작은 이동은 아침 메일 발송에만 쓰고, 수신을 거부하면 지워요. 동의하지 않아도 앱은 그대로 쓸 수 있어요. 만 14세 이상만 신청할 수 있어요.",
    mailPendingNote: "이메일은 이 기기에 기억해 둘게요.",
    mailSent: "내일 아침, 이메일로 찾아갈게요.",
    mailError: "지금은 연결이 어려워요. 그대로 계속해도 괜찮아요.",
    home: "홈으로"
  };

  // Handoff text, used only if a Gate0.copy key is missing (none are at the time of writing).
  var FALLBACK = {
    arrival: "도착했습니다. 당신은 새로운 Verse에 착륙했습니다.",
    affirmationLabel: "오늘의 확언",
    futureLabel: "미래의 나로부터",
    actionLabel: "내일의 작은 이동",
    actionExample: "내일, 하고 싶었던 일 하나를 5분만 시작해보세요",
    actionCheck: "내일 해볼게요",
    emailLabel: "아침 도착 리포트 받기",
    mailPending: "준비 중",
    closing: "이제 편안히 쉬어도 됩니다. 좋은 밤. 내일 다시 만나요.",
    foreshadow: "눈을 감으면, 여행은 계속됩니다."
  };
  var NIGHT_KO = { plain: "평범한 밤", hopeful: "기대되는 밤", heavy: "무거운 밤", wish: "간절한 밤" };
  var RIDE_KO = { train: "별빛 열차", ferry: "레조넌스 페리", comet: "코멧 캐리지", liner: "드리프트 라이너",
    mist: "미스트 크로싱", elevator: "문 엘리베이터" };
  var TOKENS = { bg: "#1B1A3A", card: "#26254D", text2: "#C9B6E4", gold: "#F4C95D", cream: "#FBF9F6" };
  var SIZES = { share: [1080, 1350], wallpaper: [1170, 2532] };

  function copy(key) {
    var c = G.copy && G.copy.s9;
    return c && typeof c[key] === "string" ? c[key] : FALLBACK[key];
  }
  function nightName(id) {
    var n = G.copy && typeof G.copy.night === "function" ? G.copy.night(id) : null;
    return (n && n.name) || NIGHT_KO[id] || "";
  }
  function rideName(id) {
    var r = G.copy && typeof G.copy.ride === "function" ? G.copy.ride(id) : null;
    return (r && r.ko) || RIDE_KO[id] || "";
  }
  function brand() { return (G.copy && G.copy.brand && G.copy.brand.app) || "Gate 0"; }

  // ---------- content choice ----------
  function pool() {
    var A = (G.content && G.content.affirmations) || {};
    return {
      night: function (night, cat) {
        if (night === "wish") {
          var w = A.wish || {};
          return (w[cat] && w[cat].length ? w[cat] : w.other) || [];
        }
        return A[night] || A.plain || [];
      },
      future: A.futureFallback || [],
      actions: A.actions && A.actions.length ? A.actions : [copy("actionExample")]
    };
  }
  function pick(list, avoid) {
    var l = (list || []).filter(function (x) { return typeof x === "string" && x.trim(); });
    if (l.length > 1 && avoid) l = l.filter(function (x) { return x !== avoid; });
    return l.length ? l[Math.floor(Math.random() * l.length)] : "";
  }
  function lastEntry() {
    var j = G.store.get("journal", []);
    return Array.isArray(j) && j.length ? j[j.length - 1] : null;
  }
  function futureFromProfile() {
    var p = G.store.get("profile", null);
    if (!p || !Array.isArray(p.answers)) return null;
    var a = p.answers.filter(function (x) { return typeof x === "string" && x.trim(); });
    if (!a.length) return null;
    var sig = [p.name, p.year].filter(function (x) { return x != null && String(x).trim(); }).join(", ");
    return { text: a[Math.floor(Math.random() * a.length)].trim(), sig: sig };
  }

  // ---------- journal ----------
  // One entry per night. The entry is written as soon as arrival begins and the SAME entry is updated as
  // each step is reached, so a night closed before the closing step is still recorded with what is known.
  // Tonight's entry is identified in memory per session object: a reload or Gate0.newNight() is a new
  // session, which becomes a new entry only when that night reaches arrival.
  // `seen` = what she has been shown so far: the affirmation from step 2, the small move from step 4.
  var nights = typeof WeakMap === "function" ? new WeakMap() : null;
  var lastNight = null; // fallback when WeakMap is missing: { s, rec }
  function record(s) {
    if (nights) { if (!nights.has(s)) nights.set(s, { index: -1, seen: {} }); return nights.get(s); }
    if (!lastNight || lastNight.s !== s) lastNight = { s: s, rec: { index: -1, seen: {} } };
    return lastNight.rec;
  }
  function today() {
    var d = new Date();
    function p2(n) { return (n < 10 ? "0" : "") + n; }
    return d.getFullYear() + "-" + p2(d.getMonth() + 1) + "-" + p2(d.getDate());
  }
  function summarize(text) {
    return Array.from(String(text || "").replace(/\s+/g, " ").trim()).slice(0, 20).join("");
  }
  // reached: "affirmation" | "action" | "all" (closing) | undefined (just keep the entry current)
  function writeJournal(s, reached) {
    var rec = record(s);
    if (reached === "all") { rec.seen.affirmation = true; rec.seen.action = true; }
    else if (reached) rec.seen[reached] = true;
    var j = G.store.get("journal", []);
    if (!Array.isArray(j)) j = [];
    var prev = rec.index >= 0 && rec.index < j.length && j[rec.index] && typeof j[rec.index] === "object" ? j[rec.index] : null;
    var entry = {
      date: today(),
      night: s.night || "plain",
      wishCategory: s.night === "wish" ? (s.wishCategory || null) : null,
      ride: s.ride || null,
      summary: summarize(s.text),
      action: rec.seen.action ? (s.action || "") : "",
      actionDone: false,
      affirmation: rec.seen.affirmation ? (s.affirmation || "") : ""
    };
    // only overwrite if that slot still holds tonight's entry (the journal was not rewritten meanwhile)
    if (prev && (prev.night !== entry.night || prev.ride !== entry.ride || prev.summary !== entry.summary)) prev = null;
    // a tick she later gives it in My Universe is kept if s9 updates the entry again
    if (prev && prev.actionDone === true) entry.actionDone = true;
    if (prev) j[rec.index] = entry;
    else { j.push(entry); rec.index = j.length - 1; }
    G.store.set("journal", j);
  }

  // ---------- card image (canvas) ----------
  function rng(seed) {
    var x = seed >>> 0 || 1;
    return function () { x ^= x << 13; x ^= x >>> 17; x ^= x << 5; return ((x >>> 0) % 100000) / 100000; };
  }
  function loadImage(url) {
    return new Promise(function (res) {
      if (!url) return res(null);
      var img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = function () { res(img); };
      img.onerror = function () { res(null); };
      img.src = url;
    });
  }
  function wrap(ctx, text, maxW) {
    var words = String(text).split(/\s+/), out = [], line = "";
    words.forEach(function (w) {
      var t = line ? line + " " + w : w;
      if (ctx.measureText(t).width <= maxW || !line) line = t; else { out.push(line); line = w; }
      // a single word wider than the box: break by character (rare in Korean with keep-all)
      while (ctx.measureText(line).width > maxW && line.length > 1) {
        var cut = line.length - 1;
        while (cut > 1 && ctx.measureText(line.slice(0, cut)).width > maxW) cut--;
        out.push(line.slice(0, cut)); line = line.slice(cut);
      }
    });
    if (line) out.push(line);
    return out;
  }
  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y); ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r); ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h); ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r); ctx.quadraticCurveTo(x, y, x + r, y); ctx.closePath();
  }
  function sparkle(ctx, cx, cy, r) {
    ctx.beginPath();
    for (var i = 0; i < 8; i++) {
      var a = (Math.PI / 4) * i - Math.PI / 2, rr = i % 2 ? r * 0.28 : r;
      ctx.lineTo(cx + Math.cos(a) * rr, cy + Math.sin(a) * rr);
    }
    ctx.closePath();
  }
  function grain(size, seed) {
    var c = document.createElement("canvas"); c.width = c.height = size;
    var x = c.getContext("2d"), d = x.createImageData(size, size), r = rng(seed);
    for (var i = 0; i < d.data.length; i += 4) d.data[i + 3] = Math.floor(r() * 16); // black, alpha 0..6%
    x.putImageData(d, 0, 0);
    return c;
  }
  function drawCard(kind, text, family, img) {
    var W = SIZES[kind][0], H = SIZES[kind][1];
    var cv = document.createElement("canvas"); cv.width = W; cv.height = H;
    var ctx = cv.getContext("2d");
    // backdrop: her arrival image under a scrim, or the starfield
    ctx.fillStyle = TOKENS.bg; ctx.fillRect(0, 0, W, H);
    if (img) {
      var s = Math.max(W / img.naturalWidth, H / img.naturalHeight);
      var iw = img.naturalWidth * s, ih = img.naturalHeight * s;
      ctx.drawImage(img, (W - iw) / 2, (H - ih) / 2, iw, ih);
      ctx.fillStyle = "rgba(0,0,0,0.5)"; ctx.fillRect(0, 0, W, H);
    } else {
      var g = ctx.createRadialGradient(W / 2, H * 0.3, 0, W / 2, H * 0.3, H * 0.8);
      g.addColorStop(0, TOKENS.card); g.addColorStop(1, TOKENS.bg);
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      var r = rng(W * 7 + H), n = Math.round((W * H) / 7000);
      for (var i = 0; i < n; i++) {
        var px = r() * W, py = r() * H, rad = 0.6 + Math.pow(r(), 3) * 2.6, k = r();
        ctx.globalAlpha = 0.25 + r() * 0.65;
        ctx.fillStyle = k < 0.06 ? TOKENS.gold : k < 0.4 ? TOKENS.text2 : TOKENS.cream;
        ctx.beginPath(); ctx.arc(px, py, rad * (W / 1080), 0, Math.PI * 2); ctx.fill();
      }
      ctx.globalAlpha = 1;
      for (var j = 0; j < 5; j++) { // a few brighter gold glints
        ctx.save(); ctx.shadowColor = TOKENS.gold; ctx.shadowBlur = 18; ctx.fillStyle = TOKENS.gold;
        sparkle(ctx, r() * W, r() * H * 0.9, (7 + r() * 8) * (W / 1080)); ctx.fill(); ctx.restore();
      }
    }
    // the paper card
    var u = W / 1080, cw = W * (kind === "wallpaper" ? 0.8 : 0.78), pad = 78 * u;
    var fs = 54 * u, lh = fs * 1.5, labelFs = 26 * u;
    ctx.font = "500 " + fs + "px " + family;
    var maxW = cw - pad * 2, lines = wrap(ctx, text, maxW);
    if (lines.length > 1) {
      var lo = maxW * 0.5, hi = maxW;
      for (var it = 0; it < 14; it++) {
        var mid = (lo + hi) / 2;
        if (wrap(ctx, text, mid).length > lines.length) lo = mid; else hi = mid;
      }
      lines = wrap(ctx, text, hi);
    }
    var orn = 30 * u, top = pad + orn * 2 + labelFs * 1.5 + 36 * u;
    var ch = top + lines.length * lh + pad * 0.9;
    var cx = W / 2, cy = kind === "wallpaper" ? H * 0.56 : H * 0.48;
    ctx.save();
    ctx.translate(cx, cy); ctx.rotate(-0.008); ctx.translate(-cw / 2, -ch / 2);
    ctx.save();
    ctx.shadowColor = "rgba(0,0,0,0.5)"; ctx.shadowBlur = 50 * u; ctx.shadowOffsetY = 18 * u;
    ctx.fillStyle = TOKENS.cream; roundRect(ctx, 0, 0, cw, ch, 10 * u); ctx.fill();
    ctx.restore();
    ctx.save(); roundRect(ctx, 0, 0, cw, ch, 10 * u); ctx.clip();
    ctx.fillStyle = ctx.createPattern(grain(160, 97), "repeat"); ctx.fillRect(0, 0, cw, ch);
    var v = ctx.createRadialGradient(cw / 2, ch / 2, Math.min(cw, ch) * 0.35, cw / 2, ch / 2, Math.max(cw, ch) * 0.75);
    v.addColorStop(0, "rgba(0,0,0,0)"); v.addColorStop(1, "rgba(0,0,0,0.13)");
    ctx.fillStyle = v; ctx.fillRect(0, 0, cw, ch);
    ctx.restore();
    ctx.strokeStyle = "rgba(0,0,0,0.22)"; ctx.lineWidth = 2 * u;
    ctx.strokeRect(22 * u, 22 * u, cw - 44 * u, ch - 44 * u);
    ctx.strokeStyle = "rgba(0,0,0,0.1)"; ctx.lineWidth = 1.5 * u;
    ctx.strokeRect(31 * u, 31 * u, cw - 62 * u, ch - 62 * u);
    ctx.fillStyle = TOKENS.gold; ctx.strokeStyle = "rgba(0,0,0,0.35)"; ctx.lineWidth = 1.5 * u;
    sparkle(ctx, cw / 2, pad + orn * 0.5, orn * 0.55); ctx.fill(); ctx.stroke();
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillStyle = "rgba(0,0,0,0.55)";
    ctx.font = "500 " + labelFs + "px " + family;
    if ("letterSpacing" in ctx) ctx.letterSpacing = (labelFs * 0.18) + "px";
    ctx.fillText(copy("affirmationLabel"), cw / 2, pad + orn * 1.5 + labelFs * 0.6);
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
    ctx.fillStyle = TOKENS.bg; ctx.font = "500 " + fs + "px " + family;
    lines.forEach(function (l, k) { ctx.fillText(l, cw / 2, top + lh * (k + 0.5)); });
    ctx.restore();
    // small brand mark on the scrim / stars
    var by = kind === "wallpaper" ? H * 0.9 : H - 70 * u;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = "500 " + (26 * u) + "px " + family;
    if ("letterSpacing" in ctx) ctx.letterSpacing = (26 * u * 0.3) + "px";
    if (img) {
      // over her picture: cream on a soft local backing (20% more black under the mark: 1 - 0.5 x 0.8 =
      // 60% in all, inside her 40 to 60%), full strength over the mark's box, fading out around it
      var tw = ctx.measureText(brand().toUpperCase()).width;
      var rx = (tw / 2 + 40 * u) / 0.65, ry = (28 * u) / 0.65;
      ctx.save();
      ctx.translate(W / 2, by); ctx.scale(rx, ry);
      var bg = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
      bg.addColorStop(0, "rgba(0,0,0,0.2)"); bg.addColorStop(0.65, "rgba(0,0,0,0.2)"); bg.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = bg; ctx.beginPath(); ctx.arc(0, 0, 1, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
      ctx.fillStyle = TOKENS.cream;
    } else {
      ctx.fillStyle = TOKENS.text2; ctx.globalAlpha = 0.85;
    }
    ctx.fillText(brand().toUpperCase(), W / 2, by);
    ctx.globalAlpha = 1;
    return cv;
  }
  // Draws at once with what is there: her arrival picture if it has already loaded (img), else the star
  // background. Never waits for the picture (the screen redraws when it arrives). Resolves {cv, art}.
  function renderCard(kind, text, family, img) {
    var ready = document.fonts && document.fonts.ready ? document.fonts.ready.catch(function () {}) : Promise.resolve();
    return ready.then(function () {
      var cv = drawCard(kind, text, family, img), art = !!img;
      if (img) {
        try { cv.toDataURL("image/png").length; } catch (e) { cv = drawCard(kind, text, family, null); art = false; } // tainted
      }
      return { cv: cv, art: art };
    });
  }
  function toBlob(cv) {
    return new Promise(function (res) {
      try { cv.toBlob(function (b) { res(b); }, "image/png"); } catch (e) { res(null); }
    });
  }

  // ---------- screen ----------
  var state = null;

  function mount(root) {
    var ui = G.ui, s = G.session || (G.session = {});
    var P = pool();
    var st = state = { alive: true, urls: [], root: root, cards: {}, away: false, waiting: [] };
    root.classList.add("s9");
    root.__s9 = st; // read by tests (loop/L17/check.py)
    if (G.fx && G.fx.stars) G.fx.stars(true);

    // decide tonight's content once (kept if s9 is mounted again for the same night)
    var last = lastEntry();
    if (!s.affirmation) s.affirmation = pick(P.night(s.night, s.wishCategory), last && last.affirmation);
    var fromProfile = futureFromProfile();
    var futureSig = "";
    if (!s.futureNote) {
      if (fromProfile) { s.futureNote = fromProfile.text; futureSig = fromProfile.sig; }
      else s.futureNote = pick(P.future);
    } else if (fromProfile) futureSig = fromProfile.sig;
    if (!s.action) s.action = pick(P.actions, last && last.action);
    if (typeof s.actionAccepted !== "boolean") s.actionAccepted = false;

    var reduced = ui.reduced();
    var slow = function (ms) { return reduced ? Math.round(ms * 0.5) : ms; };
    // Every visible beat counts only while the page is shown (core pausable timers). The card pre-render and
    // the journal are not beats: they keep the wall clock.
    var beat = function (fn, ms) { return ui.later(fn, ms, { pausable: true }); };

    // ---------- hold while hidden (L17, L21) ----------
    // The core holds the pausable timers and, through ui.hold(root), the running CSS transitions and animations
    // (step fades, the arrival line's per-part transition-delay, the backdrop fade, button fades). Visual
    // changes due while away (a frame callback, a mail reply) wait here for the return (ui.onAway).
    st.away = ui.away();
    ui.hold(root);
    ui.onAway(function (away) {
      if (!st.alive) return;
      st.away = away;
      if (away) return;
      var w = st.waiting; st.waiting = [];
      w.forEach(function (fn) { try { fn(); } catch (e) { /* ignore */ } });
    });
    function whenShown(fn) { if (st.away) st.waiting.push(fn); else fn(); }

    // Her arrival picture. The backdrop goes in only once the file has really loaded (own preload) while
    // the arrival line is still showing; an error, or no load within 4 s, keeps the no-picture look (stars
    // at full strength, no dark layer). Inserted later, below, once the stage exists.
    var backdrop = null;
    var artUrl = G.assets && G.assets.url ? G.assets.url("arrival", "image") : null;
    // the share card and wallpaper: their own (CORS) load from the start; they never wait for it
    st.art = null;
    if (artUrl) loadImage(artUrl).then(function (img) {
      if (!st.alive || !img) return;
      st.art = img;
      redrawCards();
    });

    // The stage is not a live region (it read each step whole, controls included, as it was appended).
    // s9 speaks for itself in its own visually hidden region: each step's words once, in reading order, as they
    // appear (additions only; the region is emptied when the next step comes). Later controls stay silent.
    // The closing lines are .g0-line reveals, which the core says once each as they appear.
    var stage = ui.el("div", "s9-stage");
    root.appendChild(stage);
    var sr = ui.el("div", "s9-sr");
    sr.setAttribute("aria-live", "polite");
    sr.setAttribute("aria-atomic", "false");
    sr.setAttribute("aria-relevant", "additions");
    root.appendChild(sr);
    if (artUrl && typeof Image === "function") {
      var picOver = false, probe = new Image();
      ui.later(function () { picOver = true; }, 4000, { pausable: true });
      probe.onload = function () {
        if (picOver || !st.alive) return;
        picOver = true;
        if (at > 0) return; // the arrival line has gone: its backdrop is not shown any more
        backdrop = ui.imageSlot ? ui.imageSlot("arrival") : null;
        if (!backdrop) return;
        backdrop.classList.add("s9-backdrop");
        root.insertBefore(backdrop, stage);
        root.classList.add("g0-onpic");
      };
      probe.onerror = function () { picOver = true; };
      probe.src = artUrl;
    }
    function speak(text) {
      text = String(text == null ? "" : text).replace(/\s+/g, " ").trim();
      if (text && st.alive) sr.appendChild(ui.el("p", null, text));
    }
    // not yet shown: out of the reading order and the tab order until it appears
    function pending(n) { n.setAttribute("aria-hidden", "true"); n.inert = true; }
    function appear(n) { n.removeAttribute("aria-hidden"); n.inert = false; }

    var steps = [stepArrival, stepAffirmation, stepFuture, stepAction, stepEmail, stepClosing];
    var current = null, at = -1;

    function show(i) {
      if (!st.alive || i <= at || i >= steps.length) return; // each step once, in order (repeat taps land here)
      at = i;
      var prev = current;
      var reached = i === 1 ? "affirmation" : i === 3 ? "action" : i === 5 ? "all" : undefined;
      var build = function () {
        if (!st.alive) return;
        if (prev && prev.parentNode) prev.parentNode.removeChild(prev);
        if (i > 0) root.classList.remove("g0-onpic"); // the picture look belongs to the arrival line only
        var box = ui.el("div", "s9-step s9-step--" + (i + 1));
        box.setAttribute("data-step", String(i + 1));
        box.__in = [];
        current = box;
        sr.textContent = "";
        stage.appendChild(box);
        stage.scrollTop = 0;
        // the night is recorded from the first step; the same entry is updated as she goes on
        if (!prev) writeJournal(s, reached);
        var done = false;
        steps[i](box, function () { if (done) return; done = true; show(i + 1); });
        requestAnimationFrame(function () { requestAnimationFrame(function () {
          whenShown(function () {
            if (!st.alive || current !== box) return;
            box.classList.add("is-in");
            box.__in.forEach(function (fn) { fn(); });
          });
        }); });
      };
      if (prev) {
        prev.classList.remove("is-in"); prev.classList.add("is-out");
        if (i === 1 && backdrop) backdrop.classList.add("is-gone");
        // the journal keeps the wall clock (same moment as before), the step itself waits for shown time
        ui.later(function () { if (st.alive) writeJournal(s, reached); }, slow(700));
        beat(build, slow(700));
      } else build();
    }
    // run when the step has visibly come in
    function onIn(box, fn) { box.__in.push(fn); }

    // quiet continue, shown after a pause
    function cont(box, onNext, delay, label) {
      var row = ui.el("div", "s9-next");
      var b = ui.button(label || UI.next, function () {
        if (b.disabled) return; b.disabled = true; onNext();
      }, "text");
      row.appendChild(b);
      box.appendChild(row);
      pending(row);
      beat(function () { whenShown(function () { row.classList.add("is-in"); appear(row); }); },
        slow(delay == null ? 1600 : delay));
      return row;
    }
    function label(text) { return ui.el("p", "s9-label", text); }
    // wrap each sentence in an inline-block span; textContent stays exactly the same string
    function sentences(node) {
      var parts = node.textContent.replace(/\.\s+/g, ".\u0000").split("\u0000");
      if (parts.length < 2) return node;
      node.textContent = "";
      parts.forEach(function (t, k) {
        if (k) node.appendChild(document.createTextNode(" "));
        node.appendChild(ui.el("span", "s9-sent", t));
      });
      return node;
    }

    // 1. arrival line
    function stepArrival(box, next) {
      var p = ui.el("p", "s9-arrival");
      // two sentences, shown one after the other (no lookbehind regex: older iOS Safari can't parse it)
      var parts = copy("arrival").replace(/\.\s+/g, ".\u0000").split("\u0000");
      parts.forEach(function (t, k) {
        if (k) p.appendChild(document.createTextNode(" "));
        var sp = ui.el("span", "s9-part", t);
        sp.style.transitionDelay = (k * slow(1400)) + "ms";
        p.appendChild(sp);
      });
      box.appendChild(p);
      // each sentence is said as it appears (same delays as the CSS); the visible line joins the reading
      // order once it is whole
      p.setAttribute("aria-hidden", "true");
      onIn(box, function () {
        parts.forEach(function (t, k) {
          var say = function () { speak(t); if (k === parts.length - 1) p.removeAttribute("aria-hidden"); };
          if (k) beat(say, k * slow(1400)); else say();
        });
      });
      cont(box, next, 1400 * parts.length + 1200);
    }

    // 2. tonight's affirmation (+ save/share and wallpaper)
    function stepAffirmation(box, next) {
      box.appendChild(label(copy("affirmationLabel")));
      var card = ui.el("div", "s9-paper s9-paper--affirm");
      var orn = ui.el("span", "s9-orn", "✦");
      orn.setAttribute("aria-hidden", "true");
      card.appendChild(orn);
      var t = ui.el("p", "s9-affirm", s.affirmation);
      card.appendChild(t);
      box.appendChild(card);
      var tools = ui.el("div", "s9-tools");
      tools.appendChild(ui.button(UI.share, function () { deliver("share"); }, "text"));
      tools.appendChild(ui.button(UI.wallpaper, function () { deliver("wallpaper"); }, "text"));
      box.appendChild(tools);
      pending(tools);
      beat(function () { whenShown(function () { tools.classList.add("is-in"); appear(tools); }); }, slow(2200));
      cont(box, next, 2600);
      onIn(box, function () { speak(copy("affirmationLabel")); speak(s.affirmation); });
      // pre-render so a tap can open the share sheet straight away (keeps the user gesture); not a beat
      st.family = getComputedStyle(t).fontFamily || "sans-serif";
      ui.later(function () { prerender("share"); prerender("wallpaper"); }, 400);
    }

    // 3. from my future self
    function stepFuture(box, next) {
      box.appendChild(label(copy("futureLabel")));
      var card = ui.el("div", "s9-paper s9-paper--letter");
      card.appendChild(ui.el("p", "s9-letter", s.futureNote));
      if (futureSig) card.appendChild(ui.el("p", "s9-sig", "— " + futureSig));
      box.appendChild(card);
      cont(box, next, 2400);
      onIn(box, function () { speak(copy("futureLabel")); speak(s.futureNote); if (futureSig) speak("— " + futureSig); });
    }

    // 4. tomorrow's small move
    function stepAction(box, next) {
      box.appendChild(label(copy("actionLabel")));
      box.appendChild(ui.el("p", "s9-action", s.action));
      var lab = ui.el("label", "s9-check");
      var input = document.createElement("input");
      input.type = "checkbox"; input.checked = !!s.actionAccepted;
      input.addEventListener("change", function () {
        s.actionAccepted = input.checked;
        writeJournal(s); // the schema has no field for the tick; this keeps the entry current, content unchanged
      });
      lab.appendChild(input);
      lab.appendChild(ui.el("span", "s9-box"));
      lab.appendChild(ui.el("span", "s9-check-text", copy("actionCheck")));
      box.appendChild(lab);
      cont(box, next, 1800);
      onIn(box, function () { speak(copy("actionLabel")); speak(s.action); });
    }

    // 5. morning arrival report (email): never blocks, skipping is one tap
    function stepEmail(box, next) {
      var h = ui.el("p", "s9-label s9-label--email", copy("emailLabel"));
      h.id = "s9-email-label";
      box.appendChild(h);
      var form = ui.el("form", "s9-form");
      form.setAttribute("novalidate", "");
      var input = document.createElement("input");
      input.type = "email"; input.name = "email"; input.className = "s9-email";
      input.autocomplete = "email"; input.inputMode = "email"; input.spellcheck = false;
      input.setAttribute("autocapitalize", "off");
      input.placeholder = UI.emailPlaceholder;
      input.setAttribute("aria-labelledby", "s9-email-label");
      input.value = G.store.get("email", "") || s.email || "";
      form.appendChild(input);
      var consent = ui.el("p", "s9-consent", UI.consent);
      consent.id = "s9-email-consent";
      input.setAttribute("aria-describedby", "s9-email-consent");
      form.appendChild(consent);
      var note = ui.el("p", "s9-note");
      note.setAttribute("role", "status");
      var row = ui.el("div", "s9-form-row");
      var send = ui.button(UI.emailSubmit, function () { submit(); }, "primary");
      var skip = ui.button((G.copy && G.copy.s1 && G.copy.s1.skip) || "건너뛰기", function () {
        if (skip.disabled) return; skip.disabled = true; next();
      }, "text");
      row.appendChild(send); row.appendChild(skip);
      form.appendChild(row);
      form.addEventListener("submit", function (e) { e.preventDefault(); submit(); });
      box.appendChild(form);
      box.appendChild(note);
      onIn(box, function () { speak(copy("emailLabel")); speak(UI.consent); });
      var busy = false;
      function submit() {
        if (busy) return;
        var email = input.value.trim();
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { note.textContent = UI.emailInvalid; note.className = "s9-note is-in"; return; }
        busy = true; send.disabled = true; input.readOnly = true;
        G.store.set("email", email);
        s.email = email;
        var call;
        try {
          call = Promise.resolve(G.mail.subscribe(email, { STATE: nightName(s.night), VEHICLE: rideName(s.ride), ACTION: s.action || "" }));
        } catch (e) { call = Promise.resolve({ status: "error" }); }
        // only the waiting is held while hidden: a real reply that comes meanwhile wins and is shown on return
        var clock = null;
        var timeout = new Promise(function (res) { clock = beat(function () { res({ status: "pending" }); }, 8000); });
        Promise.race([call, timeout]).catch(function () { return { status: "error" }; }).then(function (r) {
          if (clock) ui.cancel(clock);
          whenShown(function () {
            if (!st.alive || at !== 4) return; // she already went on (skip)
            var status = r && r.status;
            note.innerHTML = "";
            if (status === "sent") note.textContent = UI.mailSent;
            else if (status === "pending") {
              note.appendChild(ui.el("span", "s9-tag", copy("mailPending")));
              note.appendChild(ui.el("span", null, UI.mailPendingNote));
            } else note.textContent = UI.mailError;
            note.className = "s9-note is-in";
            form.classList.add("is-done");
            row.style.display = "none";
            cont(box, next, 900);
          });
        });
      }
    }

    // 6. closing, then the journal entry and the way home
    function stepClosing(box) {
      var lines = ui.el("div", "s9-closing");
      box.appendChild(lines);
      var texts = [[copy("closing")], [copy("foreshadow")]]; // two stanzas
      var home = false;
      var done = function () {
        if (!st.alive) return;
        cont(box, function () { if (home) return; home = true; G.go("home"); }, 1400, UI.home);
      };
      if (ui.reveal) {
        // core reveal: pausable lines, each said once by the core as it appears
        var revealing = ui.reveal(lines, texts, { gap: slow(2200), stanzaGap: slow(2600) });
        [].forEach.call(lines.querySelectorAll(".g0-line"), sentences); // spans exist synchronously
        revealing.then(done, done);
      } else {
        texts.forEach(function (t) { lines.appendChild(sentences(ui.el("p", null, t[0]))); });
        onIn(box, function () { texts.forEach(function (t) { speak(t[0]); }); });
        done();
      }
    }

    // ---------- save / share ----------
    function prerender(kind) {
      if (st.cards[kind]) return st.cards[kind];
      return build(kind);
    }
    // (Re)draws one card with whatever is there now; the newest drawing is the one kept as kind+"Ready".
    function build(kind) {
      var p = renderCard(kind, s.affirmation, st.family || "sans-serif", st.art).then(function (r) {
        return toBlob(r.cv).then(function (blob) {
          var name = kind === "wallpaper" ? "gate0-wallpaper.png" : "gate0-card.png";
          var file = null;
          try { if (blob) file = new File([blob], name, { type: "image/png" }); } catch (e) {}
          return { canvas: r.cv, blob: blob, file: file, name: name, ready: true, art: r.art };
        });
      });
      st.cards[kind] = p;
      p.then(function (c) { if (st.cards[kind] === p) st.cards[kind + "Ready"] = c; });
      return p;
    }
    // Her picture arrived after a card was drawn on the star background: draw it again with the picture,
    // and an open preview of that card shows the new drawing.
    function redrawCards() {
      ["share", "wallpaper"].forEach(function (kind) {
        var old = st.cards[kind];
        if (!old) return; // not drawn yet: it will be drawn with the picture
        old.then(function (c) {
          if (!st.alive || c.art || st.cards[kind] !== old) return;
          build(kind).then(function (n) {
            if (!st.alive || st.cards[kind + "Ready"] !== n) return;
            if (st.preview && st.previewKind === kind) refreshPreview(n);
          });
        });
      });
    }
    function refreshPreview(c) {
      try { st.previewImg.src = c.canvas.toDataURL("image/png"); } catch (e) {}
      if (st.previewLink && c.blob && window.URL && URL.createObjectURL) {
        var u = URL.createObjectURL(c.blob); st.urls.push(u);
        st.previewLink.href = u;
      }
    }
    function canShare(file) {
      try { return !!(file && navigator.share && navigator.canShare && navigator.canShare({ files: [file] })); }
      catch (e) { return false; }
    }
    function deliver(kind) {
      var ready = st.cards[kind + "Ready"];
      if (ready && canShare(ready.file)) { share(ready, kind); return; } // still inside the tap
      prerender(kind).then(function (c) {
        if (!st.alive) return;
        if (canShare(c.file)) share(c, kind); else preview(c, kind);
      });
    }
    function share(c, kind) {
      navigator.share({ files: [c.file], title: brand() }).catch(function (err) {
        if (err && err.name === "AbortError") return; // she closed the sheet: nothing to do
        if (st.alive) preview(c, kind);
      });
    }
    function preview(c, kind) {
      closePreview();
      var ov = ui.el("div", "s9-preview s9-preview--" + kind);
      ov.setAttribute("role", "dialog");
      ov.setAttribute("aria-modal", "true");
      var img = document.createElement("img");
      img.className = "s9-preview-img";
      img.alt = s.affirmation;
      try { img.src = c.canvas.toDataURL("image/png"); } catch (e) {}
      ov.appendChild(img);
      ov.appendChild(ui.el("p", "s9-hint", UI.holdToSave));
      var row = ui.el("div", "s9-preview-row");
      if (c.blob && window.URL && URL.createObjectURL) {
        var u = URL.createObjectURL(c.blob); st.urls.push(u);
        var a = ui.el("a", "s9-download", UI.download);
        a.href = u; a.download = c.name;
        row.appendChild(a);
        st.previewLink = a;
      }
      row.appendChild(ui.button(UI.close, closePreview, "text"));
      ov.appendChild(row);
      root.appendChild(ov);
      st.preview = ov;
      st.previewKind = kind;
      st.previewImg = img;
      requestAnimationFrame(function () { ov.classList.add("is-in"); });
    }
    function closePreview() {
      if (st.preview && st.preview.parentNode) st.preview.parentNode.removeChild(st.preview);
      st.preview = null;
      st.previewKind = st.previewImg = st.previewLink = null;
    }

    show(0);
  }

  function unmount() {
    if (!state) return;
    state.alive = false;
    state.waiting = [];
    state.urls.forEach(function (u) { try { URL.revokeObjectURL(u); } catch (e) {} });
    state = null;
  }

  G.screen("s9", { mount: mount, unmount: unmount });
})();
