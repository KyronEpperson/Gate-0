/* S8 — wormhole journey (handoff section 4, S8). Owner: Ride and jump worker.
   Her sequence: the ride leaves the terminal -> the city gets smaller -> stars multiply -> the screen bends
   long into a wormhole -> a brief blackout -> the new world. With no illustration files this is told with
   light and motion only: a slow pull-back from a few warm lights, the star count rising, the field stretching
   and curving into a tunnel, a short full black, then a soft opening of light. Her four loading lines fade
   in and out in order. One simulation drives two renderers (Three.js through the shared renderer when it
   is loaded, a 2D canvas otherwise; it can switch mid-journey). Reduced motion: still stars, lines only.
   Durations (QUESTIONS.md): 22 s, heavy night 34 s; reduced motion 18 s / 24 s. Then Gate0.next(). */
(function () {
  "use strict";
  var G = window.Gate0;

  var DUR = { normal: 22000, heavy: 34000, reducedNormal: 18000, reducedHeavy: 24000 };
  // Line windows as fractions of the journey: start, length, fade. All end before the blackout (0.80).
  var LINE_START = [0.04, 0.23, 0.42, 0.61], LINE_LEN = 0.17, LINE_FADE = 0.03;

  var NS = 1500, NS_2D = 1500, NC = 70, NR = 14, RING_SEG = 48;
  var DNEAR = 1, DFAR = 160, RANGE = DFAR - DNEAR, FOV = 60;

  /* ---------------------------------------------------------------- helpers */
  function clamp01(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  function sm(a, b, x) { var t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); }
  function dpr() { return Math.min(window.devicePixelRatio || 1, 2); }
  function hex(v, fb) {
    var m = /^#?([0-9a-f]{6})$/i.exec(String(v || "").trim()) || /^#?([0-9a-f]{6})$/i.exec(fb);
    var n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function palette() {
    var cs = getComputedStyle(document.documentElement);
    return [
      hex(cs.getPropertyValue("--cream"), "#FBF9F6"),
      hex(cs.getPropertyValue("--text2"), "#C9B6E4"),
      hex(cs.getPropertyValue("--gold"), "#F4C95D")
    ];
  }
  function rng(seed) {
    var s = seed >>> 0;
    return function () {
      s = (s + 0x6D2B79F5) >>> 0;
      var t = s;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* ---------------------------------------------------------------- the story, as functions of u = t / D */
  function speedAt(u) {            // world units per second; negative = pulling back
    if (u < 0.16) return -4;
    if (u < 0.36) return -4 + 14 * sm(0.16, 0.36, u);
    if (u < 0.62) { var k = (u - 0.36) / 0.26; return 10 + 140 * k * k; }
    if (u < 0.70) return 150;
    return 150 * (1 - sm(0.70, 0.82, u));
  }
  function tubeAt(u) { return sm(0.36, 0.52, u) * (1 - sm(0.80, 0.86, u)); }
  function visibleAt(u) { return 0.2 + 0.8 * sm(0.10, 0.38, u); }
  function cityAt(u) { return 1 - sm(0.10, 0.34, u); }
  function blackAt(u) { return sm(0.80, 0.83, u) * (1 - sm(0.885, 0.92, u)); }
  function lightAt(u) { return sm(0.885, 0.97, u); }
  function lineAt(i, u) {
    var s = LINE_START[i];
    return sm(s, s + LINE_FADE, u) * (1 - sm(s + LINE_LEN - LINE_FADE, s + LINE_LEN, u));
  }

  /* ---------------------------------------------------------------- simulation (no per-frame allocation) */
  function Sim() {
    var r = rng(4663);
    this.sx = new Float32Array(NS); this.sy = new Float32Array(NS); this.sd = new Float32Array(NS);
    this.sa = new Float32Array(NS); this.sr = new Float32Array(NS); this.sb = new Float32Array(NS);
    this.ss = new Float32Array(NS); this.ph = new Float32Array(NS); this.tw = new Float32Array(NS);
    this.sc = new Uint8Array(NS);
    // Output per star (world space, camera at origin looking down -z): X, Y, depth, alpha, tail depth.
    this.X = new Float32Array(NS); this.Y = new Float32Array(NS); this.A = new Float32Array(NS);
    this.TD = new Float32Array(NS);
    for (var i = 0; i < NS; i++) {
      this.sx[i] = (r() - 0.5) * 56;   // field kept close to the view cone, so most stars land on screen
      this.sy[i] = (r() - 0.5) * 110;
      this.sd[i] = 2 + r() * (DFAR - 2);
      this.sa[i] = r() * Math.PI * 2;
      this.sr[i] = 5 + r() * 3.5;
      // Birth order mixes index and chance so the 2D subset (first NS_2D) also fills in gradually.
      this.sb[i] = r();
      this.ss[i] = 0.6 + Math.pow(r(), 2) * 1.4;
      this.ph[i] = r() * Math.PI * 2;
      this.tw[i] = 0.5 + r() * 1.5;
      var p = r();
      this.sc[i] = p < 0.08 ? 2 : p < 0.3 ? 1 : 0;
    }
    // Warm lights left behind (no drawn city: only small lights that recede and go).
    this.cx = new Float32Array(NC); this.cy = new Float32Array(NC); this.cd = new Float32Array(NC);
    this.cs = new Float32Array(NC); this.cA = new Float32Array(NC); this.cY = new Float32Array(NC);
    for (var c = 0; c < NC; c++) {
      this.cx[c] = (r() - 0.5) * 44;
      this.cy[c] = -6.5 - r() * 2.5;
      this.cd[c] = 10 + r() * 26;
      this.cs[c] = 0.5 + r() * 0.7;
    }
    this.gd = 15; this.gy = -5.5; this.gA = 1;       // one soft glow where the terminal was
    this.rd = new Float32Array(NR); this.rA = new Float32Array(NR);
    this.rX = new Float32Array(NR); this.rY = new Float32Array(NR);
    for (var k = 0; k < NR; k++) this.rd[k] = 4 + k * (DFAR - 4) / NR;
    this.v = 0; this.T = 0; this.bend = 0; this.time = 0; this.cityA = 1; this.dropY = 0;
  }

  Sim.prototype.step = function (dt, u) {
    var v = speedAt(u), T = tubeAt(u), vis = visibleAt(u);
    this.time += dt;
    this.v = v; this.T = T;
    var time = this.time;
    var bend = T * (0.7 + 0.3 * Math.sin(time * 0.21));
    var bx = 14 * Math.sin(time * 0.35), by = 9 * Math.cos(time * 0.27);
    this.bend = bend;
    var calm = 1 - Math.min(1, Math.abs(v) / 20);
    var streak = v > 15 ? Math.min(14, v * 0.05) : 0;
    for (var i = 0; i < NS; i++) {
      var d = this.sd[i] - v * dt;
      if (d < DNEAR) { d += RANGE; this.sa[i] = Math.random() * Math.PI * 2; }
      this.sd[i] = d;
      var tx = Math.cos(this.sa[i]) * this.sr[i], ty = Math.sin(this.sa[i]) * this.sr[i];
      var q = d / 100; q *= q;
      this.X[i] = this.sx[i] + (tx - this.sx[i]) * T + bend * bx * q;
      this.Y[i] = this.sy[i] + (ty - this.sy[i]) * T + bend * by * q;
      var a = (0.72 + 0.28 * (this.ss[i] - 0.6) / 1.4) * (1 - sm(140, DFAR, d)) * sm(DNEAR, 5, d);
      a *= clamp01((vis - this.sb[i]) / 0.06);
      a *= 1 - 0.3 * calm * (0.5 + 0.5 * Math.sin(time * this.tw[i] + this.ph[i]));
      this.A[i] = a;
      this.TD[i] = d + streak;
    }
    var ca = cityAt(u);
    this.cityA = ca;
    this.dropY = -10 * sm(0, 0.34, u);
    for (var c = 0; c < NC; c++) {
      this.cd[c] -= v * dt;
      this.cY[c] = this.cy[c] + this.dropY;
      this.cA[c] = ca * (0.55 + 0.45 * Math.sin(time * 1.3 + c)) * (this.cd[c] > DNEAR ? 1 : 0);
    }
    this.gd -= v * dt;
    this.gA = ca * (this.gd > DNEAR ? 1 : 0);
    for (var k = 0; k < NR; k++) {
      var rd = this.rd[k] - v * dt;
      if (rd < DNEAR) rd += RANGE;
      this.rd[k] = rd;
      var qq = rd / 100; qq *= qq;
      this.rX[k] = bend * bx * qq;
      this.rY[k] = bend * by * qq;
      this.rA[k] = T * 0.3 * (1 - sm(100, DFAR, rd)) * sm(DNEAR, 8, rd);
    }
  };

  /* ---------------------------------------------------------------- 2D renderer */
  var BUCKETS = [0.18, 0.4, 0.65, 0.9];
  function Renderer2D(cv, pal) {
    this.cv = cv; this.x = cv.ctx; this.pal = pal;
    this.px = new Float32Array(NS_2D); this.py = new Float32Array(NS_2D);
    this.qx = new Float32Array(NS_2D); this.qy = new Float32Array(NS_2D);
    this.pr = new Float32Array(NS_2D); this.pb = new Int8Array(NS_2D);
    this.fill = []; this.stroke = [];
    for (var c = 0; c < 3; c++) for (var b = 0; b < 4; b++) {
      this.fill.push("rgba(" + pal[c].join(",") + "," + BUCKETS[b] + ")");
      this.stroke.push("rgba(" + pal[c].join(",") + "," + (BUCKETS[b] * 0.8).toFixed(2) + ")");
    }
    this.ring = "rgb(" + pal[1].join(",") + ")";
    this.cityC = "rgb(" + pal[2].join(",") + ")";
    var g = document.createElement("canvas");
    g.width = g.height = 128;
    var gx = g.getContext("2d"), rg = gx.createRadialGradient(64, 64, 0, 64, 64, 64);
    rg.addColorStop(0, "rgba(" + pal[0].join(",") + ",0.9)");
    rg.addColorStop(0.25, "rgba(" + pal[2].join(",") + ",0.45)");
    rg.addColorStop(1, "rgba(" + pal[2].join(",") + ",0)");
    gx.fillStyle = rg;
    gx.fillRect(0, 0, 128, 128);
    this.glow = g;
  }
  Renderer2D.prototype.draw = function (s) {
    var cv = this.cv, x = this.x, k = cv.dpr || dpr(), W = cv.cssWidth, H = cv.cssHeight;
    var f = (H / 2) / Math.tan(FOV * Math.PI / 360), ox = W / 2, oy = H / 2;
    x.setTransform(k, 0, 0, k, 0, 0);
    x.clearRect(0, 0, W, H);
    var i, d, b;
    // Project.
    for (i = 0; i < NS_2D; i++) {
      var a = s.A[i];
      d = s.sd[i];
      if (a < 0.05 || d <= DNEAR) { this.pb[i] = -1; continue; }
      this.px[i] = ox + s.X[i] / d * f;
      this.py[i] = oy - s.Y[i] / d * f;
      var td = s.TD[i];
      this.qx[i] = ox + s.X[i] / td * f;
      this.qy[i] = oy - s.Y[i] / td * f;
      var rr = s.ss[i] * f / d * 0.05;
      this.pr[i] = rr < 0.8 ? 0.8 : rr > 2.8 ? 2.8 : rr;
      b = a < 0.29 ? 0 : a < 0.52 ? 1 : a < 0.77 ? 2 : 3;
      this.pb[i] = s.sc[i] * 4 + b;
    }
    // Rings of the tunnel.
    if (s.T > 0.01) {
      x.strokeStyle = this.ring;
      for (var r = 0; r < NR; r++) {
        if (s.rA[r] < 0.01) continue;
        d = s.rd[r];
        x.globalAlpha = s.rA[r];
        x.lineWidth = Math.min(2.2, 26 / d);
        x.beginPath();
        x.arc(ox + s.rX[r] / d * f, oy - s.rY[r] / d * f, 6.8 / d * f, 0, Math.PI * 2);
        x.stroke();
      }
      x.globalAlpha = 1;
    }
    // Stars, or streaks once the tunnel is moving.
    var streaks = s.v > 15;
    x.lineCap = "round";
    for (b = 0; b < 12; b++) {
      x.beginPath();
      var any = false;
      for (i = 0; i < NS_2D; i++) {
        if (this.pb[i] !== b) continue;
        any = true;
        if (streaks) { x.moveTo(this.qx[i], this.qy[i]); x.lineTo(this.px[i], this.py[i]); }
        else { x.moveTo(this.px[i] + this.pr[i], this.py[i]); x.arc(this.px[i], this.py[i], this.pr[i], 0, Math.PI * 2); }
      }
      if (!any) continue;
      if (streaks) { x.strokeStyle = this.stroke[b]; x.lineWidth = 1.1; x.stroke(); }
      else { x.fillStyle = this.fill[b]; x.fill(); }
    }
    // The lights left behind.
    if (s.cityA > 0.01) {
      x.fillStyle = this.cityC;
      for (var c = 0; c < NC; c++) {
        d = s.cd[c];
        if (s.cA[c] < 0.02 || d <= DNEAR) continue;
        x.globalAlpha = s.cA[c] * 0.8;
        var cr = Math.max(0.6, Math.min(2.4, s.cs[c] * f / d * 0.08));
        x.beginPath();
        x.arc(ox + s.cx[c] / d * f, oy - s.cY[c] / d * f, cr, 0, Math.PI * 2);
        x.fill();
      }
      if (s.gA > 0.01 && s.gd > DNEAR) {
        var gs = Math.min(W * 0.6, 5 / s.gd * f);
        x.globalAlpha = s.gA * 0.6;
        x.drawImage(this.glow, ox - gs / 2, oy - (s.gy + s.dropY) / s.gd * f - gs / 2, gs, gs);
      }
      x.globalAlpha = 1;
    }
  };
  Renderer2D.prototype.dispose = function () {};

  /* ---------------------------------------------------------------- Three.js renderer */
  var PT_VERT = [
    "attribute vec3 aColor; attribute float aAlpha; attribute float aSize;",
    "uniform float uDpr; uniform float uScale; varying vec3 vC; varying float vA;",
    "void main(){ vC = aColor; vA = aAlpha;",
    "  vec4 mv = modelViewMatrix * vec4(position, 1.0);",
    "  gl_PointSize = clamp(aSize * uScale / -mv.z, 0.8, 7.0) * uDpr;",
    "  gl_Position = projectionMatrix * mv; }"
  ].join("\n");
  var PT_FRAG = [
    "varying vec3 vC; varying float vA;",
    "void main(){ float d = length(gl_PointCoord - 0.5); float a = smoothstep(0.5, 0.05, d) * vA;",
    "  if (a < 0.01) discard; gl_FragColor = vec4(vC, a); }"
  ].join("\n");
  var LN_VERT = [
    "attribute vec3 aColor; attribute float aAlpha; varying vec3 vC; varying float vA;",
    "void main(){ vC = aColor; vA = aAlpha; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }"
  ].join("\n");
  var LN_FRAG = "varying vec3 vC; varying float vA; void main(){ gl_FragColor = vec4(vC, vA); }";

  function Renderer3D(T, cv, pal, sim) {
    var W = cv.cssWidth, H = cv.cssHeight;
    this.cv = cv;
    var keep = this.keep = [];
    function k(o) { keep.push(o); return o; }
    var scene = this.scene = new T.Scene();
    var cam = this.cam = new T.PerspectiveCamera(FOV, W / H, 0.1, 400);
    cam.position.set(0, 0, 0);
    cam.lookAt(0, 0, -1);
    var f = (H / 2) / Math.tan(FOV * Math.PI / 360);

    function mat(vs, fs, uniforms) {
      return k(new T.ShaderMaterial({ uniforms: uniforms || {}, vertexShader: vs, fragmentShader: fs,
        transparent: true, depthWrite: false, depthTest: false }));
    }
    function geo(n, withSize) {
      var g = k(new T.BufferGeometry());
      var o = { pos: new Float32Array(n * 3), col: new Float32Array(n * 3), alpha: new Float32Array(n) };
      g.setAttribute("position", new T.BufferAttribute(o.pos, 3));
      g.setAttribute("aColor", new T.BufferAttribute(o.col, 3));
      g.setAttribute("aAlpha", new T.BufferAttribute(o.alpha, 1));
      if (withSize) { o.size = new Float32Array(n); g.setAttribute("aSize", new T.BufferAttribute(o.size, 1)); }
      o.geo = g;
      return o;
    }
    function col(o, i, c, m) { o.col[i * 3] = c[0] / 255 * m; o.col[i * 3 + 1] = c[1] / 255 * m; o.col[i * 3 + 2] = c[2] / 255 * m; }
    var ptU = { uDpr: { value: dpr() }, uScale: { value: f * 0.1 } };

    this.stars = geo(NS, true);
    for (var i = 0; i < NS; i++) { col(this.stars, i, pal[sim.sc[i]], 1); this.stars.size[i] = sim.ss[i]; }
    this.starsObj = new T.Points(this.stars.geo, mat(PT_VERT, PT_FRAG, ptU));
    this.streaks = geo(NS * 2, false);
    for (i = 0; i < NS; i++) { col(this.streaks, i * 2, pal[sim.sc[i]], 1); col(this.streaks, i * 2 + 1, pal[sim.sc[i]], 1); }
    this.streakObj = new T.LineSegments(this.streaks.geo, mat(LN_VERT, LN_FRAG));
    this.rings = geo(NR * RING_SEG * 2, false);
    for (i = 0; i < NR * RING_SEG * 2; i++) col(this.rings, i, pal[1], 1);
    this.ringObj = new T.LineSegments(this.rings.geo, mat(LN_VERT, LN_FRAG));
    this.city = geo(NC, true);
    for (i = 0; i < NC; i++) { col(this.city, i, pal[2], 1); this.city.size[i] = sim.cs[i] * 1.6; }
    this.cityObj = new T.Points(this.city.geo, mat(PT_VERT, PT_FRAG, ptU));
    // Glow sprite from a small canvas gradient.
    var g = document.createElement("canvas");
    g.width = g.height = 128;
    var gx = g.getContext("2d"), rg = gx.createRadialGradient(64, 64, 0, 64, 64, 64);
    rg.addColorStop(0, "rgba(" + pal[0].join(",") + ",0.9)");
    rg.addColorStop(0.25, "rgba(" + pal[2].join(",") + ",0.45)");
    rg.addColorStop(1, "rgba(" + pal[2].join(",") + ",0)");
    gx.fillStyle = rg;
    gx.fillRect(0, 0, 128, 128);
    var gt = k(new T.CanvasTexture(g));
    this.glowMat = k(new T.SpriteMaterial({ map: gt, transparent: true, depthWrite: false, depthTest: false }));
    this.glow = new T.Sprite(this.glowMat);
    [this.starsObj, this.streakObj, this.ringObj, this.cityObj, this.glow].forEach(function (o) {
      o.frustumCulled = false;
      scene.add(o);
    });
    this.cos = new Float32Array(RING_SEG + 1); this.sin = new Float32Array(RING_SEG + 1);
    for (i = 0; i <= RING_SEG; i++) { this.cos[i] = Math.cos(i / RING_SEG * Math.PI * 2); this.sin[i] = Math.sin(i / RING_SEG * Math.PI * 2); }
  }
  Renderer3D.prototype.draw = function (s) {
    var i, o, st = this.stars, sk = this.streaks, streaks = s.v > 15;
    for (i = 0; i < NS; i++) {
      o = i * 3;
      st.pos[o] = s.X[i]; st.pos[o + 1] = s.Y[i]; st.pos[o + 2] = -s.sd[i];
      st.alpha[i] = streaks ? s.A[i] * 0.5 : s.A[i];
      var a = streaks ? s.A[i] * 0.85 : 0;
      sk.pos[o * 2] = s.X[i]; sk.pos[o * 2 + 1] = s.Y[i]; sk.pos[o * 2 + 2] = -s.sd[i];
      sk.pos[o * 2 + 3] = s.X[i]; sk.pos[o * 2 + 4] = s.Y[i]; sk.pos[o * 2 + 5] = -s.TD[i];
      sk.alpha[i * 2] = a; sk.alpha[i * 2 + 1] = 0;
    }
    st.geo.attributes.position.needsUpdate = true; st.geo.attributes.aAlpha.needsUpdate = true;
    sk.geo.attributes.position.needsUpdate = true; sk.geo.attributes.aAlpha.needsUpdate = true;
    var rg = this.rings, n = 0;
    for (var r = 0; r < NR; r++) {
      var d = s.rd[r], cx = s.rX[r], cy = s.rY[r], R = 6.8, al = s.rA[r];
      for (var q = 0; q < RING_SEG; q++) {
        rg.pos[n * 3] = cx + this.cos[q] * R; rg.pos[n * 3 + 1] = cy + this.sin[q] * R; rg.pos[n * 3 + 2] = -d;
        rg.alpha[n++] = al;
        rg.pos[n * 3] = cx + this.cos[q + 1] * R; rg.pos[n * 3 + 1] = cy + this.sin[q + 1] * R; rg.pos[n * 3 + 2] = -d;
        rg.alpha[n++] = al;
      }
    }
    rg.geo.attributes.position.needsUpdate = true; rg.geo.attributes.aAlpha.needsUpdate = true;
    this.ringObj.visible = s.T > 0.01;
    var ct = this.city;
    for (i = 0; i < NC; i++) {
      ct.pos[i * 3] = s.cx[i]; ct.pos[i * 3 + 1] = s.cY[i]; ct.pos[i * 3 + 2] = -s.cd[i];
      ct.alpha[i] = s.cA[i] * 0.8;
    }
    ct.geo.attributes.position.needsUpdate = true; ct.geo.attributes.aAlpha.needsUpdate = true;
    this.cityObj.visible = s.cityA > 0.01;
    this.glow.visible = s.gA > 0.01 && s.gd > DNEAR;
    this.glow.position.set(0, s.gy + s.dropY, -Math.max(DNEAR, s.gd));
    this.glow.scale.set(5, 5, 1);
    this.glowMat.opacity = s.gA * 0.6;
    if (this.cv.render(this.scene, this.cam) === false) throw new Error("no renderer");
  };
  Renderer3D.prototype.dispose = function () {
    var sc = this.scene;
    while (sc.children.length) sc.remove(sc.children[0]);
    this.keep.forEach(function (d) { try { d.dispose(); } catch (e) { /* ignore */ } });
    this.keep.length = 0;
  };

  /* ---------------------------------------------------------------- sound */
  // The looping "wormhole" sound through Gate0.audio (silent without a file). It is paused while the page
  // is away and played on from the same point on return. The core handle offers only stop(), so when it
  // has no pause()/resume() of its own, the element it makes is captured during that one synchronous call.
  function startSound() {
    var h = null, el = null, A = window.Audio;
    if (!G.audio || !G.audio.play) return { h: null, el: null };
    try {
      if (typeof A === "function") {
        var Spy = function (u) { var a = new A(u); el = a; return a; };
        Spy.prototype = A.prototype;
        window.Audio = Spy;
      }
      h = G.audio.play("wormhole", { loop: true });
    } catch (e) { h = null; } finally {
      if (typeof A === "function") window.Audio = A;
    }
    return { h: h, el: el };
  }

  /* ---------------------------------------------------------------- screen */
  G.screen("s8", {
    mount: function (root, ctx) {
      var ui = G.ui, C = G.copy;
      var st = { dead: false, raf: 0, last: 0, t: 0, r: null, cv: null, done: false, audio: null, el: null,
        soundHeld: false, starsOff: false, shown: [false, false, false, false], gone: [false, false, false, false] };
      this._st = st;
      root.classList.add("s8");
      var heavy = G.session && G.session.night === "heavy";
      var reduced = ui.reduced();
      var D = reduced ? (heavy ? DUR.reducedHeavy : DUR.reducedNormal) : (heavy ? DUR.heavy : DUR.normal);
      st.D = D;
      root.setAttribute("data-duration", String(D));
      if (reduced) root.classList.add("is-still");

      // Her wormhole image, when the slot has a file: a backdrop behind the effect, with its scrim.
      // (assets.url("wormhole") also answers with the sound file, which shares the id: ask images only.)
      var mf = G.assets && G.assets.manifest, hasImg = !!(mf && mf.images && mf.images.wormhole);
      var slot = hasImg && ui.imageSlot ? ui.imageSlot("wormhole") : null;
      if (slot) { root.appendChild(slot); root.classList.add("has-slot"); }
      var fx = ui.el("div", "s8-fx");
      fx.setAttribute("aria-hidden", "true");
      var deep = ui.el("div", "s8-deep"), black = ui.el("div", "s8-black"), light = ui.el("div", "s8-light");
      var glow = light.appendChild(ui.el("div", "s8-glow")); // scales inside light, which clips it
      [deep, black, light].forEach(function (n) { n.setAttribute("aria-hidden", "true"); });
      // Lines go through the core's line route (g0-line: g0-pending -> g0-shown): the core's one live region
      // says each line once, in order, as it appears. A line that has faded out is hidden again, so it is
      // never read a second time.
      var linesBox = ui.el("div", "s8-lines");
      var lines = C.s8.lines.map(function (t) {
        var p = ui.el("p", "s8-line g0-line g0-pending", t);
        linesBox.appendChild(p);
        return p;
      });
      root.appendChild(fx);
      root.appendChild(deep);
      root.appendChild(linesBox);
      root.appendChild(black);
      root.appendChild(light);

      // CSS animations and transitions under the screen (its fade-in) stop while the page is away.
      ui.hold(root);

      // Sound slot: silent until she supplies a file. The core stops it on leaving.
      var snd = startSound();
      st.audio = snd.h; st.el = snd.el;

      function release(cv) {
        try { if (cv.release) cv.release(); else if (cv.parentNode) cv.parentNode.removeChild(cv); } catch (e) { /* ignore */ }
      }
      // With no effect canvas at all, the screen lets the shared star background show behind the lines.
      function bare(on) {
        root.classList.toggle("is-bare", !!on);
        if (on && st.starsOff && G.fx && G.fx.stars) { G.fx.stars(true); st.starsOff = false; }
        root.setAttribute("data-renderer", on ? "none" : (st.r && st.r instanceof Renderer2D ? "2d" : "gl"));
      }
      function make2d(pal) {
        try {
          var c2 = G.fx.canvas("2d");
          if (c2 && c2.ctx) {
            c2.setAttribute("aria-hidden", "true");
            fx.appendChild(c2);
            st.cv = c2; st.r = new Renderer2D(c2, pal);
            return true;
          }
          if (c2) release(c2);
        } catch (e) { /* no 2D canvas */ }
        st.r = null; st.cv = null;
        return false;
      }

      var sim = null;
      if (!reduced) {
        sim = new Sim();
        var pal = palette();
        // Our own field replaces the shared one; switch it off once this screen has faded in over it, and
        // only while there is an effect to show instead. Counts only while the page is shown.
        ui.later(function () {
          if (st.dead || !st.r || !G.fx || !G.fx.stars) return;
          G.fx.stars(false);
          st.starsOff = true;
        }, 800, { pausable: true });
        bare(!make2d(pal));
        // Upgrade to Three.js whenever it arrives, mid-journey if need be. Never wait for it.
        if (G.fx && G.fx.three) G.fx.three().then(function (T) {
          if (!T || st.dead || st.done || st.t / D > 0.8) return;
          var cvg = null, r3 = null;
          try {
            cvg = G.fx.canvas("gl", { direct: true });
            if (!cvg || !cvg.gl || typeof cvg.render !== "function") throw new Error("no gl");
            cvg.setAttribute("aria-hidden", "true");
            fx.appendChild(cvg);
            r3 = new Renderer3D(T, cvg, pal, sim);
            r3.draw(sim);
          } catch (e) {
            if (r3) { try { r3.dispose(); } catch (e2) { /* ignore */ } }
            if (cvg) release(cvg);
            return;
          }
          if (st.r) st.r.dispose();
          if (st.cv) release(st.cv);
          st.r = r3; st.cv = cvg;
          bare(false);
        }, function () { /* never rejects; stay in 2D */ });
      } else {
        root.setAttribute("data-renderer", "still");
      }

      var lastOp = [-1, -1, -1, -1, -1, -1, -1];
      function setOp(i, node, v) {
        var r = Math.round(v * 100) / 100;
        if (r === lastOp[i]) return;
        lastOp[i] = r;
        node.style.opacity = String(r);
        return r;
      }

      function finish() {
        if (st.done || st.dead) return;
        st.done = true;
        if (st.raf) cancelAnimationFrame(st.raf);
        st.raf = 0;
        G.next();
      }

      // The journey clock: shown time only. It is advanced by animation frames (at most 50 ms per frame) and
      // only while the page is not away; every line, fade, the tunnel and the advance are functions of it.
      function frame(now) {
        st.raf = 0;
        if (st.dead || st.done || ui.away()) return;
        var dt = st.last ? Math.min(50, Math.max(0, now - st.last)) : 16;
        st.last = now;
        st.t += dt;
        var u = Math.min(1, st.t / D);
        if (sim) {
          sim.step(dt / 1000, u);
          if (st.r) {
            try { st.r.draw(sim); } catch (e) {
              // GL trouble at any frame: the same journey goes on in 2D from the same point.
              try { st.r.dispose(); } catch (e2) { /* ignore */ }
              if (st.cv) release(st.cv);
              st.r = null; st.cv = null;
              if (make2d(palette())) {
                bare(false);
                try { st.r.draw(sim); } catch (e4) { /* next frame */ }
              } else bare(true);   // no effect at all; the lines still run over the star background
            }
          }
          setOp(4, deep, 0.5 * sim.T);
        }
        for (var i = 0; i < 4; i++) {
          setOp(i, lines[i], lineAt(i, u));
          if (!st.shown[i] && u >= LINE_START[i]) {
            st.shown[i] = true;
            lines[i].classList.remove("g0-pending");
            lines[i].classList.add("g0-shown");
          }
          if (st.shown[i] && !st.gone[i] && u >= LINE_START[i] + LINE_LEN) {
            st.gone[i] = true;
            lines[i].setAttribute("aria-hidden", "true");
          }
        }
        setOp(5, black, blackAt(u));
        var L = lightAt(u);
        if (setOp(6, light, L) !== undefined) glow.style.transform = "scale(" + (0.7 + 0.6 * L).toFixed(3) + ")";
        root.setAttribute("data-u", u.toFixed(3));
        if (u >= 1) { finish(); return; }
        st.raf = requestAnimationFrame(frame);
      }
      function run() {
        if (st.dead || st.done || st.raf || ui.away()) return;
        st.last = 0;
        st.raf = requestAnimationFrame(frame);
      }

      // Away (phone locked, tab hidden, page frozen): the clock, the sound and CSS stop where they are.
      ui.onAway(function (away) {
        if (st.dead) return;
        if (away) {
          if (st.raf) cancelAnimationFrame(st.raf);
          st.raf = 0;
          soundHold(true);
        } else {
          soundHold(false);
          run();
        }
      });
      function soundHold(on) {
        var h = st.audio, el = st.el;
        if (!h || h.playing === false) return;
        try {
          if (on) {
            if (st.soundHeld) return;
            if (typeof h.pause === "function") { h.pause(); st.soundHeld = true; }
            else if (el && !el.paused) { el.pause(); st.soundHeld = true; }
          } else if (st.soundHeld) {
            st.soundHeld = false;
            if (st.done) return;
            var p = typeof h.resume === "function" ? h.resume() : el ? el.play() : null;
            if (p && p.catch) p.catch(function () { /* stays silent */ });
          }
        } catch (e) { /* sound is optional */ }
      }
      if (ui.away()) soundHold(true);

      // Read-only view for tests.
      var view = {};
      ["t", "D", "done", "raf"].forEach(function (k) {
        Object.defineProperty(view, k, { enumerable: true, get: function () { return st[k]; } });
      });
      Object.defineProperty(view, "u", { enumerable: true, get: function () { return Math.min(1, st.t / D); } });
      Object.defineProperty(view, "simTime", { enumerable: true, get: function () { return sim ? sim.time : null; } });
      Object.defineProperty(view, "shown", { enumerable: true, get: function () { return st.shown.slice(); } });
      Object.defineProperty(view, "renderer", { enumerable: true, get: function () { return root.getAttribute("data-renderer"); } });
      Object.defineProperty(view, "soundHeld", { enumerable: true, get: function () { return st.soundHeld; } });
      try { Object.defineProperty(root, "__s8", { value: Object.freeze(view) }); } catch (e) { /* ignore */ }

      run();
    },

    unmount: function () {
      var st = this._st;
      if (!st) return;
      st.dead = true;
      if (st.raf) cancelAnimationFrame(st.raf);
      st.raf = 0;
      if (st.audio && st.audio.stop) { try { st.audio.stop(); } catch (e) { /* ignore */ } }
      if (st.r) { try { st.r.dispose(); } catch (e) { /* ignore */ } st.r = null; }
      if (st.cv) {
        try { if (st.cv.release) st.cv.release(); else if (st.cv.parentNode) st.cv.parentNode.removeChild(st.cv); } catch (e) { /* ignore */ }
        st.cv = null;
      }
      if (st.starsOff && G.fx && G.fx.stars) G.fx.stars(true);
      this._st = null;
    }
  });
})();
