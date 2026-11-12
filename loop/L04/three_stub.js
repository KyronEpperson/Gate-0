/* L04 stand-in for three.js r128 (real Three.js cannot load on this machine).
   Exposes only the surface fx.js needs, records every member touched (window.__threeUsed), and can be told
   to fail in each way the check simulates via window.__STUB.mode:
     healthy | nowebgl | shader | lost | loopthrow | syntax
   It draws dots on its own canvas with a 2D context so "stars visible" can be measured. */
(function () {
  "use strict";
  var cfg = window.__STUB || { mode: "healthy" };
  if (cfg.mode === "syntax") throw new Error("stub: simulated script error inside three.min.js");
  var used = (window.__threeUsed = window.__threeUsed || {});
  function rec(k) { used[k] = (used[k] || 0) + 1; }
  function wrap(name, obj) {
    return new Proxy(obj, {
      get: function (t, k) { if (typeof k === "string" && k !== "then" && k !== "toJSON") rec(name + "." + k); return t[k]; },
      set: function (t, k, v) { if (typeof k === "string") rec(name + "." + k + "="); t[k] = v; return true; }
    });
  }
  function V3() { return wrap("Vector3", { x: 0, y: 0, z: 0, set: function (x, y, z) { this.x = x; this.y = y; this.z = z; return this; } }); }
  function Euler() { return wrap("Euler", { x: 0, y: 0, z: 0 }); }

  var programs = [];
  function WebGLRenderer(params) {
    rec("new WebGLRenderer(" + Object.keys(params || {}).sort().join(",") + ")");
    if (cfg.mode === "nowebgl") throw new Error("Error creating WebGL context.");
    var cv = document.createElement("canvas");
    var c = cv.getContext("2d");
    var lost = false, frames = 0, ratio = 1;
    var glctx = { LINK_STATUS: 35714, isContextLost: function () { return lost; },
      getProgramParameter: function (p, k) { return k === 35714 ? !p.bad : null; } };
    var self = {
      domElement: cv, debug: { checkShaderErrors: true }, info: wrap("WebGLInfo", { programs: programs }),
      setPixelRatio: function (r) { ratio = r; },
      setClearColor: function () {},
      setSize: function (w, h) { cv.width = Math.round(w * ratio); cv.height = Math.round(h * ratio); cv.style.width = w + "px"; cv.style.height = h + "px"; },
      setRenderTarget: function () {},
      getContext: function () { return glctx; },
      compile: function () { ensureProgram(); },
      clear: function () { c.clearRect(0, 0, cv.width, cv.height); },
      dispose: function () { window.__stubDisposed = (window.__stubDisposed || 0) + 1; },
      render: function (scene) {
        if (lost) return; // r128: render() returns early while the context is lost
        frames++;
        window.__stubFrames = frames;
        if (cfg.mode === "loopthrow" && frames > (cfg.after || 20)) throw new TypeError("stub: simulated exception in render");
        var bad = ensureProgram();
        c.clearRect(0, 0, cv.width, cv.height);
        if (bad) return; // a failed program draws nothing; r128 logs console.error and does not throw
        c.fillStyle = "rgb(251,249,246)";
        for (var i = 0; i < 160; i++) c.fillRect((i * 97) % cv.width, (i * 61 + frames) % cv.height, 8, 8);
      },
      // test hooks (not part of three.js)
      __lose: function () { lost = true; c.clearRect(0, 0, cv.width, cv.height); cv.dispatchEvent(new Event("webglcontextlost")); },
      __restore: function () { lost = false; cv.dispatchEvent(new Event("webglcontextrestored")); }
    };
    function ensureProgram() {
      if (programs.length) return programs[0].bad;
      var bad = cfg.mode === "shader";
      if (bad) console.error("THREE.WebGLProgram: shader error:  0 35715 false gl.getProgramInfoLog (stub)");
      programs.push({ program: { bad: bad }, bad: bad,
        diagnostics: { runnable: !bad, programLog: bad ? "stub link failure" : "", vertexShader: {}, fragmentShader: {} } });
      return bad;
    }
    window.__stubRenderer = self;
    return wrap("WebGLRenderer", self);
  }
  function BufferAttribute(array, itemSize) {
    rec("new BufferAttribute(" + (array && array.constructor.name) + "," + itemSize + ")");
    return wrap("BufferAttribute", { array: array, itemSize: itemSize, needsUpdate: false });
  }
  function BufferGeometry() {
    rec("new BufferGeometry()");
    var attrs = {};
    return wrap("BufferGeometry", { attributes: attrs, setAttribute: function (n, a) { rec("attribute:" + n); attrs[n] = a; return this; }, dispose: function () {} });
  }
  function ShaderMaterial(p) {
    rec("new ShaderMaterial(" + Object.keys(p || {}).sort().join(",") + ")");
    Object.keys((p && p.uniforms) || {}).forEach(function (u) { rec("uniform:" + u); });
    var m = { uniforms: p.uniforms, transparent: p.transparent, depthWrite: p.depthWrite, dispose: function () {} };
    return wrap("ShaderMaterial", m);
  }
  function Points(g, m) {
    rec("new Points(geometry,material)");
    return wrap("Points", { geometry: g, material: m, position: V3(), rotation: Euler() });
  }
  function Scene() { rec("new Scene()"); var ch = []; return wrap("Scene", { children: ch, add: function (o) { ch.push(o); return this; } }); }
  function PerspectiveCamera(fov, aspect, near, far) {
    rec("new PerspectiveCamera(" + [typeof fov, typeof aspect, typeof near, typeof far].join(",") + ")");
    return wrap("PerspectiveCamera", { fov: fov, aspect: aspect, near: near, far: far, position: V3(), updateProjectionMatrix: function () {} });
  }
  var T = { REVISION: "128", WebGLRenderer: WebGLRenderer, BufferGeometry: BufferGeometry, BufferAttribute: BufferAttribute,
    ShaderMaterial: ShaderMaterial, Points: Points, Scene: Scene, PerspectiveCamera: PerspectiveCamera };
  window.THREE = wrap("THREE", T);
})();
