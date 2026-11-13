/* API-surface mock of the parts of three.js r128 that s7/s8 (and core fx) call. It renders nothing.
   It exists only to exercise the WebGL code paths (selection, timing, swap, dispose) when no real
   three.js build is available. Every method that is not defined here throws, so a typo shows up.
   window.__threeLog counts constructions, renders and disposals. */
(function () {
  "use strict";
  var log = window.__threeLog = { created: 0, disposed: 0, renders: 0, kinds: {} };
  function V3() { this.x = 0; this.y = 0; this.z = 0; }
  V3.prototype.set = function (x, y, z) { this.x = x; this.y = y; this.z = z; return this; };
  function Obj() {
    this.position = new V3(); this.rotation = new V3(); this.scale = new V3().set(1, 1, 1);
    this.children = []; this.visible = true; this.frustumCulled = true; this.parent = null;
  }
  Obj.prototype.add = function () {
    for (var i = 0; i < arguments.length; i++) { arguments[i].parent = this; this.children.push(arguments[i]); }
    return this;
  };
  Obj.prototype.remove = function (o) { var k = this.children.indexOf(o); if (k >= 0) this.children.splice(k, 1); return this; };
  Obj.prototype.lookAt = function () {};
  function disposable(kind) {
    var C = function (a, b) {
      log.created++; log.kinds[kind] = (log.kinds[kind] || 0) + 1;
      this.params = a; this.extra = b; this.needsUpdate = false;
      if (a && typeof a === "object" && !Array.isArray(a)) for (var k in a) this[k] = a[k];
      if (kind === "ShaderMaterial" && (!a || !a.vertexShader || !a.fragmentShader)) throw new Error("shader source missing");
    };
    C.prototype.dispose = function () { log.disposed++; };
    return C;
  }
  function objKind(kind, check) {
    var C = function (a, b) {
      Obj.call(this);
      if (check) check(a, b);
      this.geometry = a; this.material = b;
      log.kinds[kind] = (log.kinds[kind] || 0) + 1;
    };
    C.prototype = Object.create(Obj.prototype);
    return C;
  }
  function needGeoMat(a, b) {
    if (!a || !a.dispose) throw new Error("geometry missing");
    if (!b || (!b.dispose && !Array.isArray(b))) throw new Error("material missing");
  }
  var BufferGeometry = disposable("BufferGeometry");
  BufferGeometry.prototype.setAttribute = function (n, a) {
    if (!(a instanceof BufferAttribute)) throw new Error("not a BufferAttribute");
    (this.attributes = this.attributes || {})[n] = a; return this;
  };
  BufferGeometry.prototype.setDrawRange = function () {};
  function BufferAttribute(arr, size) {
    if (!(arr instanceof Float32Array)) throw new Error("attribute array must be Float32Array");
    if (arr.length % size) throw new Error("attribute length not a multiple of item size");
    this.array = arr; this.itemSize = size; this.needsUpdate = false;
  }
  var PlaneGeometry = disposable("PlaneGeometry");
  var ExtrudeGeometry = disposable("ExtrudeGeometry");
  ExtrudeGeometry.prototype.translate = function () { return this; };
  function Shape() { this.ops = 0; }
  Shape.prototype.moveTo = Shape.prototype.lineTo = Shape.prototype.quadraticCurveTo = function () { this.ops++; return this; };
  function Color(r, g, b) { this.r = r; this.g = g; this.b = b; }
  var Scene = objKind("Scene");
  var Group = objKind("Group");
  var Camera = function (fov, aspect, near, far) {
    Obj.call(this);
    if (!(aspect > 0) || !(near > 0) || !(far > near)) throw new Error("bad camera params");
    this.fov = fov; this.aspect = aspect;
  };
  Camera.prototype = Object.create(Obj.prototype);
  Camera.prototype.updateProjectionMatrix = function () {};
  var Light = function (c, i) { Obj.call(this); this.intensity = i; };
  Light.prototype = Object.create(Obj.prototype);

  function WebGLRenderer(o) {
    this.domElement = document.createElement("canvas");
    this.domElement.width = 2; this.domElement.height = 2;
  }
  WebGLRenderer.prototype.setPixelRatio = function (r) { if (r > 2) throw new Error("pixel ratio over 2"); this.pr = r; };
  WebGLRenderer.prototype.setClearColor = function () {};
  WebGLRenderer.prototype.setSize = function (w, h) { this.domElement.width = w * (this.pr || 1); this.domElement.height = h * (this.pr || 1); };
  WebGLRenderer.prototype.setRenderTarget = function () {};
  WebGLRenderer.prototype.clear = function () {};
  WebGLRenderer.prototype.render = function (scene, cam) {
    if (!(scene instanceof Scene) || !(cam instanceof Camera)) throw new Error("render needs Scene and Camera");
    // Walk the graph and check every drawable's attribute arrays for NaN (catches maths bugs).
    (function walk(o) {
      if (o.geometry && o.geometry.attributes) {
        var at = o.geometry.attributes;
        for (var k in at) {
          var a = at[k].array;
          for (var i = 0; i < a.length; i += 97) if (a[i] !== a[i]) throw new Error("NaN in attribute " + k);
        }
      }
      o.children.forEach(walk);
    })(scene);
    log.renders++;
  };
  WebGLRenderer.prototype.dispose = function () {};

  window.THREE = {
    REVISION: "128-mock",
    Scene: Scene, Group: Group, PerspectiveCamera: Camera,
    AmbientLight: Light, DirectionalLight: Light,
    WebGLRenderer: WebGLRenderer,
    BufferGeometry: BufferGeometry, BufferAttribute: BufferAttribute,
    PlaneGeometry: PlaneGeometry, ExtrudeGeometry: ExtrudeGeometry, Shape: Shape, Color: Color,
    CanvasTexture: disposable("CanvasTexture"),
    MeshLambertMaterial: disposable("MeshLambertMaterial"),
    MeshBasicMaterial: disposable("MeshBasicMaterial"),
    ShaderMaterial: disposable("ShaderMaterial"),
    SpriteMaterial: disposable("SpriteMaterial"),
    Mesh: objKind("Mesh", needGeoMat),
    Points: objKind("Points", needGeoMat),
    LineSegments: objKind("LineSegments", needGeoMat),
    Sprite: objKind("Sprite", function (m) { if (!m || !m.dispose) throw new Error("sprite material missing"); }),
    LinearFilter: 1006
  };
})();
