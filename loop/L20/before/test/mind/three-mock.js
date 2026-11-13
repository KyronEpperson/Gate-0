/* Test-only stand-in for THREE (r128 API surface used by fx.js and s5.js). It draws nothing:
   it proves the GL code path runs and calls render each frame, not what WebGL would show. */
(function () {
  var calls = (window.__threeMock = { render: 0, geometries: 0, disposed: 0, materials: 0 });
  function Renderer(opts) {
    this.domElement = (opts && opts.canvas) || document.createElement("canvas");
  }
  Renderer.prototype = {
    setPixelRatio: function () {}, setSize: function (w, h) { this.domElement.width = w; this.domElement.height = h; },
    setClearColor: function () {}, setRenderTarget: function () {}, clear: function () {},
    render: function () { calls.render++; }, dispose: function () {}
  };
  function Attr(arr, n) { this.array = arr; this.itemSize = n; this.needsUpdate = false; }
  Attr.prototype.setUsage = function () { return this; };
  function Geo() { this.attributes = {}; calls.geometries++; }
  Geo.prototype = {
    setAttribute: function (k, a) { this.attributes[k] = a; return this; },
    setDrawRange: function (s, c) { this.drawRange = { start: s, count: c }; },
    dispose: function () { calls.disposed++; }
  };
  function Obj() { this.children = []; this.position = { x: 0, y: 0, z: 0, set: function (x, y, z) { this.x = x; this.y = y; this.z = z; } }; this.rotation = { z: 0 }; }
  Obj.prototype.add = function (o) { this.children.push(o); };
  Obj.prototype.remove = function (o) { var i = this.children.indexOf(o); if (i >= 0) this.children.splice(i, 1); };
  function Cam() { Obj.call(this); } Cam.prototype = Object.create(Obj.prototype); Cam.prototype.updateProjectionMatrix = function () {};
  function Points(g, m) { Obj.call(this); this.geometry = g; this.material = m; } Points.prototype = Object.create(Obj.prototype);
  function Mat(o) { this.uniforms = o.uniforms; this.vertexShader = o.vertexShader; this.fragmentShader = o.fragmentShader; calls.materials++; }
  Mat.prototype.dispose = function () { calls.disposed++; };
  window.THREE = {
    REVISION: "128-mock", WebGLRenderer: Renderer, BufferGeometry: Geo, BufferAttribute: Attr, DynamicDrawUsage: 35048,
    Scene: Obj, PerspectiveCamera: Cam, Points: Points, ShaderMaterial: Mat,
    Color: function (c) { this.value = c; }
  };
})();
