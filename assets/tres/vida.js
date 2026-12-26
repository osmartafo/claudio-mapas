// Vida: las cosas del cuarto actúan. Aquí no hay lugares ni escenas hechas, solo maneras de moverse que sirven para
// cualquier modelo: peso (caer, rebotar, mecerse), material que cede (hundirse), luz que cambia el cuarto y aire en capas.
// Todo se calcula directo del segundo t, sin guardar estado: el mismo cuadro sale igual aunque se dibuje suelto.
//
// def.actos = [{ verbo, id, t (segundos), ...}]
import * as THREE from 'three';

const TAU = Math.PI * 2, R = THREE.MathUtils.degToRad;
const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const suave = (x) => { x = lim(x); return x * x * (3 - 2 * x); };
const entre = (a, b, k) => a + (b - a) * k;
// resorte amortiguado que parte de 1 y se calma en 0
const resorte = (t, hz, calma) => t <= 0 ? 1 : Math.exp(-calma * t) * Math.cos(TAU * hz * t);
// ruido suave que no se repite a simple vista
const deriva = (t, s) => Math.sin(t * 0.83 + s * 5.1) * 0.5 + Math.sin(t * 1.37 + s * 2.3) * 0.32 + Math.sin(t * 2.41 + s * 7.7) * 0.18;
const azar = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };

const HUECO = `uniform vec4 uHueco; uniform float uHondo;
            float huecoH(vec3 p){ vec2 d = p.xz - uHueco.xz; float r = length(d) / uHueco.w, a = atan(d.y, d.x);
              float centro = exp(-r * r * 2.2), pliegue = 0.09 * sin(a * 7.0 + r * 3.0) * smoothstep(0.25, 0.8, r) * exp(-r * r * 0.8);
              return uHondo * (centro + pliegue - 0.10 * exp(-(r - 1.25) * (r - 1.25) * 9.0)) * smoothstep(uHueco.y - 0.30, uHueco.y - 0.02, p.y); }\n`;
const BAJA = `#include <begin_vertex>
              { vec3 pw = (modelMatrix * vec4(position, 1.0)).xyz; transformed += (inverse(modelMatrix) * vec4(0.0, -huecoH(pw), 0.0, 0.0)).xyz; }`;

function mancha(centro = 1) {  // disco difuminado para vapor y polvo
  const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d');
  const g = x.createRadialGradient(64, 64, 0, 64, 64, 64);
  g.addColorStop(0, `rgba(255,255,255,${centro})`); g.addColorStop(0.35, `rgba(255,255,255,${centro * 0.45})`); g.addColorStop(1, 'rgba(255,255,255,0)');
  x.fillStyle = g; x.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

function pasillo() {  // lo que se ve detrás de una puerta abierta: un pasillo con un foco al fondo, fuera de foco
  const c = document.createElement('canvas'); c.width = 256; c.height = 512; const x = c.getContext('2d'); x.fillStyle = '#4a3a2c'; x.fillRect(0, 0, 256, 512);
  x.filter = 'blur(7px)'; x.fillStyle = '#2b2018'; x.beginPath(); x.moveTo(0, 512); x.lineTo(92, 330); x.lineTo(164, 330); x.lineTo(256, 512); x.fill();
  x.fillStyle = '#6d543c'; x.fillRect(92, 110, 72, 220); x.fillStyle = '#7a6048'; x.beginPath(); x.moveTo(0, 0); x.lineTo(92, 110); x.lineTo(164, 110); x.lineTo(256, 0); x.fill(); x.filter = 'none';
  const g = x.createRadialGradient(128, 100, 0, 128, 100, 330); g.addColorStop(0, 'rgba(255,236,200,1)'); g.addColorStop(0.12, 'rgba(255,214,160,0.75)'); g.addColorStop(1, 'rgba(255,190,120,0)'); x.fillStyle = g; x.fillRect(0, 0, 256, 512);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

// caída con rebotes: regresa la altura (1 arriba, 0 en el piso) y cuántas veces ha pegado
export function caida(t, alto, rebote = 0.32) {
  const g = 9.8; let t0 = Math.sqrt(2 * alto / g);
  if (t <= 0) return [alto, 0];
  if (t < t0) return [alto - 0.5 * g * t * t, 0];
  let v = g * t0 * rebote, r = t - t0, n = 1;
  while (v > 0.12 && n < 7) { const d = 2 * v / g; if (r < d) return [v * r - 0.5 * g * r * r, n]; r -= d; v *= rebote; n++; }
  return [0, n];
}

export function crearVida({ escena, objetos, base, luces, def, renderer, camara, grado, ambientes }) {
  const actos = (def.actos || []).filter(a => a && a.verbo), dur = def._dur || 4, hechos = [];
  const cuando = (a) => Math.min(a.t ?? 0.4, dur * 0.45);
  const cajaDe = (g) => { g.updateMatrixWorld(true); return new THREE.Box3().setFromObject(g); };
  const alrededor = (g, pivote, eje, ang) => { g.position.sub(pivote).applyAxisAngle(eje, ang).add(pivote); g.quaternion.premultiply(new THREE.Quaternion().setFromAxisAngle(eje, ang)); };
  const X = new THREE.Vector3(1, 0, 0), Y = new THREE.Vector3(0, 1, 0), Z = new THREE.Vector3(0, 0, 1);

  // ------------------------------------------------ material que cede: colchón, sillón, almohada
  function blando(g, u) {
    g.traverse(n => { if (!n.isMesh) return;
      n.material = [].concat(n.material).map(m0 => {
        const m = m0.clone(), antes = m0.onBeforeCompile;
        m.onBeforeCompile = (sh, r) => {
          if (antes) antes(sh, r);
          sh.uniforms.uHueco = u.hueco; sh.uniforms.uHondo = u.hondo;
          sh.vertexShader = HUECO + sh.vertexShader
            .replace('#include <beginnormal_vertex>', `#include <beginnormal_vertex>
              { vec3 pw = (modelMatrix * vec4(position, 1.0)).xyz; mat3 rm = mat3(modelMatrix); float e = 0.02;
                vec3 nw = normalize(rm * objectNormal); float h0 = huecoH(pw);
                nw = normalize(vec3(nw.x + nw.y * (huecoH(pw + vec3(e,0,0)) - h0) / e, nw.y, nw.z + nw.y * (huecoH(pw + vec3(0,0,e)) - h0) / e));
                objectNormal = normalize(inverse(rm) * nw); }`)
            .replace('#include <begin_vertex>', BAJA);
        };
        m.customProgramCacheKey = () => 'blando' + (antes ? antes.toString().length : 0);
        return m; })[0];
      // la sombra también tiene que hundirse; si no, el hueco sale manchado
      const dm = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking }); dm.onBeforeCompile = (sh) => { sh.uniforms.uHueco = u.hueco; sh.uniforms.uHondo = u.hondo;
        sh.vertexShader = HUECO + sh.vertexShader.replace('#include <begin_vertex>', BAJA); }; n.customDepthMaterial = dm; });
  }

  // ------------------------------------------------ preparar cada acto
  const PREPARA = {
    // alguien que no se ve se acuesta, se sienta o se levanta: solo lo cuenta el hueco que deja
    hunde(a, g) {
      const u = { hueco: { value: new THREE.Vector4() }, hondo: { value: 0 } }; const cc = a.punto ? null : cajaDe(g).getCenter(new THREE.Vector3()), [x, z] = a.punto || [cc.x, cc.z];
      escena.updateMatrixWorld(true);
      const hit = new THREE.Raycaster(new THREE.Vector3(x, 6, z), new THREE.Vector3(0, -1, 0)).intersectObject(g, true)[0];
      u.hueco.value.set(x, hit ? hit.point.y : 0.5, z, a.radio || 0.4); blando(g, u);
      for (const o of a.junto || []) if (objetos[o]) blando(objetos[o], u);
      return (t) => {
        const s = t - cuando(a), h = a.hondo || 0.09;
        // entrar es un golpe que se asienta; salir es espuma: suelta rápido la mitad y el resto tarda
        u.hondo.value = a.sale ? h * (s <= 0 ? 1 : 0.5 * Math.exp(-s * 5) + 0.5 * Math.exp(-s * 0.75) + 0.05 * Math.sin(s * 15) * Math.exp(-s * 4))
          : s <= 0 ? 0 : h * (1 - resorte(s, 1.9, 4.2) * Math.exp(-s * 2));
      };
    },
    // cae desde arriba, rebota y se acomoda girando
    cae(a, g) {
      const b = base[a.id], alto = a.alto || 0.8;
      return (t) => { const s = t - cuando(a), [h, n] = caida(s, alto, a.rebote ?? 0.3);
        g.visible = s > -0.02; g.position.y = b.pos.y + h;
        const q = Math.exp(-Math.max(0, s) * 5), giro = n === 0 ? 1 : q;
        g.position.x += (a.de?.[0] || 0) * q; g.position.z += (a.de?.[1] || 0) * q;
        g.rotation.x += R(a.giro?.[0] ?? 70) * giro * (n ? Math.cos(s * 21) : 1); g.rotation.y += R(a.giro?.[1] ?? 110) * q; g.rotation.z += R(a.giro?.[2] ?? 30) * giro * (n ? Math.sin(s * 17) : 1); };
    },
    // alguien lo empuja: arranca, frena por fricción y cabecea al detenerse
    desliza(a, g) {
      const v = new THREE.Vector3(...a.hacia), eje = new THREE.Vector3(v.z, 0, -v.x).normalize(), d = a.dura || 0.9;
      return (t) => { const s = (t - cuando(a)) / d, k = s <= 0 ? 0 : s >= 1 ? 1 : 1 - Math.pow(1 - s, 2.6);
        g.position.addScaledVector(v, a.llega ? k - 1 : k);
        if (s > 0) alrededor(g, g.position.clone(), eje, R(a.cabeceo ?? 1.5) * (s < 1 ? -s * (1 - s) * 3 : resorte((s - 1) * d, 3.2, 7) * 0.6)); };
    },
    // cuelga y se queda meciéndose
    mece(a, g) {
      const c = cajaDe(g), piv = new THREE.Vector3((c.min.x + c.max.x) / 2, c.max.y, (c.min.z + c.max.z) / 2), eje = new THREE.Vector3(...(a.eje || [0, 0, 1])).normalize();
      return (t) => { const s = t - cuando(a), hz = a.hz || 0.75;
        const ang = s <= 0 ? 0 : Math.sin(TAU * hz * s) * Math.exp(-s * (a.calma ?? 0.55)); alrededor(g, piv, eje, R(a.grados || 11) * ang);
        alrededor(g, piv, Y, R(a.grados || 11) * 0.5 * (s <= 0 ? 0 : Math.sin(TAU * hz * 0.63 * s) * Math.exp(-s * 0.5))); };
    },
    // la jalan del tubo: sale de lado meciéndose y ya no está
    seva(a, g) { const m = PREPARA.mece({ ...a, grados: 16, hz: 1.1 }, g), v = new THREE.Vector3(...a.hacia);
      return (t) => { m(t); const s = (t - cuando(a)) / (a.dura || 0.7); g.position.addScaledVector(v, s <= 0 ? 0 : Math.pow(lim(s), 1.7)); if (s >= 1) g.visible = false; }; },
    // un despertador: vibra a ráfagas y camina tantito
    suena(a, g) {
      return (t) => { const s = t - cuando(a); if (s < 0) return; const r = (s % 1.1) < 0.72 ? 1 : 0, f = a.fuerza || 1;
        g.rotation.z += R(3.2) * f * r * Math.sin(s * 118); g.rotation.y += R(4) * f * r * Math.sin(s * 91) + R(3) * f * Math.sin(Math.floor(s / 1.1) * 2.1);
        g.position.y += 0.004 * f * r * Math.abs(Math.sin(s * 64)); g.position.x += 0.0025 * f * r * Math.sin(s * 103); };
    },
    // gira parejo sobre su eje: el plato de un tocadiscos, un ventilador
    gira(a, g) {
      let quien = g; if (a.parte) g.traverse(n => { if (n.name && n.name.startsWith(a.parte)) quien = n; });
      const c = new THREE.Box3().setFromObject(quien).getCenter(new THREE.Vector3());
      if (quien !== g) { const p = quien.parent, piv = new THREE.Group(); piv.position.copy(p.worldToLocal(c.clone())); p.add(piv); piv.attach(quien); quien = piv; }
      const q0 = quien.quaternion.clone(), eje = Y.clone().applyQuaternion(quien.getWorldQuaternion(new THREE.Quaternion()).invert());
      return (t) => { const s = t - cuando(a), v = TAU * (a.vueltas || 0.55);
        // al apagarse el motor sigue por inercia y se detiene
        const ang = !a.para ? v * t : s <= 0 ? v * t : v * (cuando(a) + (1 - Math.exp(-s * 1.3)) / 1.3);
        quien.quaternion.copy(q0).multiply(new THREE.Quaternion().setFromAxisAngle(eje, -ang)); };
    },
    // puerta sobre su bisagra: se abre con peso o se cierra y el marco tiembla
    abre(a, g) {
      const c = cajaDe(g), piv = new THREE.Vector3(a.bisagra === 'der' ? c.max.x : c.min.x, 0, (c.min.z + c.max.z) / 2), gr = R(a.grados || 48);
      const hueco = new THREE.Mesh(new THREE.PlaneGeometry(c.max.x - c.min.x, c.max.y), new THREE.MeshBasicMaterial({ map: pasillo(), color: new THREE.Color(a.color || '#FFC98A').multiplyScalar(a.brillo ?? 1.5) }));
      hueco.position.set((c.min.x + c.max.x) / 2, c.max.y / 2, c.min.z - 0.012); escena.add(hueco);
      const l = new THREE.SpotLight(new THREE.Color(a.color || '#FFC98A'), 0, 9, 0.75, 0.55, 1.3); l.position.set((c.min.x + c.max.x) / 2, 1.7, c.min.z - 0.9);
      l.target.position.set((c.min.x + c.max.x) / 2 + 0.3, 0, c.max.z + 2); l.castShadow = true; l.shadow.mapSize.set(1024, 1024); l.shadow.bias = -0.002; escena.add(l, l.target);
      return (t) => { const s = t - cuando(a); let k = a.cierra ? 1 - Math.pow(lim(s / (a.dura || 0.9)), 2.2) : suave(s / (a.dura || 1.8)) * (1 + 0.04 * Math.sin(s * 2) * Math.exp(-s));
        const golpe = a.cierra ? s - (a.dura || 0.9) : -1;
        if (golpe > 0) k = 0.02 * Math.abs(resorte(golpe, 7, 14));
        alrededor(g, piv, Y, -gr * k * (a.bisagra === 'der' ? -1 : 1)); hueco.visible = k > 0.003; l.intensity = (a.luz ?? 38) * lim(k * 1.4); };
    },
    // ------------------------------------------------ luz
    // un foco viejo: titubea, se pasa tantito y se asienta; el ojo tarda en acostumbrarse
    prende(a) { const L = luces.filter(l => l.id === a.id); const m = brillos(a.lampara);
      return (t) => { const s = t - cuando(a), k = s <= 0 ? 0 : s < 0.05 ? 0.5 : s < 0.11 ? 0.06 : 1 + 0.25 * Math.exp(-s * 6);
        for (const l of L) l.luz.intensity = l.base * k; m(k); exposicion *= s > 0 ? 1 + 0.45 * Math.exp(-s * 1.6) : 1.12; }; },
    // la lámpara respira apenas, como toda luz de verdad
    respira(a) { const L = luces.filter(l => l.id === a.id); return (t) => { for (const l of L) l.luz.intensity *= 1 + 0.035 * deriva(t * 3, 4); }; },
    parpadea(a) { const L = luces.filter(l => l.id === a.id), m = brillos(a.lampara);
      return (t) => { const s = t - cuando(a), n = Math.floor(s * 11), k = s < 0 ? 1 : a.muere && s > 1.1 ? 0 : azar(n + 3) > 0.45 ? 1 : 0.08; for (const l of L) l.luz.intensity = l.base * k; m(k);
        exposicion *= entre(a.muere ? 0.22 : 0.6, 1, k); }; },  // si falla la luz del lugar, se oscurece el lugar
    // el recuerdo se acaba en la misma toma: se va la luz, y cuando el ojo se acostumbra ya no están sus cosas
    se_acaba(a) {
      const L = luces.filter(l => l.id === a.luz), m = brillos(a.lampara), de = ambientes.recuerdo, a2 = ambientes.ausencia;
      const hemi = escena.children.find(o => o.isHemisphereLight), ventana = []; escena.traverse(o => { if (o.isSpotLight && o.userData.luna) ventana.push([o, o.intensity]); });
      const c = (h) => new THREE.Color(h);
      return (t) => { const s = t - cuando(a), k = s < 0 ? 1 : s < 0.07 ? 0.35 : s < 0.13 ? 0.8 : 0, f = suave((s - 0.25) / 1.1);
        for (const l of L) l.luz.intensity = l.base * k; m(k);
        for (const id of a.quita || []) if (objetos[id]) objetos[id].visible = s < 0.2;
        for (const id of a.pone || []) if (objetos[id]) objetos[id].visible = s >= 0.2;
        exposicion *= entre(1, a2.exp / de.exp, f) * (s > 0.13 ? 1 - 0.7 * Math.exp(-(s - 0.13) * 2.4) : 1);
        if (grado) grado.uniforms.tinte.value.set(...de.tinte.map((x, i) => entre(x, a2.tinte[i], f)));
        hemi.color.copy(c(de.hemi[0])).lerp(c(a2.hemi[0]), f); hemi.intensity = entre(de.hemi[2], a2.hemi[2], f);
        for (const [o, i0] of ventana) o.intensity = entre(i0, a.luna ?? 95, f);
        const fondo = c(de.fondo).lerp(c(a2.fondo), f); escena.background.copy(fondo); escena.fog.color.copy(fondo); };
    },
    // un coche pasa por la calle y su luz recorre el cuarto a través de la ventana
    faros(a) {
      const l = new THREE.SpotLight(new THREE.Color(a.color || '#FFE0B0'), 0, 12, 0.42, 0.5, 1.1); l.castShadow = true; l.shadow.mapSize.set(1024, 1024); l.shadow.bias = -0.002;
      const p = new THREE.Vector3(...a.de), v = new THREE.Vector3(...a.barre); l.position.copy(p); escena.add(l, l.target);
      return (t) => { const s = (t - cuando(a)) / (a.dura || 2.4); l.intensity = s <= 0 || s >= 1 ? 0 : (a.fuerza || 60) * Math.pow(Math.sin(Math.PI * s), 1.5); l.target.position.copy(p).add(new THREE.Vector3(...a.hacia)).addScaledVector(v, lim(s) - 0.5); };
    },
    // la pantalla de un teléfono es una luz: llega el aviso y pinta lo que tiene cerca
    avisa(a, g) {
      const p = g.userData.pantalla; if (!p) return () => {};
      return (t) => { const s = t - cuando(a), fin = a.dura || 99; const k = s <= 0 ? 0 : s > fin ? Math.exp(-(s - fin) * 7) : 1 - Math.exp(-s * 14);
        p.pinta(s, a); p.mat.color.setScalar(1.25 * k); p.luz.intensity = p.fuerza * k * (1 + 0.04 * deriva(t * 4, 2));
        if (s > 0 && s < 0.5) g.position.x += 0.0016 * Math.sin(s * 160); };
    },
    // ------------------------------------------------ aire
    // vapor de algo caliente: sube, se abre y se deshace; con "acaba" se va enfriando
    vapor(a, g) {
      const c = cajaDe(g), n = a.n || 26, tx = mancha(0.8), o = new THREE.Vector3((c.min.x + c.max.x) / 2, c.max.y - 0.01, (c.min.z + c.max.z) / 2), e = a.escala || 1, S = [];
      for (let i = 0; i < n; i++) { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tx, transparent: true, depthWrite: false, opacity: 0, color: a.color || '#CFC6BC', rotation: azar(i) * 6 })); escena.add(s); S.push(s); }
      return (t) => { const muere = a.acaba ? 1 - suave((t - cuando(a)) / a.acaba) : 1;
        S.forEach((s, i) => { const v = 2.6 + azar(i + 9), k = ((t + 20) / v + i / n) % 1, y = k * 0.30 * e, ancho = (0.012 + 0.055 * k) * e;
          s.position.set(o.x + e * (0.018 * Math.sin(k * 7 + i * 2.4 + t * 0.7) * (0.3 + k * 1.5) + 0.03 * k * deriva(t * 0.5, 1)), o.y + y, o.z + e * 0.016 * Math.cos(k * 6 + i * 1.7) * k);
          s.scale.setScalar(ancho * 1.9); s.material.opacity = (a.fuerza || 0.2) * muere * Math.sin(Math.PI * Math.pow(k, 0.6)); }); };
    },
    // polvo que flota y solo se nota donde pega la luz
    polvo(a) {
      const n = a.n || 90, c = a.centro || [0, 1.1, -0.6], m = a.medida || [2.6, 1.8, 2.2], g = new THREE.BufferGeometry(), P = new Float32Array(n * 3); g.setAttribute('position', new THREE.BufferAttribute(P, 3));
      const pts = new THREE.Points(g, new THREE.PointsMaterial({ map: mancha(1), size: 0.011, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: a.fuerza || 0.32, color: a.color || '#FFDDB0' })); pts.frustumCulled = false; escena.add(pts);
      return (t) => { for (let i = 0; i < n; i++) for (let j = 0; j < 3; j++) { const v = [0.012, -0.010, 0.009][j] * (0.5 + azar(i * 3 + j)); let x = (azar(i * 7.3 + j * 1.9) + v * t / m[j] * 2 + 0.02 * deriva(t * 0.6, i + j) + 10) % 1; P[i * 3 + j] = c[j] + (x - 0.5) * m[j]; } g.attributes.position.needsUpdate = true; };
    },
    lluvia(a) {
      const n = a.n || 900, P = new Float32Array(n * 6), g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3));
      const l = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: a.color || '#8FA4C8', transparent: true, opacity: a.fuerza || 0.22, depthWrite: false })); l.frustumCulled = false; escena.add(l);
      const aros = []; for (let i = 0; i < 46; i++) { const r = new THREE.Mesh(new THREE.RingGeometry(0.8, 1, 22), new THREE.MeshBasicMaterial({ color: '#9FB2D6', transparent: true, depthWrite: false })); r.rotation.x = -Math.PI / 2; escena.add(r); aros.push(r); }
      return (t) => { for (let i = 0; i < n; i++) { const x = (azar(i) - 0.5) * 8, z = (azar(i + 0.4) - 0.6) * 8, v = 6.5 + azar(i + 2) * 2, y = 5 - ((t * v + azar(i + 5) * 5) % 5); P.set([x + y * 0.06, y, z, x + (y + 0.16) * 0.06, y + 0.16, z], i * 6); } g.attributes.position.needsUpdate = true;
        aros.forEach((r, i) => { const k = (t * 1.6 + azar(i + 8)) % 1, n0 = Math.floor(t * 1.6 + azar(i + 8)); r.position.set((azar(i * 3 + n0) - 0.5) * 5, 0.012, (azar(i * 5 + n0) - 0.7) * 5); r.scale.setScalar(0.01 + 0.06 * k); r.material.opacity = 0.28 * (1 - k); }); };
    },
    // cortina con viento: tela de verdad, y su sombra se mueve con ella
    cortina(a) {
      const ve = a.ventana, w = 0.62, h = 1.5, lados = [];
      for (const s of [-1, 1]) { const g = new THREE.PlaneGeometry(w, h, 26, 30), m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: a.color || '#8D8378', roughness: 0.95, side: THREE.DoubleSide }));
        m.castShadow = m.receiveShadow = true; const c = new THREE.Group(); c.position.set(...ve.pos); c.rotation.y = ve.giro; m.position.set(s * 0.47, 0.66, 0.09); c.add(m); escena.add(c); lados.push([g, g.attributes.position.array.slice(), s]); }
      return (t) => { for (const [g, p0, s] of lados) { const p = g.attributes.position; for (let i = 0; i < p.count; i++) { const x = p0[i * 3], y = p0[i * 3 + 1], q = (h / 2 - y) / h, viento = 0.55 + 0.45 * deriva(t * 0.7, 3);
          p.array[i * 3] = x + s * 0.03 * q * Math.sin(t * 1.1 + s); p.array[i * 3 + 2] = 0.022 * Math.sin(x * 46 + s) * (1 - q * 0.25) + (a.viento || 0.16) * q * q * viento * (0.6 + 0.4 * Math.sin(t * 1.9 - q * 3 + x * 4 + s)); }
        p.needsUpdate = true; g.computeVertexNormals(); } };
    },
  };
  function brillos(id) { const ms = []; if (objetos[id]) objetos[id].traverse(n => { if (n.isMesh) for (const m of [].concat(n.material)) if (m.userData.brilla) ms.push([m, m.emissiveIntensity]); }); return (k) => { for (const [m, e] of ms) m.emissiveIntensity = e * k; }; }

  let exposicion = 1; const exp0 = renderer.toneMappingExposure;
  for (const a of actos) { const g = a.id ? objetos[a.id] : null; if (!PREPARA[a.verbo]) { console.log('acto desconocido', a.verbo); continue; }
    if (['hunde', 'cae', 'desliza', 'mece', 'seva', 'suena', 'gira', 'abre', 'avisa', 'vapor'].includes(a.verbo) && !g) { console.log('acto sin objeto', a.verbo, a.id); continue; }
    try { hechos.push(PREPARA[a.verbo](a, g)); } catch (err) { console.log('acto no se pudo preparar', a.verbo, err); } }
  return {
    cuadro(t) { exposicion = 1; for (const f of hechos) f(t); renderer.toneMappingExposure = exp0 * exposicion; },
    // cámara en mano, con peso: deriva lenta que no se repite. El foco puede pasar de una cosa a otra
    pulso(t, cam, k = 1) { cam.position.x += 0.012 * k * deriva(t * 0.9, 1); cam.position.y += 0.009 * k * deriva(t * 0.8, 6); cam.rotateZ(R(0.28) * k * deriva(t * 0.6, 9)); cam.rotateX(R(0.16) * k * deriva(t * 1.1, 12)); },
    foco(t) { const F = def.foco; if (!F || !F.length) return null; const d = (id) => camara.position.distanceTo(cajaDe(objetos[id]).getCenter(new THREE.Vector3()));
      const L = F.filter(f => objetos[f.id]); if (!L.length) return null; let v = d(L[0].id); for (const f of L.slice(1)) v = entre(v, d(f.id), suave((t - Math.min(f.t, dur * 0.5)) / 0.7)); return v; },
  };
}

// un teléfono con cristal, marco y pantalla que sí alumbra
export function celular(o) {
  const g = new THREE.Group(), w = 0.074, h = 0.156, r = 0.011, s = new THREE.Shape(); const x = -w / 2, y = -h / 2;
  s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r); s.lineTo(x + w, y + h - r); s.quadraticCurveTo(x + w, y + h, x + w - r, y + h); s.lineTo(x + r, y + h); s.quadraticCurveTo(x, y + h, x, y + h - r); s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y);
  const cuerpo = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 0.006, bevelEnabled: true, bevelSize: 0.0012, bevelThickness: 0.0012, bevelSegments: 4, curveSegments: 10 }), new THREE.MeshPhysicalMaterial({ color: '#15161A', roughness: 0.3, metalness: 0.7, clearcoat: 0.4 }));
  cuerpo.castShadow = true; g.add(cuerpo);
  const c = document.createElement('canvas'); c.width = 540; c.height = 1140; const k = c.getContext('2d'), tx = new THREE.CanvasTexture(c); tx.colorSpace = THREE.SRGBColorSpace; tx.anisotropy = 8;
  const mat = new THREE.MeshBasicMaterial({ map: tx }); const p = new THREE.Mesh(new THREE.PlaneGeometry(w * 0.94, h * 0.965), mat); p.position.z = 0.0076; g.add(p);
  const luz = new THREE.PointLight(new THREE.Color(o.luz || '#A9C4FF'), 0, 1.6, 1.7); luz.position.z = 0.16; g.add(luz);
  const letra = (t, px, py, tam, peso, col, ancho) => { k.font = `${peso} ${tam}px "Helvetica Neue", Inter, Arial, sans-serif`; k.fillStyle = col; let l = '', yy = py; for (const w0 of String(t).split(' ')) { if (k.measureText(l + w0).width > ancho && l) { k.fillText(l.trim(), px, yy); yy += tam * 1.25; l = ''; } l += w0 + ' '; } k.fillText(l.trim(), px, yy); return yy; };
  const pinta = (s0, a) => {
    const gr = k.createLinearGradient(0, 0, 200, 1140); gr.addColorStop(0, '#22304E'); gr.addColorStop(1, '#0C1222'); k.fillStyle = gr; k.fillRect(0, 0, 540, 1140); k.textAlign = 'center';
    letra(a.hora || '4:32', 270, 250, 132, 300, '#EAF0FF', 520); k.textAlign = 'left';
    const e = Math.min(1, Math.max(0, (s0 - 0.12) / 0.3)), ee = 1 - Math.pow(1 - e, 3); if (ee <= 0) { tx.needsUpdate = true; return; }
    k.save(); k.globalAlpha = ee; k.translate(0, (1 - ee) * -60); k.fillStyle = 'rgba(232,238,255,0.17)'; k.beginPath(); k.roundRect(28, 370, 484, 250, 38); k.fill();
    letra(a.nombre || 'Mensaje', 66, 442, 42, 600, '#FFFFFF', 410);
    if (a.escribiendo) { const n = Math.floor(s0 * 2.6) % 4; letra('escribiendo' + '.'.repeat(n), 66, 512, 40, 400, '#C9D6F5', 420); } else letra(a.texto || '', 66, 512, 40, 400, '#DCE5FB', 420);
    k.restore(); tx.needsUpdate = true;
  };
  g.userData.pantalla = { mat, luz, pinta, fuerza: o.fuerza || 0.5 }; mat.color.setScalar(0); return g;
}
