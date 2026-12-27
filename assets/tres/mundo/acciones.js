// Acciones: qué hace la pareja en la toma. Cada una coloca a "yo" y a "ex" para el segundo t y dice a dónde mira la cámara.
import { POSES as P, mezcla, camina } from './gente.js';
import { lim, suave, entre } from './base.js';

const PI = Math.PI, hacia = (de, a) => Math.atan2(a[0] - de[0], a[1] - de[1]);
const paso = (t, a, b) => suave((t - a) / Math.max(.01, b - a));
// un punto junto al ancla: lado a la derecha, frente hacia donde ve la gente
const junto = (A, lado, frente) => [A.x + Math.cos(A.rot) * lado + Math.sin(A.rot) * frente, A.z - Math.sin(A.rot) * lado + Math.cos(A.rot) * frente];
const quien = (p, rot, pose, ex = {}) => ({ p, rot, pose, ex });
const sentado = (p, h) => Object.assign({}, p, { alto: h });
const ADE = -.02;

export const ACCIONES = {
  // ---- los dos
  platican: (t, d, L, h) => { const A = L.anclas.sentados || L.anclas.parados, s = !!L.anclas.sentados, b = s ? n => sentado(P[n], A.h) : () => P.relajado;
    const r = .5 + .5 * Math.sin(t * .9), rie = paso(t, d * .45, d * .55) * (1 - paso(t, d * .85, d));
    return { yo: quien(junto(A, -.30, ADE), A.rot + .30, mezcla(b('sentado'), Object.assign({}, b('sentado'), { bD: -.95, cD: 1.15, tx: .10, nz: .10 }), r), { animo: .75 + .25 * rie, ny: .55, habla: h === 'yo' || t % 3.4 < 1.6 }),
      ex: quien(junto(A, .32, ADE), A.rot - .30, Object.assign({}, b('sentado_orilla'), { nx: -.06 - .22 * rie, nz: -.05, tx: -.04 - .06 * rie + .02 * Math.sin(t * 7) * rie }), { animo: .8 + .2 * rie, ny: -.55, habla: h === 'ex' || t % 3.4 > 1.9 }) }; },
  recargados: (t, d, L) => { const A = L.anclas.sentados || L.anclas.parados, k = paso(t, .4, 1.9), S = n => L.anclas.sentados ? sentado(P[n], A.h) : P[n === 'apoyado_en' ? 'relajado' : 'parado'];
    return { yo: quien(junto(A, entre(-.32, -.20, k), ADE), A.rot + .06, mezcla(S('sentado'), Object.assign({}, S('apoyado_en'), { tz: -.15, nz: -.34 }), k), { animo: .5, ojos: .75 * k }), ex: quien(junto(A, .20, ADE), A.rot - .05, mezcla(S('sentado'), Object.assign({}, S('sentado'), { bI: -.06, byI: .62, bzI: .95, cI: .7, nz: .16, tz: .03 }), k), { animo: .5, ojos: .15 }) }; },
  abrazo: (t, d, L) => { const A = L.anclas.parados, c = [A.x, A.z], k = paso(t, 0, d * .32), s = entre(.75, .135, k), ro = .10 * Math.sin(t * .9) * k, a = A.rot + PI / 2 + ro, yo = [c[0] - Math.sin(a) * s, c[1] - Math.cos(a) * s], ex = [c[0] + Math.sin(a) * s, c[1] + Math.cos(a) * s];
    const kb = paso(t, d * .16, d * .40), ap = k < 1 ? camina(t, .7) : P.parado, me = .035 * Math.sin(t * .9);
    return { yo: quien(yo, a, mezcla(mezcla(ap, P.parado, k), Object.assign({}, P.abraza, { tz: me }), kb), { animo: .45, ojos: kb }), ex: quien(ex, a + PI, mezcla(mezcla(ap, P.parado, k), Object.assign({}, P.abraza_alto, { tz: -me }), kb), { animo: .35, ojos: kb * .9 }) }; },
  caminan: (t, d, L, h) => { const [a, b] = [L.anclas.camino.de, L.anclas.camino.a], v = 1.0, lar = Math.hypot(b[0] - a[0], b[1] - a[1]), k0 = Math.max(0, .55 - v * d / lar / 2), k = Math.min(1.1, k0 + v * t / lar), r = hacia(a, b), c = [entre(a[0], b[0], k), entre(a[1], b[1], k)], l = .27;
    const w = camina(t, v, .2), w2 = camina(t + .06, v, .2);
    return { yo: quien([c[0] - Math.cos(r) * l, c[1] + Math.sin(r) * l], r, Object.assign({}, w, { bD: -.12 + .10 * w.bD, cD: .16, bzD: .10, ny: .30 + .25 * Math.sin(t * .8) }), { animo: .7, habla: h !== 'ex' && t % 3 < 1.7 }), ex: quien([c[0] + Math.cos(r) * l, c[1] - Math.sin(r) * l], r, Object.assign({}, w2, { bI: -.12 + .10 * w.bD, cI: .16, bzI: .10, ny: -.32 - .15 * Math.sin(t * .7) }), { animo: .65, habla: t % 3 > 1.9 }), centro: c, rot: r }; },
  bailan: (t, d, L) => { const A = L.anclas.parados, a = A.rot + .5 + t * .62, s = .20, c = [A.x + .10 * Math.sin(t * 1.3), A.z + .06 * Math.cos(t * 1.3)], m = Math.sin(t * 2.6), pi = x => ({ alto: .885 + .008 * Math.abs(m), pI: -.12 * Math.max(0, x), rI: .28 * Math.max(0, x), pD: -.12 * Math.max(0, -x), rD: .28 * Math.max(0, -x), cz: .05 * x, tz: -.05 * x });
    return { yo: quien([c[0] - Math.sin(a) * s, c[1] - Math.cos(a) * s], a, Object.assign({}, P.abraza, pi(m), { bI: -1.15, byI: .5, bzI: .10, cI: .75, gI: 0, nz: .16, nx: .02 }), { animo: .75, ojos: .3 }), ex: quien([c[0] + Math.sin(a) * s, c[1] + Math.cos(a) * s], a + PI, Object.assign({}, P.abraza_alto, pi(-m), { bD: -1.05, byD: .5, bzD: .10, cD: .75, gD: 0, nx: .18, nz: .06 }), { animo: .8 }) }; },
  discuten: (t, d, L, h) => { const A = L.anclas.parados, c = [A.x, A.z], a = A.rot + PI / 2 - .12, s = .52, g = .5 + .5 * Math.sin(t * 5.2) * Math.sin(t * 1.7), y = paso(t, d * .55, d * .75), hy = h !== 'ex';
    const re = Object.assign({}, P.reclama, { cI: .95 + .55 * g, cD: .9 + .45 * (1 - g), bI: -.62 - .28 * g, bD: -.78 - .20 * (1 - g), tx: .10 + .05 * g }), cr = Object.assign({}, P.cruzado, { ny: .75 * y, nx: .10 * y });
    return { yo: quien([c[0] - Math.sin(a) * s, c[1] - Math.cos(a) * s], a, hy ? re : cr, { animo: -.7, enojo: hy ? 1 : .6, habla: hy }), ex: quien([c[0] + Math.sin(a) * s, c[1] + Math.cos(a) * s], a + PI, hy ? cr : re, { animo: -.7, enojo: hy ? .6 : 1, habla: !hy }) }; },
  distantes: (t, d, L) => { const A = L.anclas.sentados || L.anclas.parados, S = n => L.anclas.sentados ? sentado(P[n], A.h) : P.cruzado, k = paso(t, d * .3, d * .5) * (1 - paso(t, d * .75, d * .9));
    return { yo: quien(junto(A, -.42, ADE), A.rot - .28, Object.assign({}, S('sentado_triste'), { ny: .95 * k, nx: .30 - .22 * k }), { animo: -.7 }), ex: quien(junto(A, .42, ADE), A.rot + .34, S('sentado_celular'), { animo: -.3, celular: true }) }; },
  se_va: (t, d, L) => { const A = L.anclas.parados, q = L.anclas.puerta, y = [A.x - .1, A.z + .15], i = [A.x + .35, A.z - .45], r = hacia(i, [q.x, q.z]), g = paso(t, .1, .9), v = .95, l = Math.max(0, t - .7) * v, ll = Math.hypot(q.x - i[0], q.z - i[1]), k = Math.min(1, l / ll), an = k < 1 ? camina(t, v, -.4) : P.parado;
    const e = paso(t, .7, 1.5) * (1 - paso(t, d * .6, d * .85)), ry = hacia(y, [entre(i[0], q.x, k), entre(i[1], q.z, k)]);
    return { yo: quien(y, ry, mezcla(mezcla(P.parado, P.estira_mano, e), P.caido, paso(t, d * .62, d * .92)), { animo: -1 }), ex: quien([entre(i[0], q.x, k), entre(i[1], q.z, k)], entre(hacia(i, y), r + (r - hacia(i, y) > PI ? -2 * PI : r - hacia(i, y) < -PI ? 2 * PI : 0), g), mezcla(P.parado, an, paso(t, .5, 1.0)), { animo: -.5 }), centro: [y[0] + .05, y[1] - .1], rot: ry + PI, vista: 'atras' }; },
  confiesa: (t, d, L) => { const A = L.anclas.parados, a = A.rot + PI / 2 - .2, s = .36, k = paso(t, d * .35, d * .6);
    return { yo: quien([A.x - Math.sin(a) * s, A.z - Math.cos(a) * s], a, mezcla(P.parado, Object.assign({}, P.caido, { bI: -.55, cI: 1.3, byI: -.2, gI: -1.0, bD: -.55, cD: 1.3, byD: -.2, gD: -1.0 }), .75), { animo: -.8, habla: true, mira: [0, -1] }), ex: quien([A.x + Math.sin(a) * s, A.z + Math.cos(a) * s], a + PI, mezcla(P.relajado, Object.assign({}, P.manos_cara, { nx: .30 }), k), { animo: entre(.1, -1, k) }) }; },
  // ---- uno solo
  solo_sentado: (t, d, L, h) => { const A = L.anclas.sentados || L.anclas.parados, k = .5 + .5 * Math.sin(t * .7), b = L.anclas.sentados ? sentado(P.sentado_triste, A.h) : P.caido, c = L.anclas.sentados ? sentado(P.sentado, A.h) : P.parado;
    return { yo: quien(junto(A, -.28, ADE), A.rot + .08, mezcla(b, Object.assign({}, c, { ny: .5, nx: .16, tx: .22 }), paso(t, d * .35, d * .62)), { animo: -.75, habla: false }) }; },
  solo_camina: (t, d, L) => { const [a, b] = [L.anclas.camino.de, L.anclas.camino.a], v = .82, lar = Math.hypot(b[0] - a[0], b[1] - a[1]), k = Math.min(1.1, Math.max(0, .55 - v * d / lar / 2) + v * t / lar), r = hacia(a, b), c = [entre(a[0], b[0], k), entre(a[1], b[1], k)];
    return { yo: quien(c, r, Object.assign({}, camina(t, v, -.75), { bI: -.40, cI: 1.55, byI: -.25, gI: -1.2, bD: -.45, cD: 1.45, byD: -.25, gD: -1.2 }), { animo: -.8 }), centro: c, rot: r }; },
  mira_celular: (t, d, L) => { const s = L.anclas.sentados, A = s || L.anclas.parados, k = paso(t, d * .60, d * .82), q = s ? sentado(P.sentado_celular, A.h) : P.celular, f = s ? sentado(P.sentado_triste, A.h) : P.caido;
    return { yo: quien(junto(A, -.26, ADE), A.rot + .10, mezcla(q, Object.assign({}, q, { nx: .10, ny: -.5, bD: q.bD + .3 }), k), { animo: -.6 - .3 * k, celular: true, luz: true }), foco: 'celular' }; },
  llora: (t, d, L) => { const s = L.anclas.sentados, A = s || L.anclas.parados, k = paso(t, .3, 1.5), q = s ? sentado(Object.assign({}, P.sentado_triste, { bI: -1.05, bD: -1.05, cI: 2.0, cD: 2.0, byI: -.42, byD: -.42, tx: .52, nx: .34 }), A.h) : P.manos_cara, x = .018 * Math.sin(t * 11) * k * (.5 + .5 * Math.sin(t * 1.9));
    return { yo: quien(junto(A, -.2, ADE), A.rot + .05, Object.assign(mezcla(s ? sentado(P.sentado_triste, A.h) : P.caido, q, k), { ade: x }), { animo: -1, ojos: .85 }) }; },
  espera: (t, d, L) => { const A = L.anclas.parados, m = Math.sin(t * .8), k = paso(t, d * .4, d * .55) * (1 - paso(t, d * .75, d * .9));
    return { yo: quien([A.x, A.z], A.rot + .15, Object.assign({}, P.cruzado, { cz: .05 * m, tz: -.05 * m, ny: .85 * k - .3 * (1 - k) * (.5 + .5 * m) }), { animo: -.45 }) }; },
  mira_lejos: (t, d, L) => { const A = L.anclas.sentados ? { x: L.anclas.parados.x, z: L.anclas.parados.z, rot: 0 } : L.anclas.parados, v = paso(t, .2, d * .8);
    return { yo: quien([A.x, A.z], PI + .1, mezcla(P.parado, Object.assign({}, P.relajado, { nx: -.08 }), v), { animo: -.4 }), rot: PI, vista: 'atras' }; },
  recuerda: (t, d, L) => { const A = L.anclas.sentados || L.anclas.parados, S = n => L.anclas.sentados ? sentado(P[n], A.h) : P.parado, f = lim(1 - (t - d * .30) / (d * .45));  // la otra persona se desvanece del lugar que ocupaba
    return { yo: quien(junto(A, -.30, ADE), A.rot + .1, Object.assign({}, mezcla(S('sentado'), S('sentado_triste'), paso(t, d * .5, d * .85)), { ny: .75 * (1 - paso(t, d * .75, d)) }), { animo: entre(.1, -.8, paso(t, d * .3, d * .8)) }), ex: quien(junto(A, .32, ADE), A.rot - .3, S('sentado'), { animo: .7, ny: -.5, velo: f }) }; },
  lugar: () => ({}),
};
