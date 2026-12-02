/* Gate 0 — S5 mind input (handoff section 7). Owner: Mind worker.
   Branches on Gate0.session.night:
     plain / hopeful : no writing step; a short quiet beat, then on.
     heavy           : write -> 내려놓기 -> letters split into jamo and scatter as gold dust -> two lines -> on.
     wish            : category -> write -> 여기에 맡겨두기 -> letters gather into one star that rises and stays -> line -> on.
   Effects: 2D canvas by default; Three.js points (soft depth) for the dust when THREE is already loaded,
   drawn only through the core's shared renderer (fx canvas("gl").render). If that is unavailable, lent, or
   fails at any frame (render() false or an exception), the same particles carry on in 2D from that frame;
   simple fades with reduced motion. All handoff wording comes from Gate0.copy.
   L09: every timed beat (the night-name beat, the pauses before, between and after her closing lines, the
   auto-advance) runs on a clock that counts only while the page is shown. Hidden, frozen or cached time does
   not count, the dust and the star hold their place, and on return the screen holds still a short moment
   before the next beat; next() runs once. Handled inside s5 (does not rely on core's pausable timers). */
(function () {
  "use strict";
  var G = window.Gate0;
  if (!G || !G.screen) return;

  var MAX_P = 2000;          // particle cap
  var SUMMARY_LEN = 20;      // journal summary: first ~20 characters
  var GOLD = "#F4C95D", CREAM = "#FBF9F6";
  var BACK_MS = 1000;        // on return from a hidden page: nothing moves on for at least this long (our own timing)
  var BACK_REDUCED_MS = 500;
  var LATE_MS = 400;         // a wake-up this late means the page was halted (no signal): that time does not count
  var WAKE_MS = 250;         // while a beat is pending the clock checks in at least this often

  /* ------------------------------------------------------------ copy */
  // Exact handoff text, used only if a key is missing from Gate0.copy (the copy check compares both).
  var FB = {
    heavyTitle: "오늘 밤, 마음에 있는 걸 적어보세요",
    heavyButton: "내려놓기",
    heavyLines: ["오늘 밤, 해결하지 않아도 되는 것들을 잠시 이곳에 두고 가세요.", "이제 가벼워졌습니다."],
    wishTitle: "오늘 밤, 마음속에 품고 있는 것을 이곳에 맡겨주세요",
    wishButton: "여기에 맡겨두기",
    wishLine: "당신의 바람을 잠시 이곳에 맡겨두었습니다. 오늘 밤에는 결과를 쫓지 않아도 괜찮아요.",
    cats: [
      { id: "love", name: "사랑", prompt: "지금 마음에 품고 있는 사람이나 관계에 대해 적어보세요" },
      { id: "career", name: "커리어", prompt: "이루고 싶은 일이나 목표를 적어보세요" },
      { id: "self", name: "나 자신", prompt: "되고 싶은 나의 모습을 적어보세요" },
      { id: "other", name: "기타", prompt: "지금 가장 이루고 싶은 걸 적어보세요" }
    ],
    nights: { plain: "평범한 밤", hopeful: "기대되는 밤", heavy: "무거운 밤", wish: "간절한 밤" }
  };
  // Not handoff text: our own quiet nudge for an empty field (listed in QUESTIONS.md).
  var NUDGE = "한 단어만 적어도 괜찮아요.";

  function dig(path) {
    var o = G.copy;
    for (var i = 0; o != null && i < path.length; i++) o = o[path[i]];
    return o;
  }
  function str(path, fb) { var v = dig(path); return typeof v === "string" && v ? v : fb; }
  function arr(path, fb) {
    var v = dig(path);
    return Array.isArray(v) && v.length === fb.length && v.every(function (s) { return typeof s === "string"; }) ? v : fb;
  }
  function cats() {
    var v = dig(["s5", "wish", "categories"]);
    if (!Array.isArray(v) || v.length !== 4) return FB.cats;
    return FB.cats.map(function (f) {
      var c = v.filter(function (x) { return x && x.id === f.id; })[0] || {};
      return { id: f.id, name: typeof c.name === "string" ? c.name : f.name,
        prompt: typeof c.prompt === "string" ? c.prompt : f.prompt };
    });
  }
  function nightName(id) {
    var n = G.copy && typeof G.copy.night === "function" ? G.copy.night(id) : null;
    return (n && n.name) || FB.nights[id] || "";
  }

  /* ------------------------------------------------------------ small helpers */
  var ui = G.ui;
  function el(tag, cls, text) { return ui.el(tag, cls, text); }
  function clamp01(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  function easeInOut(x) { return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; }
  function easeSine(x) { return -(Math.cos(Math.PI * x) - 1) / 2; }
  function summarize(text) {
    return Array.from(String(text).replace(/\s+/g, " ").trim()).slice(0, SUMMARY_LEN).join("");
  }
  function token(name, fb) {
    try {
      var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      return v || fb;
    } catch (e) { return fb; }
  }

  // Hangul syllable -> compatibility jamo [L, V, T?] plus layout hints.
  var JL = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";
  var JV = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ";
  var JT = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ";
  var V_BOTTOM = { 8: 1, 12: 1, 13: 1, 17: 1, 18: 1 }; // ㅗ ㅛ ㅜ ㅠ ㅡ sit under the initial
  function jamo(ch) {
    var c = ch.charCodeAt(0) - 0xAC00;
    if (ch.length !== 1 || c < 0 || c > 11171) return null;
    var l = Math.floor(c / 588), v = Math.floor((c % 588) / 28), t = c % 28;
    return { l: JL[l], v: JV[v], t: t ? JT[t] : "", bottom: !!V_BOTTOM[v] };
  }

  /* ------------------------------------------------------------ glyph measurement (mirror of the textarea) */
  var MIRROR_PROPS = ["boxSizing", "width", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
    "borderTopWidth", "borderRightWidth", "borderBottomWidth", "borderLeftWidth", "borderStyle",
    "fontFamily", "fontSize", "fontWeight", "fontStyle", "letterSpacing", "lineHeight", "textTransform",
    "wordBreak", "overflowWrap", "textIndent", "tabSize", "wordSpacing", "textAlign"];

  // Returns visible characters with their centre in viewport coordinates, and the font used.
  function measure(ta) {
    var cs = getComputedStyle(ta);
    var r = ta.getBoundingClientRect();
    var m = document.createElement("div");
    MIRROR_PROPS.forEach(function (p) { m.style[p] = cs[p]; });
    m.style.position = "fixed";
    m.style.left = r.left + "px";
    m.style.top = r.top + "px";
    m.style.width = r.width + "px";
    m.style.height = "auto";
    m.style.whiteSpace = "pre-wrap";
    m.style.visibility = "hidden";
    m.style.pointerEvents = "none";
    m.style.borderColor = "transparent";
    var chars = Array.from(ta.value), spans = [];
    var frag = document.createDocumentFragment();
    chars.forEach(function (ch) {
      if (ch === "\n" || ch === " " || ch === "\t") { frag.appendChild(document.createTextNode(ch)); return; }
      var s = document.createElement("span");
      s.textContent = ch;
      spans.push(s);
      frag.appendChild(s);
    });
    m.appendChild(frag);
    document.body.appendChild(m);
    var out = [], st = ta.scrollTop;
    var fs = parseFloat(cs.fontSize) || 17;
    spans.forEach(function (s) {
      var b = s.getBoundingClientRect();
      var cy = b.top + b.height / 2 - st;
      if (cy < r.top + 2 || cy > r.bottom - 2) return; // scrolled out of view
      out.push({ ch: s.textContent, x: b.left + b.width / 2, y: cy, w: b.width, fs: fs });
    });
    document.body.removeChild(m);
    var font = cs.fontStyle + " " + cs.fontWeight + " " + fs + "px " + cs.fontFamily;
    return { chars: out, font: font, fs: fs, family: cs.fontFamily, weight: cs.fontWeight };
  }

  /* ------------------------------------------------------------ the effect engine */
  // One simulation, two renderers (2D canvas, or Three.js points for the dust).
  function Effect(opts) {
    this.mode = opts.mode;              // "scatter" | "gather"
    this.three = opts.three || null;
    this.onEvent = opts.onEvent;        // (name) -> void : "lines", "settled"
    this.held = opts.held || null;      // () -> true while the page is hidden: the timeline holds its place
    this.dead = false;
    this.t = 0;
    this.n = 0;
    var P = MAX_P;
    this.px = new Float32Array(P); this.py = new Float32Array(P); this.pz = new Float32Array(P);
    this.vx = new Float32Array(P); this.vy = new Float32Array(P); this.vz = new Float32Array(P);
    this.sx = new Float32Array(P); this.sy = new Float32Array(P);
    this.life = new Float32Array(P); this.delay = new Float32Array(P);
    this.size = new Float32Array(P); this.seed = new Float32Array(P);
    this.alpha = new Float32Array(P); this.swirl = new Float32Array(P);
    this.glyphs = [];      // syllables as typed
    this.pieces = [];      // jamo pieces (scatter)
    this.fired = {};
    this.star = { x: 0, y: 0, gx: 0, gy: 0, fx: 0, fy: 0, a: 0, s: 0 };
    this.gold = token("--gold", GOLD);
    this.cream = token("--cream", CREAM);
    this.loop = this.loop.bind(this);
  }

  Effect.prototype.setup = function (m, canvas2d, canvasGl) {
    this.c2 = canvas2d;
    var rect = canvas2d.getBoundingClientRect();
    this.ox = rect.left; this.oy = rect.top;
    this.w = Math.max(1, rect.width); this.h = Math.max(1, rect.height);
    this.dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas2d.width = Math.round(this.w * this.dpr);
    canvas2d.height = Math.round(this.h * this.dpr);
    this.ctx = canvas2d.getContext("2d");
    this.font = m.font; this.fs = m.fs;
    this.pieceFont = (m.weight + " " + Math.round(m.fs * 0.62) + "px " + m.family);
    var self = this, cx = 0, cy = 0;
    m.chars.forEach(function (c) {
      var g = { ch: c.ch, x: c.x - self.ox, y: c.y - self.oy };
      self.glyphs.push(g); cx += g.x; cy += g.y;
    });
    var k = Math.max(1, this.glyphs.length);
    this.tcx = cx / k; this.tcy = cy / k;
    if (this.mode === "scatter") this.buildPieces();
    this.star.gx = this.tcx; this.star.gy = Math.max(this.h * 0.32, this.tcy - this.fs * 1.2);
    this.star.fx = this.w / 2; this.star.fy = this.h * 0.2;
    this.star.x = this.star.gx; this.star.y = this.star.gy;
    this.sprite = makeStarSprite(this.dpr, this.gold, this.cream);
    this.speck = makeSpeck(this.dpr, this.gold);
    if (this.three && canvasGl && canvasGl !== canvas2d) this.setupGl(canvasGl);
    if (!this.dbg) this.note("2d", this.mode === "gather" ? "wish star (always 2D)" : "3D not available");
    this.last = 0;
    this.raf = requestAnimationFrame(this.loop);
  };

  Effect.prototype.buildPieces = function () {
    var fs = this.fs, self = this;
    this.glyphs.forEach(function (g) {
      var j = jamo(g.ch);
      var parts = [];
      if (!j) parts.push({ ch: g.ch, ox: 0, oy: 0, big: true });
      else {
        var up = j.t ? -0.16 : 0;
        if (j.bottom) { parts.push({ ch: j.l, ox: 0, oy: (up - 0.17) * fs }); parts.push({ ch: j.v, ox: 0, oy: (up + 0.2) * fs }); }
        else { parts.push({ ch: j.l, ox: -0.2 * fs, oy: up * fs }); parts.push({ ch: j.v, ox: 0.22 * fs, oy: up * fs }); }
        if (j.t) parts.push({ ch: j.t, ox: 0, oy: 0.3 * fs });
      }
      parts.forEach(function (p) {
        var d = Math.sqrt(p.ox * p.ox + p.oy * p.oy) || 1;
        var sp = 10 + Math.random() * 16;
        self.pieces.push({
          ch: p.ch, big: !!p.big, x: g.x + p.ox * 0.55, y: g.y + p.oy * 0.55, bx: g.x, by: g.y, ox: p.ox, oy: p.oy,
          vx: (p.ox / d) * sp + (Math.random() - 0.5) * 6, vy: (p.oy / d) * sp - 6 - Math.random() * 8,
          r: 0, vr: (Math.random() - 0.5) * 1.2
        });
      });
    });
  };

  // Rasterise the current glyphs (or pieces) off-screen and turn lit pixels into particles.
  Effect.prototype.sample = function (usePieces) {
    var oc = document.createElement("canvas");
    oc.width = Math.ceil(this.w); oc.height = Math.ceil(this.h);
    var o = oc.getContext("2d");
    o.fillStyle = "#fff"; o.textAlign = "center"; o.textBaseline = "middle";
    var i, p;
    if (usePieces) {
      for (i = 0; i < this.pieces.length; i++) {
        p = this.pieces[i];
        o.font = p.big ? this.font : this.pieceFont;
        o.save(); o.translate(p.x, p.y); o.rotate(p.r); o.fillText(p.ch, 0, 0); o.restore();
      }
    } else {
      o.font = this.font;
      for (i = 0; i < this.glyphs.length; i++) o.fillText(this.glyphs[i].ch, this.glyphs[i].x, this.glyphs[i].y);
    }
    var data = o.getImageData(0, 0, oc.width, oc.height).data;
    var step = 2, cand = 0, x, y;
    for (y = 0; y < oc.height; y += step) for (x = 0; x < oc.width; x += step) if (data[(y * oc.width + x) * 4 + 3] > 110) cand++;
    var keep = Math.min(1, MAX_P / Math.max(1, cand)), n = 0;
    for (y = 0; y < oc.height && n < MAX_P; y += step) {
      for (x = 0; x < oc.width && n < MAX_P; x += step) {
        if (data[(y * oc.width + x) * 4 + 3] <= 110 || Math.random() > keep) continue;
        this.initParticle(n++, x + Math.random(), y + Math.random());
      }
    }
    this.n = n;
  };

  Effect.prototype.initParticle = function (i, x, y) {
    this.px[i] = this.sx[i] = x; this.py[i] = this.sy[i] = y; this.pz[i] = 0;
    this.seed[i] = Math.random();
    this.size[i] = Math.random() < 0.06 ? 2.6 + Math.random() * 1.6 : 0.9 + Math.random() * 1.0;
    this.alpha[i] = 0;
    if (this.mode === "scatter") {
      var dx = x - this.tcx, dy = y - this.tcy, d = Math.sqrt(dx * dx + dy * dy) || 1;
      var out = 8 + Math.random() * 30;
      this.vx[i] = (dx / d) * out + (Math.random() - 0.5) * 18;
      this.vy[i] = (dy / d) * out * 0.5 - 14 - Math.random() * 34;
      this.vz[i] = (Math.random() - 0.5) * 140;
      this.life[i] = 2.2 + Math.random() * 2.2;
      this.delay[i] = Math.random() * 0.25;
    } else {
      this.vx[i] = this.vy[i] = this.vz[i] = 0;
      this.delay[i] = Math.random() * 0.7;
      this.life[i] = 1.3 + Math.random() * 0.7;
      this.swirl[i] = (Math.random() - 0.5) * 90;
    }
  };

  // Timeline (seconds).
  var SC = { gold: 0.35, split: 0.85, dust: 1.05, lines: 2.4, end: 5.6 };
  var GA = { glow: 0.45, gatherEnd: 0.45 + 0.7 + 2.0, rise: 3.6 };

  Effect.prototype.loop = function (now) {
    if (this.dead) return;
    if (this.held && this.held()) { this.last = 0; this.raf = requestAnimationFrame(this.loop); return; }
    var dt = this.last ? (now - this.last) / 1000 : 0.016;
    this.last = now;
    if (dt > 0.05) dt = 0.05;  // tab hidden / slow frame: no jumps
    this.t += dt;
    if (this.mode === "scatter") this.stepScatter(dt); else this.stepGather(dt);
    if (this.dbg) this.dbg.t = this.t;
    this.draw();
    this.raf = requestAnimationFrame(this.loop);
  };

  Effect.prototype.fire = function (name) {
    if (this.fired[name]) return;
    this.fired[name] = true;
    if (this.onEvent) this.onEvent(name);
  };

  Effect.prototype.stepScatter = function (dt) {
    var t = this.t, i;
    if (t > SC.gold) {
      for (i = 0; i < this.pieces.length; i++) {
        var p = this.pieces[i];
        p.vx *= 1 - 0.6 * dt; p.vy *= 1 - 0.6 * dt;
        p.x += p.vx * dt; p.y += p.vy * dt; p.r += p.vr * dt;
      }
    }
    if (t >= SC.dust && !this.sampled) { this.sampled = true; this.sample(true); }
    if (this.sampled) {
      var age0 = t - SC.dust;
      for (i = 0; i < this.n; i++) {
        var age = age0 - this.delay[i];
        if (age < 0) { this.alpha[i] = Math.min(1, age0 * 6); continue; }
        var s = this.seed[i];
        this.vx[i] += Math.sin(s * 6.283 + age * 1.4) * 9 * dt;
        this.vy[i] += (-9 + Math.cos(s * 9.1 + age * 1.1) * 4) * dt;
        var damp = 1 - 0.32 * dt;
        this.vx[i] *= damp; this.vy[i] *= damp; this.vz[i] *= damp;
        this.px[i] += this.vx[i] * dt; this.py[i] += this.vy[i] * dt; this.pz[i] += this.vz[i] * dt;
        var k = 1 - age / this.life[i];
        var tw = 0.72 + 0.28 * Math.sin(age * (5 + s * 6) + s * 40);
        this.alpha[i] = k > 0 ? Math.pow(k, 1.4) * tw * Math.min(1, age0 * 6) : 0;
      }
    }
    if (t >= SC.lines) this.fire("lines");
    if (t >= SC.end) this.fire("dustGone");
  };

  Effect.prototype.stepGather = function (dt) {
    var t = this.t, st = this.star, i, arrived = 0;
    if (t >= GA.glow && !this.sampled) { this.sampled = true; this.sample(false); }
    if (this.sampled) {
      var age0 = t - GA.glow;
      for (i = 0; i < this.n; i++) {
        var age = age0 - this.delay[i];
        var e = easeInOut(clamp01(age / this.life[i]));
        var dx = st.gx - this.sx[i], dy = st.gy - this.sy[i], d = Math.sqrt(dx * dx + dy * dy) || 1;
        var bend = Math.sin(Math.PI * e) * this.swirl[i];
        this.px[i] = this.sx[i] + dx * e + (-dy / d) * bend;
        this.py[i] = this.sy[i] + dy * e + (dx / d) * bend;
        this.pz[i] = Math.sin(Math.PI * e) * this.swirl[i] * 1.5;
        var tw = 0.8 + 0.2 * Math.sin(age * 7 + this.seed[i] * 30);
        this.alpha[i] = e >= 1 ? 0 : (e > 0.82 ? (1 - e) / 0.18 : 1) * tw;
        if (e >= 1) arrived++;
      }
      var target = this.n ? arrived / this.n : 1;
      st.a += (target - st.a) * Math.min(1, dt * 3);
    }
    if (t > GA.gatherEnd) {
      st.a += (1 - st.a) * Math.min(1, dt * 2);
      var r = easeSine(clamp01((t - GA.gatherEnd) / GA.rise));
      st.x = st.gx + (st.fx - st.gx) * r;
      st.y = st.gy + (st.fy - st.gy) * r;
      if (r >= 1) this.fire("settled");
    }
    // A gentle breath once it is kept.
    st.s = 1 + 0.07 * Math.sin(t * 1.3) + (t > GA.gatherEnd ? 0 : -0.25 * (1 - st.a));
  };

  Effect.prototype.draw = function () {
    var c = this.ctx, dpr = this.dpr, t = this.t, i;
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, this.w, this.h);
    c.textAlign = "center"; c.textBaseline = "middle";

    // Letters as typed, warming to gold.
    if (this.mode === "scatter") {
      var g1 = clamp01(1 - (t - SC.gold) / (SC.split - SC.gold));
      if (g1 > 0) this.drawGlyphs(c, g1, clamp01(t / SC.gold));
      var pa = t < SC.gold ? 0 : t < SC.dust ? clamp01((t - SC.gold) / 0.3) : clamp01(1 - (t - SC.dust) / 0.25);
      if (pa > 0) {
        c.fillStyle = this.gold;
        c.globalAlpha = pa;
        for (i = 0; i < this.pieces.length; i++) {
          var p = this.pieces[i];
          c.font = p.big ? this.font : this.pieceFont;
          c.save(); c.translate(p.x, p.y); c.rotate(p.r); c.fillText(p.ch, 0, 0); c.restore();
        }
      }
    } else {
      var ga = t < GA.glow ? 1 : clamp01(1 - (t - GA.glow) / 0.3);
      if (ga > 0) this.drawGlyphs(c, ga, clamp01(t / GA.glow));
    }

    // Dust: 3D while the shared renderer draws it; from the first frame it cannot, the same particles in 2D.
    if (this.gl) this.drawGl();
    if (!this.gl) this.drawDust2d(c);

    // The kept star.
    if (this.mode === "gather" && this.star.a > 0.01) {
      var S = 46 * this.star.s;
      c.globalAlpha = clamp01(this.star.a) * (0.9 + 0.1 * Math.sin(t * 0.9));
      c.drawImage(this.sprite, this.star.x - S / 2, this.star.y - S / 2, S, S);
    }
    c.globalAlpha = 1;
  };

  Effect.prototype.drawGlyphs = function (c, alpha, warm) {
    c.font = this.font;
    c.globalAlpha = alpha * (1 - warm * 0.85);
    c.fillStyle = this.cream;
    var i, g;
    for (i = 0; i < this.glyphs.length; i++) { g = this.glyphs[i]; c.fillText(g.ch, g.x, g.y); }
    c.globalAlpha = alpha * warm;
    c.fillStyle = this.gold;
    for (i = 0; i < this.glyphs.length; i++) { g = this.glyphs[i]; c.fillText(g.ch, g.x, g.y); }
  };

  Effect.prototype.drawDust2d = function (c) {
    // D: the GL camera distance after a switch from 3D (same projection, so nothing jumps), else 700.
    var cx = this.w / 2, cy = this.h / 2, D = this.D || 700, i;
    c.fillStyle = this.gold;
    for (i = 0; i < this.n; i++) {
      var a = this.alpha[i];
      if (a < 0.02) continue;
      var k = D / (D - this.pz[i]);
      var x = cx + (this.px[i] - cx) * k, y = cy + (this.py[i] - cy) * k, s = this.size[i] * k;
      c.globalAlpha = a > 1 ? 1 : a;
      if (s > 2.4) c.drawImage(this.speck, x - s, y - s, s * 2, s * 2);
      else c.fillRect(x - s / 2, y - s / 2, s, s);
    }
  };

  /* ---- Three.js points (soft depth), only through the core's shared renderer */
  function fxLent() {
    try { return !!(G.fx && typeof G.fx.lent === "function" && G.fx.lent()); } catch (e) { return false; }
  }

  Effect.prototype.setupGl = function (canvas) {
    var THREE = this.three;
    this.glCanvas = canvas;
    // Never a renderer of our own: one shared WebGL renderer for the whole app.
    if (typeof canvas.render !== "function" || !canvas.gl) { this.to2d("no shared renderer"); return; }
    if (fxLent()) { this.to2d("shared renderer lent"); return; }
    try {
      var rect = canvas.getBoundingClientRect();
      var w = rect.width || this.w, h = rect.height || this.h;
      var fov = 50, d = (h / 2) / Math.tan((fov / 2) * Math.PI / 180);
      var camera = new THREE.PerspectiveCamera(fov, w / h, 1, d * 4);
      camera.position.set(0, 0, d);
      var geo = new THREE.BufferGeometry();
      this.glPos = new Float32Array(MAX_P * 3);
      this.glA = new Float32Array(MAX_P);
      this.glS = new Float32Array(MAX_P);
      var aPos = new THREE.BufferAttribute(this.glPos, 3), aA = new THREE.BufferAttribute(this.glA, 1), aS = new THREE.BufferAttribute(this.glS, 1);
      [aPos, aA, aS].forEach(function (a) { if (a.setUsage) a.setUsage(THREE.DynamicDrawUsage); });
      geo.setAttribute("position", aPos);
      geo.setAttribute("aAlpha", aA);
      geo.setAttribute("aSize", aS);
      geo.setDrawRange(0, 0);
      var col = new THREE.Color(this.gold);
      var mat = new THREE.ShaderMaterial({
        uniforms: { uColor: { value: col }, uScale: { value: d * this.dpr } },
        vertexShader:
          "attribute float aAlpha; attribute float aSize; uniform float uScale; varying float vA;" +
          "void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv;" +
          " gl_PointSize = aSize * uScale / -mv.z; vA = aAlpha; }",
        fragmentShader:
          "uniform vec3 uColor; varying float vA;" +
          "void main(){ vec2 c = gl_PointCoord - 0.5; float a = smoothstep(0.5, 0.0, length(c)); a *= a;" +
          " gl_FragColor = vec4(uColor, a * vA); }",
        transparent: true, depthWrite: false, depthTest: false
      });
      var pts = new THREE.Points(geo, mat);
      pts.frustumCulled = false;
      var scene = new THREE.Scene();
      scene.add(pts);
      this.gl = { scene: scene, camera: camera, geo: geo, mat: mat, aPos: aPos, aA: aA, aS: aS, w: w, h: h, d: d };
      this.note("gl", "");
    } catch (e) {
      this.gl = { geo: geo, mat: mat }; // whatever was built, so to2d disposes it
      this.to2d("exception while building: " + (e && e.message ? e.message : e));
    }
  };

  // Returns false when the frame could not be drawn in 3D; the effect is then 2D for good.
  Effect.prototype.drawGl = function () {
    var g = this.gl, n = this.n, hw = this.w / 2, hh = this.h / 2, i, ok;
    try {
      if (fxLent()) { this.to2d("shared renderer lent"); return false; }
      for (i = 0; i < n; i++) {
        this.glPos[i * 3] = this.px[i] - hw;
        this.glPos[i * 3 + 1] = hh - this.py[i];
        this.glPos[i * 3 + 2] = this.pz[i];
        this.glA[i] = this.alpha[i];
        this.glS[i] = this.size[i] * 2.4; // soft disc: a larger, feathered sprite
      }
      g.geo.setDrawRange(0, n);
      g.aPos.needsUpdate = true; g.aA.needsUpdate = true; g.aS.needsUpdate = true;
      ok = this.glCanvas.render(g.scene, g.camera);
    } catch (e) {
      this.to2d("exception while rendering: " + (e && e.message ? e.message : e));
      return false;
    }
    if (ok === false) { this.to2d("render() returned false"); return false; }
    return true;
  };

  // One-way switch to the 2D dust in the same frame: the simulation (positions, velocities, fade) is shared,
  // so the particles simply carry on; the GL overlay (holding the last 3D frame) goes away at once.
  Effect.prototype.to2d = function (why) {
    var g = this.gl;
    this.gl = null;
    if (g) {
      if (g.d) this.D = g.d;
      try { if (g.scene) g.scene.remove(g.scene.children[0]); } catch (e) {}
      try { if (g.geo) g.geo.dispose(); } catch (e) {}
      try { if (g.mat) g.mat.dispose(); } catch (e) {}
    }
    var cv = this.glCanvas;
    this.glCanvas = null;
    if (cv) {
      try { if (cv.release) cv.release(); else if (cv.parentNode) cv.parentNode.removeChild(cv); } catch (e) {}
    }
    this.note("2d", why);
    if (window.console && console.warn) console.warn("[s5] gold dust continues in 2D: " + why);
  };

  // Gate0.debug.s5dust = { dust: "gl" | "2d", reason, at (effect seconds when it changed), t (now) }.
  Effect.prototype.note = function (mode, why) {
    try {
      var d = G.debug;
      if (!d || (typeof d !== "object" && typeof d !== "function")) return;
      this.dbg = d.s5dust = { dust: mode, reason: why || "", at: Math.round(this.t * 1000) / 1000, t: this.t };
    } catch (e) {}
  };

  Effect.prototype.destroy = function () {
    this.dead = true;
    if (this.raf) cancelAnimationFrame(this.raf);
    try { if (this.ctx) { this.ctx.setTransform(1, 0, 0, 1, 0, 0); this.ctx.clearRect(0, 0, this.c2.width, this.c2.height); } } catch (e) {}
    if (this.gl) {
      try {
        this.gl.scene.remove(this.gl.scene.children[0]);
        this.gl.geo.dispose(); this.gl.mat.dispose();
      } catch (e) {}
      this.gl = null;
    }
    this.glyphs = this.pieces = null;
  };

  // Pre-drawn sprites (made once per effect; nothing is allocated per frame).
  function makeStarSprite(dpr, gold, cream) {
    var S = Math.round(64 * dpr), c = document.createElement("canvas");
    c.width = c.height = S;
    var x = c.getContext("2d"), h = S / 2, i;
    x.fillStyle = gold;
    // Hand-built glow: stacked faint discs instead of a glossy gradient.
    for (i = 14; i >= 1; i--) {
      x.globalAlpha = 0.045;
      x.beginPath(); x.arc(h, h, (S * 0.48) * (i / 14), 0, Math.PI * 2); x.fill();
    }
    // Four uneven, slightly tapered rays (a drawn star, not a lens flare).
    x.globalAlpha = 0.85;
    var rays = [0.46, 0.33, 0.42, 0.3];
    for (i = 0; i < 4; i++) {
      var a = i * Math.PI / 2 + 0.06, L = S * rays[i], wd = S * 0.022;
      x.beginPath();
      x.moveTo(h + Math.cos(a) * L, h + Math.sin(a) * L);
      x.lineTo(h + Math.cos(a + Math.PI / 2) * wd, h + Math.sin(a + Math.PI / 2) * wd);
      x.lineTo(h - Math.cos(a) * S * 0.04, h - Math.sin(a) * S * 0.04);
      x.lineTo(h + Math.cos(a - Math.PI / 2) * wd, h + Math.sin(a - Math.PI / 2) * wd);
      x.closePath(); x.fill();
    }
    x.globalAlpha = 1;
    x.beginPath(); x.arc(h, h, S * 0.07, 0, Math.PI * 2); x.fill();
    x.fillStyle = cream;
    x.beginPath(); x.arc(h, h, S * 0.035, 0, Math.PI * 2); x.fill();
    return c;
  }
  function makeSpeck(dpr, gold) {
    var S = Math.round(16 * dpr), c = document.createElement("canvas");
    c.width = c.height = S;
    var x = c.getContext("2d"), h = S / 2, i;
    x.fillStyle = gold;
    for (i = 6; i >= 1; i--) { x.globalAlpha = 0.16; x.beginPath(); x.arc(h, h, h * (i / 6), 0, Math.PI * 2); x.fill(); }
    return c;
  }

  /* ------------------------------------------------------------ the page-shown clock */
  // Timers on a clock that runs only while the page is shown. A hide signal (visibilitychange->hidden,
  // pagehide, freeze) stops it; any return signal (visibilitychange->visible, pageshow, focus, resume, and as
  // a last resort the first touch) starts it again. A timer that fires far too late (JS was halted with no
  // signal) does not count the halt. On every return the next beat is at least BACK away, so what is on
  // screen is seen again; the order and spacing of the beats never change. Each timer runs at most once.
  function ShownClock(s) {
    var back = ui.reduced() ? BACK_REDUCED_MS : BACK_MS;
    var base = 0, since = null, items = [], timer = null, dead = false, seq = 0;
    var armedAt = 0, armedFor = 0, armedV = 0;   // real time and clock time of the last wake-up
    var c = this;
    function rnow() { return window.performance ? performance.now() : Date.now(); }
    function vnow() { return base + (since != null ? rnow() - since : 0); }
    function disarm() { if (timer != null) { ui.cancel(timer); timer = null; } }
    function earliest() {
      var m = null;
      for (var i = 0; i < items.length; i++) if (m == null || items[i].due < m) m = items[i].due;
      return m;
    }
    // While beats are pending the clock wakes at least every WAKE_MS, so a halt is never counted for long.
    function arm() {
      disarm();
      if (dead || since == null || !items.length) return;
      var d = Math.min(WAKE_MS, Math.max(0, earliest() - vnow()));
      armedAt = rnow(); armedFor = d; armedV = vnow();
      timer = ui.later(tick, d);
    }
    function grace() {   // the next beat is at least `back` away: shift the whole clock back (gaps unchanged)
      var e = earliest();
      if (e == null) return;
      var r = e - vnow();
      if (r < back) base -= back - r;
    }
    // A wake-up far later than asked: the page was halted (no signal). Nothing since the last wake-up counts.
    function frozen() {
      if (rnow() - armedAt - armedFor <= LATE_MS) return false;
      base = armedV; since = rnow();
      grace();
      return true;
    }
    function tick() {
      timer = null;
      if (dead || since == null) return;
      if (frozen()) { arm(); return; }
      var v = vnow();
      var due = items.filter(function (x) { return x.due <= v; }).sort(function (a, b) { return a.due - b.due || a.id - b.id; });
      items = items.filter(function (x) { return x.due > v; });
      due.forEach(function (x) {
        if (x.ran || dead) return;
        x.ran = true;
        try { x.fn(); } catch (e) { if (window.console) console.error("[s5]", e); }
      });
      arm();
    }
    this.after = function (fn, ms) {
      var x = { id: ++seq, due: vnow() + (ms || 0), fn: fn, ran: false };
      items.push(x);
      arm();
      return x.id;
    };
    this.paused = function () { return since == null; };
    this.pause = function () {
      if (dead || since == null) return;
      // Hidden right after a halt nobody signalled: the halt does not count either.
      if (timer != null && rnow() - armedAt - armedFor > LATE_MS) base = armedV; else base = vnow();
      since = null;
      disarm();
    };
    this.resume = function () {
      if (dead) return;
      if (since == null) { since = rnow(); grace(); arm(); return; }
      // Already running but the wake-up is overdue (frozen, not fired yet): do not count that time.
      if (timer != null && frozen()) arm();
    };
    this.stop = function () { dead = true; disarm(); items = []; };

    function hidden() { return !!document.hidden; }
    function onVis() { if (hidden()) c.pause(); else c.resume(); }
    function onBack() { if (!hidden()) c.resume(); }
    function onTouch() {
      if (since != null || hidden()) return;
      s.eatTap = true;   // this touch only brings the page back; it does not also skip ahead
      ui.later(function () { s.eatTap = false; }, 700);
      c.resume();
    }
    on(s, document, "visibilitychange", onVis);
    on(s, document, "freeze", c.pause);
    on(s, window, "pagehide", c.pause);
    on(s, document, "resume", onBack);
    on(s, window, "pageshow", onBack);
    on(s, window, "focus", onBack);
    on(s, document, "pointerdown", onTouch, true);
    if (!hidden()) since = rnow();
  }

  // A tap moves on (after her lines, or during the night-name beat), unless that tap brought the page back.
  function tapOn(s) {
    on(s, s.root, "click", function () {
      if (s.eatTap) { s.eatTap = false; return; }
      finish(s);
    });
  }

  // Her lines one by one (same markup as ui.reveal), every wait on the page-shown clock.
  // done() runs `tail` ms after the last line.
  function revealLines(s, container, lines, gap, tail, done) {
    var box = container.appendChild(el("div", "g0-text"));
    var st = box.appendChild(el("div", "g0-stanza"));
    var spans = lines.map(function (line) { return st.appendChild(el("span", "g0-line g0-pending", line)); });
    var i = 0;
    (function step() {
      if (state !== s) return;
      if (i >= spans.length) { s.clock.after(done, tail); return; }
      var node = spans[i];
      s.clock.after(function () {
        if (state !== s) return;
        node.classList.remove("g0-pending");
        node.classList.add("g0-shown");
        i++;
        step();
      }, i === 0 ? 0 : gap);
    })();
  }

  /* ------------------------------------------------------------ the screen */
  var state = null;

  function mount(root, ctx) {
    var night = (G.session && G.session.night) || (ctx && ctx.params && ctx.params.night) || "plain";
    if (night !== "heavy" && night !== "wish" && night !== "hopeful") night = "plain";
    state = { root: root, night: night, effect: null, three: null, done: false, cleanups: [] };
    var s = state;
    s.clock = new ShownClock(s);
    // L15: was the last input a key press (true) or a touch/click (false)? Decides where focus goes after an
    // in-screen step change (the text field only by keyboard, so a tap never pops the on-screen keyboard).
    s.keyed = false;
    on(s, document, "keydown", function (ev) {
      if (ev && !/^(Shift|Control|Alt|Meta|CapsLock|Process|Unidentified)$/.test(ev.key || "")) s.keyed = true;
    }, true);
    ["pointerdown", "mousedown", "touchstart"].forEach(function (t) {
      on(s, document, t, function () { s.keyed = false; }, { capture: true, passive: true });
    });
    root.classList.add("s5", "s5--" + night);
    root.setAttribute("data-night", night);
    try { if (G.fx && G.fx.stars) G.fx.stars(true); } catch (e) {}

    // Three.js is optional: remember it if it arrives; nothing waits for it.
    if (!ui.reduced() && G.fx && typeof G.fx.three === "function") {
      try {
        G.fx.three().then(function (T) { if (state === s) s.three = T || null; }, function () {});
      } catch (e) {}
    }

    if (night === "heavy") buildWrite(s, null);
    else if (night === "wish") buildCategories(s);
    else buildBeat(s);
  }

  function unmount() {
    var s = state;
    state = null;
    if (!s) return;
    s.done = true;
    if (s.clock) s.clock.stop();
    if (s.effect) { s.effect.destroy(); s.effect = null; }
    s.cleanups.forEach(function (fn) { try { fn(); } catch (e) {} });
    s.cleanups.length = 0;
  }

  function on(s, node, type, fn, opt) {
    node.addEventListener(type, fn, opt);
    s.cleanups.push(function () { node.removeEventListener(type, fn, opt); });
  }

  function finish(s) {
    if (s.done || state !== s) return;
    s.done = true;
    G.next();
  }

  /* ---- L15: focus after an in-screen step change */
  // The old step's focused control is gone with it, so focus would fall to <body>. Put it on the new step's
  // lead: a line takes tabindex=-1 only while it holds focus (a tap elsewhere never focuses it). No scroll.
  // The ring follows the core rule (none after a tap, :focus-visible after a key press).
  function focusStep(s, node) {
    if (!node || state !== s || !node.isConnected) return;
    if (node.tabIndex < 0 && !node.hasAttribute("tabindex")) {   // a line, not a control
      node.setAttribute("tabindex", "-1");
      node.setAttribute("data-s5-focus", "");
      var drop = function () {
        if (document.hasFocus && !document.hasFocus()) return; // window lost focus: focus comes back here
        node.removeEventListener("blur", drop);
        if (node.hasAttribute("data-s5-focus")) { node.removeAttribute("tabindex"); node.removeAttribute("data-s5-focus"); }
      };
      node.addEventListener("blur", drop);
    }
    try { node.focus({ preventScroll: true }); } catch (e) { try { node.focus(); } catch (e2) {} }
  }

  /* ---- plain / hopeful: a short quiet beat */
  function buildBeat(s) {
    var wrap = el("div", "s5-beat");
    var label = el("p", "s5-beat__name", nightName(s.night));
    wrap.appendChild(label);
    s.root.appendChild(wrap);
    // The beat counts from the frame the name starts to appear (a timer stands in if no frame comes).
    var started = false;
    function start() {
      if (started || state !== s) return;
      started = true;
      label.classList.add("is-in");
      s.clock.after(function () { label.classList.remove("is-in"); label.classList.add("is-out"); }, 1700);
      s.clock.after(function () { finish(s); }, 2500);
    }
    requestAnimationFrame(start);
    ui.later(start, 250);
    tapOn(s);
  }

  /* ---- wish: category first */
  function buildCategories(s, again) {
    s.root.textContent = "";
    var wrap = el("div", "s5-cats");
    wrap.appendChild(el("p", "s5-cats__night", nightName("wish")));
    var list = el("div", "s5-cats__list");
    list.setAttribute("role", "list");
    cats().forEach(function (c) {
      var b = el("button", "g0-card g0-card--choice s5-cat", c.name);
      b.type = "button";
      b.setAttribute("data-cat", c.id);
      b.setAttribute("role", "listitem");
      b.addEventListener("click", function () {
        if (state !== s || s.busy) return;
        G.session.wishCategory = c.id;
        buildWrite(s, c, true);
      });
      list.appendChild(b);
    });
    wrap.appendChild(list);
    s.root.appendChild(wrap);
    var first = list.querySelector("button");
    // Back from the writing step (in-screen): focus at once, so it never sits on <body>. On mount: as before.
    if (first && again) { s.root.scrollTop = 0; focusStep(s, first); }
    else if (first) ui.later(function () { try { first.focus({ preventScroll: true }); } catch (e) {} }, 50);
  }

  /* ---- heavy and wish: the writing step */
  function buildWrite(s, cat, again) {
    var wish = s.night === "wish";
    s.root.textContent = "";
    var form = el("div", "s5-write");
    if (wish) {
      var chip = el("button", "s5-chip", cat.name);
      chip.type = "button";
      chip.setAttribute("data-cat", cat.id);
      chip.addEventListener("click", function () {
        if (s.busy || state !== s) return;
        s.draft = s.ta ? s.ta.value : ""; // switching category keeps what she wrote
        buildCategories(s, true);
      });
      form.appendChild(chip);
    }
    var title = el("h1", "g0-title s5-title", wish ? str(["s5", "wish", "title"], FB.wishTitle) : str(["s5", "heavy", "title"], FB.heavyTitle));
    title.id = "s5-title";
    form.appendChild(title);
    var guide = null;
    if (wish) {
      guide = el("p", "g0-muted s5-guide", cat.prompt);
      guide.id = "s5-guide";
      form.appendChild(guide);
    }
    var ta = el("textarea", "g0-textarea s5-field");
    ta.setAttribute("rows", "5");
    ta.setAttribute("aria-labelledby", wish ? "s5-title s5-guide" : "s5-title");
    ta.setAttribute("autocomplete", "off");
    ta.setAttribute("spellcheck", "false");
    ta.setAttribute("lang", "ko");
    if (s.draft) ta.value = s.draft; // set once at creation, never while typing
    form.appendChild(ta);
    var nudge = el("p", "s5-nudge");
    nudge.setAttribute("aria-live", "polite");
    form.appendChild(nudge);
    var btn = ui.button(wish ? str(["s5", "wish", "button"], FB.wishButton) : str(["s5", "heavy", "button"], FB.heavyButton), null, "primary");
    btn.classList.add("s5-go");
    form.appendChild(btn);
    s.root.appendChild(form);
    s.form = form; s.ta = ta; s.btn = btn; s.nudge = nudge;

    // IME: never read mid-composition, never write the field's value while typing.
    s.composing = false;
    on(s, ta, "compositionstart", function () { s.composing = true; });
    on(s, ta, "compositionend", function () { s.composing = false; });
    on(s, ta, "input", function () { if (nudge.textContent) { nudge.textContent = ""; nudge.classList.remove("is-on"); } });
    on(s, btn, "click", function () { submit(s, cat); });
    // In-screen change (a category was chosen): the title, or the field when she came by keyboard.
    if (again) { s.root.scrollTop = 0; focusStep(s, s.keyed ? ta : title); }
  }

  // Resolve once any IME composition has been committed (blur commits it on most keyboards).
  function settled(s) {
    return new Promise(function (resolve) {
      if (!s.composing) { resolve(); return; }
      try { s.ta.blur(); } catch (e) {}
      var waited = 0;
      (function poll() {
        if (!s.composing || waited > 600) { resolve(); return; }
        waited += 30;
        ui.later(poll, 30);
      })();
    });
  }

  function submit(s, cat) {
    if (s.busy || s.done || state !== s) return;
    s.busy = true;
    settled(s).then(function () {
      if (state !== s) return;
      var text = s.ta.value;
      if (!text.replace(/\s+/g, "")) {
        s.busy = false;
        s.nudge.textContent = NUDGE;
        s.nudge.classList.add("is-on");
        try { s.ta.focus(); } catch (e) {}
        return;
      }
      s.btn.disabled = true;
      s.btn.setAttribute("aria-busy", "true");
      var check;
      try { check = G.safety && G.safety.check ? G.safety.check(text) : Promise.resolve({ ok: true }); }
      catch (e) { check = Promise.resolve({ ok: true }); }
      Promise.resolve(check).then(function (r) { return r || { ok: true }; }, function (e) {
        if (window.console) console.warn("[s5] safety.check failed; continuing", e);
        return { ok: true };
      }).then(function (res) {
        if (state !== s) return;
        if (res.ok === false) {
          // The hook declined: keep her text, say what the hook says (if anything), let her edit.
          s.busy = false;
          s.btn.disabled = false;
          s.btn.removeAttribute("aria-busy");
          if (res.message) { s.nudge.textContent = String(res.message); s.nudge.classList.add("is-on"); }
          return;
        }
        G.session.text = summarize(text);
        if (s.night === "wish") G.session.wishCategory = cat.id;
        release(s);
      });
    });
  }

  // The scatter (heavy) or the kept star (wish).
  function release(s) {
    var wish = s.night === "wish";
    var reduced = ui.reduced();
    s.ta.readOnly = true;
    s.ta.blur();
    var after = el("div", "s5-after" + (wish ? " s5-after--wish" : ""));
    s.root.appendChild(after);
    var lines = wish ? [str(["s5", "wish", "line"], FB.wishLine)] : arr(["s5", "heavy", "lines"], FB.heavyLines);
    focusStep(s, after); // the field is gone from use: her lines' box holds focus (no keyboard, no scroll)

    var showLines = function () {
      if (state !== s || s.linesShown) return;
      s.linesShown = true;
      revealLines(s, after, lines, 2600, 900, function () {
        if (state !== s) return;
        tapOn(s);
        s.clock.after(function () { finish(s); }, wish ? 4200 : 3200);
      });
    };
    var clearField = function () {
      // After the effect has taken the letters: drop the full text (only the summary is kept).
      if (state === s && s.ta) { s.ta.value = ""; }
    };

    if (reduced) {
      s.form.classList.add("s5-write--fade");
      s.clock.after(clearField, 1300);
      if (wish) {
        var star = el("div", "s5-star");
        star.setAttribute("aria-hidden", "true");
        s.root.appendChild(star);
        s.clock.after(function () { star.classList.add("is-in"); s.root.classList.add("s5--kept"); }, 900);
        s.clock.after(showLines, 2300);
      } else {
        s.clock.after(showLines, 1400);
      }
      return;
    }

    var m;
    try { m = measure(s.ta); } catch (e) { m = null; }
    var c2 = makeCanvas(s, "2d");
    if (!m || !c2) { // no canvas: behave like reduced motion
      s.form.classList.add("s5-write--fade");
      s.clock.after(showLines, 1400);
      return;
    }
    s.ta.classList.add("s5-field--taken"); // the canvas now draws the letters
    s.form.classList.add("s5-write--leave");
    // The wish star is always 2D. The dust asks for 3D only when the shared renderer is free right now.
    var gl = s.three && !wish && !fxLent() ? makeCanvas(s, "gl") : null;
    var fx = new Effect({
      mode: wish ? "gather" : "scatter",
      three: gl ? s.three : null,
      held: function () { return s.clock.paused(); },
      onEvent: function (name) {
        if (name === "settled") s.root.classList.add("s5--kept");
        if (name === "lines" || name === "settled") showLines();
        if (name === "dustGone") clearField();
      }
    });
    s.effect = fx;
    fx.setup(m, c2, gl);
    if (wish) s.clock.after(clearField, 1500);
  }

  function makeCanvas(s, kind) {
    var c = null;
    try { if (G.fx && typeof G.fx.canvas === "function") c = G.fx.canvas(kind); } catch (e) { c = null; }
    if (c && c.tagName === "CANVAS") {
      var r = c.getBoundingClientRect();
      var usable = r.width > 0 && r.height > 0 && (kind !== "gl" || c.gl || typeof c.render !== "function");
      if (usable) {
        c.classList.add("s5-canvas--fx"); // lifted above the form by s5.css so the dust drifts in front
        return c;
      }
      if (c.release) c.release(); else if (c.parentNode) c.parentNode.removeChild(c);
    }
    if (kind === "gl") return null; // no WebGL: the 2D dust is used
    // Fallback: our own overlay inside this screen (goes away with the section).
    c = document.createElement("canvas");
    c.className = "s5-canvas s5-canvas--fx";
    c.setAttribute("aria-hidden", "true");
    s.root.appendChild(c);
    return c;
  }

  G.screen("s5", { mount: mount, unmount: unmount });
})();
