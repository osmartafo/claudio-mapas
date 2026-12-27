// Gente: figuras articuladas hechas con código, con peso y respiración. Cada postura es una lista de ángulos y las acciones las
// mezclan en el tiempo. Todo sale directo del segundo t, sin guardar estado: un cuadro suelto se ve igual que en la toma.
import * as THREE from 'three';
import { mat, lim, suave, entre, azar } from './base.js';
import { une, hueso as capsula, perfil, mallar, vestir, mano } from './cuerpo.js';

const PI = Math.PI;
const H = { cadera: 0.9, muslo: 0.43, pierna: 0.41, brazo: 0.27, ante: 0.25, hombro: 0.44 };

function cabeza(o, piel) {
  const g = new THREE.Group(), r = 0.118;
  const c = new THREE.SphereGeometry(r, 36, 28), p = c.attributes.position;
  for (let i = 0; i < p.count; i++) {
    let x = p.getX(i) / r, y = p.getY(i) / r, z = p.getZ(i) / r;
    const baja = lim(-y);                                       // mandíbula: se angosta y se adelanta un poco la barba
    x *= 0.9 * (1 - (o.hombre ? 0.26 : 0.38) * baja * baja); z *= 1 - 0.12 * baja; z += 0.10 * baja * lim(z * 2 + 0.4);
    y *= y < 0 ? 1.16 : 1.06;
    p.setXYZ(i, x * r, y * r, z * r);
  }
  c.computeVertexNormals(); g.add(new THREE.Mesh(c, piel));
  const nariz = new THREE.Mesh(new THREE.SphereGeometry(0.016, 12, 10), piel); nariz.scale.set(0.8, 1.25, 1.1); nariz.position.set(0, -0.022, 0.119); g.add(nariz);
  for (const s of [-1, 1]) { const or = new THREE.Mesh(new THREE.SphereGeometry(0.024, 12, 10), piel); or.scale.set(0.45, 1.1, 0.75); or.position.set(s * 0.105, -0.012, -0.004); g.add(or); }
  // ojos: párpado que baja, iris oscuro y un brillo que los vuelve vivos
  const blanco = mat(o.raro ? '#B9BDB8' : '#EFE9E4', { rim: 0 }), iris = mat(o.raro ? '#0A0808' : '#2A1B14', { rim: 0 }), pelo = mat(o.pelo, { rim: 0.25 }), brillo = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const ojos = [];
  for (const s of [-1, 1]) {
    const e = new THREE.Group(); e.position.set(s * 0.043, 0.012, 0.0985); e.rotation.y = s * 0.33;
    const b = new THREE.Mesh(new THREE.SphereGeometry(0.0205, 18, 14), blanco); b.scale.set(1.05, 0.86, 0.42);
    const ir = new THREE.Group(), i1 = new THREE.Mesh(new THREE.SphereGeometry(0.0125, 14, 12), iris); i1.scale.z = 0.34; i1.position.z = 0.0068;
    const br = new THREE.Mesh(new THREE.SphereGeometry(0.0032, 8, 6), brillo); br.position.set(0.004, 0.005, 0.0116); ir.add(i1, br);
    const parpado = new THREE.Mesh(new THREE.SphereGeometry(0.0222, 18, 10, 0, PI * 2, 0, PI * 0.5), piel); parpado.scale.set(1.08, 0.92, 0.55);
    const pest = new THREE.Mesh(new THREE.TorusGeometry(0.0212, 0.0021, 6, 16, PI), mat('#1A100C', { rim: 0 })); pest.scale.set(1.08, 0.5, 1); pest.position.z = 0.0085;
    const tapa = new THREE.Group(); tapa.add(parpado, pest);
    const ceja = new THREE.Mesh(new THREE.CapsuleGeometry(0.0042, 0.028, 4, 8), pelo); ceja.rotation.z = PI / 2 - s * 0.12; ceja.position.set(0, 0.036, 0.004);
    if (o.raro) { const h = new THREE.Mesh(new THREE.SphereGeometry(0.021, 18, 14), mat('#' + new THREE.Color(o.piel).multiplyScalar(0.34).getHexString(), { rim: 0 })); h.scale.set(1.42, 1.32, 0.36); h.position.set(0, -0.002, -0.0015); e.add(h); }
    e.add(b, ir, tapa, ceja); g.add(e); ojos.push({ ir, tapa, ceja, pest, s });
  }
  const labio = mat(o.hombre ? '#8C5348' : '#A8483F', { rim: 0 });
  const boca = new THREE.Mesh(new THREE.TorusGeometry(0.026, 0.0052, 8, 18, PI * 0.72), labio); boca.position.set(0, -0.066, 0.103); g.add(boca);
  const dentro = new THREE.Mesh(new THREE.SphereGeometry(0.014, 14, 10), mat('#3A1512', { rim: 0 })); dentro.position.set(0, -0.063, 0.1055); dentro.scale.set(1, 0.01, 0.35); g.add(dentro);
  if (o.barba) { const b = c.clone(), q = b.attributes.position; for (let i = 0; i < q.count; i++) { const X = q.getX(i) / r, y = q.getY(i) / r, z = q.getZ(i) / r, bajo = lim((-0.36 - 0.10 * lim(z) + 0.42 * Math.abs(X) - y) * 6), boca = Math.exp(-((X * X) / 0.05 + ((y + 0.60) ** 2) / 0.010)) * lim(z * 3), k = bajo * lim((z + 0.30) * 5) * (1 - boca), f = entre(0.95, 1.018, suave(k)); q.setXYZ(i, q.getX(i) * f, q.getY(i) * f, q.getZ(i) * f); } b.computeVertexNormals(); const m = new THREE.Color(o.pelo).lerp(new THREE.Color(o.piel), 0.38); g.add(new THREE.Mesh(b, mat('#' + m.getHexString(), { rim: 0.12 }))); }
  // pelo: un casco con línea de nacimiento (lo que cae sobre la cara se esconde bajo la piel) y volumen según el corte
  const casco = new THREE.SphereGeometry(r, 48, 36), q = casco.attributes.position;
  for (let i = 0; i < q.count; i++) {
    const x = q.getX(i) / r, y = q.getY(i) / r, z = q.getZ(i) / r;
    const at = lim(-z + 0.45), lado = lim((Math.abs(x) - 0.55) * 3);
    const linea = o.corte === 'corto' ? 0.56 - 0.42 * lado - 0.95 * at + 0.05 * Math.sin(x * 9 + 1) : 0.52 + 0.24 * x * (o.raya || 1) - 0.30 * lado - 1.05 * lim(-z + 0.62);
    const ang = Math.atan2(z, x), k = suave((y - linea) * (o.corte === 'corto' ? 3.4 : 5) + 0.5), mecha = (o.corte === 'corto' ? 0.016 * Math.sin(x * 26 + z * 5) * lim(y * 2) : 0.012 * Math.sin(ang * 23 + y * 5)) + (o.corte === 'rizado' ? 0.05 * Math.sin(x * 19) * Math.sin(y * 17 + z * 13) : 0);
    const alto = (o.corte === 'corto' ? 1.03 + 0.13 * lim(y * 1.6 - 0.35) * (0.6 + 0.6 * lim(z + 0.5)) : o.corte === 'rizado' ? 1.32 : 1.10) + mecha, f = entre(0.88, alto, k);
    q.setXYZ(i, x * r * f * 0.95, y * r * f * 1.05, z * r * f * 1.02);
  }
  casco.computeVertexNormals(); if (o.corte !== 'calvo') g.add(new THREE.Mesh(casco, pelo));
  const cola = new THREE.Group(); g.add(cola);
  if (o.corte === 'largo') {
    const m = new THREE.CylinderGeometry(0.100, 0.075, 0.34, 36, 14, true, PI * 0.42, PI * 1.16), w = m.attributes.position;
    for (let i = 0; i < w.count; i++) { const y = w.getY(i), a = Math.atan2(w.getX(i), w.getZ(i)), onda = 1.14 + 0.05 * Math.sin(a * 21) + 0.07 * Math.sin(y * 22 + a * 2); w.setXYZ(i, w.getX(i) * onda, y, w.getZ(i) * onda * 0.92); }
    m.computeVertexNormals(); const pl = mat(o.pelo, { rim: 0.3 }).clone(); pl.side = THREE.DoubleSide; pl.onBeforeCompile = mat(o.pelo, { rim: 0.3 }).onBeforeCompile;
    const k = new THREE.Mesh(m, pl); k.position.set(0, -0.155, -0.012); cola.add(k);
  } else if (o.corte === 'chongo') {
    const k = new THREE.Mesh(new THREE.SphereGeometry(0.056, 20, 16), pelo); k.position.set(0, 0.112, -0.085); k.scale.set(1.1, 0.95, 1); cola.add(k);
  }
  if (o.lentes) {  // armazón delgado: dos aros, puente y patitas hasta la oreja
    const m = mat('#1C1714', { rim: 0.4 }), tubo = (a, b) => { const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), k = new THREE.Mesh(new THREE.CylinderGeometry(0.0021, 0.0021, A.distanceTo(B), 6), m); k.position.copy(A).lerp(B, 0.5); k.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), B.sub(A).normalize()); g.add(k); };
    for (const s of [-1, 1]) { const a = new THREE.Mesh(new THREE.TorusGeometry(0.0300, 0.0025, 8, 32), m); a.scale.y = 0.86; a.position.set(s * 0.043, 0.008, 0.123); a.rotation.y = s * 0.22; g.add(a); tubo([s * 0.072, 0.014, 0.115], [s * 0.108, 0.006, 0.002]); }
    tubo([-0.014, 0.012, 0.1285], [0.014, 0.012, 0.1285]);
  }
  if (o.edad === 'mayor') {  // surcos suaves junto a la boca y bajo los ojos
    const m = mat('#' + new THREE.Color(o.piel).multiplyScalar(0.62).getHexString(), { rim: 0 });
    for (const s of [-1, 1]) { const c = new THREE.CatmullRomCurve3([[0.026, -0.030, 0.1115], [0.041, -0.050, 0.1005], [0.044, -0.072, 0.0890]].map(q => new THREE.Vector3(s * q[0], q[1], q[2]))); g.add(new THREE.Mesh(new THREE.TubeGeometry(c, 12, 0.0014, 6), m)); }
  }
  g.traverse(n => { if (n.isMesh) n.castShadow = true; });
  return { g, ojos, boca, dentro, cola };
}

const cortes = new Map();
export function crearPersona(o) {
  o = Object.assign({ hombre: false, piel: '#C98F6B', pelo: '#20130E', corte: 'largo', arriba: '#B5533C', abajo: '#2B3550', zapato: '#E8E2D8', alto: 1 }, o);
  const piel = mat(o.piel, { rim: 0.35 }), tela = mat(o.arriba, { rim: 0.55 }), panta = mat(o.abajo, { rim: 0.4 }), zap = mat(o.zapato, { rim: 0.2 });
  const h = o.hombre, gr = o.cuerpo || 1, gm = 1 + (gr - 1) * 0.55, raiz = new THREE.Group(), caderas = new THREE.Group(), torso = new THREE.Group(), cuello = new THREE.Group(); raiz.add(caderas);
  const M = (g, m) => { const k = new THREE.Mesh(g, m); k.castShadow = true; return k; };
  torso.position.y = 0.05; caderas.add(torso); caderas.position.y = H.cadera;
  const HB = [h ? 0.160 : 0.138, H.hombro - 0.060], brazos = [], piernas = [], ABRE = 0.85, SEP = 0.10;
  const reg = M(new THREE.SphereGeometry(0.1, 20, 14), panta); reg.scale.set(1.2 * gr, 0.8, 0.80 * gr); reg.position.set(0, -0.060, 0.012); caderas.add(reg);
  cuello.position.set(0, 0.462, 0.004); torso.add(cuello);
  const ck = M(new THREE.CylinderGeometry(h ? 0.049 : 0.040, h ? 0.058 : 0.050, 0.15, 18), piel); ck.position.y = 0.028; cuello.add(ck);
  const cab = cabeza(o, piel); cab.g.position.set(0, 0.178, 0.018); const giraCab = new THREE.Group(); giraCab.add(cab.g); cuello.add(giraCab);
  for (const s of [-1, 1]) {
    const a = new THREE.Group(), codo = new THREE.Group(), mun = new THREE.Group(); a.position.set(s * HB[0], HB[1], 0); a.rotation.order = 'YZX'; codo.rotation.order = 'YXZ'; torso.add(a); codo.position.y = -H.brazo; a.add(codo); mun.position.y = -H.ante; codo.add(mun);
    mun.add(M(mano(s), piel)); a.rotation.z = s * ABRE; brazos.push({ a, codo, mun });
    const l = new THREE.Group(), rod = new THREE.Group(), pie = new THREE.Group(); l.position.set(s * 0.080, -0.03, 0); l.rotation.order = 'ZYX'; caderas.add(l); rod.position.y = -H.muslo; l.add(rod); pie.position.y = -H.pierna; rod.add(pie); l.rotation.z = s * SEP;
    const zg = mallar(p => Math.max(-(p[1] + 0.036), une(capsula([p[0], p[1] * 1.12, p[2]], [0, -0.004, -0.022], [0, -0.012, 0.105], 0.044, 0.035), capsula(p, [0, 0.05, -0.012], [0, 0.0, -0.01], 0.043, 0.045), 0.04)), [-0.07, -0.05, -0.09], [0.07, 0.08, 0.17], 0.0075); pie.add(M(zg, zap));
    const su = M(new THREE.CapsuleGeometry(0.043, 0.115, 4, 16).rotateX(PI / 2).scale(1, 0.32, 1), mat('#2A2624', { rim: 0 })); su.position.set(0, -0.036, 0.040); pie.add(su); piernas.push({ l, rod, pie });
  }
  // la ropa: suéter que cae sobre la cadera y pantalón, cada uno de una pieza
  const T0 = H.cadera + 0.05, PT = h ? [[-0.10, 0.172], [-0.04, 0.170], [0.10, 0.150], [0.22, 0.158], [0.33, 0.172], [0.39, 0.160], [0.43, 0.118], [0.465, 0.070], [0.50, 0.060]] : [[-0.12, 0.184], [-0.05, 0.176], [0.07, 0.137], [0.14, 0.126], [0.26, 0.146], [0.34, 0.144], [0.39, 0.128], [0.43, 0.090], [0.46, 0.058], [0.49, 0.050]]; for (const q of PT) q[1] *= entre(gr, 1, suave((q[0] - 0.26) / 0.16));
  const br = s => { const A = [s * HB[0], T0 + HB[1], 0], d = [s * Math.sin(ABRE), -Math.cos(ABRE), 0], q = l => [A[0] + d[0] * l, A[1] + d[1] * l, 0]; return { A, d, C: q(H.brazo), M: q(H.brazo + H.ante - 0.035) }; }, BR = [br(-1), br(1)], rb = (h ? [0.055, 0.047, 0.037] : [0.049, 0.040, 0.032]).map(r => r * gm);
  const fs = p => { const y = p[1] - T0, busto = h ? 0 : 0.020 * Math.exp(-((y - 0.265) ** 2) / 0.0042) * lim(p[2] * 12), R = perfil(PT, y) + 0.0016 * Math.sin(y * 62 + p[0] * 24 + p[2] * 15) * suave((0.14 - y) * 6); let d = (Math.hypot(p[0], (p[2] - busto) / ((h ? 0.70 : 0.74) + 0.09 * suave((0.10 - y) * 7))) - R) * 0.82; d = Math.max(d, -y - (h ? 0.10 : 0.12), y - 0.482);
    for (const b of BR) { const e = Math.hypot(p[0] - b.C[0], p[1] - b.C[1], p[2]), k = 0.0017 * Math.sin((p[0] * b.d[0] + p[1] * b.d[1]) * 95 + p[2] * 40) * Math.exp(-e * e / 0.006); d = une(d, une(capsula(p, b.A, b.C, rb[0], rb[1]), capsula(p, b.C, b.M, rb[1], rb[2]), 0.02) + k, 0.055); } return d; };
  const LG = [-1, 1].map(s => { const A = [s * 0.080, H.cadera - 0.03, 0], d = [s * Math.sin(SEP), -Math.cos(SEP), 0], q = l => [A[0] + d[0] * l, A[1] + d[1] * l, 0]; return { A, d, C: q(H.muslo), M: q(H.muslo + H.pierna - 0.045) }; }), ancho = o.falda ? 1.25 : 1;
  const fp = p => { const y = p[1] - H.cadera; let d = (Math.hypot(p[0], p[2] / 0.76) - gr * perfil([[-0.12, 0.10], [-0.03, h ? 0.142 : 0.152], [0.03, h ? 0.128 : 0.126], [0.06, 0.108]], y)) * 0.82; d = Math.max(d, y - 0.050, -y - 0.10); for (const b of LG) { const k = 0.0020 * Math.sin(p[1] * 70 + p[0] * 45 + p[2] * 30) * (Math.exp(-((p[1] - 0.47) ** 2) / 0.004) + suave((0.22 - p[1]) * 9)); d = une(d, une(capsula(p, b.A, b.C, (h ? 0.079 : 0.081) * gm, 0.057 * ancho * gm), capsula(p, b.C, b.M, 0.057 * ancho * gm, (h ? 0.050 : 0.043) * ancho), 0.03) + k, 0.030); } return d; };
  const proy = (p, b) => { const u = [p[0] - b.A[0], p[1] - b.A[1], p[2]], a = u[0] * b.d[0] + u[1] * b.d[1]; return [a, Math.hypot(u[0] - a * b.d[0], u[1] - a * b.d[1], u[2])]; };
  const HU = [caderas, torso, brazos[0].a, brazos[0].codo, brazos[1].a, brazos[1].codo, piernas[0].l, piernas[0].rod, piernas[1].l, piernas[1].rod];
  const ps = p => { const y = p[1] - T0, i = p[0] < 0 ? 0 : 1, [a, r] = proy(p, BR[i]), w = suave((a + 0.045) / 0.11) * (1 - suave((r - rb[0] * 1.15) / (rb[0] * 1.0))), c = suave((a - H.brazo + 0.05) / 0.10) * w, cd = (1 - suave((y + 0.03) / 0.14)) * (1 - w); return [[1, (1 - w) - cd], [0, cd], [2 + i * 2, w - c], [3 + i * 2, c]]; };
  const pp = p => { const D = suave((p[0] + 0.018) / 0.036), r = []; let resto = 1; LG.forEach((b, i) => { const lado = i ? D : 1 - D, [a] = proy(p, b), w = suave((a + 0.05) / 0.15) * lado, k = suave((a - H.muslo + 0.055) / 0.11) * w; resto -= w; r.push([6 + i * 2, w - k], [7 + i * 2, k]); }); return [[0, Math.max(0, resto)], ...r]; };
  const clave = JSON.stringify([!!h, !!o.falda, gr]); if (!cortes.has(clave)) cortes.set(clave, [mallar(fs, [-0.66, 0.78, -0.17 * gr], [0.66, 1.46, 0.19 * gr], 0.0125), mallar(fp, [-0.26 * gr, 0.05, -0.16 * gr], [0.26 * gr, 1.05, 0.16 * gr], 0.0125)]);
  const [gs, gp] = cortes.get(clave).map(g => g.clone()); vestir(gs, HU, ps, tela, raiz); vestir(gp, HU, pp, panta, raiz);
  const cuelloRopa = M(new THREE.TorusGeometry(h ? 0.062 : 0.053, 0.013, 10, 26), tela); cuelloRopa.rotation.x = PI / 2 + 0.10; cuelloRopa.scale.y = 0.9; cuelloRopa.position.set(0, 0.478, 0.004); torso.add(cuelloRopa);
  if (o.capucha && !o.bufanda) { const c = M(new THREE.TorusGeometry(0.078, 0.030, 12, 28), tela); c.scale.set(1.05, 1.0, 1.15); c.rotation.x = PI / 2 + 0.42; c.position.set(0, 0.452, -0.028); torso.add(c); }
  if (o.bufanda) { const m = mat(o.bufanda, { rim: 0.5, ruido: 0.15 }); for (const [y, r] of [[0.478, 0.074], [0.505, 0.066]]) { const b = M(new THREE.TorusGeometry(r, 0.026, 12, 28), m); b.rotation.set(PI / 2 + 0.16, 0.05, 0); b.position.y = y; torso.add(b); } const c = M(new THREE.CapsuleGeometry(0.030, 0.22, 4, 12), m); c.scale.z = 0.42; c.position.set(0.048, 0.35, 0.118); c.rotation.x = -0.05; torso.add(c); }
  raiz.scale.setScalar(o.alto);
  const cel = new THREE.Group(); { const c = M(new THREE.BoxGeometry(0.070, 0.145, 0.009), mat('#14161B', { rim: 0.5 })); const p = new THREE.Mesh(new THREE.PlaneGeometry(0.062, 0.134), new THREE.MeshBasicMaterial({ color: '#BFD8FF' })); p.position.z = 0.0052; cel.add(c, p); cel.userData.p = p; cel.position.set(0, -0.085, 0.03); cel.rotation.set(-2.5, 0, 0); cel.visible = false; brazos[1].mun.add(cel); }
  const semilla = o.semilla || (h ? 3.7 : 1.3);

  function poner(e, t, ex = {}) {  // e: ángulos; ex: { animo, habla, mira:[lado, alto] }
    const P = k => e[k] || 0, resp = Math.sin(t * 1.55 + semilla);
    caderas.position.set(0, (e.alto ?? H.cadera) + 0.002 * resp, P('ade'));
    caderas.rotation.set(P('cx'), P('cy'), P('cz'));
    torso.rotation.set(P('tx') + 0.012 * resp, P('ty') + 0.02 * Math.sin(t * 0.43 + semilla), P('tz') + 0.01 * Math.sin(t * 0.7 + semilla * 2));
    torso.scale.set(1 + 0.006 * resp, 1, 1 + 0.016 * resp);
    giraCab.rotation.order = 'YXZ'; giraCab.rotation.set(P('nx') + 0.02 * Math.sin(t * 0.9 + semilla), P('ny') + 0.035 * Math.sin(t * 0.51 + semilla * 3), P('nz') + 0.015 * Math.sin(t * 0.63));
    cab.cola.rotation.x = -P('nx') * 0.35 - P('tx') * 0.5 + 0.02 * Math.sin(t * 1.9); 
    ['I', 'D'].forEach((l, i) => {
      const s = i ? 1 : -1, b = brazos[i], q = piernas[i];
      b.a.rotation.set(P('b' + l) + 0.012 * resp, s * P('by' + l), s * (P('bz' + l) + 0.10)); b.codo.rotation.set(-(P('c' + l) + 0.12), s * P('g' + l), 0); b.mun.rotation.set(P('m' + l), 0, 0);
      q.l.rotation.set(P('p' + l), s * P('py' + l), s * P('pz' + l)); q.rod.rotation.x = P('r' + l);
      q.pie.rotation.x = e['f' + l] ?? -(P('p' + l) + P('r' + l) + P('cx'));
    });
    // cara: parpadeo irregular, cejas y boca según el ánimo, y la boca se mueve al hablar
    const an = ex.animo ?? 0, blk = [0, 1, 2].some(k => { const c = Math.floor(t / 2.7) + k - 1, m = (c + azar(c + semilla * 9)) * 2.7; return Math.abs(t - m) < 0.07; });
    const mie = o.raro ? 0 : ex.miedo ?? 0, cierre = o.raro ? 0.10 : Math.max(blk ? 1 : 0, ex.ojos ?? 0, entre(an < 0 ? 0.32 * -an : 0.14, -0.08, mie));
    for (const j of cab.ojos) { j.tapa.rotation.x = entre(-0.95, 0.62, cierre); j.ir.position.set(0.006 * (ex.mira?.[0] ?? 0) + 0.0018 * Math.sin(t * 0.8), 0.005 * (ex.mira?.[1] ?? 0) - (an < 0 ? 0.002 : 0), 0); j.ceja.rotation.z = PI / 2 - j.s * (ex.enojo ? -0.42 * ex.enojo : an < 0 ? 0.04 - 0.42 * an : 0.04 - 0.06 * an); j.ceja.position.y = 0.036 + (ex.enojo ? -0.005 * ex.enojo : 0.004 * Math.abs(an)) + 0.009 * mie; if (o.raro) { j.ceja.rotation.z = PI / 2 + j.s * 0.10; j.ceja.position.y = 0.031; } }
    const abre = ex.habla ? 0.25 + 0.75 * Math.abs(Math.sin(t * 9.1 + semilla) * Math.sin(t * 5.3)) : 0;
    cab.boca.rotation.z = an >= 0 ? -PI * 0.86 : PI * 0.14; cab.boca.position.y = an >= 0 ? -0.047 : -0.083; cab.boca.scale.set(0.95 + 0.38 * Math.max(0, an), an >= 0 ? 0.25 + 0.72 * an : Math.max(0.22, -an * 0.62), 0.6); if (an >= 0) cab.boca.position.y += 0; else cab.boca.position.y += 0.012 * (1 + an);
    cab.dentro.scale.y = 0.01 + Math.max(abre * 0.75, 0.42 * mie); if (mie > 0.3) cab.boca.scale.set(0.8, 0.30, 0.6); cel.visible = !!ex.celular;
  }
  return { raiz, poner, cel, cabeza: giraCab, o };
}

// ---------------------------------------------------------------- posturas
export const POSES = {
  parado: { bzI: 0.03, bzD: 0.03, cI: 0.15, cD: 0.15, pzI: 0.03, pzD: 0.05, pyD: 0.2 },
  relajado: { bzI: 0.05, cI: 0.35, bI: -0.1, bD: -0.35, cD: 0.8, byD: -0.3, cz: 0.05, tz: -0.06, pD: -0.12, rD: 0.18, pzD: 0.05, nz: 0.05 },
  caido: { tx: 0.16, nx: 0.42, bI: -0.12, bD: -0.12, cI: 0.18, cD: 0.18, pzI: 0.02, pzD: 0.03 },
  sentado: { gI: -0.55, gD: -0.55, alto: 0.50, pI: -1.50, pD: -1.44, rI: 1.42, rD: 1.55, pzI: 0.05, pzD: 0.07, tx: 0.06, bI: -0.62, bD: -0.58, cI: 0.72, cD: 0.75, byI: -0.18, byD: -0.18 },
  sentado_triste: { gI: -0.5, gD: -0.5, alto: 0.50, pI: -1.48, pD: -1.44, rI: 1.45, rD: 1.52, pzI: 0.06, pzD: 0.08, tx: 0.44, nx: 0.36, bI: -0.62, bD: -0.62, cI: 0.80, cD: 0.80, byI: -0.45, byD: -0.45 },
  sentado_orilla: { alto: 0.50, pI: -1.42, pD: -1.36, rI: 1.10, rD: 1.35, pzI: 0.05, pzD: 0.08, tx: -0.06, bI: 0.42, bD: 0.42, cI: 0.05, cD: 0.05, bzI: 0.12, bzD: 0.12, nx: -0.12 },
  apoyado_en: { gI: -0.6, gD: -0.6, alto: 0.50, pI: -1.50, pD: -1.44, rI: 1.42, rD: 1.55, pzI: 0.05, pzD: 0.07, tz: 0.13, nz: 0.36, nx: 0.12, bI: -0.62, bD: -0.6, cI: 0.75, cD: 0.8, byI: -0.2, byD: -0.3 },
  brazo_encima: { gI: -1.0, gD: -0.4, alto: 0.50, pI: -1.46, pD: -1.50, rI: 1.36, rD: 1.50, pzI: 0.10, pzD: 0.06, tx: -0.03, tz: -0.05, nz: -0.14, bD: -0.55, cD: 0.7, byD: -0.2, bI: -0.35, bzI: 1.18, cI: 0.75, byI: -0.75 },
  abraza: { gI: -1.45, gD: -1.45, tx: 0.10, nx: 0.16, nz: 0.26, bI: -1.32, bD: -1.12, byI: -0.50, byD: -0.55, cI: 0.85, cD: 1.05, bzI: 0.10, bzD: 0.05, pzI: 0.02, pzD: 0.04 },
  abraza_alto: { gI: -1.5, gD: -1.5, tx: 0.07, nx: 0.24, nz: 0.22, bI: -0.98, bD: -0.86, byI: -0.62, byD: -0.62, cI: 1.02, cD: 1.18, bzI: 0.16, bzD: 0.14, pzI: 0.05, pzD: 0.05 },
  celular: { gI: -0.1, gD: -0.55, tx: 0.05, nx: 0.40, bD: -0.62, cD: 1.42, byD: -0.35, bI: -0.05, cI: 0.25, pzI: 0.03, pzD: 0.05 },
  sentado_celular: { gI: -0.5, gD: -0.5, alto: 0.50, pI: -1.50, pD: -1.44, rI: 1.42, rD: 1.55, pzI: 0.05, pzD: 0.07, tx: 0.20, nx: 0.38, bD: -0.72, cD: 1.35, byD: -0.35, bI: -0.62, cI: 0.75, byI: -0.2 },
  cruzado: { gI: -1.3, gD: -1.25, tx: -0.02, nx: 0.05, bI: -0.62, bD: -0.70, byI: -0.72, byD: -0.72, cI: 1.55, cD: 1.45, pD: -0.10, rD: 0.14, pzD: 0.06, cz: 0.04 },
  reclama: { tx: 0.12, nx: -0.04, bI: -0.62, cI: 0.95, byI: 0.25, bD: -0.78, cD: 0.90, byD: 0.20, bzI: 0.14, bzD: 0.18, pI: -0.12, rI: 0.05, pD: 0.12 },
  manos_cara: { gI: -0.35, gD: -0.35, tx: 0.30, nx: 0.38, bI: -1.22, bD: -1.22, byI: -0.42, byD: -0.42, cI: 1.95, cD: 1.95, bzI: -0.05, bzD: -0.05 },
  estira_mano: { tx: 0.10, bD: -1.12, cD: 0.18, bI: -0.05, cI: 0.2, pI: -0.16, rI: 0.06, pD: 0.14, nx: -0.02 },
  // terror
  tieso: { bzI: -0.02, bzD: -0.02, cI: 0.02, cD: 0.02, pzI: 0.0, pzD: 0.0, nx: 0.16, tx: 0.03 },
  helado: { tx: -0.05, nx: -0.03, bI: -0.20, bD: -0.26, cI: 0.75, cD: 0.85, byI: -0.10, byD: -0.10, bzI: 0.06, bzD: 0.06, pD: 0.12, rD: 0.10, pzD: 0.04 },
  oreja: { tx: 0.02, nx: 0.06, nz: -0.10, bD: -1.35, cD: 2.11, byD: -0.80, bzD: 0.75, gD: 0.98, mD: -0.47, bI: -0.10, cI: 0.35, pzI: 0.03, pzD: 0.05 },
  trabaja: { gI: -0.7, gD: -0.7, tx: 0.14, nx: 0.22, bI: -0.50, bD: -0.55, cI: 1.10, cD: 1.05, byI: -0.18, byD: -0.12, pzI: 0.04, pzD: 0.05 },
  recargado: { tx: 0.30, nx: -0.12, ade: 0, bI: -0.92, bD: -0.92, cI: 0.55, cD: 0.55, byI: -0.10, byD: -0.10, pI: 0.10, pD: -0.05, rD: 0.15 },
};
export function mezcla(a, b, k) {
  k = suave(k); const r = {};
  for (const n of new Set([...Object.keys(a), ...Object.keys(b)])) { const d = n === 'alto' ? H.cadera : n[0] === 'f' ? undefined : 0; const x = a[n] ?? d, y = b[n] ?? d; if (x !== undefined && y !== undefined) r[n] = entre(x, y, k); }
  return r;
}
export function camina(t, v = 1.05, animo = 0) {  // v en m/s; el paso sale de la velocidad para que el pie no patine
  const f = v / 1.28 * 2 * PI, a = t * f, amp = 0.30 + 0.12 * Math.min(1.2, v), s = Math.sin(a), c = Math.cos(a);
  const rod = x => 0.12 + 0.85 * Math.max(0, Math.sin(x)) ** 1.6 * amp / 0.42;
  return { alto: H.cadera - 0.012 - 0.018 * Math.abs(c) * 0 - 0.02 * (1 - Math.abs(c)) * -0.4 - 0.022 * Math.abs(s), cy: 0.07 * s, cz: 0.022 * c, ty: -0.13 * s, tz: -0.018 * c, tx: 0.05 + 0.12 * Math.max(0, -animo), nx: 0.30 * Math.max(0, -animo), ny: 0.06 * s,
    pI: -amp * s, pD: amp * s, rI: rod(a + 0.55 + PI / 2 - PI / 2 + 0.6), rD: rod(a + PI + 1.15), bI: 0.42 * amp / 0.42 * s * (1 + 0.5 * animo), bD: -0.42 * amp / 0.42 * s * (1 + 0.5 * animo), cI: 0.32 + 0.16 * Math.max(0, -s), cD: 0.32 + 0.16 * Math.max(0, s), bzI: 0.02, bzD: 0.02,
    fI: 0.10 * s - 0.25 * Math.max(0, -c * 0.6), fD: -0.10 * s - 0.25 * Math.max(0, c * 0.6) };
}
