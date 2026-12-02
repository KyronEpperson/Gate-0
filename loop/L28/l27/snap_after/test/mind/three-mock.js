/* Test-only stand-in for three.js r128 for test/mind (real Three.js cannot load on this machine).
   Taken from loop/L06/three_raster.js (L06), which covers fx.js's r128 surface (info.programs, getContext,
   compile) as well as s5's. It DRAWS: render() rasterises s5's dust Points (the geometry with an aAlpha
   attribute) onto its own canvas with a 2D context, using the same perspective as the GL camera; starfield
   Points are drawn as a few cream dots. That is not what WebGL would show.
   window.__RASTER = { nowebgl: true } makes the constructor throw like r128 without WebGL;
   window.__RASTER = { throwOnAAlpha: true } makes geometry.setAttribute("aAlpha") throw (s5 build fails).
   Counters: window.__raster = { renderers, renders, dustRenders }; window.__threeMock = { render, geometries,
   disposed, materials } (the names test/mind/run.py reads; disposed counts geometry and material disposals).
   Not three.js. */
(function () {
  "use strict";
  var cfg = window.__RASTER || {};
  var stats = (window.__raster = { renderers: 0, renders: 0, dustRenders: 0 });
  var calls = (window.__threeMock = { render: 0, geometries: 0, disposed: 0, materials: 0 });
  function V3() { return { x: 0, y: 0, z: 0, set: function (x, y, z) { this.x = x; this.y = y; this.z = z; return this; } }; }

  var programs = [];
  function WebGLRenderer() {
    stats.renderers++;
    if (cfg.nowebgl) throw new Error("Error creating WebGL context.");
    var cv = document.createElement("canvas");
    var c = cv.getContext("2d");
    var lost = false, ratio = 1, cssW = 1, cssH = 1;
    var glctx = { LINK_STATUS: 35714, isContextLost: function () { return lost; },
      getProgramParameter: function () { return true; } };
    if (!programs.length) programs.push({ program: {}, diagnostics: { runnable: true } });
    var self = {
      domElement: cv, debug: { checkShaderErrors: true }, info: { programs: programs },
      setPixelRatio: function (r) { ratio = r; },
      setClearColor: function () {},
      setSize: function (w, h) { cssW = w; cssH = h; cv.width = Math.round(w * ratio); cv.height = Math.round(h * ratio); cv.style.width = w + "px"; cv.style.height = h + "px"; },
      setRenderTarget: function () {},
      getContext: function () { return glctx; },
      compile: function () {},
      clear: function () { c.clearRect(0, 0, cv.width, cv.height); },
      dispose: function () {},
      render: function (scene, camera) {
        if (lost) return;
        stats.renders++;
        calls.render++;
        c.setTransform(1, 0, 0, 1, 0, 0);
        c.clearRect(0, 0, cv.width, cv.height);
        var kids = (scene && scene.children) || [];
        for (var k = 0; k < kids.length; k++) {
          var g = kids[k].geometry;
          if (!g || !g.attributes) continue;
          if (g.attributes.aAlpha) { stats.dustRenders++; drawDust(g, camera); }
          else { c.fillStyle = "rgb(251,249,246)"; for (var i = 0; i < 60; i++) c.fillRect((i * 97) % cv.width, (i * 61) % cv.height, 4, 4); }
        }
      },
      __lose: function () { lost = true; c.clearRect(0, 0, cv.width, cv.height); cv.dispatchEvent(new Event("webglcontextlost")); }
    };
    // Same projection as the s5 camera at (0, 0, d) looking down -z; same point size as the 2D dust.
    function drawDust(g, cam) {
      var P = g.attributes.position.array, A = g.attributes.aAlpha.array, S = g.attributes.aSize.array;
      var n = g.drawRange ? g.drawRange.count : 0, d = cam.position.z, hw = cssW / 2, hh = cssH / 2;
      c.setTransform(ratio, 0, 0, ratio, 0, 0);
      c.fillStyle = "rgb(244,201,93)";
      for (var i = 0; i < n; i++) {
        var a = A[i];
        if (a < 0.02) continue;
        var kk = d / (d - P[i * 3 + 2]);
        var x = hw + P[i * 3] * kk, y = hh - P[i * 3 + 1] * kk, s = (S[i] / 2.4) * kk;
        c.globalAlpha = a > 1 ? 1 : a;
        c.fillRect(x - s / 2, y - s / 2, s, s);
      }
      c.globalAlpha = 1;
      c.setTransform(1, 0, 0, 1, 0, 0);
    }
    window.__rasterRenderer = self;
    return self;
  }
  function BufferAttribute(array, itemSize) { return { array: array, itemSize: itemSize, needsUpdate: false, setUsage: function () { return this; } }; }
  function BufferGeometry() {
    var attrs = {};
    calls.geometries++;
    return { attributes: attrs, drawRange: { start: 0, count: Infinity },
      setAttribute: function (nm, a) {
        if (nm === "aAlpha" && cfg.throwOnAAlpha) throw new TypeError("raster stub: simulated exception while building the dust");
        attrs[nm] = a; return this;
      },
      setDrawRange: function (s, n) { this.drawRange = { start: s, count: n }; },
      dispose: function () { window.__rasterDisposed = (window.__rasterDisposed || 0) + 1; calls.disposed++; } };
  }
  function ShaderMaterial(p) { calls.materials++; return { uniforms: p.uniforms, dispose: function () { calls.disposed++; } }; }
  function Points(g, m) { return { geometry: g, material: m, position: V3(), rotation: V3() }; }
  function Scene() {
    var ch = [];
    return { children: ch, add: function (o) { ch.push(o); return this; },
      remove: function (o) { var i = ch.indexOf(o); if (i >= 0) ch.splice(i, 1); return this; } };
  }
  function PerspectiveCamera(fov, aspect, near, far) {
    return { fov: fov, aspect: aspect, near: near, far: far, position: V3(), updateProjectionMatrix: function () {} };
  }
  function Color(v) { this.value = v; }
  window.THREE = { REVISION: "128", WebGLRenderer: WebGLRenderer, BufferGeometry: BufferGeometry, BufferAttribute: BufferAttribute,
    ShaderMaterial: ShaderMaterial, Points: Points, Scene: Scene, PerspectiveCamera: PerspectiveCamera, Color: Color,
    DynamicDrawUsage: 35048 };
})();
