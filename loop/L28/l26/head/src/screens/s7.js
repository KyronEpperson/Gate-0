/* S7 — ride reveal, the tarot card (handoff section 5). Owner: Ride and jump worker.
   The ride is assigned at random, never chosen. Sequence (her wording):
   card face down (navy, faint stars) -> "오늘 당신을 데리러 올 것은..." -> tap -> 3D flip with sparkles and light
   running along the border -> the ride -> "오늘 당신을 태울 탈것은 [이름]입니다. ..." -> board.
   Flip: a WebGL card through the shared renderer when THREE is loaded, a CSS 3D flip otherwise, a cross-fade
   with reduced motion. All words are live DOM text; the card art is her file from slot "ride-<id>" or, until
   she uploads it, the star pattern alone. Nothing here draws a vehicle. */
(function () {
  "use strict";
  var G = window.Gate0;
  var RIDES = ["train", "ferry", "comet", "liner", "mist", "elevator"];
  // Smallest sensible label; the handoff names none here (QUESTIONS.md, "From the build").
  var BOARD_LABEL = "탑승하기";

  var T_FLIP = 1800, T_BURST = 850, T_WORDS = 2200, T_ANNOUNCE = 3000, T_BUTTON = 4300, T_GL_END = 3500;
  var R_WORDS = 700, R_ANNOUNCE = 1500, R_BUTTON = 2600; // reduced motion

  /* ---------------------------------------------------------------- palette (tokens only) */
  function hex(v, fb) {
    var m = /^#?([0-9a-f]{6})$/i.exec(String(v || "").trim()) || /^#?([0-9a-f]{6})$/i.exec(fb);
    var n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function palette() {
    var cs = getComputedStyle(document.documentElement);
    return {
      bg: hex(cs.getPropertyValue("--bg"), "#1B1A3A"),
      card: hex(cs.getPropertyValue("--card"), "#26254D"),
      lav: hex(cs.getPropertyValue("--text2"), "#C9B6E4"),
      gold: hex(cs.getPropertyValue("--gold"), "#F4C95D"),
      cream: hex(cs.getPropertyValue("--cream"), "#FBF9F6")
    };
  }
  function rgba(c, a) { return "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + a + ")"; }
  function dpr() { return Math.min(window.devicePixelRatio || 1, 2); }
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
  function ease(p) { return p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2; }
  function clamp01(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }

  /* ---------------------------------------------------------------- card painting (shared by DOM and GL) */
  var noiseTile = null;
  function grainTile() {
    if (noiseTile) return noiseTile;
    var c = document.createElement("canvas");
    c.width = c.height = 96;
    var x = c.getContext("2d"), d = x.createImageData(96, 96), r = rng(7);
    for (var i = 0; i < d.data.length; i += 4) {
      var v = r() < 0.5 ? 0 : 255;
      d.data[i] = d.data[i + 1] = d.data[i + 2] = v;
      d.data[i + 3] = Math.round(r() * 26);
    }
    x.putImageData(d, 0, 0);
    noiseTile = c;
    return c;
  }
  function roundRect(x, X, Y, w, h, r) {
    x.beginPath();
    x.moveTo(X + r, Y);
    x.lineTo(X + w - r, Y); x.arcTo(X + w, Y, X + w, Y + r, r);
    x.lineTo(X + w, Y + h - r); x.arcTo(X + w, Y + h, X + w - r, Y + h, r);
    x.lineTo(X + r, Y + h); x.arcTo(X, Y + h, X, Y + h - r, r);
    x.lineTo(X, Y + r); x.arcTo(X, Y, X + r, Y, r);
    x.closePath();
  }
  function sparkle(x, cx, cy, s, c, a) {
    x.fillStyle = rgba(c, a);
    x.beginPath();
    x.moveTo(cx, cy - s);
    x.quadraticCurveTo(cx, cy, cx + s, cy);
    x.quadraticCurveTo(cx, cy, cx, cy + s);
    x.quadraticCurveTo(cx, cy, cx - s, cy);
    x.quadraticCurveTo(cx, cy, cx, cy - s);
    x.fill();
  }
  function starDust(x, w, h, k, pal, seed, n, bright) {
    var r = rng(seed);
    for (var i = 0; i < n; i++) {
      var p = r(), c = p < 0.1 ? pal.gold : p < 0.35 ? pal.lav : pal.cream;
      var a = (0.12 + r() * 0.38) * bright, rad = (0.35 + Math.pow(r(), 2.5) * 1.1) * k;
      x.fillStyle = rgba(c, a.toFixed(3));
      x.beginPath();
      x.arc(r() * w, r() * h, rad, 0, Math.PI * 2);
      x.fill();
    }
    for (var j = 0; j < 7; j++) sparkle(x, r() * w, r() * h, (2 + r() * 3) * k, pal.gold, (0.22 * bright).toFixed(3));
  }
  function frameLines(x, w, h, k, pal, a) {
    x.lineWidth = 1 * k;
    x.strokeStyle = rgba(pal.gold, a);
    roundRect(x, 9 * k, 9 * k, w - 18 * k, h - 18 * k, 8 * k); x.stroke();
    x.strokeStyle = rgba(pal.lav, a * 0.45);
    roundRect(x, 13 * k, 13 * k, w - 26 * k, h - 26 * k, 6 * k); x.stroke();
  }
  function finishFace(x, w, h, k, noVignette) {
    var g = x.createPattern(grainTile(), "repeat");
    x.save();
    x.globalCompositeOperation = "source-atop";
    x.fillStyle = g;
    x.fillRect(0, 0, w, h);
    // With her picture on the revealed face there is no vignette: the words' own layer (s7.css) is the only
    // darkening, so it stays 58% where the words sit, and the corners of her art stay as she made them.
    if (noVignette) { x.restore(); return; }
    var v = x.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.3, w / 2, h / 2, Math.max(w, h) * 0.75);
    v.addColorStop(0, "rgba(0,0,0,0)");
    v.addColorStop(1, "rgba(0,0,0,0.28)");
    x.fillStyle = v;
    x.fillRect(0, 0, w, h);
    x.restore();
  }
  function sizeCanvas(cv, w, h) {
    var k = dpr();
    cv.width = Math.round(w * k);
    cv.height = Math.round(h * k);
    var x = cv.getContext("2d");
    x.setTransform(1, 0, 0, 1, 0, 0);
    x.clearRect(0, 0, cv.width, cv.height);
    return { x: x, w: cv.width, h: cv.height, k: cv.width / w };
  }
  // Cover fit, never stretched. Centred by default. `clear` (canvas px, optional) is how far down the face
  // stays clear of the words' dark layer: when the picture is taller than the face, it moves (as far as cover
  // allows) so its centre box (the middle 30%, where a subject usually is) sits in that clear part, whole when
  // it fits there, and otherwise starts at the top edge so none of it is cut off. A wide picture has no room
  // to move up or down; centred is already its best fit.
  var SUBJ = 0.3;
  function drawCover(x, img, w, h, clear) {
    var s = Math.max(w / img.naturalWidth, h / img.naturalHeight);
    var iw = img.naturalWidth * s, ih = img.naturalHeight * s;
    var y = (h - ih) / 2;
    if (clear > 0 && clear < h && ih > h + 0.5) {
      var sh = ih * SUBJ;
      var top = sh <= clear ? (clear - sh) / 2 : Math.min(0, Math.max(clear - sh, (h - sh) / 2));
      y = Math.min(0, Math.max(h - ih, top - ih * (1 - SUBJ) / 2));
    }
    x.drawImage(img, (w - iw) / 2, y, iw, ih);
  }
  function paintBack(cv, w, h, pal, radius, img) {
    var c = sizeCanvas(cv, w, h), x = c.x, k = c.k;
    roundRect(x, 0, 0, c.w, c.h, radius * k);
    x.fillStyle = rgba(pal.card, 1);
    x.fill();
    x.save();
    x.clip();
    if (img && img.naturalWidth) {   // her "card-back" file, when the slot has one
      drawCover(x, img, c.w, c.h);
      finishFace(x, c.w, c.h, k);
      x.restore();
      return;
    }
    starDust(x, c.w, c.h, k, pal, 11, 90, 1);
    frameLines(x, c.w, c.h, k, pal, 0.38);
    // Centre mark: a thin orbit and one small four-point star.
    var cx = c.w / 2, cy = c.h / 2, R = c.w * 0.17;
    x.lineWidth = 1 * k;
    x.strokeStyle = rgba(pal.gold, 0.3);
    x.beginPath(); x.arc(cx, cy, R, 0, Math.PI * 2); x.stroke();
    x.strokeStyle = rgba(pal.lav, 0.18);
    x.beginPath(); x.arc(cx, cy, R * 1.35, 0, Math.PI * 2); x.stroke();
    sparkle(x, cx, cy, R * 0.42, pal.gold, 0.6);
    for (var i = 0; i < 3; i++) {
      var a = -Math.PI / 2 + i * (Math.PI * 2 / 3) + 0.4;
      x.fillStyle = rgba(pal.cream, 0.5);
      x.beginPath(); x.arc(cx + Math.cos(a) * R, cy + Math.sin(a) * R, 1.6 * k, 0, Math.PI * 2); x.fill();
    }
    finishFace(x, c.w, c.h, k);
    x.restore();
  }
  function paintFront(cv, w, h, pal, radius, img, clear) {
    var c = sizeCanvas(cv, w, h), x = c.x, k = c.k;
    var art = !!(img && img.naturalWidth);
    roundRect(x, 0, 0, c.w, c.h, radius * k);
    x.fillStyle = rgba(pal.bg, 1);
    x.fill();
    x.save();
    x.clip();
    if (art) {
      drawCover(x, img, c.w, c.h, clear > 0 ? clear * k : 0);
    } else {
      starDust(x, c.w, c.h, k, pal, 23, 130, 1.25);
    }
    frameLines(x, c.w, c.h, k, pal, 0.5);
    finishFace(x, c.w, c.h, k, art);
    x.restore();
  }

  // Rounded-rect perimeter point at u in [0,1), centred on 0,0, y up. Writes into out[o], out[o+1].
  function perimeter(u, w, h, r, out, o) {
    var sw = w - 2 * r, sh = h - 2 * r, arc = Math.PI * r / 2;
    var L = 2 * sw + 2 * sh + 4 * arc, s = (u - Math.floor(u)) * L, hw = w / 2, hh = h / 2, a;
    if (s < sw) { out[o] = -hw + r + s; out[o + 1] = hh; return; } s -= sw;
    if (s < arc) { a = Math.PI / 2 - s / r; out[o] = hw - r + Math.cos(a) * r; out[o + 1] = hh - r + Math.sin(a) * r; return; } s -= arc;
    if (s < sh) { out[o] = hw; out[o + 1] = hh - r - s; return; } s -= sh;
    if (s < arc) { a = -s / r; out[o] = hw - r + Math.cos(a) * r; out[o + 1] = -hh + r + Math.sin(a) * r; return; } s -= arc;
    if (s < sw) { out[o] = hw - r - s; out[o + 1] = -hh; return; } s -= sw;
    if (s < arc) { a = -Math.PI / 2 - s / r; out[o] = -hw + r + Math.cos(a) * r; out[o + 1] = -hh + r + Math.sin(a) * r; return; } s -= arc;
    if (s < sh) { out[o] = -hw; out[o + 1] = -hh + r + s; return; } s -= sh;
    a = Math.PI - s / r; out[o] = -hw + r + Math.cos(a) * r; out[o + 1] = hh - r + Math.sin(a) * r;
  }

  /* ---------------------------------------------------------------- sparkles (shared data, two renderers) */
  var N_BURST = 150, N_TRAIL = 26;
  function Burst() {
    this.p = new Float32Array(N_BURST * 3);
    this.v = new Float32Array(N_BURST * 3);
    this.age = new Float32Array(N_BURST);
    this.max = new Float32Array(N_BURST);
    this.ph = new Float32Array(N_BURST);
    this.sz = new Float32Array(N_BURST);
    this.gold = new Uint8Array(N_BURST);
    this.alpha = new Float32Array(N_BURST);
    this.live = false;
  }
  // Emit from a vertical line (the card seen edge-on) centred at cx, cy (y up), height h, depth z.
  Burst.prototype.emit = function (cx, cy, h, z) {
    var r = Math.random;
    for (var i = 0; i < N_BURST; i++) {
      var side = r() < 0.5 ? -1 : 1, o = i * 3;
      this.p[o] = cx + side * r() * 6;
      this.p[o + 1] = cy + (r() - 0.5) * h;
      this.p[o + 2] = z;
      this.v[o] = side * (30 + r() * 150);
      this.v[o + 1] = (r() - 0.4) * 70;
      this.v[o + 2] = r() * 60;
      this.age[i] = 0;
      this.max[i] = 0.9 + r() * 1.3;
      this.ph[i] = r() * 6.283;
      this.sz[i] = 2.5 + r() * 4;
      this.gold[i] = r() < 0.65 ? 1 : 0;
      this.alpha[i] = 0;
    }
    this.live = true;
  };
  Burst.prototype.step = function (dt, t) {
    if (!this.live) return false;
    var any = false, damp = Math.pow(0.2, dt);
    for (var i = 0; i < N_BURST; i++) {
      var o = i * 3;
      this.age[i] += dt;
      var k = this.age[i] / this.max[i];
      if (k >= 1) { this.alpha[i] = 0; continue; }
      any = true;
      this.v[o] *= damp; this.v[o + 1] = this.v[o + 1] * damp - 22 * dt; this.v[o + 2] *= damp;
      this.p[o] += this.v[o] * dt; this.p[o + 1] += this.v[o + 1] * dt; this.p[o + 2] += this.v[o + 2] * dt;
      var tw = 0.6 + 0.4 * Math.sin(t * 9 + this.ph[i]);
      this.alpha[i] = Math.pow(1 - k, 1.4) * Math.min(1, k * 8) * tw;
    }
    this.live = any;
    return any;
  };

  /* ---------------------------------------------------------------- WebGL flip */
  var PT_VERT = [
    "attribute vec3 aColor; attribute float aAlpha; attribute float aSize;",
    "uniform float uDpr; varying vec3 vC; varying float vA;",
    "void main(){ vC = aColor; vA = aAlpha;",
    "  gl_PointSize = aSize * uDpr;",
    "  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }"
  ].join("\n");
  var PT_FRAG = [
    "varying vec3 vC; varying float vA;",
    "void main(){ vec2 p = gl_PointCoord - 0.5; float d = length(p);",
    "  float a = smoothstep(0.5, 0.0, d); a *= a;",
    "  float c = max(0.0, 1.0 - abs(p.x) * 12.0) * smoothstep(0.5, 0.1, abs(p.y))",
    "          + max(0.0, 1.0 - abs(p.y) * 12.0) * smoothstep(0.5, 0.1, abs(p.x));",
    "  a = max(a, c * 0.55) * vA; if (a < 0.01) discard;",
    "  gl_FragColor = vec4(vC, a); }"
  ].join("\n");

  function GLFlip(T, cv, box, pal, faces, burst) {
    var W = cv.cssWidth || cv.clientWidth, H = cv.cssHeight || cv.clientHeight;
    var fov = 35, dist = (H / 2) / Math.tan(fov * Math.PI / 360);
    var camera = new T.PerspectiveCamera(fov, W / H, 10, dist * 4);
    camera.position.set(0, 0, dist);
    camera.lookAt(0, 0, 0);
    var scene = new T.Scene();
    var amb = new T.AmbientLight(0xffffff, 0.7);
    var dir = new T.DirectionalLight(0xffffff, 0.36); // 0.7 + 0.36 * cos = 1.0 face-on, so the swap is seamless
    dir.position.set(-0.4, 0.5, 1);
    scene.add(amb);
    scene.add(dir);

    var w = box.w, h = box.h, th = 3, rad = box.r;
    var disposables = [];
    function keep(o) { disposables.push(o); return o; }
    function tex(c) {
      var t = keep(new T.CanvasTexture(c));
      t.minFilter = T.LinearFilter; t.magFilter = T.LinearFilter; t.generateMipmaps = false;
      return t;
    }
    var texBack = tex(faces.back), texFront = tex(faces.front);
    var plane = keep(new T.PlaneGeometry(w, h));
    var back = new T.Mesh(plane, keep(new T.MeshLambertMaterial({ map: texBack, alphaTest: 0.5 })));
    back.position.z = th / 2;
    var front = new T.Mesh(plane, keep(new T.MeshLambertMaterial({ map: texFront, alphaTest: 0.5 })));
    front.rotation.y = Math.PI;
    front.position.z = -th / 2;
    var shape = new T.Shape();
    shape.moveTo(-w / 2 + rad, -h / 2);
    shape.lineTo(w / 2 - rad, -h / 2); shape.quadraticCurveTo(w / 2, -h / 2, w / 2, -h / 2 + rad);
    shape.lineTo(w / 2, h / 2 - rad); shape.quadraticCurveTo(w / 2, h / 2, w / 2 - rad, h / 2);
    shape.lineTo(-w / 2 + rad, h / 2); shape.quadraticCurveTo(-w / 2, h / 2, -w / 2, h / 2 - rad);
    shape.lineTo(-w / 2, -h / 2 + rad); shape.quadraticCurveTo(-w / 2, -h / 2, -w / 2 + rad, -h / 2);
    var edgeGeo = keep(new T.ExtrudeGeometry(shape, { depth: th - 0.2, bevelEnabled: false, curveSegments: 6 }));
    edgeGeo.translate(0, 0, -(th - 0.2) / 2);
    var capMat = keep(new T.MeshBasicMaterial({ visible: false }));
    var edgeMat = keep(new T.MeshLambertMaterial({ color: new T.Color(pal.cream[0] / 255, pal.cream[1] / 255, pal.cream[2] / 255) }));
    var edge = new T.Mesh(edgeGeo, [capMat, edgeMat]);
    var card = new T.Group();
    card.add(back); card.add(front); card.add(edge);
    card.position.set(box.cx, box.cy, 0);
    scene.add(card);

    function pointsMat() {
      return keep(new T.ShaderMaterial({
        uniforms: { uDpr: { value: dpr() } }, vertexShader: PT_VERT, fragmentShader: PT_FRAG,
        transparent: true, depthWrite: false
      }));
    }
    function cloud(n) {
      var g = keep(new T.BufferGeometry());
      var a = {
        pos: new Float32Array(n * 3), col: new Float32Array(n * 3),
        alpha: new Float32Array(n), size: new Float32Array(n)
      };
      g.setAttribute("position", new T.BufferAttribute(a.pos, 3));
      g.setAttribute("aColor", new T.BufferAttribute(a.col, 3));
      g.setAttribute("aAlpha", new T.BufferAttribute(a.alpha, 1));
      g.setAttribute("aSize", new T.BufferAttribute(a.size, 1));
      var pts = new T.Points(g, pointsMat());
      pts.frustumCulled = false;
      a.geo = g; a.obj = pts;
      return a;
    }
    function setCol(a, i, c) { a.col[i * 3] = c[0] / 255; a.col[i * 3 + 1] = c[1] / 255; a.col[i * 3 + 2] = c[2] / 255; }

    // Light running along the border: a short comet of points riding the front face's edge.
    var trail = cloud(N_TRAIL);
    for (var i = 0; i < N_TRAIL; i++) {
      setCol(trail, i, i < 3 ? pal.cream : pal.gold);
      trail.size[i] = i === 0 ? 9 : 7 - 5 * (i / N_TRAIL);
      trail.pos[i * 3 + 2] = -(th / 2 + 0.8);
    }
    card.add(trail.obj);
    var sp = cloud(N_BURST);
    for (var j = 0; j < N_BURST; j++) setCol(sp, j, burst.gold[j] ? pal.gold : pal.cream);
    scene.add(sp.obj);

    var emitted = false, swapped = false, last = 0;
    var tmp = new Float32Array(2);

    function frame(t, onSwap) {
      var dt = Math.min(0.05, Math.max(0, (t - last) / 1000));
      last = t;
      var p = clamp01(t / T_FLIP), e = ease(p), lift = Math.sin(Math.PI * p);
      card.rotation.set(0.1 * lift, Math.PI * e, -0.03 * lift);
      card.position.set(box.cx, box.cy + 10 * lift, 80 * lift);
      if (!emitted && t >= T_BURST) { emitted = true; burst.emit(box.cx, box.cy + 10, h * 0.9, 70); }
      burst.step(dt, t / 1000);
      for (var k = 0; k < N_BURST; k++) {
        sp.pos[k * 3] = burst.p[k * 3]; sp.pos[k * 3 + 1] = burst.p[k * 3 + 1]; sp.pos[k * 3 + 2] = burst.p[k * 3 + 2];
        sp.alpha[k] = burst.alpha[k]; sp.size[k] = burst.sz[k];
      }
      sp.geo.attributes.position.needsUpdate = true;
      sp.geo.attributes.aAlpha.needsUpdate = true;
      sp.geo.attributes.aSize.needsUpdate = true;

      var lt = (t - 900) / 2400, fade = lt <= 0 || lt >= 1 ? 0 : Math.min(1, lt * 8, (1 - lt) * 6);
      for (var q = 0; q < N_TRAIL; q++) {
        perimeter(lt * 2 - q * 0.0045, w - 2, h - 2, rad, tmp, 0);
        trail.pos[q * 3] = tmp[0]; trail.pos[q * 3 + 1] = tmp[1];
        trail.alpha[q] = fade * Math.pow(1 - q / N_TRAIL, 1.6);
      }
      trail.geo.attributes.position.needsUpdate = true;
      trail.geo.attributes.aAlpha.needsUpdate = true;

      if (!swapped && t >= T_FLIP) {
        swapped = true;
        back.visible = false; front.visible = false; edge.visible = false; // DOM card takes over
        if (onSwap) onSwap();
      }
      if (cv.render(scene, camera) === false) throw new Error("no renderer");
      return t < T_GL_END;
    }

    return {
      frame: frame,
      refreshFront: function () { texFront.needsUpdate = true; },
      dispose: function () {
        scene.remove(card); scene.remove(sp.obj);
        disposables.forEach(function (d) { try { d.dispose(); } catch (e) { /* ignore */ } });
        disposables.length = 0;
      }
    };
  }

  /* ---------------------------------------------------------------- 2D sparkles (CSS-flip path) */
  function draw2dSparkles(cv, burst, trailT, box, pal) {
    var x = cv.ctx, k = cv.dpr || dpr(), W = cv.cssWidth, H = cv.cssHeight;
    x.setTransform(k, 0, 0, k, 0, 0);
    x.clearRect(0, 0, W, H);
    for (var i = 0; i < N_BURST; i++) {
      var a = burst.alpha[i];
      if (a <= 0.01) continue;
      var px = W / 2 + burst.p[i * 3], py = H / 2 - burst.p[i * 3 + 1], s = burst.sz[i] * 0.5;
      var c = burst.gold[i] ? pal.gold : pal.cream;
      x.fillStyle = rgba(c, (a * 0.35).toFixed(3));
      x.beginPath(); x.arc(px, py, s * 1.6, 0, Math.PI * 2); x.fill();
      sparkle(x, px, py, s * 1.4, c, (a * 0.9).toFixed(3));
    }
  }

  /* ---------------------------------------------------------------- screen */
  G.screen("s7", {
    mount: function (root, ctx) {
      var ui = G.ui, C = G.copy;
      var st = { dead: false, raf: 0, flipped: false, gl: null, glCanvas: null, cv2d: null, listeners: [] };
      this._st = st;
      root.classList.add("s7");

      // Random ride (ctx.params.ride is a test hook only; nothing in the flow passes it).
      var forced = ctx && ctx.params && RIDES.indexOf(ctx.params.ride) >= 0 ? ctx.params.ride : null;
      var rideId = forced || RIDES[Math.floor(Math.random() * RIDES.length)];
      var ride = C.ride(rideId);
      G.session.ride = rideId;
      root.setAttribute("data-ride", rideId);

      var reduced = ui.reduced();
      var pal = palette();

      /* ---- DOM */
      var fx = ui.el("div", "s7-fx");
      fx.setAttribute("aria-hidden", "true");
      var stage = ui.el("div", "s7-stage");
      var card = ui.el("div", "s7-card");
      card.setAttribute("role", "button");
      card.tabIndex = 0;
      // The card's name is her line, from a hidden copy (never read in browse mode, only as the name). The
      // visible line below starts empty and gets its words when it appears, so the screen's own polite live
      // region announces it once, at that moment (a region created with its text is never announced).
      var leadId = "s7-lead-" + Date.now();
      var leadName = ui.el("span", null, C.s7.lead);
      leadName.id = leadId;
      leadName.hidden = true;
      card.setAttribute("aria-labelledby", leadId);
      var shadow = ui.el("div", "s7-shadow");
      var inner = ui.el("div", "s7-inner");
      var back = ui.el("div", "s7-face s7-back");
      var front = ui.el("div", "s7-face s7-front");
      front.setAttribute("aria-hidden", "true");
      var backCv = document.createElement("canvas"), frontCv = document.createElement("canvas");
      back.appendChild(backCv);
      back.appendChild(ui.el("div", "s7-light"));
      front.appendChild(frontCv);
      front.appendChild(ui.el("div", "s7-scrim"));
      front.appendChild(ui.el("div", "s7-light"));
      var svgNS = "http://www.w3.org/2000/svg";
      var svg = document.createElementNS(svgNS, "svg");
      svg.setAttribute("class", "s7-border");
      svg.setAttribute("aria-hidden", "true");
      var rim = document.createElementNS(svgNS, "path"), run = document.createElementNS(svgNS, "path");
      rim.setAttribute("class", "s7-rim"); run.setAttribute("class", "s7-run");
      rim.setAttribute("pathLength", "100"); run.setAttribute("pathLength", "100");
      svg.appendChild(rim); svg.appendChild(run);
      front.appendChild(svg);

      var tag = ui.el("p", "s7-tag");
      var words = ui.el("div", "s7-words");
      var en = ui.el("p", "s7-en"), ko = ui.el("p", "s7-ko"), desc = ui.el("p", "s7-desc"), quote = ui.el("p", "s7-quote");
      var mark = document.createElementNS(svgNS, "svg");
      mark.setAttribute("class", "s7-mark");
      mark.setAttribute("viewBox", "-10 -10 20 20");
      mark.setAttribute("aria-hidden", "true");
      var mp = document.createElementNS(svgNS, "path");
      mp.setAttribute("d", "M0-9Q0 0 9 0Q0 0 0 9Q0 0-9 0Q0 0 0-9Z");
      mp.setAttribute("fill", "currentColor");
      mark.appendChild(mp);
      words.appendChild(en); words.appendChild(ko); words.appendChild(mark); words.appendChild(desc); words.appendChild(quote);
      // Words first, tag last: the reading order is English name, Korean name, description, quote, tag.
      // The tag is positioned absolutely (top right), so its place in the DOM does not move it on screen.
      front.appendChild(words);
      front.appendChild(tag);

      inner.appendChild(back); inner.appendChild(front);
      card.appendChild(shadow); card.appendChild(inner); card.appendChild(leadName);

      var below = ui.el("div", "s7-below");
      below.setAttribute("aria-live", "polite");
      var lead = ui.el("p", "s7-lead");
      var after = ui.el("div", "s7-after");
      var announce = ui.el("p", "s7-announce");
      var parts = String(C.s7.announce).split("[이름]");
      announce.appendChild(document.createTextNode(parts[0]));
      if (parts.length > 1) {
        announce.appendChild(ui.el("b", null, ride.ko));
        announce.appendChild(document.createTextNode(parts.slice(1).join(ride.ko)));
      }
      var board = ui.button(BOARD_LABEL, function () {
        if (st.dead || st.boarded) return;
        st.boarded = true;
        G.next();
      }, "primary");
      board.disabled = true;
      after.appendChild(announce);
      after.appendChild(board);
      below.appendChild(lead);
      below.appendChild(after);

      stage.appendChild(card);
      stage.appendChild(below);
      root.appendChild(fx);
      root.appendChild(stage);
      if (reduced) card.classList.add("is-fade");

      /* ---- sizing and faces */
      var box = { w: 300, h: 450, r: 14 };
      var art = null, backArt = null;
      // How far down the face stays clear of the words' dark layer (CSS px), once the words are on the card;
      // 0 before that (the picture is then centred). Only used with her picture.
      function clearTop() {
        if (!art || !words.offsetHeight) return 0;
        var fade = -parseFloat(getComputedStyle(words, "::before").top) || 0;   // the layer's fade (s7.css)
        return Math.max(0, words.offsetTop - Math.max(0, fade));
      }
      function layout() {
        var W = root.clientWidth || 390, H = root.clientHeight || 844;
        // Landscape phone (wider than tall, short): card on the left, her lines and the button beside it.
        var wide = W > H * 1.15 && H < 640;
        root.classList.toggle("s7--wide", wide);
        var cw = wide
          ? Math.floor(Math.max(180, Math.min(300, W * 0.4, (H - 52 - 18) / 1.5)))
          : Math.floor(Math.max(200, Math.min(300, W * 0.76, (H - 64 - 26 - 170) / 1.5)));
        card.style.setProperty("--cw", cw + "px");
        box.w = cw; box.h = Math.round(cw * 1.5);
        var rcss = parseFloat(getComputedStyle(back).borderTopLeftRadius);
        box.r = isFinite(rcss) && rcss > 0 ? rcss : 14;
        paintBack(backCv, box.w, box.h, pal, box.r, backArt);
        paintFront(frontCv, box.w, box.h, pal, box.r, art, clearTop());
        var w = box.w, h = box.h, r = box.r, i = 1;
        var d = "M" + (r) + "," + i + "H" + (w - r) + "A" + (r - i) + "," + (r - i) + " 0 0 1 " + (w - i) + "," + r +
          "V" + (h - r) + "A" + (r - i) + "," + (r - i) + " 0 0 1 " + (w - r) + "," + (h - i) +
          "H" + r + "A" + (r - i) + "," + (r - i) + " 0 0 1 " + i + "," + (h - r) +
          "V" + r + "A" + (r - i) + "," + (r - i) + " 0 0 1 " + r + "," + i + "Z";
        svg.setAttribute("viewBox", "0 0 " + w + " " + h);
        rim.setAttribute("d", d); run.setAttribute("d", d);
      }
      layout();
      var onResize = function () { if (!st.dead && !st.busy) layout(); };
      window.addEventListener("resize", onResize);
      st.listeners.push(["resize", onResize, window]);
      function listen(target, type, fn, capture) {
        target.addEventListener(type, fn, !!capture);
        st.listeners.push([type, fn, target, !!capture]);
      }

      /* ---- page shown / hidden
         Every timed beat goes through the core's pausable timers (beat below), and the running CSS animations
         and transitions are held by the core (ui.hold(root), below). The flip timeline that
         requestAnimationFrame drives is held here through ui.onAway (timeline(): its time does not move while
         away, and the first frame after return is a zero step). */
      function beat(fn, ms) { return ui.later(fn, ms, { pausable: true }); }
      st.away = ui.away();
      function nowMs() { return window.performance ? performance.now() : Date.now(); }
      ui.onAway(function (away) {
        if (st.dead) return;
        if (away) {
          if (st.tl && !st.away) st.tl.step(nowMs());   // count the shown time up to the hide
          st.away = true;
        } else if (st.away) {
          st.away = false;
          if (st.tl) st.tl.last = nowMs();               // shown time counts again from here
        }
      });
      // Input mode, for the board button's focus: keyboard until the next touch or click, and back.
      // (A real touch or key press while away is a return by itself in the core.)
      st.keys = false;
      listen(document, "keydown", function () { st.keys = true; }, true);
      listen(document, "pointerdown", function () { st.keys = false; }, true);
      // Shown-time timeline for a requestAnimationFrame loop (ms since the tap, does not move while away).
      function timeline() {
        var tl = { t: 0, last: nowMs() };
        tl.step = function (now) {
          if (st.away) return 0;
          var dt = Math.max(0, now - tl.last);
          tl.last = Math.max(tl.last, now);
          tl.t += dt;
          return dt;
        };
        st.tl = tl;
        return tl;
      }

      // Her files, when the slots have them: this ride's illustration, and the card back.
      // A file on another origin is asked for with CORS first (the WebGL flip needs a clean texture). A server
      // that sends no CORS headers fails that request; the file is then loaded again as a plain picture: a 2D
      // canvas still shows it (only reading it back is blocked), and img.__g0tainted sends this card to the
      // CSS flip instead of WebGL. If that fails too, the face keeps its stars. Nothing here throws.
      function loadSlot(slotId, onLoad) {
        var url = G.assets && G.assets.url ? G.assets.url(slotId, "image") : null;
        if (!url) return;
        var cross = /^https?:/i.test(url) && url.indexOf(location.origin) !== 0;
        function attempt(cors) {
          var img = new Image();
          if (cors) img.crossOrigin = "anonymous";
          img.onload = function () {
            if (st.dead) return;
            img.__g0tainted = cross && !cors;
            try { onLoad(img); } catch (e) { /* keep the stars */ }
          };
          img.onerror = function () { if (cors && !st.dead) attempt(false); };
          img.src = url;
        }
        attempt(cross);
      }
      function tainted() { return !!((art && art.__g0tainted) || (backArt && backArt.__g0tainted)); }
      loadSlot("ride-" + rideId, function (img) {
        art = img;
        front.classList.add("has-art");
        paintFront(frontCv, box.w, box.h, pal, box.r, art, clearTop());
        // A clean picture refreshes the WebGL face mid-flip; a tainted one must never reach a texture (the
        // DOM face shows it when it takes over).
        if (st.gl && !img.__g0tainted) st.gl.refreshFront();
      });
      loadSlot("card-back", function (img) {
        backArt = img;
        if (!st.flipped) paintBack(backCv, box.w, box.h, pal, box.r, backArt);
      });

      // Start fetching THREE now; never wait for it.
      var THREEref = null;
      if (!reduced && G.fx && G.fx.three) G.fx.three().then(function (T) { THREEref = T; });

      /* ---- sequence */
      beat(function () { card.classList.add("is-in"); }, 60);
      beat(function () {
        lead.textContent = C.s7.lead;   // into the existing live region: said once, politely, as it appears
        lead.classList.add("is-on-text");
      }, reduced ? 500 : 1100);
      var tapReady = false;
      beat(function () { tapReady = true; }, 400);

      function fillWords() {
        tag.textContent = ride.tag;
        en.textContent = ride.en;
        ko.textContent = ride.ko;
        desc.textContent = ride.desc;
        quote.textContent = ride.quote;
        // The words now have their height: place her picture clear of them (before the flip shows the face).
        if (art) paintFront(frontCv, box.w, box.h, pal, box.r, art, clearTop());
      }
      function afterReveal(tWords, tAnn, tBtn) {
        beat(function () {
          front.classList.add("show-words");
          front.removeAttribute("aria-hidden");   // read as text once the words are on the card
        }, tWords);
        beat(function () {
          lead.classList.remove("is-on-text");
          lead.setAttribute("aria-hidden", "true");   // faded out: not read again (its text never changes)
        }, Math.max(0, tWords - 600));
        beat(function () { after.classList.add("is-on"); announce.classList.add("is-on-text"); }, tAnn);
        beat(function () {
          board.disabled = false;
          board.classList.add("is-on-text");
          // Focus moves to the button only for keyboard users whose focus is still on the card (or nowhere).
          var a = document.activeElement;
          if (st.keys && (!a || a === card || a === document.body || a === document.documentElement)) {
            try { board.focus({ preventScroll: true }); } catch (e) { /* ignore */ }
          }
        }, tBtn);
      }
      function cssFlip(withSparkles) {
        card.classList.remove("is-gl");
        card.classList.add("is-flipping");
        card.classList.add("is-lit");   // border light: 900 to 3300 ms, the same span as the GL trail
        beat(function () { card.classList.add("is-flipped"); card.classList.remove("is-flipping"); st.busy = false; }, T_FLIP);
        if (!withSparkles || !G.fx || !G.fx.canvas) return;
        var cv;
        try { cv = G.fx.canvas("2d"); } catch (e) { cv = null; }
        if (!cv || !cv.ctx) return;
        st.cv2d = cv;
        fx.appendChild(cv);
        var burst = new Burst(), tl = timeline(), emitted = false;
        var cb = cardBox(cv);
        function tick(now) {
          st.raf = 0;
          if (st.dead) return;
          var dt = Math.min(0.05, tl.step(now) / 1000), t = tl.t;
          if (!emitted && t >= T_BURST) { emitted = true; burst.emit(cb.cx, cb.cy + 8, cb.h * 0.9, 0); }
          var alive = burst.step(dt, t / 1000);
          draw2dSparkles(cv, burst, t, cb, pal);
          if (alive || t < T_BURST + 100) st.raf = requestAnimationFrame(tick);
          else { cv.ctx.clearRect(0, 0, cv.width, cv.height); release(cv); st.cv2d = null; }
        }
        st.raf = requestAnimationFrame(tick);
      }
      // Card centre in the overlay canvas's space (origin at canvas centre, y up), in CSS px.
      function cardBox(cv) {
        var cr = cv.getBoundingClientRect(), r = inner.getBoundingClientRect();
        var sx = (cv.cssWidth || cr.width) / (cr.width || 1), sy = (cv.cssHeight || cr.height) / (cr.height || 1);
        return {
          cx: ((r.left + r.width / 2) - cr.left) * sx - (cv.cssWidth || cr.width) / 2,
          cy: (cv.cssHeight || cr.height) / 2 - ((r.top + r.height / 2) - cr.top) * sy,
          w: box.w, h: box.h, r: box.r
        };
      }
      function glFlip(T) {
        var cv = G.fx.canvas("gl");
        if (!cv || !cv.gl || typeof cv.render !== "function") { if (cv) release(cv); return false; }
        fx.appendChild(cv);
        st.glCanvas = cv;
        var b = cardBox(cv);
        var burst = new Burst();
        var flip;
        try {
          flip = GLFlip(T, cv, b, pal, { back: backCv, front: frontCv }, burst);
          flip.frame(0);
        } catch (e) {
          if (flip) flip.dispose();
          release(cv); st.glCanvas = null;
          return false;
        }
        st.gl = flip;
        card.classList.add("is-gl");
        var tl = timeline();
        function onSwap() {
          card.classList.remove("is-gl");
          card.classList.add("is-flipped");
          st.busy = false;
        }
        function tick(now) {
          st.raf = 0;
          if (st.dead) return;
          tl.step(now);
          var more;
          try { more = flip.frame(tl.t, onSwap); } catch (e) {
            // Any GL trouble mid-flip: finish with the CSS flip instead.
            flip.dispose(); st.gl = null; release(cv); st.glCanvas = null;
            if (!card.classList.contains("is-flipped")) cssFlip(true);
            return;
          }
          if (more) st.raf = requestAnimationFrame(tick);
          else { flip.dispose(); st.gl = null; release(cv); st.glCanvas = null; }
        }
        st.raf = requestAnimationFrame(tick);
        return true;
      }
      function release(cv) {
        try { if (cv.release) cv.release(); else if (cv.parentNode) cv.parentNode.removeChild(cv); } catch (e) { /* ignore */ }
      }

      function reveal() {
        if (st.flipped || st.dead || !tapReady) return;
        st.flipped = true;
        st.busy = true;
        // Not a button any more, but it keeps the focus it has (tabindex -1: out of the tab order).
        card.removeAttribute("role");
        card.removeAttribute("aria-labelledby");
        if (leadName.parentNode) leadName.parentNode.removeChild(leadName);
        card.tabIndex = -1;
        card.style.cursor = "default";
        fillWords();
        if (reduced) {
          card.classList.add("is-flipped");
          st.busy = false;
          afterReveal(R_WORDS, R_ANNOUNCE, R_BUTTON);
          return;
        }
        var used = false;
        // A picture without CORS taints its canvas, which WebGL cannot use: this card takes the CSS flip.
        if ((THREEref || window.THREE) && !tainted()) {
          try { used = glFlip(THREEref || window.THREE); } catch (e) { used = false; }
        }
        if (!used) cssFlip(true);
        afterReveal(T_WORDS, T_ANNOUNCE, T_BUTTON);
      }
      // A second tap, a double tap or a repeated Enter/Space all land here and change nothing: st.flipped.
      card.addEventListener("click", reveal);
      card.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " " || ev.key === "Spacebar") { ev.preventDefault(); reveal(); }
      });
      // Enter still held down from the card must not press the button the moment it takes focus.
      board.addEventListener("keydown", function (ev) {
        if (ev.repeat && (ev.key === "Enter" || ev.key === " ")) ev.preventDefault();
      });
      ui.hold(root);
      root.__s7 = st;   // test hook: away, keys, tl (read only)
    },

    unmount: function () {
      var st = this._st;
      if (!st) return;
      st.dead = true;
      if (st.raf) cancelAnimationFrame(st.raf);
      st.raf = 0;
      if (st.gl) { try { st.gl.dispose(); } catch (e) { /* ignore */ } st.gl = null; }
      [st.glCanvas, st.cv2d].forEach(function (cv) {
        if (!cv) return;
        try { if (cv.release) cv.release(); else if (cv.parentNode) cv.parentNode.removeChild(cv); } catch (e) { /* ignore */ }
      });
      st.listeners.forEach(function (l) { l[2].removeEventListener(l[0], l[1], !!l[3]); });
      st.listeners.length = 0;
      this._st = null;
    }
  });
})();
