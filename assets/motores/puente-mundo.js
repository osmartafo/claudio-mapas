/* Puente entre los mundos (bahía, jardín, barrio) y el bot. Sustituye al Estudio de video de la página:
   el bot pide cuadro por cuadro con preparar(modelo, ancho, alto) y cuadro(u), igual que en tres/escena.html. */
function Director(w) {
  'use strict';
  var C = { pos: new THREE.Vector3(), look: new THREE.Vector3(), fov: 60, roll: 0 }, toma = null, dur = 4, n = 1, fps = 15, reloj = 0, ahora = 0, hecho = -1;
  function suave(u) { return u < .5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2; }
  // arranque y freno muy leves: la toma se corta en movimiento, nunca parada
  function curva(u) { return .75 * u + .25 * suave(u); }
  function camara() {
    if (!toma.cam) return;  // sin cam: la cámara propia del mundo (paseo, lancha)
    var s = Math.max(0, reloj), c = w.camera; C.fov = c.fov; C.roll = 0;
    toma.cam(curva(Math.min(1, s / dur)), s, dur, C);
    c.position.copy(C.pos); c.up.set(0, 1, 0); c.lookAt(C.look); if (C.roll) c.rotateZ(C.roll);
    if (Math.abs(c.fov - C.fov) > .01) { c.fov = C.fov; c.updateProjectionMatrix(); }
  }
  function tamano(W, H) {
    w.renderer.setPixelRatio(1); w.renderer.setSize(W, H, false);
    if (w.composer) { w.composer.setPixelRatio(1); w.composer.setSize(W, H); }
    w.camera.aspect = W / H; w.camera.updateProjectionMatrix();
  }
  function paso(ms) { ahora += ms; w.frame(ahora); }
  window.preparar = async function (m, W, H) {
    var sem = (m.semilla || 7) % 2147483646 + 1;
    Math.random = function () { sem = sem * 16807 % 2147483647; return (sem - 1) / 2147483646; };
    toma = w.presets[m.toma]; if (!toma) throw new Error('toma desconocida: ' + m.toma);
    n = m._n || 60; fps = m._fps || 15; dur = n / fps;
    w.DIR.busy = true; await new Promise(function (r) { setTimeout(r, 60); });
    if (w.onRecordStart) w.onRecordStart();
    ahora = performance.now(); w.setLast(ahora); if (toma.start) toma.start();
    w.DIR.override = camara;
    // el mundo ya viene en marcha: se adelanta unos segundos en chiquito, que casi no cuesta
    tamano(48, 84); for (var k = 0; k < Math.round((m.adelanto == null ? .6 : m.adelanto) * 10); k++) paso(100);
    tamano(W, H); hecho = -1; paso(1);
  };
  window.cuadro = async function (u) {
    var i = Math.round(u * (n - 1)); reloj = i / fps;
    paso(1000 / fps * Math.max(1, i - hecho)); hecho = i;
    return w.canvas.toDataURL('image/jpeg', .92);
  };
  window.tomas = Object.keys(w.presets); window.listo = true;
  return { open: function () {}, close: function () {}, state: {}, record: function () {} };
}
