"""Registro de errores para revisión automática.

Cada error que el bot registra con logging.exception se guarda en /data/errores.json (los últimos 200),
sin llaves ni tokens. Un servidor web mínimo los muestra en
  /salud     si el bot está vivo y si está produciendo un video en este momento
  /errores   la lista de errores, en JSON. Solo con la clave de la variable STORY_MONITOR_CLAVE:
             /errores?clave=LA_CLAVE o el encabezado X-Clave. Sin esa variable, /errores no existe.
  /taller/...   la fila de escenas para la Mac del dueño (story/taller.py), con su propia clave
  /diagnostico  la revisión completa de servicios y piezas (story/salud.py), con la misma clave
Para que se vea desde fuera, en Railway hay que generar un dominio público para el servicio
(Settings, Networking, Generate Domain). Una tarea programada lo lee cada 48 horas y corrige el código.
"""
import hmac, json, logging, os, re, shutil, threading, time, traceback, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .datos import guardar_json

CARPETA = "/data" if os.path.isdir("/data") else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "datos_locales")
ARCHIVO = os.path.join(CARPETA, "errores.json")
INICIO = time.time()
VERSION = os.environ.get("RAILWAY_GIT_COMMIT_SHA", "")[:7]
estado_bot = {"ahora": None}
_publicos = {}  # nombre aleatorio -> (ruta, vence): videos que Instagram descarga por su cuenta


def compartir_video(ruta, minutos=120):
    """Deja el video disponible unas horas en https://DOMINIO/v/<nombre aleatorio>.mp4 para que Instagram lo descargue."""
    import secrets
    dominio = os.environ.get("RAILWAY_PUBLIC_DOMAIN") or os.environ.get("STORY_DOMINIO")
    if not dominio:
        return None
    nombre = secrets.token_urlsafe(24)
    ahora = time.time()
    for k in [k for k, (_, v) in _publicos.items() if v < ahora]:
        _publicos.pop(k, None)
    _publicos[nombre] = (ruta, ahora + minutos * 60)
    return f"https://{dominio}/v/{nombre}.mp4"
_candado = threading.Lock()

_PATRONES = [
    (re.compile(r"EAA[A-Za-z0-9]{20,}"), "EAA***"),
    (re.compile(r"GOCSPX-[\w-]+"), "GOCSPX-***"),
    (re.compile(r"sk-ant-[\w-]+"), "sk-ant-***"),
    (re.compile(r"1//[\w-]{6,}"), "1//***"),            # permisos de Google (YouTube)
    (re.compile(r"ya29\.[\w.-]+"), "ya29.***"),
    (re.compile(r"\b(act|rft)\.[\w.!*-]{6,}"), r"\1.***"),  # permisos de TikTok
    (re.compile(r"bot\d{6,}:[\w-]+"), "bot***"),
    (re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}"), "***"),
    (re.compile(r"(access_token|token|key|secret|code|refresh_token)=([^&\s\"']+)", re.I), r"\1=***"),
    (re.compile(r"(Bearer|OAuth)\s+[\w.\-]+", re.I), r"\1 ***"),
]


def limpiar(texto):
    """Quita cualquier llave o token del texto antes de guardarlo o mostrarlo."""
    t = str(texto)
    for v in os.environ.values():
        v = v.strip()
        if len(v) >= 16 and v in t:
            t = t.replace(v, "***")
    for p, r in _PATRONES:
        t = p.sub(r, t)
    return t


def _leer():
    try:
        return json.load(open(ARCHIVO))
    except Exception:
        return []


def registrar(donde, mensaje, detalle=""):
    with _candado:
        lista = _leer()
        lista.append({"cuando": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()) + " UTC", "donde": donde,
                      "mensaje": limpiar(mensaje)[:800], "detalle": limpiar(detalle)[-3000:], "version": VERSION})
        try:
            guardar_json(ARCHIVO, lista[-200:], indent=1)
        except Exception:
            pass


class FiltroSecretos(logging.Filter):
    """Limpia tokens del mensaje y del rastro de cada registro antes de que llegue a stdout (los registros de Railway)."""
    def filter(self, record):
        try:
            record.msg, record.args = limpiar(record.getMessage()), ()
            if record.exc_info and not record.exc_text:
                record.exc_text = limpiar("".join(traceback.format_exception(*record.exc_info))).rstrip("\n")
        except Exception:
            pass
        return True


def instalar_filtro(logger=None):
    """Pone el filtro en cada salida del registro raíz (un filtro en el logger no alcanza a los registros de otros módulos)."""
    raiz = logger or logging.getLogger()
    for h in raiz.handlers:
        if not any(isinstance(f, FiltroSecretos) for f in h.filters):
            h.addFilter(FiltroSecretos())


def es_ruido(mensaje):
    """Lo que asyncio avisa cuando el bot se apaga para actualizarse: no es una falla."""
    return str(mensaje).startswith("Task was destroyed but it is pending")


class _Captura(logging.Handler):
    def emit(self, record):
        if record.levelno < logging.ERROR:
            return
        detalle = "".join(traceback.format_exception(*record.exc_info)) if record.exc_info else ""
        mensaje = record.getMessage()
        if es_ruido(mensaje):
            return
        if record.exc_info and record.exc_info[1] is not None:
            mensaje = f"{mensaje}: {type(record.exc_info[1]).__name__}: {record.exc_info[1]}"
        registrar(record.name if record.name != "root" else "bot", mensaje, detalle)


def _rango(texto, tam):
    """Rango pedido como (inicio, fin), None si no hay rango válido (se manda completo) o False si está fuera (416)."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (texto or "").strip())
    if not m or not (m.group(1) or m.group(2)):
        return None
    if not m.group(1):  # "bytes=-10": los últimos 10
        n = int(m.group(2))
        return (max(0, tam - n), tam - 1) if n and tam else False
    ini = int(m.group(1))
    fin = min(int(m.group(2)), tam - 1) if m.group(2) else tam - 1
    if m.group(2) and int(m.group(2)) < ini:
        return None
    return (ini, fin) if ini < tam else False


class _Web(BaseHTTPRequestHandler):
    def _con_clave(self):
        clave = os.environ.get("STORY_MONITOR_CLAVE", "").strip()
        q = urllib.parse.parse_qs(self.path.partition("?")[2])
        dada = self.headers.get("X-Clave") or (q.get("clave") or [""])[0]
        return bool(clave) and hmac.compare_digest(clave.encode(), dada.encode())

    def _json(self, datos, codigo=200):
        cuerpo = json.dumps(datos, ensure_ascii=False, indent=1).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _video(self, nombre):
        dato = _publicos.get(nombre)
        if not dato or dato[1] < time.time() or not os.path.exists(dato[0]):
            return self._json({"error": "no existe"}, 404)
        tam = os.path.getsize(dato[0])
        ini, fin = 0, tam - 1
        rango = _rango(self.headers.get("Range"), tam)
        if rango is False:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{tam}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if rango:
            ini, fin = rango
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {ini}-{fin}/{tam}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fin - ini + 1))
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(dato[0], "rb") as f:
            f.seek(ini)
            falta = fin - ini + 1
            while falta > 0:
                bloque = f.read(min(1 << 20, falta))
                if not bloque:
                    break
                self.wfile.write(bloque)
                falta -= len(bloque)

    def do_HEAD(self):
        ruta = self.path.split("?")[0]
        if ruta.startswith("/v/") and ruta.endswith(".mp4"):
            return self._video(ruta[3:-4])
        self.send_response(404); self.end_headers()

    # ---- taller: solo con el encabezado X-Taller; sin clave contesta lo mismo que una página que no existe
    def _taller(self):
        from . import taller
        self.connection.settimeout(120)
        partes = self.path.split("?")[0].strip("/").split("/")[1:]
        if not taller.permitido(self.headers.get("X-Taller")):
            self.close_connection = True
            return self._json({"error": "no existe"}, 404)
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = -1
        que, ident = (partes + ["", ""])[:2]
        if self.command == "GET" and que == "trabajo":
            return self._json(taller.tomar(self.headers.get("X-Equipo", ""), dibuja=self.headers.get("X-Puede") != "texto", estudio=self.headers.get("X-Puede") == "estudio") or {})
        if self.command == "GET" and que == "estudio":
            return self._json(taller.como_va(ident))
        if self.command == "GET" and que in ("modelo", "hecho"):
            ruta = taller.modelo(ident) if que == "modelo" else taller.resultado_encargo(ident)
            if not ruta:
                return self._json({"error": "no existe"}, 404)
            self.send_response(200)
            self.send_header("Content-Type", {".png": "image/png", ".mp4": "video/mp4"}.get(ruta[-4:], "model/gltf-binary"))
            self.send_header("Content-Length", str(os.path.getsize(ruta)))
            self.end_headers()
            with open(ruta, "rb") as f:
                shutil.copyfileobj(f, self.wfile, 1 << 20)
            return
        if self.command == "PUT" and que == "resultado":
            self.close_connection = True  # si se rechaza a medias, lo que falte por llegar no se lee como otra petición
            ok = taller.recibir(ident, self.rfile, largo)
            return self._json({"ok": ok}, 200 if ok else 409)
        if self.command == "PUT" and que == "estudio":
            self.close_connection = True
            ok = taller.recibir_encargo(ident, self.rfile, largo)
            return self._json({"ok": ok}, 200 if ok else 409)
        if self.command == "POST" and que == "encargo" and 0 < largo <= 2 * taller.MAX_ENCARGO:
            try:
                return self._json({"id": taller.encargar(json.loads(self.rfile.read(largo)))})
            except (ValueError, TypeError, KeyError, AttributeError) as err:
                return self._json({"error": str(err)[:200]}, 400)
        if self.command == "POST" and que in ("avance", "falla") and 0 <= largo <= 4000:
            try:
                d = json.loads(self.rfile.read(largo) or b"{}")
                if que == "avance":
                    return self._json({"sigue": taller.avance(ident, d.get("hechos") or 0)})
                taller.falla(ident, d.get("por") or "")
                return self._json({"ok": True})
            except (ValueError, TypeError, AttributeError):
                return self._json({"error": "no se entiende"}, 400)
        if self.command == "POST" and que == "texto" and 0 <= largo <= taller.MAX_TEXTO:
            try:
                return self._json({"ok": taller.recibir_texto(ident, json.loads(self.rfile.read(largo) or b"{}").get("texto"))})
            except (ValueError, AttributeError):
                return self._json({"error": "no se entiende"}, 400)
        self.close_connection = True
        self._json({"error": "no existe"}, 404)

    def _otro(self):
        if self.path.startswith("/taller/"):
            return self._taller()
        self.close_connection = True
        self._json({"error": "no existe"}, 404)

    do_PUT = do_POST = _otro

    def do_GET(self):
        ruta = self.path.split("?")[0].rstrip("/")
        if ruta.startswith("/taller/"):
            return self._taller()
        if ruta.startswith("/v/") and ruta.endswith(".mp4"):
            return self._video(ruta[3:-4])
        if ruta in ("", "/salud"):
            self._json({"vivo": True, "version": VERSION, "minutos_encendido": int((time.time() - INICIO) / 60),
                        # el tema del próximo video no es público: sin clave solo se dice si hay uno en curso
                        "produciendo": estado_bot.get("ahora") if self._con_clave() else bool(estado_bot.get("ahora")),
                        "errores_guardados": len(_leer())})
        elif ruta == "/errores" and self._con_clave():
            self._json(_leer())
        elif ruta == "/diagnostico" and self._con_clave():
            from . import salud
            self._json(salud.revisar())
        else:
            self._json({"error": "no existe"}, 404)

    def log_message(self, *a):
        pass


def arrancar():
    logging.getLogger().addHandler(_Captura())
    instalar_filtro()
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), _Web)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    except Exception as err:
        print("monitor sin servidor web:", err)
