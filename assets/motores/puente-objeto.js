/* Puente entre los objetos blandos (gelatina, pastel, plastilina) y el bot. Usa el director del motor, que avanza el guion
   con el tiempo exacto; aquí se le hace esperar en cada cuadro hasta que el bot pide el siguiente. */
(function () {
  'use strict';
  var pedir = null, entregar = null, fallo = null, mesa = document.createElement('canvas');
  // el motor original es de día: aquí se revela como el resto de STORY, a media luz y con las orillas en sombra
  function revelar(lienzo) {
    var W = mesa.width = lienzo.width, H = mesa.height = lienzo.height, c = mesa.getContext('2d');
    c.filter = 'brightness(.62) contrast(1.16) saturate(1.05)'; c.drawImage(lienzo, 0, 0); c.filter = 'none';
    var g = c.createRadialGradient(W / 2, H * .5, W * .28, W / 2, H * .5, H * .62);
    g.addColorStop(0, 'rgba(6,8,18,0)'); g.addColorStop(.55, 'rgba(6,8,18,.55)'); g.addColorStop(1, 'rgba(6,8,18,.94)');
    c.fillStyle = g; c.fillRect(0, 0, W, H);
    return mesa.toDataURL('image/jpeg', .92);
  }
  window.preparar = async function (m, W, H) {
    var n = m._n || 60, fps = m._fps || 15;
    var r = Director.parse({ formato: [W, H], fps: fps, duracion: n / fps, inicio: m.inicio || {}, eventos: m.eventos || [] });
    if (r.errores.length) throw new Error(r.errores.join('; '));
    r.plan.frames = n; r.plan.W = W; r.plan.H = H;
    var primero = new Promise(function (ok) { pedir = ok; });
    Director.run(r.plan, async function (lienzo) {
      var img = revelar(lienzo);  // en cuanto se dibuja: después el navegador vacía el lienzo
      await primero;
      primero = new Promise(function (ok) { pedir = ok; }); entregar(img);
    }).catch(function (e) { fallo = e; if (entregar) entregar(null); });
  };
  window.cuadro = function () {
    if (fallo) return Promise.reject(fallo);
    return new Promise(function (ok, no) { entregar = function (x) { x ? ok(x) : no(fallo); }; pedir(); });
  };
  (function espera() { if (window.Director && window.__postre && window.__postre.pageReady) setTimeout(function () { window.listo = true; }, 300); else setTimeout(espera, 50); })();
})();
