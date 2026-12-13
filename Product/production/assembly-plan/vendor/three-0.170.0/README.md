# three.js 0.170.0

The 3D viewer of the assembly plan, unchanged from the npm package `three@0.170.0`
(https://registry.npmjs.org/three/-/three-0.170.0.tgz, integrity
`sha512-FQK+LEpYc0fBD+J8g6oSEyyNzjp+Q7Ks1C568WWaoMRLW+TkNNWmenWeGgJjV105Gd+p/2ql1ZcjYvNiPZBhuQ==`), MIT
licence in [LICENSE](LICENSE).

| File | Path in the package | SHA-256 |
|---|---|---|
| three.module.min.js | build/three.module.min.js | 08fd7545d13d2c7fb65ab691530a802dafefd638596501854f267d0fb13c39e7 |
| OrbitControls.js | examples/jsm/controls/OrbitControls.js | 80efaadea4f8a636a65fb0bd08bfef62f3d93a0bb94e2e7500f23176c5c07f4e |
| GLTFLoader.js | examples/jsm/loaders/GLTFLoader.js | 45139faddd5aaf48ed2d62203d976e5cbd703db1a592de40527f9f6cf58abd44 |
| BufferGeometryUtils.js | examples/jsm/utils/BufferGeometryUtils.js | c25b7930e570e9ec56173cd3b866ec8d2e10016630db3937efb439daf1cedbf6 |
| LICENSE | LICENSE | 4c40a1ef62450b857c3b2aaf294936304cd552d965fbcd9d32d4c5bcf4ba4454 |

A browser does not load module files from a page opened as `file://`, so
[build_page.py](../../build_page.py) writes `modules.js`, a classic script that carries these four modules as
strings; the page turns them into an import map. In GLTFLoader.js the relative import of
`../utils/BufferGeometryUtils.js` becomes the import map's name for that module.
