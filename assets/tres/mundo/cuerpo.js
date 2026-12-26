// Cuerpo: ropa y manos de una sola pieza. La forma se describe como volúmenes que se funden (campo de distancia), se convierte en
// malla y se cuelga de los huesos, así el codo, el hombro y la rodilla se doblan sin que se abra la tela.
import * as THREE from 'three';
import { lim, suave, entre } from './base.js';

const une = (a, b, k) => { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * .25; };
export function hueso(p, a, b, ra, rb) {  // cápsula que cambia de grueso
  const x = b[0] - a[0], y = b[1] - a[1], z = b[2] - a[2], u = p[0] - a[0], v = p[1] - a[1], w = p[2] - a[2], k = lim((u * x + v * y + w * z) / (x * x + y * y + z * z));
  return Math.hypot(u - x * k, v - y * k, w - z * k) - entre(ra, rb, k);
}
export function perfil(lista, y) {  // radio según la altura, suave entre puntos
  if (y <= lista[0][0]) return lista[0][1]; for (let i = 1; i < lista.length; i++) if (y <= lista[i][0]) return entre(lista[i - 1][1], lista[i][1], suave((y - lista[i - 1][0]) / (lista[i][0] - lista[i - 1][0])) * .5 + .5 * (y - lista[i - 1][0]) / (lista[i][0] - lista[i - 1][0])); return lista[lista.length - 1][1];
}
export function mallar(f, min, max, paso) {  // surface nets
  const n = [0, 1, 2].map(i => Math.ceil((max[i] - min[i]) / paso) + 1), [nx, ny, nz] = n, val = new Float32Array(nx * ny * nz), p = [0, 0, 0], id = (i, j, k) => i + nx * (j + ny * k);
  for (let k = 0; k < nz; k++) for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { p[0] = min[0] + i * paso; p[1] = min[1] + j * paso; p[2] = min[2] + k * paso; val[id(i, j, k)] = f(p); }
  const cel = new Int32Array(nx * ny * nz).fill(-1), pos = [], ix = [], E = [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]];
  for (let k = 0; k < nz - 1; k++) for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) { const c = []; let m = 0; for (let q = 0; q < 8; q++) { const v = val[id(i + (q & 1), j + (q >> 1 & 1), k + (q >> 2))]; c.push(v); if (v < 0) m++; } if (!m || m === 8) continue; let x = 0, y = 0, z = 0, s = 0;
    for (const [a, b] of E) if (c[a] < 0 !== c[b] < 0) { const t = c[a] / (c[a] - c[b]); x += entre(a & 1, b & 1, t); y += entre(a >> 1 & 1, b >> 1 & 1, t); z += entre(a >> 2, b >> 2, t); s++; } cel[id(i, j, k)] = pos.length / 3; pos.push(min[0] + (i + x / s) * paso, min[1] + (j + y / s) * paso, min[2] + (k + z / s) * paso); }
  const cara = (a, b, c, d, r) => { if (a < 0 || b < 0 || c < 0 || d < 0) return; r ? ix.push(a, c, b, a, d, c) : ix.push(a, b, c, a, c, d); };
  for (let k = 1; k < nz - 1; k++) for (let j = 1; j < ny - 1; j++) for (let i = 1; i < nx - 1; i++) { const v = val[id(i, j, k)] < 0; if (v !== val[id(i + 1, j, k)] < 0) cara(cel[id(i, j - 1, k - 1)], cel[id(i, j, k - 1)], cel[id(i, j, k)], cel[id(i, j - 1, k)], !v); if (v !== val[id(i, j + 1, k)] < 0) cara(cel[id(i - 1, j, k - 1)], cel[id(i - 1, j, k)], cel[id(i, j, k)], cel[id(i, j, k - 1)], !v); if (v !== val[id(i, j, k + 1)] < 0) cara(cel[id(i - 1, j - 1, k)], cel[id(i, j - 1, k)], cel[id(i, j, k)], cel[id(i - 1, j, k)], !v); }
  const g = new THREE.BufferGeometry(), no = new Float32Array(pos.length), e = paso * .5; for (let i = 0; i < pos.length; i += 3) { const q = [pos[i], pos[i + 1], pos[i + 2]], d = [0, 1, 2].map(a => { const o = q[a]; q[a] = o + e; const u = f(q); q[a] = o - e; const w = f(q); q[a] = o; return u - w; }), l = Math.hypot(...d) || 1; for (let a = 0; a < 3; a++) no[i + a] = d[a] / l; }
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(no, 3)); g.setIndex(ix); return g;
}
export function vestir(geo, huesos, pesos, material, raiz) {  // pesos(p) -> [[hueso, peso], ...]
  const n = geo.attributes.position.count, I = new Uint16Array(n * 4), W = new Float32Array(n * 4), P = geo.attributes.position;
  for (let i = 0; i < n; i++) { const l = pesos([P.getX(i), P.getY(i), P.getZ(i)]).filter(x => x[1] > .001).sort((a, b) => b[1] - a[1]).slice(0, 4), s = l.reduce((a, b) => a + b[1], 0) || 1; l.forEach(([h, w], j) => { I[i * 4 + j] = h; W[i * 4 + j] = w / s; }); }
  geo.setAttribute('skinIndex', new THREE.BufferAttribute(I, 4)); geo.setAttribute('skinWeight', new THREE.BufferAttribute(W, 4));
  const m = new THREE.SkinnedMesh(geo, material); m.castShadow = m.receiveShadow = true; m.frustumCulled = false; raiz.add(m); raiz.updateMatrixWorld(true); m.bind(new THREE.Skeleton(huesos)); return m;
}
export { une };
const manos = new Map(); export function mano(s) {  // palma, cuatro dedos apenas curvos y pulgar
  if (manos.has(s)) return manos.get(s); const D = [[-.024, .058, .0085], [-.008, .066, .009], [.009, .062, .0088], [.024, .050, .0078]];
  const f = p => { let d = hueso(p, [0, .012, 0], [0, -.018, 0], .021, .021); d = une(d, hueso([p[0] * 1.9, p[1], p[2]], [0, -.020, -.016], [0, -.044, -.014], .021, .019), .02); d = une(d, hueso([p[0] * 1.9, p[1], p[2]], [0, -.020, .014], [0, -.044, .012], .021, .019), .02);
    for (const [z, l, r] of D) { const a = [0, -.056, z * .95], b = [-s * .006, -.056 - l * .5, z * 1.08], c = [-s * .020, -.056 - l * .94, z * 1.05]; d = une(d, Math.min(hueso(p, a, b, r, r * .95), hueso(p, b, c, r * .95, r * .78)), .008); }
    return une(d, Math.min(hueso(p, [0, -.018, .024], [-s * .010, -.046, .043], .0125, .0105), hueso(p, [-s * .010, -.046, .043], [-s * .014, -.070, .046], .0105, .0085)), .014); };
  const g = mallar(f, [-.06, -.135, -.05], [.06, .045, .07], .0042); manos.set(s, g); return g;
}
