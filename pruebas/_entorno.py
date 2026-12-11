"""Entorno común de las pruebas: rutas, módulos falsos, red bloqueada y carpetas temporales.

Cada archivo test_*.py lo importa primero, así las pruebas corren igual con
    python -m pytest pruebas
que con
    python -m unittest discover -s pruebas -t .
"""
import asyncio, atexit, json, os, shutil, socket, sys, tempfile, types, unittest
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STUBS = os.path.join(RAIZ, "pruebas", "stubs")
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)
if STUBS not in sys.path:
    sys.path.append(STUBS)  # al final: si el paquete real está instalado, gana el real

# ---------- variables de entorno fijas: nada de llaves reales ----------
_TMP = tempfile.mkdtemp(prefix="story_pruebas_")
atexit.register(shutil.rmtree, _TMP, True)
for _k in list(os.environ):
    if _k.startswith(("FACEBOOK_", "INSTAGRAM_", "YOUTUBE_", "TIKTOK_", "STORY_", "FRONTERAS_", "RAILWAY_")):
        os.environ.pop(_k)
os.environ.update({
    "ANTHROPIC_API_KEY": "sk-ant-prueba-no-es-real",
    "ELEVENLABS_API_KEY": "eleven-prueba",
    "TELEGRAM_TOKEN": "123456:prueba",
    "TELEGRAM_USUARIOS": "111",
    "STORY_SALIDA": os.path.join(_TMP, "videos"),
    "STORY_DATOS": os.path.join(_TMP, "datos"),
})

# ---------- red bloqueada: solo se permite 127.0.0.1 ----------
_conectar_original = socket.socket.connect
_resolver_original = socket.getaddrinfo


def _es_local(host):
    return isinstance(host, str) and (host.startswith("127.") or host in ("localhost", "::1"))


def _conectar(self, direccion):
    if self.family == getattr(socket, "AF_UNIX", None) or (isinstance(direccion, tuple) and _es_local(direccion[0])):
        return _conectar_original(self, direccion)
    raise RuntimeError(f"Red bloqueada en las pruebas: {direccion}")


def _resolver(host, *a, **k):
    if host is None or _es_local(host):
        return _resolver_original(host, *a, **k)
    raise RuntimeError(f"Red bloqueada en las pruebas: {host}")


socket.socket.connect = _conectar
socket.getaddrinfo = _resolver


# ---------- respuestas HTTP simuladas ----------
class Resp:
    def __init__(self, status=200, datos=None, texto=None, headers=None):
        self.status_code = status
        self.ok = 200 <= status < 400
        self._datos = datos
        self.text = texto if texto is not None else (json.dumps(datos) if datos is not None else "")
        self.headers = headers or {}

    def json(self):
        if self._datos is None:
            raise ValueError("no es JSON")
        return self._datos


class HTTPFalso:
    """Reemplaza requests.get/post/put. reglas: lista de (método, pedazo de la URL, respuesta o excepción o función).
    Una regla con lista de respuestas las va entregando en orden (la última se repite)."""

    def __init__(self, reglas):
        self.reglas = reglas
        self.llamadas = []

    def _atiende(self, metodo, url, **k):
        self.llamadas.append((metodo, url, k))
        for m, pedazo, r in self.reglas:
            if m == metodo and pedazo in url:
                if isinstance(r, list):
                    r = r.pop(0) if len(r) > 1 else r[0]
                if callable(r) and not isinstance(r, Resp):
                    r = r(url, k)
                if isinstance(r, BaseException):
                    raise r
                return r
        raise AssertionError(f"Llamada HTTP no prevista: {metodo} {url}")

    def instalar(self, caso, *modulos):
        for metodo in ("get", "post", "put"):
            p = mock.patch("requests." + metodo, side_effect=lambda url, *a, _m=metodo, **k: self._atiende(_m, url, **k))
            p.start()
            caso.addCleanup(p.stop)
        return self

    def cuantas(self, metodo, pedazo):
        return sum(1 for m, u, _ in self.llamadas if m == metodo and pedazo in u)


# ---------- Claude simulado ----------
class Bloque:
    def __init__(self, texto):
        self.type, self.text = "text", texto


class Mensaje:
    def __init__(self, texto, stop_reason="end_turn"):
        self.content = [Bloque(texto)]
        self.stop_reason = stop_reason


class ClaudeFalso:
    """Cliente con messages.stream(...) y messages.create(...) que entrega respuestas guionadas y anota cada llamada."""

    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.llamadas = []
        self.messages = self

    def _siguiente(self, params):
        self.llamadas.append(params)
        if not self.respuestas:
            raise AssertionError("Claude falso se quedó sin respuestas")
        r = self.respuestas.pop(0)
        if isinstance(r, BaseException):
            raise r
        if isinstance(r, str):
            r = Mensaje(r)
        return r

    def create(self, **params):
        return self._siguiente(params)

    def stream(self, **params):
        msg = self._siguiente(params)

        class _Flujo:
            def __enter__(self_):
                return self_

            def __exit__(self_, *a):
                return False

            def get_final_message(self_):
                return msg
        return _Flujo()

    def __call__(self, *a, **k):  # se usa como anthropic.Anthropic(...)
        return self


# ---------- Telegram simulado ----------
class MensajeTG:
    _n = 0

    def __init__(self, chat_id=111, texto=""):
        MensajeTG._n += 1
        self.message_id = MensajeTG._n
        self.chat_id = chat_id
        self.text = texto
        self.enviados = []
        self.voice = self.audio = None

    async def reply_text(self, texto, **k):
        self.enviados.append(("texto", texto, k))
        return MensajeTG(self.chat_id, texto)

    async def reply_photo(self, foto, **k):
        self.enviados.append(("foto", k.get("caption"), k))
        return MensajeTG(self.chat_id)

    async def reply_video(self, video, **k):
        self.enviados.append(("video", k.get("caption"), k))
        return MensajeTG(self.chat_id)

    async def edit_text(self, texto, **k):
        self.enviados.append(("editado", texto, k))
        self.text = texto
        return self

    async def delete(self):
        self.enviados.append(("borrado", None, {}))


class BotTG:
    def __init__(self):
        self.enviados = []

    async def send_message(self, chat, texto, **k):
        self.enviados.append(("texto", chat, texto, k))
        return MensajeTG(chat, texto)

    async def send_video(self, chat, f, **k):
        self.enviados.append(("video", chat, k.get("caption"), k))
        return MensajeTG(chat)

    async def send_chat_action(self, *a, **k):
        pass


class Consulta:
    def __init__(self, datos, mensaje):
        self.data = datos
        self.message = mensaje
        self.respuestas = []

    async def answer(self, texto=None, **k):
        self.respuestas.append(texto)

    async def edit_message_text(self, texto, **k):
        self.message.enviados.append(("editado", texto, k))

    async def edit_message_reply_markup(self, **k):
        self.message.enviados.append(("botones", None, k))


def actualizacion(usuario=111, texto="", datos=None):
    """Un Update de Telegram falso: mensaje de texto o, con datos, toque de botón."""
    msg = MensajeTG(usuario, texto)
    u = types.SimpleNamespace(effective_user=types.SimpleNamespace(id=usuario),
                              effective_chat=types.SimpleNamespace(id=usuario),
                              effective_message=msg, message=msg, callback_query=None)
    if datos is not None:
        u.callback_query = Consulta(datos, msg)
        u.message = None
    return u


def contexto(args=None):
    bot = BotTG()
    return types.SimpleNamespace(bot=bot, args=args or [], chat_data={},
                                 application=types.SimpleNamespace(bot=bot))


def correr(corrutina):
    return asyncio.run(corrutina)


# ---------- caso base: cada prueba escribe en su propia carpeta temporal ----------
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="caso_", dir=_TMP)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        from story import ajustes, monitor, estilos, youtube, tiktok
        datos = os.path.join(self.tmp, "datos")
        os.makedirs(datos, exist_ok=True)
        cambios = [
            (ajustes, "CARPETA", datos), (ajustes, "ARCHIVO", os.path.join(datos, "ajustes.json")),
            (monitor, "CARPETA", datos), (monitor, "ARCHIVO", os.path.join(datos, "errores.json")),
            (estilos, "CARPETA", datos), (estilos, "HISTORIAL", os.path.join(datos, "estilos_usados.json")),
            (youtube, "CARPETA", datos), (youtube, "ARCHIVO", os.path.join(datos, "youtube.json")),
            (tiktok, "CARPETA", datos), (tiktok, "ARCHIVO", os.path.join(datos, "tiktok.json")),
        ]
        if "story.fabrica" in sys.modules:
            cambios.append((sys.modules["story.fabrica"], "SALIDA", os.path.join(self.tmp, "videos")))
        if "story.bot" in sys.modules:
            cambios.append((sys.modules["story.bot"], "_HECHOS", os.path.join(datos, "hechos.json")))
        for mod, nombre, valor in cambios:
            p = mock.patch.object(mod, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        self.datos = datos
