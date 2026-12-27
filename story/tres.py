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
CARPETA_JS = f"{RAIZ}/assets"
_servidor = {}
CUADRO_MS = 90000  # un cuadro que tarda más que esto es un WebGL trabado. El primero de cada escena es lento: ahí se preparan los materiales
CALLADO = 240      # segundos sin un solo cuadro nuevo para darlas por trabadas. Mientras avancen, se les espera


def _url(pagina="tres/escena.html"):
    """Sirve assets por http local (los módulos de JavaScript no cargan desde file://)."""
    if "url" not in _servidor:
        srv = _Servidor(("127.0.0.1", 0), partial(_Callado, directory=CARPETA_JS))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        _servidor["url"] = f"http://127.0.0.1:{srv.server_address[1]}/"
    return _servidor["url"] + pagina


class _Servidor(ThreadingHTTPServer):
    # la escena pide unos 20 módulos a la vez; con la fila de fábrica (5) se rechazan conexiones y la escena no carga
    request_queue_size = 128
    daemon_threads = True


class _Callado(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def cuadros_de(seg, fps):
    return max(1, round(seg * fps))


def completa(carpeta, seg, fps):
    """¿Ya están todos los cuadros de esa escena?"""
    return os.path.isdir(carpeta) and len([f for f in os.listdir(carpeta) if f.endswith(".jpg")]) == cuadros_de(seg, fps)


def ajuste_luz(rutas):
    """Mira unos cuadros de la toma: si está quemada regresa un factor para bajar la exposición, si está negra uno
    para subirla, y None si está bien."""
    try:
        import numpy as np
        from PIL import Image
        medias, quemado = [], []
        for f in rutas:
            g = np.asarray(Image.open(f).convert("L").resize((76, 135)), dtype=np.float32) / 255
            medias.append(g.mean())
            quemado.append((g > 0.94).mean())
        media, q = float(np.mean(medias)), float(np.mean(quemado))
        if q > 0.05 or media > 0.6:  # también manchas quemadas grandes (faros, ventanas), no solo toda la toma
            return 0.62
        if media < 0.05:
            return 1.8
    except Exception as err:
        print("revisión de luz:", err)
    return None


def _dibujar(nav, modelo, seg, carpeta, ancho, alto, fps, al_cuadro):
    """Una escena completa. Primero dibuja tres cuadros sueltos y revisa la luz: si sale quemada o negra se corrige ahí,
    con tres cuadros gastados en vez de la toma entera. Esos tres ya no se vuelven a dibujar."""
    n = cuadros_de(seg, fps)
    modelo = dict(modelo, _dur=modelo.get("_dur") or round(seg, 3))
    pag = nav.new_page(viewport={"width": ancho, "height": alto})
    try:
        pag.set_default_timeout(60000)
        pag.goto(_url("tres/mundo.html" if modelo.get("mundo") else "tres/escena.html"))
        pag.wait_for_function("window.listo === true", timeout=30000)

        def preparar():
            # evaluate no tiene tiempo límite propio: una promesa que nunca se resuelve dejaría el hilo colgado
            pag.evaluate(f"([d, w, h]) => Promise.race([window.preparar(d, w, h), new Promise((_, no) => "
                         f"setTimeout(() => no(new Error('preparar trabado')), {CUADRO_MS * 3}))])", [modelo, ancho, alto])

        def cuadro(i):
            datos = pag.evaluate(f"u => Promise.race([window.cuadro(u), new Promise((_, no) => "
                                 f"setTimeout(() => no(new Error('cuadro trabado')), {CUADRO_MS}))])", i / max(1, n - 1))
            ruta = f"{carpeta}/c{i:05d}.jpg"
            with open(ruta, "wb") as f:
                f.write(base64.b64decode(datos.split(",", 1)[1]))
            return ruta

        preparar()
        listos = set()
        if not modelo.get("_reexpuesta"):  # los lugares de amor ya traen su luz probada
            for _ in range(4):
                listos = {0, n // 2, n - 1}
                k = ajuste_luz([cuadro(i) for i in sorted(listos)])
                if not k or _ == 3:  # tres correcciones como mucho
                    break
                modelo = dict(modelo, exposicion=round((modelo.get("exposicion") or (0.9 if not modelo.get("ambiente") else 0.85)) * k, 3))
                pag.goto(_url("tres/mundo.html" if modelo.get("mundo") else "tres/escena.html"))
                pag.wait_for_function("window.listo === true", timeout=30000)
                preparar()
        for i in range(n):
            if i not in listos:
                cuadro(i)
            al_cuadro()
    finally:
        try:
            pag.close()
        except Exception:
            pass


def render_escenas(trabajos, ancho=1080, alto=1920, fps=30, aviso=None):
    """trabajos: lista de (modelo, segundos, carpeta). Dibuja cada escena en su carpeta como c00000.jpg... Una escena que
    falla no tumba a las demás: se borra lo que alcanzó a dibujar, se abre otro navegador y se sigue. Regresa las que fallaron."""
    import shutil
    from playwright.sync_api import sync_playwright
    hechos, fallaron = 0, []
    total = sum(cuadros_de(seg, fps) for _, seg, _ in trabajos) or 1

    def al_cuadro():
        nonlocal hechos
        hechos += 1
        if aviso and hechos % 15 == 0:
            aviso(hechos / total)

    with sync_playwright() as p:
        # Railway no tiene tarjeta gráfica (swiftshader dibuja con el procesador); en una Mac de pruebas se usa la suya
        gl = os.environ.get("STORY_3D_GL") or ("metal" if sys.platform == "darwin" else "swiftshader")
        abrir = lambda: p.chromium.launch(args=["--use-gl=angle", f"--use-angle={gl}", "--enable-unsafe-swiftshader",
                                                "--ignore-gpu-blocklist", "--disable-dev-shm-usage"])
        nav = abrir()
        for modelo, seg, carpeta in trabajos:
            os.makedirs(carpeta, exist_ok=True)
            if completa(carpeta, seg, fps):
                continue  # ya estaba dibujada (por ejemplo al rehacer el video con otro look)
            try:
                _dibujar(nav, modelo, seg, carpeta, ancho, alto, fps, al_cuadro)
            except Exception as err:
                print(f"Escena 3D {os.path.basename(carpeta)} falló:", str(err)[:300])
                fallaron.append(carpeta)
                shutil.rmtree(carpeta, ignore_errors=True)
                try:
                    nav.close()
                except Exception:
                    pass
                nav = abrir()
        nav.close()
    return fallaron


def _trabajador(lote, ancho, alto, fps):
    return render_escenas(lote, ancho, alto, fps)


def _esperar(futuros, limite, callado, contar, cada=2.0):
    """Espera a que terminen. Regresa None si terminaron, o por qué se dejó de esperar: porque ya no sale ningún cuadro nuevo
    (callado) o porque se acabó el tiempo total (limite). Ir lento no es motivo para cortar."""
    inicio = visto = time.monotonic()
    ultimo = contar()
    while True:
        _, pend = wait(futuros, timeout=cada)
        if not pend:
            return None
        ahora, van = time.monotonic(), contar()
        if van != ultimo:
            ultimo, visto = van, ahora
        if ahora - visto > callado:
            return f"llevan {callado:.0f} s sin avanzar"
        if ahora - inicio > limite:
            return f"tardaron más de {limite:.0f} s"


def _matar(ex):
    """Mata los procesos del grupo (y con ellos su Chromium): un WebGL colgado no muere solo."""
    for proc in list((getattr(ex, "_processes", None) or {}).values()):
        try:
            proc.kill()
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)


def render_paralelo(trabajos, ancho=720, alto=1280, fps=30, aviso=None):
    """Reparte las escenas entre varios navegadores: cada uno toma la siguiente en cuanto se desocupa. Se dibuja chico y el motor lo escala.
    Solo se corta si dejan de salir cuadros (STORY_3D_CALLADO) o si pasa el tope total (STORY_3D_LIMITE, una hora): entonces se matan los
    navegadores y se lanza TimeoutError, así la cola no se queda tomada. Regresa las carpetas que fallaron; las demás quedan completas."""
    import multiprocessing as mp
    from . import maquina
    n = max(1, min(len(trabajos), int(os.environ.get("STORY_3D_PROCESOS") or maquina.dibujantes())))
    total = sum(cuadros_de(seg, fps) for _, seg, _ in trabajos) or 1
    limite, callado = float(os.environ.get("STORY_3D_LIMITE") or 3600), float(os.environ.get("STORY_3D_CALLADO") or CALLADO)

    def contar():
        listos = sum(len(os.listdir(c)) for _, _, c in trabajos if os.path.isdir(c))
        if aviso:
            aviso(min(1.0, listos / total))
        return listos

    ex, colgado = ProcessPoolExecutor(n, mp_context=mp.get_context("spawn")), False
    try:
        futuros = [ex.submit(_trabajador, [t], ancho, alto, fps) for t in sorted(trabajos, key=lambda x: -x[1])]
        por = _esperar(futuros, limite, callado, contar)
        if por:
            colgado = True
            _matar(ex)
            raise TimeoutError(f"Las escenas 3D {por}")
        return [c for f in futuros for c in f.result() or []]
    finally:
        ex.shutdown(wait=not colgado, cancel_futures=True)
