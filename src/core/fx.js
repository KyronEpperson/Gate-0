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

  /* ------------------------------------------------------------ 3D state for the session
     Any 3D failure (script error or 404, slow load, no WebGL, shader compile failure, context lost,
     an exception while rendering) calls off3d(reason) once: the starfield drops to 2D and stays there,
     three() resolves null, gl overlay canvases refuse to render, and the reason is kept in
     Gate0.debug.fx3d and Gate0.fx.status(), with one console.warn. Nothing here throws into a screen. */
  var THREE_WAIT_MS = 4000;     // "a few seconds": later than this and the session stays 2D
  var REV = "128";              // the cdnjs build we load; another revision is used but noted
  var dead3d = false, reason3d = "", state3d = "pending";

  function note3d(state, why) {
    state3d = state;
    var rec = { state: state, reason: why || "", revision: (window.THREE && window.THREE.REVISION) || null,
      at: Math.round(window.performance ? performance.now() : 0) };
    try {
      var d = G.debug;
      if (!d || (typeof d !== "object" && typeof d !== "function")) d = G.debug = {};
      d.fx3d = rec;
    } catch (e) { /* debug is optional */ }
  }

  function off3d(why) {
    if (dead3d) return;
    dead3d = true;
    reason3d = String(why || "unknown");
    note3d("off", reason3d);
    try { if (window.console && console.warn) console.warn("[Gate0 fx] 3D off for this session: " + reason3d); } catch (e) { /* ignore */ }
    try { fallBack2d(); } catch (e) { /* the 2D layer is still there */ }
  }

  /* ------------------------------------------------------------ Three.js loading */
  var threePromise = null;
  function threeScript() { return document.getElementById("g0-three"); }
  // Watch the tag from the moment fx.js runs, so an early 404 is seen as an error, not as a timeout.
  var scriptFailed = false;
  (function watchScript() {
    var s = threeScript();
    if (!s) return;
    s.addEventListener("error", function () { scriptFailed = true; });
  })();

  function usableThree() {
    var T = window.THREE;
    if (!T || typeof T.WebGLRenderer !== "function") return null;
    return T;
  }

  function three() {
    if (dead3d) return Promise.resolve(null);
    if (threePromise) return threePromise;
    threePromise = new Promise(function (resolve) {
      var settled = false;
      var finish = function (T, why) {
        if (settled) return;
        settled = true;
        if (!T) off3d(why);
        resolve(dead3d ? null : T);
      };
      var now = usableThree();
      if (now) { finish(now); return; }
      if (window.THREE) { finish(null, "THREE present but has no WebGLRenderer"); return; }
      var s = threeScript();
      if (!s) { finish(null, "no three.js script tag"); return; }
      if (scriptFailed) { finish(null, "three.js script failed to load (error or 404)"); return; }
      s.addEventListener("load", function () {
        var T = usableThree();
        finish(T, T ? "" : (window.THREE ? "THREE present but has no WebGLRenderer" : "three.js script ran but THREE is missing (script error)"));
      });
      s.addEventListener("error", function () { finish(null, "three.js script failed to load (error or 404)"); });
      setTimeout(function () {
        if (usableThree()) finish(usableThree());
        else finish(null, "three.js load slower than " + THREE_WAIT_MS + " ms");
      }, THREE_WAIT_MS);
    });
    return threePromise;
  }

  /* ------------------------------------------------------------ shared renderer */
  var renderer = null, rendererFailed = false;
  function sharedRenderer() {
    if (dead3d) return null;
    if (renderer || rendererFailed || !usableThree()) return renderer;
    try {
      // r128: WebGLRenderer(parameters) tries webgl2 then webgl; throws "Error creating WebGL context."
      renderer = new window.THREE.WebGLRenderer({ alpha: true, antialias: false, powerPreference: "low-power" });
      if (renderer.debug) renderer.debug.checkShaderErrors = true; // r128 default; needed for diagnostics
      renderer.setPixelRatio(dpr());
      renderer.setClearColor(0x000000, 0);
      var sz = frameSize();
      renderer.setSize(sz.w, sz.h);
      renderer.domElement.className = "g0-stars-canvas";
      renderer.domElement.setAttribute("aria-hidden", "true");
      // r128 calls preventDefault on webglcontextlost and rebuilds on restore; we stay 2D either way.
      renderer.domElement.addEventListener("webglcontextlost", function () { off3d("WebGL context lost"); }, false);
      renderer.domElement.addEventListener("webglcontextrestored", function () {
        note3d("off", reason3d + " (context restored later; staying 2D)");
      }, false);
      if (String(window.THREE.REVISION) !== REV && window.console && console.info) {
        console.info("[Gate0 fx] THREE.REVISION " + window.THREE.REVISION + ", expected r" + REV);
      }
    } catch (e) {
      rendererFailed = true;
      renderer = null;
      off3d("WebGL unavailable: " + (e && e.message ? e.message : e));
    }
    return renderer;
  }

  // After a render: did any new program fail to compile or link, or did the context go away?
  // r128: renderer.info.programs is the program cache array; each WebGLProgram has .program (the raw
  // WebGLProgram) and, with debug.checkShaderErrors, .diagnostics = { runnable, programLog, ... }.
  // Three.js logs the failure with console.error but never throws, so it must be looked for.
  function glHealthy(r) {
    var g = null;
    try { g = r.getContext ? r.getContext() : null; } catch (e) { g = null; }
    if (g && g.isContextLost && g.isContextLost()) return "WebGL context lost";
    var list = r.info && r.info.programs;
    if (!list || !list.length) return "";
    for (var i = 0; i < list.length; i++) {
      var p = list[i];
      if (!p || p.__g0ok) continue;
      if (p.diagnostics && p.diagnostics.runnable === false) return "shader compile failure";
      if (g && p.program && g.getProgramParameter && g.getProgramParameter(p.program, g.LINK_STATUS) === false) {
        return "shader compile failure";
      }
      p.__g0ok = true;
    }
    return "";
  }

  // Render through the shared renderer; any trouble switches 3D off and returns false (never throws).
  function safeRender(r, scene, camera) {
    if (dead3d) return false;
    try {
      r.setRenderTarget(null);
      r.render(scene, camera);
    } catch (e) {
      off3d("exception while rendering: " + (e && e.message ? e.message : e));
      return false;
    }
    var bad = glHealthy(r);
    if (bad) { off3d(bad); return false; }
    return true;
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
    try { return build3dScene(T, r); } catch (e) {
      off3d("exception while building the 3D starfield: " + (e && e.message ? e.message : e));
      return false;
    }
  }
  function build3dScene(T, r) {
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
    geo.setAttribute("aColor", new T.BufferAttribute(col, 3)); // not "color": r128 declares that itself when vertexColors is on
    geo.setAttribute("size", new T.BufferAttribute(size, 1));
    geo.setAttribute("phase", new T.BufferAttribute(phase, 1));
    var mat = new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: { uTime: { value: 0 }, uDpr: { value: dpr() }, uStill: { value: 0 } },
      vertexShader: [
        "attribute float size; attribute float phase; attribute vec3 aColor;",
        "uniform float uTime; uniform float uDpr; uniform float uStill;",
        "varying vec3 vColor; varying float vAlpha; varying float vPhase;",
        "void main(){",
        "  vec4 mv = modelViewMatrix * vec4(position, 1.0);",
        "  float tw = mix(0.72 + 0.28 * sin(uTime * (0.5 + fract(phase) * 1.3) + phase), 1.0, uStill);",
        "  vColor = aColor; vPhase = phase;",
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
    if (!renderer || dead3d) return;
    try {
      var sz = frameSize();
      renderer.setPixelRatio(dpr());
      renderer.setSize(sz.w, sz.h);
      if (gl) {
        gl.camera.aspect = sz.w / sz.h;
        gl.camera.updateProjectionMatrix();
        gl.mat.uniforms.uDpr.value = dpr();
      }
    } catch (e) { off3d("exception while resizing: " + (e && e.message ? e.message : e)); }
  }

  // Returns false when 3D could not draw (and has been switched off for the session).
  function draw3d(t) {
    if (!gl || !renderer || lease) return !dead3d;
    try { pose3d(t); } catch (e) {
      off3d("exception in the render loop: " + (e && e.message ? e.message : e));
      return false;
    }
    return safeRender(renderer, gl.scene, gl.camera);
  }
  function pose3d(t) {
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
  }

  /* ------------------------------------------------------------ loop */
  // While the shared canvas is lent, the starfield falls back to its 2D layer.
  function eff() { return mode === "gl" && !lease ? "gl" : "2d"; }

  // One drawing step; a failing 3D draw has already switched to 2D, so draw the 2D field in the same frame.
  var warned2d = false;
  function drawAt(t) {
    if (eff() === "gl" && draw3d(t)) return;
    if (!ctx2d) return;
    try { draw2d(t); } catch (e) {
      if (!warned2d && window.console) { warned2d = true; console.warn("[Gate0 fx] 2D stars draw failed", e); }
    }
  }
  function frame(t) {
    raf = 0;
    if (!running) return;
    drawAt(t - t0);
    if (!reduced()) raf = requestAnimationFrame(frame);
  }
  function drawOnce() {
    drawAt((window.performance ? performance.now() : Date.now()) - t0);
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

  // Switch the starfield to 3D only after one frame has rendered cleanly (shaders linked, context alive),
  // so the 2D stars never fade out in favour of an empty canvas.
  function upgrade(T) {
    if (!T || mode === "gl" || dead3d) return;
    if (!build3d(T)) return;
    resize3d();
    if (dead3d) return;
    try { pose3d((window.performance ? performance.now() : Date.now()) - t0); } catch (e) {
      off3d("exception in the render loop: " + (e && e.message ? e.message : e));
      return;
    }
    if (lease) {
      // The canvas is lent right now: compile the field without drawing over the lender's frame.
      try { if (renderer.compile) renderer.compile(gl.scene, gl.camera); } catch (e) {
        off3d("exception while compiling: " + (e && e.message ? e.message : e));
        return;
      }
      var bad = glHealthy(renderer);
      if (bad) { off3d(bad); return; }
    } else if (!safeRender(renderer, gl.scene, gl.camera)) {
      return;
    }
    mode = "gl";
    note3d("on", "");
    setLayers();
    if (starsOn) { stop(); start(); }
  }

  // Show the 2D layer at once, freshly drawn, with no cross-fade (used when the GL layer empties suddenly).
  function snapTo2d() {
    var l2 = c2d && c2d.parentNode, lg = document.querySelector("[data-g0-starsgl]");
    [l2, lg].forEach(function (n) { if (n && n.style) n.style.transition = "none"; });
    if (ctx2d) { try { draw2d((window.performance ? performance.now() : Date.now()) - t0); } catch (e) { /* ignore */ } }
    setLayers();
    if (l2) void l2.offsetWidth; // apply the opacity change before transitions come back
    setTimeout(function () { [l2, lg].forEach(function (n) { if (n && n.style) n.style.transition = ""; }); }, 60);
  }

  // Back to 2D for the rest of the session: the 2D layer shows at once (no cross-fade through an
  // empty sky), the GL canvas leaves the starfield layer, and the shared renderer is let go.
  function fallBack2d() {
    var wasGl = mode === "gl";
    mode = "2d";
    snapTo2d();
    if (renderer && !lease) {
      var cv = renderer.domElement;
      if (cv && cv.parentNode) cv.parentNode.removeChild(cv);
      try { renderer.dispose(); } catch (e) { /* ignore */ }
    }
    if (wasGl && starsOn) { stop(); start(); }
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
    // Upgrade when THREE turns up within THREE_WAIT_MS, without ever waiting for it. A later arrival
    // is ignored for the session (three() has already resolved null and recorded why).
    three().then(function (T) {
      try { upgrade(T); } catch (e) { off3d("exception while upgrading: " + (e && e.message ? e.message : e)); }
    }, function () { /* never rejects */ });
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
    var r = usableThree() ? sharedRenderer() : null;
    if (!r || lease || dead3d) return null;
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
      if (!lease || lease.cv !== cv || dead3d) return false;
      return safeRender(r, scene, camera);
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
      if (dead3d) {
        // 3D went away while lent: the canvas does not go back; the 2D field is already showing.
        if (cv.parentNode) cv.parentNode.removeChild(cv);
        try { r.dispose(); } catch (e) { /* ignore */ }
      } else {
        var layer = document.querySelector("[data-g0-starsgl]");
        if (layer) layer.appendChild(cv);
      }
      setLayers();
      if (starsOn) { stop(); start(); } else if (mode === "gl") drawOnce();
    };
    cv.release = remove;
    if (G._onUnmount) G._onUnmount(remove);
    snapTo2d(); // the GL canvas has just left the starfield layer: 2D shows at once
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
      cv.gl = !!(usableThree() && sharedRenderer());
      cv.render = function (scene, camera) {
        var r = sharedRenderer();
        if (!r || lease || dead3d) return false; // no 3D, or the canvas is lent to a direct effect
        if (!r.domElement.parentNode) {
          var layer = document.querySelector("[data-g0-starsgl]");
          if (layer) layer.appendChild(r.domElement);
        }
        if (!safeRender(r, scene, camera)) { cv.gl = false; return false; }
        try {
          c2.clearRect(0, 0, cv.width, cv.height);
          c2.drawImage(r.domElement, 0, 0, cv.width, cv.height);
          // Put the starfield back on the shared canvas in the same task, so it never flickers.
          if (eff() === "gl") drawOnce(); else r.clear();
        } catch (e) {
          off3d("exception while copying a gl frame: " + (e && e.message ? e.message : e));
          cv.gl = false;
          return false;
        }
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
  function report(e) { try { if (window.console) console.error("[Gate0 fx]", e); } catch (x) { /* ignore */ } }
  G.fx = {
    stars: function (on) {
      try {
        init();
        starsOn = on !== false;
        setLayers();
        if (starsOn) start(); else stop();
      } catch (e) { report(e); }
    },
    three: function () {
      try { return three(); } catch (e) { report(e); return Promise.resolve(null); }
    },
    canvas: function (kind, opts) {
      try { return overlayCanvas(kind, opts); } catch (e) { report(e); return null; }
    },
    mode: function () { return mode; }, // "2d" | "gl" (for tests and screens that want to know)
    lent: function () { return !!lease; }, // true while a direct "gl" canvas holds the shared renderer
    // { three: "pending" | "on" | "off", reason } — why 3D is off, for Gate0.debug and tests.
    status: function () { return { mode: mode, three: state3d, reason: reason3d }; }
  };
  note3d("pending", "");
})();
