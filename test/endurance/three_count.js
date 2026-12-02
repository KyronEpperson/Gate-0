/* L30: appended after loop/L06/three_raster.js when it is served as the Three.js stand-in. Counts objects
   made and disposed for the classes the stand-in implements with dispose(). Test-only. */
(function () {
  "use strict";
  var T = window.THREE;
  if (!T) return;
  var c = (window.__L30three = {});
  ["WebGLRenderer", "BufferGeometry", "ShaderMaterial"].forEach(function (n) {
    var C = T[n];
    if (typeof C !== "function") return;
    c[n] = { made: 0, disposed: 0 };
    T[n] = function () {
      var o = C.apply(this, arguments);
      c[n].made++;
      var d = o.dispose;
      o.dispose = function () { if (!o.__l30d) { o.__l30d = 1; c[n].disposed++; } return d ? d.apply(this, arguments) : undefined; };
      return o;
    };
  });
})();
