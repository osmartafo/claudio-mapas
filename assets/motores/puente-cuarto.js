/* Puente entre el cuarto iluminado por un monitor y el bot. Se abre con ?video, así el motor no corre solo. */
(function () {
  'use strict';
  var V = window.LitRoomVideo, n = 60;
  // en STORY el monitor solo muestra el mensaje: sin pestañas, marca ni ayudas del proyecto original
  var css = document.createElement('style');
  css.textContent = '#page .bar,#page .hint,#page .transport{visibility:hidden!important}';
  document.head.appendChild(css);
  window.preparar = async function (m, W, H) {
    var G = V.guion, fps = m._fps || 15; n = m._n || 60;
    for (var k in G) delete G[k];
    Object.assign(G, m.guion, { formato: [W, H], fps: fps, dur: n / fps, muestras: m.muestras || 2 });
    await V.listo;
  };
  window.cuadro = function (u) { return V.frame(Math.round(u * (n - 1)), .92); };
  window.modo = function () { return window.__lr && window.__lr.mode; };
  V.listo.then(function () { window.listo = true; });
})();
