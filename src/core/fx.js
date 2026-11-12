/* Gate 0 fx — the shared starfield behind every screen, plus overlay canvases for screen effects.
   2D canvas by default; upgrades to a Three.js points field when THREE has loaded. Nothing waits on Three.js.
   One shared WebGLRenderer (pixel ratio capped at 2), paused while the page is hidden, a still frame with
   reduced motion. Colours are the palette tokens only. */
(function () {
  "use strict";
  var G = (window.Gate0 = window.Gate0 || {});
  var DPR_CAP = 2;
  var COLORS = {
    cream: [251, 249, 246],   // --cream
    lav: [201, 182, 228],     // --text2
    gold: [244, 201, 93]      // --gold
  };

  function dpr() { return Math.min(window.devicePixelRatio || 1, DPR_CAP); }
  function reduced() { return G.ui && G.ui.reduced ? G.ui.reduced() : false; }
  function frameEl() { return document.querySelector("[data-g0-frame]") || document.body; }
  function frameSize() {
    var r = frameEl().getBoundingClientRect();
    return { w: Math.max(1, Math.round(r.width)), h: Math.max(1, Math.round(r.height)) };
  }

  // Small seeded random so the sky is the same shape on every load (feels drawn, not generated).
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

  /* ------------------------------------------------------------ Three.js loading */
  var threePromise = null;
  function threeScript() { return document.getElementById("g0-three"); }
  function three() {
    if (window.THREE) return Promise.resolve(window.THREE);
    if (threePromise) return threePromise;
    threePromise = new Promise(function (resolve) {
      var s = threeScript();
      if (!s) { resolve(null); return; }
      var settled = false;
      var done = function () {
        if (settled) return;
        settled = true;
        resolve(window.THREE || null);
      };
      s.addEventListener("load", done);
      s.addEventListener("error", done);
      setTimeout(done, 8000);
    });
    // A late load still upgrades later callers.
    threePromise.then(function (T) { if (!T) threePromise = null; });
    return threePromise;
  }

  /* ------------------------------------------------------------ shared renderer */
  var renderer = null, rendererFailed = false;
  function sharedRenderer() {
    if (renderer || rendererFailed || !window.THREE) return renderer;
    try {
      renderer = new window.THREE.WebGLRenderer({ alpha: true, antialias: false, powerPreference: "low-power" });
      renderer.setPixelRatio(dpr());
      renderer.setClearColor(0x000000, 0);
      var sz = frameSize();
      renderer.setSize(sz.w, sz.h);
      renderer.domElement.className = "g0-stars-canvas";
      renderer.domElement.setAttribute("aria-hidden", "true");
    } catch (e) {
      rendererFailed = true;
      renderer = null;
    }
    return renderer;
  }

  /* ------------------------------------------------------------ 2D starfield */
  var c2d = null, ctx2d = null, stars2d = [], shooting = null, nextShoot = 0;
  var W = 1, H = 1, R = 1;
  var running = false, raf = 0, starsOn = false, mode = "2d", t0 = 0;

  function build2d() {
    var rand = rng(20261112);
    var area = W * H;
    var n = Math.round(Math.min(420, Math.max(140, area / 1100)));
    stars2d = [];
    for (var i = 0; i < n; i++) {
      var depth = rand();                       // 0 far .. 1 near
      var big = rand() < 0.06;
      var pick = rand();
      stars2d.push({
        x: rand() * W, y: rand() * H,
        r: (big ? 1.1 + rand() * 0.8 : 0.35 + Math.pow(rand(), 2.2) * 0.9),
        a: 0.35 + rand() * 0.55,
        tw: 0.4 + rand() * 1.4,                 // twinkle speed
        ph: rand() * Math.PI * 2,
        d: 0.25 + depth * 0.9,                  // drift factor
        c: pick < 0.08 ? COLORS.gold : pick < 0.3 ? COLORS.lav : COLORS.cream,
        sparkle: big && rand() < 0.5,
        wob: rand() * 0.35                      // slight unevenness of the dot
      });
    }
  }

  function resize2d() {
    if (!c2d) return;
    var sz = frameSize();
    W = sz.w; H = sz.h; R = dpr();
    c2d.width = Math.round(W * R);
    c2d.height = Math.round(H * R);
    ctx2d.setTransform(R, 0, 0, R, 0, 0);
    build2d();
  }

  function rgba(c, a) { return "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + a.toFixed(3) + ")"; }

  function draw2d(t) {
    var still = reduced();
    ctx2d.clearRect(0, 0, W, H);
    var sec = t / 1000;
    for (var i = 0; i < stars2d.length; i++) {
      var s = stars2d[i];
      var x = s.x, y = s.y, a = s.a;
      if (!still) {
        x = (s.x - sec * 1.6 * s.d) % W; if (x < 0) x += W;
        y = (s.y - sec * 0.7 * s.d) % H; if (y < 0) y += H;
        a = s.a * (0.72 + 0.28 * Math.sin(sec * s.tw + s.ph));
      }
      ctx2d.fillStyle = rgba(s.c, a);
      ctx2d.beginPath();
      ctx2d.ellipse(x, y, s.r * (1 + s.wob), s.r, s.ph, 0, Math.PI * 2);
      ctx2d.fill();
      if (s.sparkle) {
        var L = s.r * 4.5 * (still ? 1 : 0.8 + 0.2 * Math.sin(sec * s.tw * 1.3 + s.ph));
        ctx2d.strokeStyle = rgba(s.c, a * 0.45);
        ctx2d.lineWidth = 0.6;
        ctx2d.beginPath();
        ctx2d.moveTo(x - L, y); ctx2d.lineTo(x + L, y);
        ctx2d.moveTo(x, y - L); ctx2d.lineTo(x, y + L);
        ctx2d.stroke();
      }
    }
    if (still) return;
    // A rare shooting star.
    if (!shooting && t > nextShoot) {
      var r = Math.random;
      shooting = { x: W * (0.2 + r() * 0.7), y: H * (0.05 + r() * 0.35), vx: -(180 + r() * 120),
        vy: 70 + r() * 60, life: 0, max: 1.1 + r() * 0.5, last: t };
      nextShoot = t + 14000 + Math.random() * 22000;
    }
    if (shooting) {
      var dt = Math.min(0.05, (t - shooting.last) / 1000);
      shooting.last = t;
      shooting.life += dt;
      shooting.x += shooting.vx * dt;
      shooting.y += shooting.vy * dt;
      var k = shooting.life / shooting.max;
      var fade = Math.sin(Math.min(1, k) * Math.PI);
      var g = ctx2d.createLinearGradient(shooting.x, shooting.y,
        shooting.x - shooting.vx * 0.22, shooting.y - shooting.vy * 0.22);
      g.addColorStop(0, rgba(COLORS.cream, 0.85 * fade));
      g.addColorStop(1, rgba(COLORS.cream, 0));
      ctx2d.strokeStyle = g;
      ctx2d.lineWidth = 1.1;
      ctx2d.beginPath();
      ctx2d.moveTo(shooting.x, shooting.y);
      ctx2d.lineTo(shooting.x - shooting.vx * 0.22, shooting.y - shooting.vy * 0.22);
      ctx2d.stroke();
      if (k >= 1) shooting = null;
    }
  }

  /* ------------------------------------------------------------ 3D starfield */
  var gl = null; // { scene, camera, points, mat }

  function build3d(T) {
    var r = sharedRenderer();
    if (!r) return false;
    var rand = rng(97111213);
    var N = 1400;
    var pos = new Float32Array(N * 3), col = new Float32Array(N * 3);
    var size = new Float32Array(N), phase = new Float32Array(N);
    var palette = [COLORS.cream, COLORS.lav, COLORS.gold];
    for (var i = 0; i < N; i++) {
      pos[i * 3] = (rand() - 0.5) * 120;
      pos[i * 3 + 1] = (rand() - 0.5) * 160;
      pos[i * 3 + 2] = -rand() * 140 - 4;
      var p = rand(), c = palette[p < 0.08 ? 2 : p < 0.3 ? 1 : 0];
      col[i * 3] = c[0] / 255; col[i * 3 + 1] = c[1] / 255; col[i * 3 + 2] = c[2] / 255;
      size[i] = rand() < 0.05 ? 2.6 + rand() * 1.6 : 0.7 + Math.pow(rand(), 2) * 1.6;
      phase[i] = rand() * 6.283;
    }
    var geo = new T.BufferGeometry();
    geo.setAttribute("position", new T.BufferAttribute(pos, 3));
    geo.setAttribute("color", new T.BufferAttribute(col, 3));
    geo.setAttribute("size", new T.BufferAttribute(size, 1));
    geo.setAttribute("phase", new T.BufferAttribute(phase, 1));
    var mat = new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: { uTime: { value: 0 }, uDpr: { value: dpr() }, uStill: { value: 0 } },
      vertexShader: [
        "attribute float size; attribute float phase; attribute vec3 color;",
        "uniform float uTime; uniform float uDpr; uniform float uStill;",
        "varying vec3 vColor; varying float vAlpha; varying float vPhase;",
        "void main(){",
        "  vec4 mv = modelViewMatrix * vec4(position, 1.0);",
        "  float tw = mix(0.72 + 0.28 * sin(uTime * (0.5 + fract(phase) * 1.3) + phase), 1.0, uStill);",
        "  vColor = color; vPhase = phase;",
        "  vAlpha = tw * clamp(1.2 - (-mv.z) / 150.0, 0.25, 1.0);",
        "  gl_PointSize = size * uDpr * (60.0 / -mv.z) + 0.6 * uDpr;",
        "  gl_Position = projectionMatrix * mv;",
        "}"
      ].join("\n"),
      fragmentShader: [
        "varying vec3 vColor; varying float vAlpha; varying float vPhase;",
        "void main(){",
        "  vec2 p = gl_PointCoord - 0.5;",
        "  p.x *= 1.0 + 0.25 * fract(vPhase * 3.7);",     // slightly uneven dots
        "  float d = length(p);",
        "  float a = smoothstep(0.5, 0.0, d);",
        "  a = a * a;",
        "  gl_FragColor = vec4(vColor, a * vAlpha);",
        "}"
      ].join("\n")
    });
    var points = new T.Points(geo, mat);
    var scene = new T.Scene();
    scene.add(points);
    var sz = frameSize();
    var camera = new T.PerspectiveCamera(60, sz.w / sz.h, 0.5, 300);
    gl = { scene: scene, camera: camera, points: points, mat: mat };
    var layer = document.querySelector("[data-g0-starsgl]");
    if (layer && r.domElement.parentNode !== layer) layer.appendChild(r.domElement);
    return true;
  }

  function resize3d() {
    if (!renderer) return;
    var sz = frameSize();
    renderer.setPixelRatio(dpr());
    renderer.setSize(sz.w, sz.h);
    if (gl) {
      gl.camera.aspect = sz.w / sz.h;
      gl.camera.updateProjectionMatrix();
      gl.mat.uniforms.uDpr.value = dpr();
    }
  }

  function draw3d(t) {
    if (!gl || !renderer || lease) return;
    var still = reduced();
    var sec = t / 1000;
    gl.mat.uniforms.uStill.value = still ? 1 : 0;
    gl.mat.uniforms.uTime.value = sec;
    if (!still) {
      gl.points.rotation.z = sec * 0.004;
      gl.camera.position.x = Math.sin(sec * 0.03) * 1.5;
      gl.camera.position.y = Math.cos(sec * 0.021) * 1.0;
      gl.points.position.z = (sec * 0.6) % 20;
    } else {
      gl.points.rotation.z = 0; gl.camera.position.set(0, 0, 0); gl.points.position.z = 0;
    }
    renderer.setRenderTarget(null);
    renderer.render(gl.scene, gl.camera);
  }

  /* ------------------------------------------------------------ loop */
  // While the shared canvas is lent, the starfield falls back to its 2D layer.
  function eff() { return mode === "gl" && !lease ? "gl" : "2d"; }

  function frame(t) {
    raf = 0;
    if (!running) return;
    if (eff() === "gl") draw3d(t - t0); else if (ctx2d) draw2d(t - t0);
    if (!reduced()) raf = requestAnimationFrame(frame);
  }
  function drawOnce() {
    var t = (window.performance ? performance.now() : Date.now()) - t0;
    if (eff() === "gl") draw3d(t); else if (ctx2d) draw2d(t);
  }
  function start() {
    if (running || !starsOn || document.hidden) return;
    running = true;
    if (reduced()) { drawOnce(); running = false; return; }
    raf = requestAnimationFrame(frame);
  }
  function stop() {
    running = false;
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
  }

  function setLayers() {
    var root = document.querySelector("[data-g0-frame]");
    if (root) {
      root.setAttribute("data-stars", starsOn ? eff() : "off");
    }
  }

  function upgrade(T) {
    if (!T || mode === "gl") return;
    if (!build3d(T)) return;
    mode = "gl";
    setLayers();
    resize3d();
    drawOnce();
    if (starsOn) { stop(); start(); }
  }

  var inited = false;
  function init() {
    if (inited) return;
    inited = true;
    c2d = document.querySelector("[data-g0-stars2d]");
    if (c2d) {
      try { ctx2d = c2d.getContext("2d"); } catch (e) { ctx2d = null; }
      if (!ctx2d) c2d = null;
    }
    t0 = window.performance ? performance.now() : Date.now();
    nextShoot = 9000 + Math.random() * 12000;
    resize2d();
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) stop(); else start();
    });
    var onResize = function () {
      resize2d();
      resize3d();
      overlays.forEach(sizeOverlay);
      if (lease) {
        var sz = frameSize();
        lease.cv.dpr = dpr(); lease.cv.cssWidth = sz.w; lease.cv.cssHeight = sz.h;
        try { lease.cv.dispatchEvent(new Event("g0resize")); } catch (e) { /* old browsers */ }
      }
      if (!running) drawOnce();
    };
    window.addEventListener("resize", onResize);
    if (window.matchMedia) {
      var mq = window.matchMedia("(prefers-reduced-motion: reduce)");
      var onMq = function () { stop(); drawOnce(); start(); };
      if (mq.addEventListener) mq.addEventListener("change", onMq);
      else if (mq.addListener) mq.addListener(onMq);
    }
    // Upgrade whenever THREE turns up, without ever waiting for it.
    three().then(upgrade);
    var s = threeScript();
    if (s) s.addEventListener("load", function () { upgrade(window.THREE); });
  }

  /* ------------------------------------------------------------ overlay canvases */
  var overlays = [];
  function sizeOverlay(cv) {
    var sz = frameSize(), r = dpr();
    cv.width = Math.round(sz.w * r);
    cv.height = Math.round(sz.h * r);
    cv.dpr = r;
    cv.cssWidth = sz.w;
    cv.cssHeight = sz.h;
    try { cv.dispatchEvent(new Event("g0resize")); } catch (e) { /* old browsers */ }
  }

  /* Direct lease: a long effect (the wormhole) borrows the shared renderer's own canvas and renders
     straight into it: one render per frame, no copy. While it is lent, the starfield shows its 2D layer
     (if stars are on at all), and copy-path "gl" canvases return false from render(). On release (or on
     unmount) the canvas goes back behind every screen and the starfield takes it back. */
  var lease = null;
  function directCanvas() {
    var r = window.THREE ? sharedRenderer() : null;
    if (!r || lease) return null;
    var cv = r.domElement;
    var sz = frameSize();
    lease = { cv: cv };
    cv.className = "g0-fxcanvas g0-fxcanvas--direct";
    cv.kind = "gl";
    cv.gl = true;
    cv.direct = true;
    cv.dpr = dpr();
    cv.cssWidth = sz.w;
    cv.cssHeight = sz.h;
    cv.render = function (scene, camera) {
      if (!lease || lease.cv !== cv) return false;
      r.setRenderTarget(null);
      r.render(scene, camera);
      return true;
    };
    var host = document.querySelector("[data-g0-screens] .g0-screen:last-child") ||
      document.querySelector("[data-g0-screens]");
    if (host) host.insertBefore(cv, host.firstChild);
    var released = false;
    var remove = function () {
      if (released) return;
      released = true;
      if (!lease || lease.cv !== cv) return;
      lease = null;
      cv.render = function () { return false; };
      cv.gl = false;
      cv.className = "g0-stars-canvas";
      try {
        r.setRenderTarget(null);
        r.setClearColor(0x000000, 0);
        r.setPixelRatio(dpr());
        var s = frameSize();
        r.setSize(s.w, s.h);
        r.clear();
      } catch (e) { /* ignore */ }
      var layer = document.querySelector("[data-g0-starsgl]");
      if (layer) layer.appendChild(cv);
      setLayers();
      if (starsOn) { stop(); start(); } else if (mode === "gl") drawOnce();
    };
    cv.release = remove;
    if (G._onUnmount) G._onUnmount(remove);
    setLayers();
    if (starsOn) { stop(); start(); }
    return cv;
  }

  function overlayCanvas(kind, opts) {
    if (kind === "gl" && opts && opts.direct) {
      var d = directCanvas();
      if (d) return d;
      // No THREE yet, no WebGL, or already lent: fall through to the copy path (its .gl says if it can draw).
    }
    var cv = document.createElement("canvas");
    cv.className = "g0-fxcanvas";
    cv.setAttribute("aria-hidden", "true");
    cv.kind = kind === "gl" ? "gl" : "2d";
    sizeOverlay(cv);
    var c2 = cv.getContext("2d");
    if (cv.kind === "gl") {
      // Draws a scene with the one shared renderer, then copies the frame onto this canvas.
      cv.gl = !!(window.THREE && sharedRenderer());
      cv.render = function (scene, camera) {
        var r = sharedRenderer();
        if (!r || lease) return false; // the canvas is lent to a direct effect
        if (!r.domElement.parentNode) {
          var layer = document.querySelector("[data-g0-starsgl]");
          if (layer) layer.appendChild(r.domElement);
        }
        r.setRenderTarget(null);
        r.render(scene, camera);
        c2.clearRect(0, 0, cv.width, cv.height);
        c2.drawImage(r.domElement, 0, 0, cv.width, cv.height);
        // Put the starfield back on the shared canvas in the same task, so it never flickers.
        if (eff() === "gl") drawOnce(); else r.clear();
        return true;
      };
    } else {
      cv.ctx = c2;
    }
    var host = document.querySelector("[data-g0-screens] .g0-screen:last-child") ||
      document.querySelector("[data-g0-screens]");
    if (host) host.insertBefore(cv, host.firstChild);
    overlays.push(cv);
    var remove = function () {
      var k = overlays.indexOf(cv);
      if (k >= 0) overlays.splice(k, 1);
      if (cv.parentNode) cv.parentNode.removeChild(cv);
      cv.render = function () { return false; };
    };
    if (G._onUnmount) G._onUnmount(remove);
    cv.release = remove;
    return cv;
  }

  /* ------------------------------------------------------------ public */
  G.fx = {
    stars: function (on) {
      init();
      starsOn = on !== false;
      setLayers();
      if (starsOn) start(); else stop();
    },
    three: three,
    canvas: overlayCanvas,
    mode: function () { return mode; }, // "2d" | "gl" (for tests and screens that want to know)
    lent: function () { return !!lease; } // true while a direct "gl" canvas holds the shared renderer
  };
})();
