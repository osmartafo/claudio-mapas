"""Escenas 3D estilo caricatura (three.js en Chromium sin ventana).

Cada escena 3D del guion trae un "modelo": objetos hechos con formas simples (caja, cilindro, cono, esfera,
toro, cápsula, cuña, engrane, resorte, tubo, plano), animaciones, etiquetas, flechas y movimientos de cámara.
render_escena() guarda los cuadros como JPEG en una carpeta, y el motor de video los usa de fondo
en lugar del mapa. Si algo falla, la escena cae a una tarjeta ilustrada en 2D y el video sale igual.
"""
import base64, os, sys, threading, time
from concurrent.futures import ProcessPoolExecutor, wait
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA_JS = f"{RAIZ}/assets/tres"
_servidor = {}
CUADRO_MS = 20000  # un cuadro que tarda más que esto es un WebGL trabado: la escena cae a tarjeta


def _url():
    """Sirve assets/tres por http local (los módulos de JavaScript no cargan desde file://)."""
    if "url" not in _servidor:
        srv = _Servidor(("127.0.0.1", 0), partial(_Callado, directory=CARPETA_JS))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        _servidor["url"] = f"http://127.0.0.1:{srv.server_address[1]}/escena.html"
    return _servidor["url"]


class _Servidor(ThreadingHTTPServer):
    # la escena pide unos 20 módulos a la vez; con la fila de fábrica (5) se rechazan conexiones y la escena no carga
    request_queue_size = 128
    daemon_threads = True


class _Callado(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def render_escenas(trabajos, ancho=1080, alto=1920, fps=30, aviso=None):
    """trabajos: lista de (modelo, segundos, carpeta). Dibuja cada escena en su carpeta como c00000.jpg..."""
    from playwright.sync_api import sync_playwright
    hechos = 0
    total = sum(max(1, round(seg * fps)) for _, seg, _ in trabajos) or 1
    with sync_playwright() as p:
        # Railway no tiene tarjeta gráfica (swiftshader dibuja con el procesador); en una Mac de pruebas se usa la suya
        gl = os.environ.get("STORY_3D_GL") or ("metal" if sys.platform == "darwin" else "swiftshader")
        nav = p.chromium.launch(args=["--use-gl=angle", f"--use-angle={gl}", "--enable-unsafe-swiftshader",
                                      "--ignore-gpu-blocklist", "--disable-dev-shm-usage"])
        for modelo, seg, carpeta in trabajos:
            os.makedirs(carpeta, exist_ok=True)
            if len([f for f in os.listdir(carpeta) if f.endswith(".jpg")]) == max(1, round(seg * fps)):
                continue  # ya estaba dibujada (por ejemplo al rehacer el video con otro look)
            pag = nav.new_page(viewport={"width": ancho, "height": alto})
            pag.set_default_timeout(60000)
            pag.goto(_url())
            pag.wait_for_function("window.listo === true", timeout=30000)
            # evaluate no tiene tiempo límite propio: una promesa que nunca se resuelve dejaría el hilo colgado
            pag.evaluate(f"([d, w, h]) => Promise.race([window.preparar(d, w, h), new Promise((_, no) => "
                         f"setTimeout(() => no(new Error('preparar trabado')), {CUADRO_MS * 3}))])", [modelo, ancho, alto])
            n = max(1, round(seg * fps))
            for i in range(n):
                datos = pag.evaluate(f"u => Promise.race([window.cuadro(u), new Promise((_, no) => "
                                     f"setTimeout(() => no(new Error('cuadro trabado')), {CUADRO_MS}))])", i / max(1, n - 1))
                with open(f"{carpeta}/c{i:05d}.jpg", "wb") as f:
                    f.write(base64.b64decode(datos.split(",", 1)[1]))
                hechos += 1
                if aviso and hechos % 15 == 0:
                    aviso(hechos / total)
            pag.close()
        nav.close()
    return True


def _trabajador(lote, ancho, alto, fps):
    return render_escenas(lote, ancho, alto, fps)


def _esperar(futuros, limite, cada=2.0, al_tick=None):
    """Espera a que terminen los futuros, con un tiempo límite total. True si terminaron todos a tiempo."""
    fin = time.monotonic() + limite
    while True:
        _, pend = wait(futuros, timeout=max(0.0, min(cada, fin - time.monotonic())))
        if al_tick:
            al_tick()
        if not pend:
            return True
        if time.monotonic() >= fin:
            return False


def _matar(ex):
    """Mata los procesos del grupo (y con ellos su Chromium): un WebGL colgado no muere solo."""
    for proc in list((getattr(ex, "_processes", None) or {}).values()):
        try:
            proc.kill()
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)


def render_paralelo(trabajos, ancho=720, alto=1280, fps=30, aviso=None):
    """Reparte las escenas entre varios navegadores para tardar menos. Se dibuja a 720x1280 y el motor lo escala.
    Con tiempo límite total (STORY_3D_LIMITE segundos; por omisión 2 min más 3 s por cuadro de cada navegador):
    si vence, se matan los navegadores y se lanza TimeoutError, así la escena cae a tarjeta y la cola no se queda tomada."""
    import multiprocessing as mp
    n = max(1, min(len(trabajos), int(os.environ.get("STORY_3D_PROCESOS", min(4, os.cpu_count() or 2)))))
    lotes = [[] for _ in range(n)]
    for k, tr in enumerate(sorted(trabajos, key=lambda x: -x[1])):
        min(lotes, key=lambda l: sum(x[1] for x in l)).append(tr)
    total = sum(max(1, round(seg * fps)) for _, seg, _ in trabajos) or 1
    limite = float(os.environ.get("STORY_3D_LIMITE") or 0) or 120 + 3.0 * total / n

    def avance():
        if aviso:
            listos = sum(len(os.listdir(c)) for _, _, c in trabajos if os.path.isdir(c))
            aviso(min(1.0, listos / total))

    ex, colgado = ProcessPoolExecutor(n, mp_context=mp.get_context("spawn")), False
    try:
        futuros = [ex.submit(_trabajador, l, ancho, alto, fps) for l in lotes if l]
        if not _esperar(futuros, limite, al_tick=avance):
            colgado = True
            _matar(ex)
            raise TimeoutError(f"Las escenas 3D tardaron más de {limite:.0f} s")
        for f in futuros:
            f.result()
    finally:
        ex.shutdown(wait=not colgado, cancel_futures=True)
