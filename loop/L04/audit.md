# L04: Three.js r128 audit

Target: `https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js` (global `THREE`, `THREE.REVISION === "128"`).

Sources: three.js Migration Guide (github.com/mrdoob/three.js/wiki/Migration-Guide; the r109→r110, r117→r118,
r124→r125, r127→r128, r151→r152, r154→r155 and r162→r163 sections were read), release notes r118, r119 and r125
(newreleases.io), a discourse.threejs.org thread on detecting failed compiles. **Not read:** the r128 source itself.
raw.githubusercontent.com, the GitHub API, unpkg and jsdelivr are all blocked or off the allowlist for this
session, and the request to attach the repo was declined. Rows marked *(from memory)* rest on knowledge of the
r128 source and were not checked against it. Where that matters (shader-failure detection), fx.js checks two
independent ways so it works whichever is right.

Legend: OK = present in r128 with this shape. Note = works at r128 but changes in a later release that matters if
the CDN pin is ever bumped.

## A. src/core/fx.js (edited in L04)

The exact members touched were recorded at runtime by the stand-in in `loop/L04/three_stub.js` across 11 cases.
`check.py` fails if any member falls outside this list (see `check_output.txt`).

| Member / shape used | r128 status | Notes |
|---|---|---|
| `THREE.REVISION` | OK (string `"128"`) | New: only read. A different revision logs one `console.info`. |
| `new WebGLRenderer({alpha, antialias, powerPreference})` | OK | `powerPreference` since r9x. Since r118 it tries webgl2 first, then webgl. With no context it **throws** `Error creating WebGL context.`, which is caught and turned into `off3d("WebGL unavailable")`. |
| `renderer.debug.checkShaderErrors` | OK (default `true`) *(from memory)* | Set to true explicitly so `diagnostics` gets filled in. |
| `setPixelRatio(n)`, `setClearColor(hex, alpha)`, `setSize(w, h)` | OK | |
| `domElement` + `webglcontextlost` / `webglcontextrestored` listeners | OK | r128 calls `preventDefault` on loss and rebuilds on restore. fx.js stays 2D after either. |
| `setRenderTarget(null)`, `render(scene, camera)`, `clear()`, `dispose()` | OK | `setRenderTarget` since r102. While the context is lost, `render` returns early without throwing *(from memory)*. |
| `compile(scene, camera)` | OK | Used only when an upgrade happens during a lease (not exercised). |
| `getContext()` → `isContextLost()`, `getProgramParameter(p, LINK_STATUS)` | OK (raw WebGL) | |
| `renderer.info.programs[i].diagnostics.runnable`, `.program` | OK *(from memory)* | `info.programs` is the program cache. With `checkShaderErrors` on, a failed link logs `console.error("THREE.WebGLProgram: shader error ...")` and **does not throw**. That is why fx.js now checks after the first render. `debug.onShaderError` does not exist at r128 (it came much later) and is not used. |
| `new BufferGeometry()`, `.setAttribute(name, attr)` | OK | `addAttribute` was renamed to `setAttribute` at r110. `addAttribute` is only a deprecated alias at r128, so `setAttribute` is right. |
| `new BufferAttribute(Float32Array, 3 or 1)` | OK | |
| `new ShaderMaterial({uniforms, vertexShader, fragmentShader, transparent, depthWrite})` | OK | Became an ES6 class at r128 (Migration Guide r127→r128). That only matters for ES5 subclassing, which the app does not do. |
| Shader: built-ins `position`, `modelViewMatrix`, `projectionMatrix` | OK | Declared by ShaderMaterial's own prefix, and not redeclared here. |
| Shader: `attribute vec3 color` | **Changed → `aColor`** | r128 declares `color` itself when `vertexColors` is set (`USE_COLOR`) *(from memory)*. It works as written today, but it collides as soon as someone sets that flag. Renamed to match s7/s8. |
| Shader: `size`, `phase` attributes. `uTime`, `uDpr`, `uStill` uniforms | OK | No clash with prefix names. |
| GLSL `gl_FragColor`, `gl_PointCoord`, `gl_PointSize`, `attribute`, `varying` | OK | On WebGL2 (r118+), a non-raw ShaderMaterial gets automatic GLSL1→3 defines (`#version 300 es`, `gl_FragColor`→`pc_fragColor`) *(from memory)*. `glslVersion` exists since r120 and is not needed. |
| `new Points(geo, mat)`, `.rotation.z`, `.position.z` | OK | |
| `new Scene()`, `.add()` | OK | |
| `new PerspectiveCamera(fov, aspect, near, far)`, `.aspect`, `.updateProjectionMatrix()`, `.position.x/.y/.set()` | OK | |
| Not used: `outputEncoding`/`sRGBEncoding`, `capabilities`, `info.render`, `Geometry`, `PointsMaterial` | n/a | `outputColorSpace`/`SRGBColorSpace` arrived at r152. `Geometry` left core at r125. Do not add any of these. |

## B. Other screens (findings for their owners; not edited)

| File | Member / shape | r128 status | Finding |
|---|---|---|---|
| s5 | `new WebGLRenderer({canvas, alpha, antialias, premultipliedAlpha})`, `setSize(w, h, false)`, `dispose()` | OK | **Finding s5-1:** this fallback runs when `cv.gl` is false. It builds a second renderer, which breaks the one-renderer rule. The fx canvas already holds a 2D context, so the constructor throws, s5 catches it and logs `console.warn`. Suggest using 2D straight away when `cv.gl` is false. |
| s5 | `BufferAttribute.setUsage(DynamicDrawUsage)` | OK (r110+) | It is guarded with `if (a.setUsage)`, which is fine. |
| s5 | `BufferGeometry.setAttribute`, `.setDrawRange(0, n)`, `attr.needsUpdate` | OK | |
| s5 | `new Color("#F4C95D")` (from `getComputedStyle(...).trim()`) | OK | `setStyle` takes hex. Without `trim()` a leading space would give white. It is trimmed, so OK. |
| s5 | `ShaderMaterial` + `Points` + `PerspectiveCamera` + `Scene`, `frustumCulled = false` | OK | |
| s5 | `canvas.render(scene, camera)`: return value ignored | n/a | **Finding s5-2:** since L04, `render()` returns `false` after any 3D failure, including mid-effect. s5 ignores it, so the gold dust would just stop drawing. Suggest switching to the 2D effect when it returns false (s7 and s8 already do). |
| s7 | `PerspectiveCamera`, `camera.lookAt(x, y, z)`, `Scene`, `Group`, `Mesh` | OK | |
| s7 | `AmbientLight(color, 0.7)`, `DirectionalLight(color, 0.36)`, `MeshLambertMaterial({map, alphaTest})` | OK, Note | At r128 the light units are the legacy ones (`physicallyCorrectLights` false by default), so 0.7 + 0.36·cos ≈ 1.0 face-on holds. It breaks from r155 (`useLegacyLights` false). |
| s7 | `CanvasTexture`, `minFilter/magFilter = LinearFilter`, `generateMipmaps = false`, `needsUpdate` | OK, Note | r128 does no sRGB conversion by default (`outputEncoding = LinearEncoding`, texture `encoding = LinearEncoding`), so the faces show their authored colours. At r152+ they would need `colorSpace = SRGBColorSpace`. |
| s7 | `PlaneGeometry(w, h)`, `Shape` + `moveTo/lineTo/quadraticCurveTo`, `ExtrudeGeometry(shape, {depth, bevelEnabled, curveSegments})`, `geo.translate` | OK | Both are BufferGeometry since r125. `depth` replaced `amount` at r93. |
| s7 | `Mesh(extrudeGeo, [capMat, edgeMat])` | OK | Groups: 0 = caps, 1 = sides *(from memory)*, so the caps are hidden and the sides use cream. |
| s7 | `MeshBasicMaterial({visible: false})`, `ShaderMaterial` points (`aColor`, `aAlpha`, `aSize`, `uDpr`), `discard` | OK | |
| s7 | `THREEref \|\| window.THREE` | n/a | It goes around `fx.three()`, which resolves null once 3D is off. It is still safe because `fx.canvas("gl").gl` is false and s7 falls back to the CSS flip. A shader failure in the card now makes `render()` return false, which s7 already turns into the CSS flip. |
| s8 | `Scene`, `PerspectiveCamera(FOV, W/H, 0.1, 400)`, `lookAt` | OK | |
| s8 | `ShaderMaterial({depthTest:false, depthWrite:false, transparent})` with `Points` and `LineSegments` | OK | |
| s8 | `CanvasTexture` → `SpriteMaterial({map, transparent, depthWrite, depthTest})` → `Sprite`, `.scale.set`, `.opacity` | OK, Note | Same colour note as s7. |
| s8 | `geo.attributes.X.needsUpdate`, `frustumCulled`, `dispose()` | OK | |
| s8 | Direct lease `fx.canvas("gl", {direct:true})` | n/a | Since L04: if 3D fails during the lease, `render()` returns false (s8 already drops to 2D), and on release the canvas is removed rather than handed back to the starfield. |

No file uses `outputEncoding`, `sRGBEncoding`, `capabilities`, `info.render`/`info.memory`, `Geometry`, `Face3`,
`addAttribute` or `setDynamic`.
