// Base: materiales con contraluz, luces, cielo, reflejo del piso y partículas. Lo usan todos los lugares.
import * as THREE from 'three';

export const lim = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const suave = x => { x = lim(x); return x * x * (3 - 2 * x); };
export const entre = (a, b, k) => a + (b - a) * k;
export const azar = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
export const RIM = { value: new THREE.Color('#8FA8FF') };   // color del contraluz, lo decide cada lugar

const guardados = new Map();
export function mat(color, { rim = 0.35, brillo = 0, ruido = 0 } = {}) {
  const clave = `${color}|${rim}|${brillo}|${ruido}`; if (guardados.has(clave)) return guardados.get(clave);
  const m = new THREE.MeshLambertMaterial({ color: new THREE.Color(color) });
  if (brillo) { m.emissive = new THREE.Color(color); m.emissiveIntensity = brillo; }
  m.onBeforeCompile = sh => {
    sh.uniforms.uRim = RIM; sh.uniforms.uFR = { value: rim }; sh.uniforms.uRu = { value: ruido };
    sh.vertexShader = 'varying vec3 vMundo;\n' + sh.vertexShader.replace('#include <project_vertex>', `#include <project_vertex>
      { vec4 mw = vec4(transformed, 1.0);
      #ifdef USE_INSTANCING
        mw = instanceMatrix * mw;
      #endif
      vMundo = (modelMatrix * mw).xyz; }`);
    sh.fragmentShader = `varying vec3 vMundo; uniform vec3 uRim; uniform float uFR, uRu;
      float hz(vec3 p){ p = fract(p * .3183 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
      float rz(vec3 x){ vec3 i = floor(x), f = fract(x); f = f*f*(3.-2.*f); return mix(mix(mix(hz(i),hz(i+vec3(1,0,0)),f.x),mix(hz(i+vec3(0,1,0)),hz(i+vec3(1,1,0)),f.x),f.y),mix(mix(hz(i+vec3(0,0,1)),hz(i+vec3(1,0,1)),f.x),mix(hz(i+vec3(0,1,1)),hz(i+vec3(1,1,1)),f.x),f.y),f.z); }\n`
      + sh.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
        if (uRu > 0.) { float n = rz(vMundo * 3.) * .6 + rz(vMundo * 14.) * .4; diffuseColor.rgb *= 1. + uRu * (n - .5) * 2.; }`)
        .replace('#include <opaque_fragment>', `{ float f = pow(1. - abs(dot(normalize(normal), normalize(vViewPosition))), 2.6); outgoingLight += uRim * f * uFR * (.35 + diffuseColor.rgb); if (!(outgoingLight.r + outgoingLight.g + outgoingLight.b >= 0.)) outgoingLight = diffuseColor.rgb * .1; }
        #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => 'mundo';
  guardados.set(clave, m); return m;
}
export const luzMat = (color, fuerza = 1) => new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(fuerza), toneMapped: true });
export function malla(g, m, x = 0, y = 0, z = 0, sombra = true) { const k = new THREE.Mesh(g, m); k.position.set(x, y, z); k.castShadow = sombra; k.receiveShadow = true; return k; }
export const caja = (w, h, d, m, x, y, z, s) => malla(new THREE.BoxGeometry(w, h, d), m, x, y, z, s);
export const tubo = (r, h, m, x, y, z, n = 10, r2 = r) => malla(new THREE.CylinderGeometry(r2, r, h, n), m, x, y, z);
export function soga(puntos, r, m, n = 24) { return malla(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(puntos.map(p => new THREE.Vector3(...p))), n, r, 5), m); }

export function lienzo(w, h, pinta, repite) {
  const c = document.createElement('canvas'); c.width = w; c.height = h; pinta(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; if (repite) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...repite); } return t;
}
let _halo; export function halo(color, tam, fuerza = 1) {
  _halo = _halo || lienzo(128, 128, x => { const g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(.18, 'rgba(255,255,255,.42)'); g.addColorStop(.5, 'rgba(255,255,255,.10)'); g.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(0, 0, 128, 128); });
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: _halo, color: new THREE.Color(color), opacity: fuerza, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false })); s.scale.setScalar(tam); return s;
}

// cielo: tres colores, estrellas que titilan, nubes que avanzan y un sol o luna con su resplandor
export function cielo(esc, { alto, medio, bajo, nube = '#000000', nubes = 0, estrellas = 0, astro = [0, .3, -1], astroColor = '#FFE9C9', astroTam = .03, resplandor = .4 }) {
  const u = { t: { value: 0 }, A: { value: new THREE.Color(alto) }, M: { value: new THREE.Color(medio) }, B: { value: new THREE.Color(bajo) }, N: { value: new THREE.Color(nube) }, kn: { value: nubes }, ke: { value: estrellas }, S: { value: new THREE.Vector3(...astro).normalize() }, SC: { value: new THREE.Color(astroColor) }, st: { value: astroTam }, sr: { value: resplandor } };
  const m = new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, fog: false, uniforms: u, vertexShader: 'varying vec3 d; void main(){ d = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.); }',
    fragmentShader: `varying vec3 d; uniform float t, kn, ke, st, sr; uniform vec3 A, M, B, N, S, SC;
      float h(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
      float r(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f); return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y); }
      float fb(vec2 p){ float a = .5, s = 0.; for (int i = 0; i < 4; i++) { s += a * r(p); p = p * 2.03 + 7.1; a *= .5; } return s; }
      void main(){ vec3 n = normalize(d); float y = n.y; vec3 c = mix(B, M, smoothstep(-.02, .20, y)); c = mix(c, A, smoothstep(.15, .72, y));
        float s = max(0., dot(n, S)); c += SC * sr * (pow(s, 7.) * .30 + pow(s, 60.) * .5);
        if (ke > 0.) { vec2 q = vec2(atan(n.x, n.z) * 60., y * 95.), i = floor(q); float k = h(i); vec2 o = fract(q) - .5 - (vec2(h(i + 3.), h(i + 9.)) - .5) * .6; if (k > .90) c += vec3(.85, .9, 1.) * ke * smoothstep(.10, .0, length(o)) * (k - .90) * 10. * (.65 + .35 * sin(t * 2.2 + k * 900.)) * smoothstep(.04, .3, y); }
        if (kn > 0.) { vec2 q = n.xz / (abs(y) + .16) * vec2(.8, 1.9); float f = smoothstep(.46, .82, fb(q + vec2(t * .035, 0.))); c = mix(c, mix(N, SC, pow(s, 5.) * .75), f * kn * smoothstep(.01, .16, y)); }
        c = mix(c, SC * 1.5, smoothstep(cos(st), cos(st * .86), s) * step(.0001, st)); gl_FragColor = vec4(c, 1.); }` });
  const k = new THREE.Mesh(new THREE.SphereGeometry(180, 40, 24), m); k.renderOrder = -10; k.userData.cielo = true; esc.add(k); return { malla: k, tic: t => { u.t.value = t; } };
}

// piso mojado o agua: dibuja el mundo de cabeza a media resolución y lo rompe con ondas
export class Reflejo {
  constructor(w, h, { color = '#10131C', fuerza = .6, onda = .02, escala = 1, agua = 0, sol = '#FFB070', solDir = [0, .2, -1], y = 0, lluvia = 0, charco = 0, base = null }) {
    this.y = y; this.rt = new THREE.WebGLRenderTarget(304, 540, { type: THREE.HalfFloatType }); this.cam = new THREE.PerspectiveCamera(); this.M = new THREE.Matrix4();
    this.u = { t: { value: 0 }, tex: { value: this.rt.texture }, tm: { value: this.M }, C: { value: new THREE.Color(color) }, C2: { value: new THREE.Color(base || color) }, k: { value: fuerza }, o: { value: onda }, e: { value: escala }, ag: { value: agua }, ll: { value: lluvia }, ch: { value: charco }, SC: { value: new THREE.Color(sol) }, S: { value: new THREE.Vector3(...solDir).normalize() }, fc: { value: new THREE.Color() }, fd: { value: 0 }, nl: { value: 0 }, lp: { value: Array.from({ length: 6 }, () => new THREE.Vector4()) }, lc: { value: Array.from({ length: 6 }, () => new THREE.Color(0)) } };
    this.malla = new THREE.Mesh(new THREE.PlaneGeometry(w, h).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({ uniforms: this.u,
      vertexShader: 'uniform mat4 tm; varying vec4 q; varying vec3 w; void main(){ vec4 m = modelMatrix * vec4(position,1.); w = m.xyz; q = tm * m; gl_Position = projectionMatrix * viewMatrix * m; }',
      fragmentShader: `varying vec4 q; varying vec3 w; uniform sampler2D tex; uniform float t,k,o,e,ag,fd,ll,ch; uniform vec3 C,C2,SC,S,fc; uniform vec4 lp[6]; uniform vec3 lc[6];
        float h(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
        float r(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f); return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y); }
        float al(vec2 p){ return r(p + vec2(t*.55, t*.21)) * .5 + r(p * 2.1 - vec2(t*.4, -t*.5)) * .3 + r(p * 4.7 + vec2(-t*.8, t*.6)) * .2; }
        void main(){ vec3 v = cameraPosition - w; float d = length(v); v /= d; vec2 p = w.xz * e; float E = .06;
          float a = al(p); vec2 g = vec2(al(p + vec2(E,0.)) - a, al(p + vec2(0.,E)) - a) / E;
          if (ll > 0.) for (int i = 0; i < 3; i++) { vec2 z = w.xz * (2.2 + float(i)) + float(i) * 5.7, c = floor(z); float f = fract(t * .9 + h(c + float(i))); vec2 y = fract(z) - .5 - (vec2(h(c + 2.), h(c + 5.)) - .5) * .5; float R = length(y); g += normalize(y + 1e-4) * sin((R - f * .42) * 60.) * smoothstep(.09, 0., abs(R - f * .42)) * (1. - f) * ll; }
          g *= mix(1., .3, smoothstep(6., 45., d));
          vec3 N = normalize(vec3(-g.x * o * 6., 1., -g.y * o * 6.)); float fr = pow(1. - max(dot(N, v), 0.), 3.);
          vec2 uv = q.xy / q.w + g * o * vec2(1., 1.7) * min(1., 6. / d + .25); vec3 rf = texture2D(tex, clamp(uv, .002, .998)).rgb;
          float mj = ch > 0. ? smoothstep(.42, .60, r(w.xz * .55) * .65 + r(w.xz * 1.7) * .35 + ch * .2) : 1.;
          float gr = r(w.xz * 9.) * .5 + r(w.xz * 31.) * .5; vec3 pi = mix(C2 * (.65 + .7 * gr), C, mj);
          for (int i = 0; i < 6; i++) { vec3 L = lp[i].xyz - w; float D = dot(L, L); pi += (C2 * 1.6 + .015) * lc[i] * (L.y / sqrt(D)) / (1. + D) * (1. - ag); }
          vec3 c = mix(pi, rf, clamp(k * mix(.25, 1., mj) * (.38 + .75 * fr), 0., 1.));
          if (ag > 0.) { vec3 H = normalize(v + S); c += SC * pow(max(dot(N, H), 0.), 140.) * ag * 1.6; c += SC * ag * .05 * smoothstep(.55, .9, a); }
          float f = 1. - exp(-fd * fd * d * d); gl_FragColor = vec4(mix(c, fc, f), 1.); }` }));
    this.malla.position.y = y;
  }
  luces(ls) { ls.slice(0, 6).forEach((l, i) => { l.updateWorldMatrix(true, false); const p = new THREE.Vector3().setFromMatrixPosition(l.matrixWorld); this.u.lp.value[i].set(p.x, p.y, p.z, 1); this.u.lc.value[i].copy(l.color).multiplyScalar(l.intensity); }); }
  dibujar(rend, esc, cam, t) {
    this.u.t.value = t; if (esc.fog) { this.u.fc.value.copy(esc.fog.color); this.u.fd.value = esc.fog.density; }
    const v = this.cam, y = this.y, d = new THREE.Vector3(); cam.updateMatrixWorld(); cam.getWorldDirection(d);
    v.fov = cam.fov; v.aspect = cam.aspect; v.near = cam.near; v.far = cam.far; v.position.set(cam.position.x, 2 * y - cam.position.y, cam.position.z); v.up.set(0, -1, 0); v.lookAt(v.position.x + d.x, v.position.y - d.y, v.position.z + d.z); v.updateProjectionMatrix(); v.updateMatrixWorld();
    this.M.set(.5, 0, 0, .5, 0, .5, 0, .5, 0, 0, .5, .5, 0, 0, 0, 1).multiply(v.projectionMatrix).multiply(v.matrixWorldInverse);
    const clip = rend.clippingPlanes, som = rend.shadowMap.autoUpdate; rend.shadowMap.autoUpdate = false; rend.clippingPlanes = [new THREE.Plane(new THREE.Vector3(0, 1, 0), -y + .01)]; this.malla.visible = false;
    rend.setRenderTarget(this.rt); rend.clear(); rend.render(esc, v); rend.setRenderTarget(null); this.malla.visible = true; rend.clippingPlanes = clip; rend.shadowMap.autoUpdate = som;
  }
}

// partículas que se calculan solas: lluvia, pétalos, luciérnagas, polvo
export function particulas(esc, n, tipo, { centro = [0, 0, 0], caja: b = [10, 6, 10], color = '#ffffff', tam = 1, vel = 1 } = {}) {
  const geo = tipo === 'lluvia' ? new THREE.PlaneGeometry(.006, .42) : tipo === 'petalo' ? new THREE.CircleGeometry(.045, 6).scale(1, .62, 1) : new THREE.CircleGeometry(.022, 10);
  const m = new THREE.MeshBasicMaterial({ color: new THREE.Color(color), transparent: true, opacity: tipo === 'lluvia' ? .30 : tipo === 'polvo' ? .35 : 1, side: THREE.DoubleSide, depthWrite: tipo === 'petalo', blending: tipo === 'petalo' ? THREE.NormalBlending : THREE.AdditiveBlending });
  const k = new THREE.InstancedMesh(geo, m, n); k.frustumCulled = false; esc.add(k); const o = new THREE.Object3D(), f = x => x - Math.floor(x);
  return (t, cam) => { for (let i = 0; i < n; i++) {
    const a = azar(i), c = azar(i + 1000), d = azar(i + 2000), e = azar(i + 3000); let x = (a - .5) * b[0], y, z = (c - .5) * b[2]; o.scale.setScalar(tam * (.6 + .8 * e)); o.rotation.set(0, 0, 0);
    if (tipo === 'lluvia') { y = (1 - f(d + t * vel * (1.7 + .5 * e))) * b[1]; x -= y * .06; { const D = Math.hypot(cam.position.x - x - centro[0], cam.position.z - z - centro[2]); o.scale.set(D < 1.6 ? 0 : Math.min(1, .35 + D * .12), D < 1.6 ? 0 : 1, 1); } o.rotation.set(0, Math.atan2(cam.position.x - x - centro[0], cam.position.z - z - centro[2]), .06); }
    else if (tipo === 'petalo') { const v = f(d + t * .055 * vel * (.7 + .6 * e)); y = (1 - v) * b[1]; x += Math.sin(t * .9 + i) * .35 + v * 1.3; z += Math.cos(t * .7 + i * 2) * .3; o.rotation.set(t * (1 + e) + i, t * .8 + i * 3, i); }
    else { y = d * b[1] + Math.sin(t * .5 * vel + i) * .25; x += Math.sin(t * .31 * vel + i * 1.7) * .5; z += Math.cos(t * .27 * vel + i * 2.3) * .5; o.lookAt(cam.position.x - centro[0], cam.position.y - centro[1], cam.position.z - centro[2]); const p = tipo === 'luciernaga' ? Math.max(0, Math.sin(t * (1.1 + e) + i * 4)) ** 2 : .7; o.scale.multiplyScalar(.05 + p); }
    o.position.set(x + centro[0], y + centro[1], z + centro[2]); if (tipo !== 'lluvia') { o.scale.multiplyScalar((tipo === 'polvo' ? .5 : .75) * suave((o.position.distanceTo(cam.position) - 1.2) / 2.2)); if (tipo !== 'petalo') o.lookAt(cam.position); } o.updateMatrix(); k.setMatrixAt(i, o.matrix); } k.instanceMatrix.needsUpdate = true; };
}
