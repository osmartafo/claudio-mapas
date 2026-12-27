"""Bot de Telegram de STORY.

Platica contigo por texto o nota de voz, te propone ideas como botones y produce los videos.
"""
import asyncio, json, html, logging, os, re, secrets, time, unicodedata
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from telegram import (Update, InlineKeyboardButton as Boton, InlineKeyboardMarkup as Botones,
                      ReplyKeyboardMarkup, BotCommand)
from telegram.error import BadRequest, NetworkError
from telegram.constants import ParseMode, ChatAction
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

from .fabrica import hacer_video, modo_de, fallas_graves, _previa
from . import generos
from . import guionista, youtube, facebook, charla, ajustes, monitor, estilos, looks, tiktok, marca, salud, gasto, taller
from .datos import guardar_json

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # no imprimir el token del bot en los registros
monitor.instalar_filtro()  # ni los de Meta, YouTube o TikTok que traen los errores de red

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANNER = f"{RAIZ}/assets/bot/bienvenida.jpg"
def _permitidos(texto):
    """Números de usuario de TELEGRAM_USUARIOS. Un valor que no es número (por ejemplo @osmar) se ignora y se avisa en
    los registros, en vez de tumbar el arranque."""
    ids = set()
    for x in (texto or "").replace(" ", "").split(","):
        if x.lstrip("-").isdigit():
            ids.add(int(x))
        elif x:
            print(f"TELEGRAM_USUARIOS trae un valor que no es número de usuario y se ignora: {x!r}")
    return ids


PERMITIDOS = _permitidos(os.environ.get("TELEGRAM_USUARIOS", ""))

cola = asyncio.Lock()
estado = {"ahora": None, "inicio": 0.0, "en_fila": 0}
formato = {}          # chat_id -> "vertical" | "horizontal"
ideas_guardadas = {}  # id -> tema
ideas_modo = {}       # id -> tipo elegido en el menú (para los temas que escribiste tras abrirlo)
# los videos hechos se guardan en el disco permanente para que sus botones sigan sirviendo tras una actualización
_HECHOS = "/data/hechos.json" if os.path.isdir("/data") else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hechos.json")


def _cargar_hechos():
    try:
        import json as _j
        d = {int(k): tuple(v) for k, v in _j.load(open(_HECHOS)).items()}
        return {k: v for k, v in d.items() if os.path.exists(v[0])}
    except Exception:
        return {}


def _guardar_hechos():
    try:
        ultimos = dict(sorted(hechos.items())[-30:])
        guardar_json(_HECHOS, {str(k): list(v) for k, v in ultimos.items()})
    except Exception:
        logging.exception("guardar hechos")


def _ruta_fila():
    return os.path.join(os.path.dirname(_HECHOS), "fila.json")


def _leer_fila():
    try:
        return [p for p in json.load(open(_ruta_fila())) if p.get("tema") and p.get("chat")]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def _anotar_fila(pedido, quitar=False):
    """Lo que pediste a mano queda en disco hasta que termina: si el bot se reinicia, no se pierde sin avisar."""
    try:
        otros = [p for p in _leer_fila() if p.get("id") != pedido["id"]]
        en_orden = sorted(otros + ([] if quitar else [pedido]), key=lambda p: p["id"])
        guardar_json(_ruta_fila(), en_orden)
    except Exception:
        logging.exception("guardar la fila")


def _ruta_publicados():
    return os.path.join(os.path.dirname(_HECHOS), "publicados.json")


def _cargar_publicados():
    try:
        return {k: dict(v) for k, v in json.load(open(_ruta_publicados())).items()}
    except Exception:
        return {}


def _anotar_publicado(video, destino, liga):
    """Guarda dónde quedó publicado cada video (por su archivo), para que un segundo toque no lo vuelva a subir.
    Con liga None borra la anotación."""
    if liga is None:
        publicados.get(video, {}).pop(destino, None)
    else:
        publicados.setdefault(video, {})[destino] = liga
    try:
        guardar_json(_ruta_publicados(), dict(list(publicados.items())[-100:]))
    except Exception:
        logging.exception("guardar publicados")


hechos = _cargar_hechos()  # id -> (video, texto, tema, horizontal)
publicados = _cargar_publicados()  # ruta del video -> {"yt": liga, "fb": liga, ...}
_subiendo = set()                  # (video, destino) que se están publicando ahora mismo
_tocados = set()                   # botones que gastan (idea, otra versión) y ya se tocaron
contador = {"video": max(hechos, default=0)}
_tareas = set()                    # trabajos en segundo plano: sin guardarlos aquí, Python puede borrarlos a la mitad


def _en_fondo(coro):
    """Corre algo sin bloquear al bot. Si truena, queda en los registros en vez de perderse en silencio."""
    async def envuelta():
        try:
            await coro
        except Exception:
            logging.exception("tarea en segundo plano")
    t = asyncio.get_running_loop().create_task(envuelta())
    _tareas.add(t)
    t.add_done_callback(_tareas.discard)
    return t


def _nueva_idea(tema, modo=None):
    """Guarda una idea y regresa los datos de su botón. El número es al azar: tras un reinicio, un botón viejo nunca
    coincide con una idea distinta (antes se contaba desde 1 y producía, y cobraba, otro tema)."""
    n = secrets.randbelow(10 ** 12) + 1
    while n in ideas_guardadas:
        n = secrets.randbelow(10 ** 12) + 1
    ideas_guardadas[n] = tema
    if modo:
        ideas_modo[n] = modo
    return f"idea:{n}"

# botones del teclado de abajo
B_IDEAS, B_NUEVO, B_FORMATO, B_ESTADO, B_AYUDA = "💡 Ideas", "🎬 Nuevo video", "📐 Formato", "📊 Estado", "❓ Ayuda"
B_ESTILO, B_PILOTO = "🎨 Estilo", "🤖 Piloto automático"
B_CURIOSIDAD, B_MAPA, B_TERROR, B_AMOR = "🧩 Curiosidad 3D", "🗺️ Historia con mapa", "👻 Corto de terror", "💘 Corto de amor"
TIPOS = {b: m for b, m in {B_CURIOSIDAD: "curiosidades", B_MAPA: "mapas", B_TERROR: "terror", B_AMOR: "amor"}.items()
         if not generos.apagado(m)}
NOMBRE_TIPO = {m: n for m, n in {"curiosidades": "🧩 Curiosidad 3D", "mapas": "🗺️ Historia con mapa", "terror": "👻 Corto de terror",
                                 "amor": "💘 Corto de amor"}.items() if not generos.apagado(m)}
# menú principal: arriba qué tipo de video quieres, en medio ideas y piloto, abajo ajustes
TECLADO = ReplyKeyboardMarkup([[B_CURIOSIDAD, B_MAPA], [b for b in (B_TERROR, B_AMOR) if b in TIPOS], [B_IDEAS, B_PILOTO], [B_ESTILO, B_FORMATO], [B_ESTADO, B_AYUDA]], resize_keyboard=True,
                              input_field_placeholder="Escríbeme o mándame un audio…")

PASOS = ["Guion investigado y verificado", "Voz grabada", "Música original", "Mapas animados"]
PASOS_AHORA = ["Investigando y escribiendo el guion", "Grabando la voz", "Componiendo la música", "Animando los mapas"]


def e(t):
    return html.escape(str(t))


def autorizado(update: Update) -> bool:
    """Falla cerrado: sin TELEGRAM_USUARIOS nadie usa el bot. /start le dice a cada quien su número para agregarlo."""
    usuario = getattr(update, "effective_user", None)
    return bool(PERMITIDOS) and usuario is not None and usuario.id in PERMITIDOS


def es_horizontal(chat_id):
    return formato.get(chat_id) == "horizontal"


def limpio(err):
    """Texto de un error sin llaves ni tokens, para el chat."""
    return monitor.limpiar(err)


def explica(err):
    t = limpio(err)
    conocido = salud.receta(t)
    if conocido:
        return f"🩺 <b>{e(conocido[0])}</b>\n\n{pasos_html(conocido[1])}"
    return f"⚠️ Algo falló\n<code>{e(type(err).__name__)}: {e(t[:400])}</code>"


def pasos_html(pasos):
    return "\n".join(f"{i}. {e(p)}" for i, p in enumerate(pasos, 1))


def barra(fraccion, largo=12):
    fraccion = max(0.0, min(1.0, fraccion))
    llenos = round(fraccion * largo)
    return "▰" * llenos + "▱" * (largo - llenos) + f"  {round(fraccion * 100)}%"


def tarjeta_progreso(tema, paso, sub=0.0, horizontal=False):
    lineas = []
    for i, nombre in enumerate(PASOS, start=1):
        if i < paso:
            lineas.append(f"✅ {nombre}")
        elif i == paso:
            lineas.append(f"⏳ <b>{PASOS_AHORA[i - 1]}…</b>")
        else:
            lineas.append(f"▫️ {nombre}")
    pesos = [0.25, 0.10, 0.05, 0.60]  # cuánto tarda cada paso, más o menos
    total = sum(pesos[:paso - 1]) + pesos[paso - 1] * sub
    seg = int(time.time() - estado["inicio"])
    fmt = "Horizontal 16:9" if horizontal else "Vertical 9:16"
    return (f"🎬 <b>{e(tema)}</b>\n<i>{fmt}</i>\n\n" + "\n".join(lineas) +
            f"\n\n<code>{barra(total)}</code>\n⏱️ {seg // 60}:{seg % 60:02d}")


def fila_menu(*antes):
    return [*antes, Boton("🏠 Menú", callback_data="menu")]


def botones_inicio():
    tipos = [Boton(n, callback_data=f"tipo:{m}") for m, n in NOMBRE_TIPO.items()]
    return Botones([*[tipos[i:i + 2] for i in range(0, len(tipos), 2)],
                    [Boton("💡 Dame ideas", callback_data="mas"), Boton("✍️ Tengo un tema", callback_data="propio")],
                    [Boton("🤖 Piloto automático", callback_data="pilmenu"), Boton("🎨 Estilo", callback_data="estsec:look")],
                    [Boton("📐 Formato", callback_data="formato"), Boton("📊 Estado", callback_data="estado")]])


def botones_ideas(ideas):
    filas = []
    for tema in ideas:
        filas.append([Boton(f"🎬 {tema}", callback_data=_nueva_idea(tema))])
    filas.append([Boton("🔄 Más ideas", callback_data="mas"), Boton("✍️ Mi propio tema", callback_data="propio")])
    filas.append(fila_menu())
    return Botones(filas)


def botones_video(n, vista=""):
    """Debajo de cada video: publicar primero; lo demás en "Más opciones". Lo que ya se publicó sale con ✅.
    vista "mas" abre las opciones y "otra" pide confirmar, porque otra versión se paga completa."""
    if vista == "otra":
        return Botones([[Boton("🔁 Sí, hacer otra (gasta créditos)", callback_data=f"otra:{n}")],
                        [Boton("🎨 Mejor solo otro look, gratis", callback_data=f"look:{n}")], [Boton("⬅️ No, volver", callback_data=f"vid:mas:{n}")]])
    if vista == "mas":
        return Botones([[Boton("🎨 Otro look, gratis", callback_data=f"look:{n}"), Boton("🔁 Otra versión", callback_data=f"vid:otra:{n}")],
                        [Boton("📋 Título y texto", callback_data=f"txt:{n}"), Boton("📝 Guion y auditoría", callback_data=f"aud:{n}")],
                        [Boton("⬅️ Volver a publicar", callback_data=f"vid::{n}")]])
    ya = publicados.get(hechos[n][0], {}) if n in hechos else {}
    listas = [d for d in ("fb", "ig", "yt", "tt") if destino_listo(d)]
    faltan = [d for d in listas if not ya.get(d)]
    filas = []
    if len(faltan) > 1:
        filas.append([Boton("🚀 Publicar en todas" if len(faltan) == len(listas) else "🚀 Publicar en las que faltan", callback_data=f"todas:{n}")])
    redes = [Boton(("✅ " if d not in faltan else "") + NOMBRES_DESTINO[d], callback_data=f"{d}:{n}") for d in listas]
    filas += [redes[k:k + 2] for k in range(0, len(redes), 2)]
    filas.append([Boton("⚙️ Más opciones", callback_data=f"vid:mas:{n}"), Boton("💡 Más ideas", callback_data="mas")])
    return Botones(filas)


# ---------------- estilo y narrador ----------------
ICONOS_LOOK = {"atlas": "🗺️", "satelite": "🛰️", "noche": "🌙", "papel": "📜", "acido": "🟢", "mesa": "✂️", "riso": "🟠", "muro": "🧱", "collage": "🟥"}
ICONOS_CEREBRO = {"curioso": "🤓", "documentalista": "🎞️", "cronista": "🌮", "detective": "🔎", "profesor": "🧑‍🏫", "epico": "⚔️", "datos": "📊"}


def _nombre_look(k):
    return f"{ICONOS_LOOK.get(k, '🎨')} {looks.LOOKS[k].get('nombre', k)}" if k in looks.LOOKS else "🎲 Automático"


def _nombre_cerebro(k):
    return f"{ICONOS_CEREBRO.get(k, '🧠')} {estilos.CEREBROS[k]['nombre']}" if k in estilos.CEREBROS else "🎲 Automático"


def _nombre_voz(k):
    return next((f"🎙️ {v['nombre']}" for v in estilos._voces() if v["id"] == k), "🎲 Automática")


def texto_estilo(chat):
    p = ajustes.estilo(chat)
    return ("<b>🎨 Estilo y narrador</b>\n<i>Lo que elijas se usa en los siguientes videos. En Automático cambio en cada video "
            "para que el canal no se vea repetido.</i>\n\n"
            f"🧩 Tipo  <b>{ {'curiosidades': '🧩 Curiosidades 3D', 'mapas': '🗺️ Historia con mapas', 'terror': '👻 Cortos de terror', 'amor': '💘 Cortos de amor'}.get(p.get('modo'), '🎲 Automático') }</b>\n"
            f"🖼️ Look  <b>{e(_nombre_look(p.get('look')))}</b>\n"
            f"🧠 Narrador  <b>{e(_nombre_cerebro(p.get('cerebro')))}</b>\n"
            f"🎙️ Voz  <b>{e(_nombre_voz(p.get('voz')))}</b>")


def botones_estilo(chat, seccion="look", video=None):
    """seccion look, narrador o voz. Con video se usa para rehacer ese video con otro look sin gastar créditos."""
    p = ajustes.estilo(chat)
    filas, par = [], []

    def agrega(texto, datos):
        par.append(Boton(texto, callback_data=datos))
        if len(par) == 2:
            filas.append(list(par))
            par.clear()

    if video is not None:
        for k in looks.LOOKS:
            agrega(_nombre_look(k), f"rlook:{video}:{k}")
    elif seccion == "look":
        agrega(("✅ " if not p.get("look") else "") + "🎲 Automático", "est:look:auto")
        for k in looks.LOOKS:
            agrega(("✅ " if p.get("look") == k else "") + _nombre_look(k), f"est:look:{k}")
    elif seccion == "narrador":
        agrega(("✅ " if not p.get("cerebro") else "") + "🎲 Automático", "est:cerebro:auto")
        for k in estilos.CEREBROS:
            agrega(("✅ " if p.get("cerebro") == k else "") + _nombre_cerebro(k), f"est:cerebro:{k}")
    elif seccion == "tipo":
        agrega(("✅ " if not p.get("modo") else "") + "🎲 Automático", "est:modo:auto")
        agrega(("✅ " if p.get("modo") == "curiosidades" else "") + "🧩 Curiosidades 3D", "est:modo:curiosidades")
        agrega(("✅ " if p.get("modo") == "mapas" else "") + "🗺️ Historia con mapas", "est:modo:mapas")
        agrega(("✅ " if p.get("modo") == "terror" else "") + "👻 Cortos de terror", "est:modo:terror")
        if not generos.apagado("amor"):
            agrega(("✅ " if p.get("modo") == "amor" else "") + "💘 Cortos de amor", "est:modo:amor")
    else:
        agrega(("✅ " if not p.get("voz") else "") + "🎲 Automática", "est:voz:auto")
        for v in estilos._voces():
            agrega(("✅ " if p.get("voz") == v["id"] else "") + f"🎙️ {v['nombre']}", f"est:voz:{v['id']}")
    if par:
        filas.append(list(par))
    if video is None:
        pestanas = [("🧩 Tipo", "tipo"), ("🖼️ Look", "look"), ("🧠 Narrador", "narrador"), ("🎙️ Voz", "voz")]
        # las pestañas van arriba, de dos en dos: en una sola fila el teléfono les corta el nombre
        tabs = [Boton(("👉 " if seccion == k else "") + t, callback_data=f"estsec:{k}") for t, k in pestanas]
        filas = [tabs[:2], tabs[2:]] + filas
        filas.append(fila_menu(Boton("👀 Ver los looks", callback_data="muestras")))
    return Botones(filas)


async def menu_estilo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat.id
    await update.effective_message.reply_text(texto_estilo(chat), parse_mode=ParseMode.HTML, reply_markup=botones_estilo(chat))


# ---------------- piloto automático ----------------
YT_MAX_DIA, dia_youtube = youtube.MAX_DIA, youtube.dia_cuota
NOMBRES_DESTINO = {"fb": "📘 Facebook", "ig": "📸 Instagram", "yt": "▶️ YouTube", "tt": "🎵 TikTok"}


def destinos_piloto(p):
    """Redes encendidas y conectadas. YouTube se quita si ya se usó la cuota gratis del día."""
    return [d for d in ("fb", "ig", "yt", "tt") if p["destinos"].get(d) and destino_listo(d)
            and not (d == "yt" and ajustes.visto_hoy("yt", dia_youtube()) >= YT_MAX_DIA)]


def destino_listo(d):
    return {"fb": facebook.configurado, "ig": facebook.configurado, "yt": youtube.configurado, "tt": tiktok.configurado}[d]()


def secciones_piloto(p=None):
    """Los tipos de video que el piloto puede hacer. Si no has escogido, todos los que estén prendidos."""
    elegidas = (p or ajustes.piloto()).get("secciones")
    prendidos = [m for m in NOMBRE_TIPO if not generos.apagado(m)]
    return [m for m in prendidos if not elegidas or m in elegidas] or prendidos


_PALABRA_SECCION = {"curiosidades": r"curiosidad(?:es)?|datos curiosos", "mapas": r"mapas?|historias?(?! de (?:amor|terror|miedo))|geografia",
                    "terror": r"terror|miedo|horror", "amor": r"amor|romanticos?|romance"}
_HABLA_PILOTO = re.compile(r"\b(?:piloto|automatic[oa]s?|(?:en |modo |el )auto\b(?! (?:electrico|rojo|nuevo|usado|viejo))|auto (?:de|con|sin|solo|nada|nomas|puro))\b")
_QUITA = re.compile(r"\b(?:sin|quita(?:le|r)?|ya no|no (?:quiero|hagas|pongas|metas|incluyas)|nada de|menos|excepto)\b")
_AGREGA = re.compile(r"\b(?:agrega(?:le|r)?|tambien|incluye|suma(?:le)?|anade|prende(?:le)?|regresa)\b")
_SOLO = re.compile(r"\b(?:solo|solamente|nada mas|nomas|puros?|puras?|unicamente)\b")


def leer_secciones(texto, tiene):
    """Lo que pides por escrito para el piloto ("ahorita solo quiero auto de mapas o de amor"). Regresa la lista nueva, o None si
    el mensaje no va de eso. Son reglas fijas: no gasta créditos."""
    t = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    if len(t) > 140 or not _HABLA_PILOTO.search(t):
        return None
    if re.search(r"\bde tod[oa]s?\b|\btod[oa]s las secciones\b|\btodo tipo\b", t) and not _QUITA.search(t):
        return list(NOMBRE_TIPO)
    pon, quita, modo = set(), set(), "pon"
    marcas = [(m.start(), "quita") for m in _QUITA.finditer(t)] + [(m.start(), "pon") for r in (_AGREGA, _SOLO) for m in r.finditer(t)] + \
             [(m.start(), s) for s, r in _PALABRA_SECCION.items() if s in NOMBRE_TIPO for m in re.finditer(rf"\b(?:{r})\b", t)]
    for _, que in sorted(marcas):
        if que in ("pon", "quita"):
            modo = que
        else:
            (pon if modo == "pon" else quita).add(que)
    if not pon and not quita:
        return None
    base = set(tiene) if (_AGREGA.search(t) and not _SOLO.search(t)) or not pon else set()
    return [m for m in NOMBRE_TIPO if m in (base | pon) - quita]


async def pide_secciones(update, texto):
    """Si el mensaje cambia las secciones del piloto, lo hace, enseña cómo quedó y regresa True."""
    van = leer_secciones(texto, secciones_piloto())
    if van is None:
        return False
    if not van:
        aviso = "Así el piloto se queda sin ninguna sección y no cambié nada. Si quieres que pare, toca ⏸️ Apagar."
    else:
        p = ajustes.fijar_piloto(secciones=van, chat=update.effective_chat.id)
        aviso = "Va. El piloto ahora solo hace " + " y ".join(NOMBRE_TIPO[m] for m in van) + "." + ("" if p["activo"] else " Está apagado: enciéndelo abajo.")
    await update.effective_message.reply_text(f"{aviso}\n\n{texto_piloto()}", parse_mode=ParseMode.HTML, reply_markup=botones_piloto())
    return True


def texto_piloto():
    p = ajustes.piloto()
    horas = ", ".join(f"{m // 60}:{m % 60:02d}" for m in ajustes.horario(p["por_dia"]))
    dest = "  ".join(NOMBRES_DESTINO[d] for d, si in p["destinos"].items() if si) or "ninguno"
    yt = "público" if p["yt_publico"] else "privado"
    return ("<b>🤖 Piloto automático</b>\n\n"
            f"{'🟢 <b>Encendido</b>' if p['activo'] else '⚪ <b>Apagado</b>'}\n\n"
            f"🎬 Videos al día  <b>{p['por_dia']}</b>\n🕒 Horas de México  <b>{horas}</b>\n🎞️ Secciones  {', '.join(NOMBRE_TIPO[m] for m in secciones_piloto(p))}\n🚀 Publica en  {dest}\n"
            f"▶️ YouTube en <b>{yt}</b>\n"
            f"👀 Tu visto bueno  <b>{'te lo pido antes de publicar' if p['visto_bueno'] else 'no hace falta, publico solo'}</b>\n\n"
            "<i>Yo elijo el tema sin repetir, solo de las secciones marcadas, y voy alternando. Uso primero los temas ya guardados, que no "
            "cuestan, y tu Mac para lo que pueda escribir. Terror y amor son los más baratos: no pagan búsqueda en internet. Te mando aquí cada video con sus ligas. "
            "Cada video gasta créditos de Claude y ElevenLabs, como si lo pidieras tú. "
            f"YouTube deja subir máximo {YT_MAX_DIA} al día por esta vía; los demás van solo a las otras redes.</i>")


def botones_piloto(vista=""):
    """Panel corto: encender, secciones y tres submenús. vista "dia" es cuántos al día y "red" dónde publica."""
    p = ajustes.piloto()
    d, volver = p["destinos"], [Boton("⬅️ Volver", callback_data="pil:v:")]
    if vista == "dia":
        n_dia = [Boton(("✅ " if p["por_dia"] == n else "") + str(n), callback_data=f"pil:n:{n}") for n in ajustes.OPCIONES_POR_DIA]
        return Botones([n_dia[i:i + 4] for i in range(0, len(n_dia), 4)] + [volver])
    if vista == "red":
        redes = [Boton(("✅ " if d.get(k) else "⬜ ") + NOMBRES_DESTINO[k], callback_data=f"pil:d:{k}") for k in ("fb", "ig", "yt", "tt")]
        return Botones([redes[:2], redes[2:],
                        [Boton("▶️ Pedir YouTube público" if not p["yt_publico"] else "▶️ Dejar YouTube en privado", callback_data="pil:ytpub")], volver])
    van = secciones_piloto(p)
    secc = [Boton(("✅ " if m in van else "⬜ ") + n, callback_data=f"pil:s:{m}") for m, n in NOMBRE_TIPO.items()]
    return Botones([
        [Boton("⏸️ Apagar" if p["activo"] else "▶️ Encender", callback_data="pil:onoff"), Boton("🎬 Hacer uno ahorita", callback_data="pil:ya")],
        *[secc[i:i + 2] for i in range(0, len(secc), 2)],
        *([[Boton("🎞️ Marcar todas", callback_data="pil:s:todas")]] if len(van) < len(NOMBRE_TIPO) else []),
        [Boton(f"🕒 {p['por_dia']} al día", callback_data="pil:v:dia"), Boton(f"🚀 Redes ({sum(1 for k in NOMBRES_DESTINO if d.get(k))})", callback_data="pil:v:red")],
        [Boton("👀 Visto bueno: sí" if p["visto_bueno"] else "👀 Visto bueno: no", callback_data="pil:vb")],
        fila_menu(),
    ])


async def menu_piloto(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(texto_piloto(), parse_mode=ParseMode.HTML, reply_markup=botones_piloto())


async def reintentar_instagram(app, chat, video, texto):
    for espera in (600, 1200, 1800):
        await asyncio.sleep(espera)
        try:
            ya = await asyncio.to_thread(facebook.ya_publicado, facebook.instagram_id(), facebook._token(), texto, time.time() - espera - 900)
            liga = ya or await asyncio.to_thread(facebook.publicar_instagram, video, texto)
            _anotar_publicado(video, "ig", liga)
            await app.bot.send_message(chat, f'✅ 📸 <b>Ya quedó en Instagram</b>\n<a href="{e(liga)}">{e(liga)}</a>',
                                       parse_mode=ParseMode.HTML, disable_web_page_preview=True)
            return
        except Exception as err:
            logging.warning(f"reintento instagram: {err}")
    await app.bot.send_message(chat, "❌ 📸 Instagram siguió rechazando ese video después de una hora. Lo reviso.")
    logging.error("Instagram rechazó el video tras tres reintentos (2207076)")


async def seguir_tiktok(app, chat, video, publish_id, usuario=""):
    """TikTok a veces tarda más de 5 minutos en procesar. Se le pregunta cada minuto, hasta dos horas, y se avisa."""
    try:
        for _ in range(120):
            await asyncio.sleep(60)
            try:
                liga = await asyncio.to_thread(tiktok.estado, publish_id, usuario)
            except RuntimeError as err:
                if "no pudo publicarlo" not in str(err):
                    logging.warning(f"estado de tiktok: {limpio(err)}")
                    continue
                _anotar_publicado(video, "tt_pendiente", None)
                await app.bot.send_message(chat, f"❌ 🎵 TikTok\n<code>{e(limpio(err)[:300])}</code>", parse_mode=ParseMode.HTML)
                return
            except Exception as err:  # corte de red al preguntar
                logging.warning(f"estado de tiktok: {limpio(err)}")
                continue
            if liga:
                _anotar_publicado(video, "tt", liga)
                _anotar_publicado(video, "tt_pendiente", None)
                await app.bot.send_message(chat, f'✅ 🎵 <b>Ya quedó en TikTok</b>\n<a href="{e(liga)}">{e(liga)}</a>',
                                           parse_mode=ParseMode.HTML, disable_web_page_preview=True)
                return
        await app.bot.send_message(chat, "⏳ 🎵 TikTok lleva dos horas procesando ese video. Revísalo en la app antes de volver a subirlo.")
    finally:
        _subiendo.discard((video, "tt"))


async def _subir_tiktok(video, texto):
    """Sube a TikTok. Si un intento anterior quedó en proceso (aunque el bot se haya reiniciado), pregunta por él primero."""
    pendiente = publicados.get(video, {}).get("tt_pendiente")
    if pendiente:
        publish_id, _, usuario = pendiente.partition("|")
        try:
            liga = await asyncio.to_thread(tiktok.estado, publish_id, usuario)
        except RuntimeError as err:
            if "no pudo publicarlo" not in str(err):
                raise
            liga = ""  # aquel intento falló: ahora sí se sube otra vez
        if liga is None:
            raise tiktok.EnProceso(publish_id, usuario)
        _anotar_publicado(video, "tt_pendiente", None)
        if liga:
            return liga
    return await asyncio.to_thread(tiktok.subir, video, texto)


async def publicar_en(destinos, video, texto, yt_publico=False, chat=None, app=None, horizontal=False):
    """Publica en los destinos y regresa (líneas de texto, botones de ligas)."""
    lineas, ligas = [], []
    for d in destinos:
        nombre = NOMBRES_DESTINO[d]
        ya = publicados.get(video, {}).get(d)
        if ya:  # doble toque o botón de ayer: se responde con la liga, no se publica otra vez
            lineas.append(f'✅ {nombre} (ya estaba publicado)\n<a href="{e(ya)}">{e(ya)}</a>')
            ligas.append((f"Ver en {nombre}", ya))
            continue
        if (video, d) in _subiendo:
            lineas.append(f"⏳ {nombre}\nYa se está publicando, te aviso al terminar.")
            continue
        _subiendo.add((video, d))
        sigue = False
        try:
            if d == "fb":
                liga = await asyncio.to_thread(facebook.publicar_reel, video, texto)
            elif d == "ig":
                try:
                    liga = await asyncio.to_thread(facebook.publicar_instagram, video, texto)
                except Exception as err:
                    if chat is not None and app is not None and "2207076" in str(err):
                        # Meta a veces rechaza un video y lo acepta minutos después: se reintenta solo y se avisa
                        _en_fondo(reintentar_instagram(app, chat, video, texto))
                        raise RuntimeError("Instagram lo rechazó por ahora. Lo reintento solo en 10, 30 y 60 minutos y te aviso aquí.") from err
                    raise
            elif d == "tt":
                liga = await _subir_tiktok(video, texto)
            else:
                extra = {"horizontal": True} if horizontal else {}
                liga = await asyncio.to_thread(youtube.subir, video, texto, "public" if yt_publico else None, **extra)
                ajustes.contar_hoy("yt", dia_youtube())  # solo cuenta lo que sí subió
            _anotar_publicado(video, d, liga)
            lineas.append(f'✅ {nombre}\n<a href="{e(liga)}">{e(liga)}</a>')
            ligas.append((f"Ver en {nombre}", liga))
        except tiktok.EnProceso as err:
            _anotar_publicado(video, "tt_pendiente", f"{err.publish_id}|{err.usuario}")
            if chat is not None and app is not None:
                sigue = True  # mientras se le da seguimiento, otro toque no lo sube dos veces
                _en_fondo(seguir_tiktok(app, chat, video, err.publish_id, err.usuario))
            lineas.append(f"⏳ {nombre}\nYa recibió el video y lo está procesando. Te aviso aquí cuando quede publicado.")
        except Exception as err:
            logging.exception(f"publicar {d}")
            lineas.append(f"❌ {nombre}\n<code>{e(limpio(err)[:300])}</code>")
        finally:
            if not sigue:
                _subiendo.discard((video, d))
    return lineas, ligas


def _ahora_mexico():
    return datetime.now(ZoneInfo("America/Mexico_City"))


async def piloto_ciclo(app: Application):
    """Revisa cada minuto si toca producir. Las horas son de la Ciudad de México."""
    await asyncio.sleep(60)
    while True:
        try:
            p = ajustes.piloto()
            ahora = _ahora_mexico()
            minuto = ahora.hour * 60 + ahora.minute
            # el turno más reciente que ya llegó (con hasta 90 minutos de tolerancia si había otro video en curso)
            vencidos = [m for m in ajustes.horario(p["por_dia"]) if 0 <= minuto - m <= 90]
            if p["activo"] and p["chat"] and not cola.locked():
                clave = ahora.strftime("%Y-%m-%d ") + f"{vencidos[-1] // 60}:{vencidos[-1] % 60:02d}" if vencidos else None
                pendiente = p["reintento"] if isinstance(p["reintento"], dict) else None
                # en segundo plano: publicar (Instagram puede tardar una hora) no detiene los siguientes turnos
                if clave and clave not in p["ultimo"]:
                    ajustes.fijar_piloto(ultimo=dict(list(p["ultimo"].items())[-40:], **{clave: "hecho"}))
                    _en_fondo(_turno_piloto(app, p["chat"], clave))
                elif pendiente and time.time() >= pendiente.get("desde", 0):
                    ajustes.fijar_piloto(reintento=None)
                    if pendiente.get("tema") and modo_de(pendiente["tema"]) not in secciones_piloto(p):
                        ajustes.guardar_ideas_piloto([pendiente["tema"]])  # apagaste esa sección: se guarda para cuando la prendas
                        await asyncio.sleep(60)
                        continue
                    _en_fondo(_turno_piloto(app, p["chat"], tema=pendiente.get("tema"), intentos=pendiente.get("intentos", 0)))
        except Exception:
            logging.exception("piloto")
        await asyncio.sleep(60)


REINTENTO_SEG, ESPERA_SEG = 900, 1800


async def _algo_impide():
    """El problema que impediría terminar un video (sin saldo, sin voz, sin disco), revisado antes de pagar el guion."""
    return await asyncio.to_thread(salud.listo_para_producir)


async def _turno_piloto(app, chat, clave=None, tema=None, intentos=0):
    """Un turno del piloto. Si algo impide terminar el video no gasta nada: avisa una vez qué hacer, vuelve a revisar cada
    media hora y sigue solo en cuanto se arregla."""
    impide = await _algo_impide()
    p = ajustes.piloto()
    if impide:
        ajustes.fijar_piloto(espera=impide["id"], reintento=p["reintento"] or
                             {"tema": tema, "desde": int(time.time()) + ESPERA_SEG, "intentos": intentos})
        if p["espera"] != impide["id"]:
            await app.bot.send_message(
                chat, f"🤖 <b>Detuve el piloto antes de gastar</b>\n\n🔴 {e(impide['nombre'])}: {e(impide['detalle'])}\n\n{pasos_html(impide['pasos'])}"
                      "\n\n<i>Reviso cada media hora. En cuanto quede, sigo solo.</i>", parse_mode=ParseMode.HTML,
                reply_markup=Botones([[Boton("🩺 Revisar salud", callback_data="sal:ver")]]))
        return
    if p["espera"]:
        ajustes.fijar_piloto(espera=None)
    bien = await (piloto_uno(app, chat, tema, intentos) if tema else piloto_uno(app, chat))
    if bien is False and clave:
        ajustes.fijar_piloto(ultimo=dict(ajustes.piloto()["ultimo"], **{clave: "falló"}))


def _tema_gratis(usados, van):
    """Un tema que no cuesta, de la sección que lleva más tiempo sin salir."""
    import random
    from . import banco_temas
    banco = {"curiosidades": banco_temas.CURIOSIDADES, "mapas": banco_temas.MAPAS, "terror": banco_temas.TERROR, "amor": banco_temas.AMOR}
    recientes = [modo_de(t) for t in list(ajustes.temas_hechos())[-12:]]
    for m in sorted(van, key=lambda m: recientes[::-1].index(m) if m in recientes else 99, reverse=True):
        tema = ajustes.sacar_idea_piloto(usados, lambda i: modo_de(i) == m)
        libres = [] if tema else [t for t in banco[m] if t not in usados]
        if tema or libres:
            return tema or random.choice(libres)
    return None


def _ideas_piloto(van):
    """Ideas nuevas de esas secciones. Las piensa tu Mac si está conectada; si no, la IA de paga."""
    pedido = pedido_ideas(secciones=van)
    try:
        ideas = (guionista._json_de(taller.escribir(charla.SISTEMA, pedido) or "") or {}).get("ideas")
        if isinstance(ideas, list) and (ideas := [str(i).strip() for i in ideas if isinstance(i, str) and i.strip()]):
            return ideas
    except Exception:
        logging.exception("piloto ideas con la Mac")
    clave = f"piloto-{time.time()}"
    try:
        return charla.responder(clave, pedido)[2]
    finally:
        charla.historial.pop(clave, None)


async def piloto_uno(app: Application, chat, tema=None, intentos=0):
    """Un video completo sin intervención: tema nuevo, producción y publicación. Con tema retoma uno que quedó a medias,
    reusando el guion y la voz que ya se pagaron. Regresa False si no se pudo hacer."""
    p = ajustes.piloto()
    if tema:
        return await _piloto_con_tema(app, chat, p, tema, intentos, retoma=True)
    hechos_antes = ajustes.temas_hechos()
    usados = set(hechos_antes) | set(ajustes.ideas_dadas())
    # de lo que no cuesta a lo que cuesta: ideas ya pagadas, luego el banco de temas y solo al final la IA (una llamada rinde varios días)
    van = secciones_piloto(p)
    tema = await asyncio.to_thread(_tema_gratis, usados, van)
    for _ in range(0 if tema else 2):
        try:
            ideas = await asyncio.to_thread(_ideas_piloto, van)
        except Exception:
            logging.exception("piloto ideas")
            ideas = []
        nuevas = [i for i in ideas if i not in usados and modo_de(i) in van]
        if nuevas:
            tema = nuevas[0]
            ajustes.guardar_ideas_piloto(nuevas[1:])
            break
    if not tema:
        await app.bot.send_message(chat, "🤖 El piloto no encontró un tema nuevo esta vez. Lo intento en la siguiente hora programada.")
        return None
    ajustes.anotar_tema(tema)
    return await _piloto_con_tema(app, chat, p, tema, intentos)


async def _piloto_con_tema(app, chat, p, tema, intentos=0, retoma=False):
    aviso = await app.bot.send_message(chat, f"🤖 <b>Piloto automático</b>\n{'Retomando' if retoma else 'Produciendo'} <b>{e(tema)}</b>…", parse_mode=ParseMode.HTML)
    # si el bot se reinicia a la mitad, al volver sabe qué hacía y si ya había empezado a publicar
    ajustes.fijar_piloto(en_curso={"tema": tema, "desde": int(time.time()), "fase": "haciendo", "intentos": intentos})
    try:
        return await _piloto_producir(app, chat, p, tema, aviso, intentos, retoma)
    finally:
        if not asyncio.current_task().cancelling():  # al apagarse el bot se conserva la nota
            ajustes.fijar_piloto(en_curso=None)


async def _piloto_producir(app, chat, p, tema, aviso, intentos=0, retoma=False):
    estilo = dict(ajustes.estilo(chat) or {}, modo=modo_de(tema))  # un tipo fijo en 🎨 Estilo no cambia la sección que tocaba
    async with cola:
        estado["ahora"], estado["inicio"] = tema, time.time()
        monitor.estado_bot["ahora"] = tema
        try:
            try:
                video, texto = await hacer_con_limite(tema, False, lambda *a: None, not retoma, estilo)
            except VideoTrabado:
                raise  # el hilo trabado sigue vivo: otro intento correría junto a él
            except Exception:
                # el segundo intento solo tiene sentido si ya quedó un guion pagado (spec.json): reusa guion y voz
                # (nuevo=False). Si lo que falló fue el guion, repetirlo sería cobrarlo dos veces.
                if not _previa(tema):
                    raise
                logging.exception("piloto video, reintento")
                video, texto = await hacer_con_limite(tema, False, lambda *a: None, False, estilo)
        except Exception as err:
            logging.exception("piloto video")
            # una vez más, más tarde y con lo ya pagado: muchos fallos son cortes de red o un servicio saturado
            otra = intentos < 1 and not isinstance(err, VideoTrabado) and ajustes.piloto()["activo"]
            if otra:
                ajustes.fijar_piloto(reintento={"tema": tema, "desde": int(time.time()) + REINTENTO_SEG, "intentos": intentos + 1})
            await aviso.edit_text(f"🤖 <b>{e(tema)}</b>\n\n{explica(err)}" + ("\n\n🔁 Lo intento solo una vez más en 15 minutos." if otra else ""),
                                  parse_mode=ParseMode.HTML)
            return False
        finally:
            estado["ahora"] = None
            monitor.estado_bot["ahora"] = None
    ajustes.fijar_piloto(en_curso={"tema": tema, "desde": int(time.time()), "fase": "entregando", "intentos": intentos})
    contador["video"] += 1
    n = contador["video"]
    hechos[n] = (video, texto, tema, False)
    _guardar_hechos()
    graves = fallas_graves(video)
    if graves:  # un video negro, mudo o cortado no se publica solo: se le manda al dueño con sus botones
        logging.error(f"piloto: no publico {tema!r}, falló la revisión: {'; '.join(graves)}")
        await aviso.edit_text(f"🤖 <b>{e(tema)}</b>\n\n⚠️ No lo publiqué: la revisión automática encontró "
                              f"<b>{e('; '.join(graves))}</b>. Revísalo abajo y publícalo con los botones si está bien.",
                              parse_mode=ParseMode.HTML)
        try:
            envio = await asyncio.to_thread(copia_telegram, video)
            with open(envio, "rb") as f:
                await app.bot.send_video(chat, f, caption=f"🤖 ⚠️ <b>{e(texto.partition(chr(10))[0])}</b>", parse_mode=ParseMode.HTML,
                                         supports_streaming=True, reply_markup=botones_video(n), read_timeout=600, write_timeout=600)
        except Exception:
            logging.exception("piloto: mandar video con fallas")
        return
    if ajustes.piloto()["visto_bueno"]:  # se lee otra vez: pudiste cambiarlo mientras se hacía el video
        envio = await asyncio.to_thread(copia_telegram, video)
        teclado = [[Boton("👍 Está bien, publícalo", callback_data=f"apr:{n}")]] + [list(f) for f in botones_video(n).inline_keyboard]
        with open(envio, "rb") as f:
            await app.bot.send_video(chat, f, caption=f"🤖 👀 <b>{e(texto.partition(chr(10))[0])}</b>\n\nEspera tu visto bueno. No lo he publicado.",
                                     parse_mode=ParseMode.HTML, supports_streaming=True, reply_markup=Botones(teclado),
                                     read_timeout=600, write_timeout=600)
        await _borrar(aviso)
        return
    destinos = destinos_piloto(p)
    try:
        await aviso.edit_text(f"🤖 <b>Piloto automático</b>\n<b>{e(tema)}</b> listo, publicando…", parse_mode=ParseMode.HTML)
    except Exception:  # que Telegram falle al editar un aviso no impide publicar el video
        logging.exception("piloto aviso")
    lineas, ligas = await publicar_en(destinos, video, texto, p["yt_publico"], chat=chat, app=app)
    titulo = texto.partition("\n")[0]
    envio = await asyncio.to_thread(copia_telegram, video)
    with open(envio, "rb") as f:
        await app.bot.send_video(chat, f, caption=f"🤖 <b>{e(titulo)}</b>", parse_mode=ParseMode.HTML,
                                 supports_streaming=True, reply_markup=botones_video(n), read_timeout=600, write_timeout=600)
    await app.bot.send_message(chat, "📍 <b>Dónde quedó publicado</b>\n\n" +
                               ("\n\n".join(lineas) or "No publiqué en ningún lado, revisa los destinos del piloto."),
                               parse_mode=ParseMode.HTML, disable_web_page_preview=True,
                               reply_markup=Botones([[Boton(t, url=u)] for t, u in ligas]) if ligas else None)
    await _borrar(aviso)


async def _borrar(mensaje):
    try:
        await mensaje.delete()
    except Exception:
        pass


class VideoTrabado(RuntimeError):
    """hacer_video pasó su tiempo límite. Su hilo no se puede matar, pero la cola se libera y se avisa."""


# el relieve en 2 vCPU tarda unos 33 min en calidad rápida y casi 2 h en normal: el límite crece con la calidad
_LIMITE_POR_CALIDAD = {"rapida": "90", "normal": "180", "maxima": "360"}
LIMITE_VIDEO = float(os.environ.get("STORY_LIMITE_VIDEO_MIN")
                     or _LIMITE_POR_CALIDAD.get(os.environ.get("STORY_CALIDAD", "rapida"), "90")) * 60


async def hacer_con_limite(*args):
    """hacer_video en un hilo, con tiempo límite total, para que un render trabado no deje la cola tomada para siempre."""
    try:
        return await asyncio.wait_for(asyncio.to_thread(hacer_video, *args), LIMITE_VIDEO)
    except asyncio.TimeoutError:
        raise VideoTrabado(f"El video tardó más de {LIMITE_VIDEO / 60:.0f} minutos y lo detuve. "
                           "Puede ser una escena 3D trabada; intenta de nuevo o con otro tema.") from None


# ---------------- pantallas ----------------
async def inicio(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not autorizado(update):
        falta = "" if PERMITIDOS else "\n\nTodavía no hay nadie autorizado. Agrega este número a TELEGRAM_USUARIOS en Railway."
        await update.message.reply_text(f"{marca.NOMBRE} es privado. Tu número de usuario es <code>{update.effective_user.id}</code>.{falta}",
                                        parse_mode=ParseMode.HTML)
        return
    texto = (f"<b>Bienvenido a {marca.NOMBRE}</b>\n<i>{marca.LEMA}</i>\n\n"
             "Soy tu fábrica de videos cortos. Platica conmigo por texto o 🎙️ nota de voz.\n\n"
             "🧩 Curiosidades en 3D   🗺️ Historia con mapas\n"
             + ("👻 Cortos de terror\n\n" if generos.apagado("amor") else "👻 Cortos de terror   💘 Cortos de amor\n\n") +
             "💡 Te propongo ideas y las eliges con un toque\n"
             "🎬 Investigo, escribo con método propio, grabo las voces y animo\n"
             "🚀 Lo publico en Facebook, Instagram, YouTube y TikTok\n"
             "🎨 Eliges look, narrador y voz con botones\n"
             "🤖 Con el piloto automático hago y publico videos solo\n\n"
             f"Tu número de usuario es <code>{update.effective_user.id}</code>")
    try:
        with open(BANNER, "rb") as f:
            await update.message.reply_photo(f, caption=texto, parse_mode=ParseMode.HTML, reply_markup=TECLADO)
    except FileNotFoundError:
        await update.message.reply_text(texto, parse_mode=ParseMode.HTML, reply_markup=TECLADO)
    await update.message.reply_text("¿Por dónde empezamos?", reply_markup=botones_inicio())


async def ayuda(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "<b>❓ Cómo usarme</b>\n\n"
        "💬 <b>Platica normal.</b> \"Dame ideas de cocina\", \"hazme el de Alaska\", \"uno sobre por qué bostezamos\"\n"
        "🎙️ <b>Notas de voz.</b> Te escucho igual que por texto\n"
        "🧩🗺️👻💘 <b>Tipo de video.</b> Toca el tipo en el menú, elige una idea o escribe la tuya\n"
        "👻 <b>Terror.</b> Leyenda urbana con lugar y hora, celular, voces distintas y encuesta final\n"
        + ("" if generos.apagado("amor") else "💘 <b>Amor.</b> La pareja animada, antes y después de terminar, y una reflexión al final\n") +
        "📝 <b>/esqueleto</b> tema arma la escaleta, <b>/auditar</b> revisa un guion tuyo\n"
        "💡 <b>Ideas.</b> Toca una y empiezo el video\n"
        "📐 <b>Formato.</b> Vertical para Shorts y Reels, horizontal para YouTube normal\n"
        "🎨 <b>Estilo.</b> Elige tipo, look, forma de narrar y voz, o déjalo en automático\n"
        "🤖 <b>Piloto automático.</b> Hago y publico videos solo, a las horas que elijas. Marca qué secciones hace, o escríbeme \"solo quiero auto de mapas y amor\"\n"
        "🩺 <b>/salud</b> revisa Claude, voces, redes, disco y dibujo; arregla lo que puede y te dice los pasos de lo demás\n"
        "🚀 <b>Redes.</b> Al terminar cada video salen los botones para publicarlo; los que ya están publicados llevan ✅\n\n"
        "Cada video tarda desde unos minutos hasta más de media hora; los mapas en relieve son los más tardados. "
        "Mientras, puedes seguir platicando conmigo.",
        parse_mode=ParseMode.HTML, reply_markup=TECLADO)


async def ver_estado(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not autorizado(update):
        return
    chat = update.effective_chat.id
    if estado["ahora"]:
        seg = int(time.time() - estado["inicio"])
        ahora = f"🎬 Produciendo <b>{e(estado['ahora'])}</b> desde hace {seg // 60}:{seg % 60:02d}"
    else:
        ahora = "😴 Libre, listo para el siguiente video"
    fila = f"\n🕒 En fila {estado['en_fila']}" if estado["en_fila"] else ""
    fmt = "Horizontal 16:9" if es_horizontal(chat) else "Vertical 9:16"
    fb = "conectados ✅" if facebook.configurado() else "sin conectar"
    await update.effective_message.reply_text(
        f"<b>📊 Estado</b>\n\n{ahora}{fila}\n📐 Formato {fmt}\n📘 Facebook e Instagram {fb}\n🎞️ Videos hechos {contador['video']}\n{texto_gasto()}",
        parse_mode=ParseMode.HTML, reply_markup=Botones([[Boton("🩺 Revisar salud", callback_data="sal:ver"), Boton("🤖 Piloto", callback_data="pilmenu")], fila_menu()]))


# ---------------- salud ----------------
def texto_gasto():
    g = gasto.mes()
    return f"💵 Este mes, aproximado: {g['videos']} videos, Claude ${g['usd']:.2f} USD, voces {g['letras']:,} letras"


def tarjeta_salud(resultados, arreglos=(), completa=False):
    """(texto, botones) del diagnóstico: primero lo que falla con sus pasos, luego todo lo demás en una línea cada uno."""
    malos = [r for r in resultados if r["estado"] == "mal"]
    avisos = [r for r in resultados if r["estado"] == "aviso"]
    titulo = f"🔴 {len(malos)} {'cosa necesita' if len(malos) == 1 else 'cosas necesitan'} arreglo" if malos else \
        "🟡 Funciona, con detalles por ver" if avisos else "✅ Todo funciona"
    texto = f"<b>🩺 Salud de STORY</b>\n<b>{titulo}</b>\n\n"
    texto += "\n".join(f"{salud.ICONO[r['estado']]} <b>{e(r['nombre'])}</b>  {e(r['detalle'])}" for r in resultados)
    if arreglos:
        texto += "\n\n<b>🔧 Esto ya lo arreglé solo</b>\n" + "\n".join(f"• {e(a)}" for a in arreglos)
    for r in [r for r in malos + avisos if r["pasos"]]:
        bloque = f"\n\n<b>{'🔴' if r['estado'] == 'mal' else '🟡'} {e(r['titulo'] or r['nombre'])}</b>\n{pasos_html(r['pasos'])}"
        if len(texto) + len(bloque) > 3700:
            texto += "\n\n<i>Hay más por arreglar: resuelve esto y vuelve a revisar.</i>"
            break
        texto += bloque
    texto += f"\n\n{texto_gasto()}"
    filas = [[Boton(salud.BOTON[r["reparar"]], callback_data=f"sal:rep:{r['reparar']}")] for r in resultados
             if r["reparar"] and r["estado"] != "ok"]
    filas.append([Boton("🔄 Revisar otra vez", callback_data="sal:ver")] + ([] if completa else [Boton("🔬 Revisión completa", callback_data="sal:todo")]))
    filas.append(fila_menu())
    return texto, Botones(filas)


async def revisar_salud(update: Update, completa=False):
    """El diagnóstico completo en el chat. Antes repara lo que no necesita permiso."""
    aviso = await update.effective_message.reply_text("🩺 Revisando todo… " + ("También dibujo una prueba en 3D, tarda un par de minutos." if completa else "Son unos segundos."))
    try:
        arreglos = await asyncio.to_thread(salud.autorreparar, cola.locked())
        resultados = await asyncio.to_thread(salud.revisar, completa and not cola.locked())
        await asyncio.to_thread(salud.cambios, resultados)  # lo que ya viste aquí no se vuelve a avisar
        texto, teclado = tarjeta_salud(resultados, arreglos, completa)
        if completa and cola.locked():
            texto += "\n<i>La prueba de dibujo la hago cuando termine el video en curso.</i>"
        await aviso.edit_text(texto, parse_mode=ParseMode.HTML, reply_markup=teclado, disable_web_page_preview=True)
    except Exception as err:
        logging.exception("salud")
        await aviso.edit_text(explica(err), parse_mode=ParseMode.HTML)


async def cmd_salud(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    _olvidar_pendiente(ctx)
    if autorizado(update):
        await revisar_salud(update)


SALUD_CADA = float(os.environ.get("STORY_SALUD_HORAS", "6")) * 3600


async def salud_ciclo(app: Application):
    """Se revisa solo cada seis horas. Solo escribe si algo se descompuso o si algo se arregló, y de noche sin sonido."""
    await asyncio.sleep(180)
    while SALUD_CADA > 0:
        try:
            await asyncio.to_thread(salud.autorreparar, cola.locked())
            nuevos, resueltos = await asyncio.to_thread(lambda: salud.cambios(salud.revisar()))
            chat = ajustes.piloto()["chat"] or (sorted(PERMITIDOS) or [None])[0]
            if chat and (nuevos or resueltos):
                partes = [f"{salud.ICONO[r['estado']]} <b>{e(r['nombre'])}</b>  {e(r['detalle'])}" + (f"\n{pasos_html(r['pasos'])}" if r["pasos"] else "") for r in nuevos]
                partes += [f"✅ <b>{e(r['nombre'])}</b> ya quedó" for r in resueltos]
                while len("\n\n".join(partes)) > 3800:  # se quitan avisos completos: a media etiqueta Telegram rechaza el mensaje
                    partes.pop()
                await app.bot.send_message(chat, "🩺 <b>Revisión automática</b>\n\n" + "\n\n".join(partes), parse_mode=ParseMode.HTML,
                                           disable_notification=not 8 <= _ahora_mexico().hour < 22, disable_web_page_preview=True,
                                           reply_markup=Botones([[Boton("🩺 Ver todo", callback_data="sal:ver")]]))
        except Exception:
            logging.exception("salud automática")
        await asyncio.sleep(SALUD_CADA)


async def elegir_formato(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat.id
    v = "✅ " if not es_horizontal(chat) else ""
    h = "✅ " if es_horizontal(chat) else ""
    await update.effective_message.reply_text(
        "<b>📐 ¿En qué formato hago los videos?</b>", parse_mode=ParseMode.HTML,
        reply_markup=Botones([[Boton(f"{v}📱 Vertical 9:16  Shorts y Reels", callback_data="fmt:vertical")],
                              [Boton(f"{h}🖥️ Horizontal 16:9  YouTube", callback_data="fmt:horizontal")], fila_menu()]))


async def pedir_tema(update: Update):
    await update.effective_message.reply_text(
        "✍️ <b>¿De qué quieres el video?</b>\nEscríbelo o mándame un audio. Por ejemplo\n<i>por qué Alaska es de Estados Unidos</i>",
        parse_mode=ParseMode.HTML)


# ---------------- ideas ----------------
CATEGORIAS = ["cocina y utensilios", "baño y regadera", "coches y bicicletas", "aviones y aeropuertos", "barcos y el mar",
              "el cuerpo humano", "animales de granja", "insectos", "animales del mar", "aves", "plantas y árboles",
              "comida mexicana", "dulces y botanas", "ropa y zapatos", "herramientas", "electrodomésticos", "celulares y computadoras",
              "deportes", "instrumentos musicales", "juguetes y juegos", "dinero y monedas", "idiomas y palabras", "el espacio",
              "el clima", "edificios y casas", "trenes y metro", "medicina y hospitales", "oficina y escuela", "mitos que todos creen",
              "inventos antiguos", "costumbres de otros países", "historia con mapas", "geografía rara"]


def pedido_ideas(extra="", secciones=None):
    """Arma la petición de ideas con categorías al azar y la lista de lo ya propuesto, para que nunca se repitan."""
    import random
    cats = random.sample(CATEGORIAS, 5)
    vistas = (ajustes.ideas_dadas() + ajustes.temas_hechos())[-120:]
    if secciones:  # el piloto pide solo lo que va a usar
        como = {"curiosidades": f"curiosidades sobre {', '.join(cats)}", "mapas": "historia o geografía con mapa, que empiecen con '¿Por qué' y nombren un país",
                "terror": "cortos de terror que empiecen con 'Corto de terror: ' (alguien escondió algo que le hizo a otra persona, y anoche le tocó pagarlo)",
                "amor": "cortos de amor que empiecen con 'Corto de amor: ' (una confesión que da pena: celos, dinero, una mentira, no haber estado)"}
        return (f"Dame {max(8, 3 * len(secciones))} ideas nuevas repartidas por igual SOLO entre: {'; '.join(como[s] for s in secciones)}. "
                "Nada de otros tipos. Prohibido repetir o parafrasear cualquiera de estas, ya se usaron: " + "; ".join(vistas))
    return (f"Dame 8 ideas nuevas{(' ' + extra) if extra else ''}. Esta vez inspírate sobre todo en estos temas: {', '.join(cats)}. "
            "Unas 5 de curiosidades, 1 de historia o geografía con mapa, 1 corto de terror que empiece con 'Corto de terror: ' "
            "(alguien escondió algo que le hizo a otra persona, y anoche le tocó pagarlo)"
            + (" y 1 de curiosidades más. Nada de cortos de amor. " if generos.apagado("amor") else " y 1 corto de amor que empiece con 'Corto de amor: ' (una confesión que da pena: celos, dinero, una mentira, no haber estado). ") +
            "Prohibido repetir o parafrasear cualquiera de estas, ya se usaron: " + "; ".join(vistas))


PENDIENTE_SEG = 120  # tras abrir el menú de un tipo, cuánto tiempo el siguiente texto se toma como "tu idea"


def _olvidar_pendiente(ctx):
    """Saca el tipo pendiente del menú (si no venció). Cualquier botón o comando lo olvida."""
    p = ctx.chat_data.pop("modo_pendiente", None) if getattr(ctx, "chat_data", None) is not None else None
    if isinstance(p, dict):
        return p.get("modo") if p.get("hasta", 0) >= time.time() else None
    return None


async def menu_tipo(update: Update, ctx: ContextTypes.DEFAULT_TYPE, modo: str):
    """Elegiste un tipo de video: te propongo tres temas de ese tipo, uno al azar, o escribes tu idea."""
    import random
    from . import banco_temas
    if generos.apagado(modo):
        await update.effective_message.reply_text(generos.aviso(modo))
        return
    banco = {"curiosidades": banco_temas.CURIOSIDADES, "mapas": banco_temas.MAPAS,
             "terror": banco_temas.TERROR, "amor": banco_temas.AMOR}[modo]
    usados = set(ajustes.temas_hechos())
    libres = [x for x in banco if x not in usados] or list(banco)
    ideas = random.sample(libres, min(3, len(libres)))
    if ctx.chat_data is not None:
        ctx.chat_data["modo_pendiente"] = {"modo": modo, "hasta": time.time() + PENDIENTE_SEG}
    filas = []
    for tema in ideas:
        filas.append([Boton(f"🎬 {tema.split(': ', 1)[-1]}", callback_data=_nueva_idea(tema))])
    filas.append([Boton("🎲 Sorpréndeme", callback_data=_nueva_idea(random.choice(libres))), Boton("🔄 Ver otras", callback_data=f"tipo:{modo}")])
    filas.append(fila_menu())
    detalle = {
        "curiosidades": "Objetos 3D reales con luz de cine y letras grandes arriba.",
        "mapas": "Mapas en relieve, zonas que se iluminan y narrador.",
        "terror": "Leyenda urbana en primera persona, lugar y hora reales, pantallas de celular y encuesta final.",
        "amor": "Alguien que ya terminó cuenta lo que quedó: la pareja animada en los lugares donde pasó, y una reflexión al final.",
    }[modo]
    await update.effective_message.reply_text(
        f"<b>{NOMBRE_TIPO[modo]}</b>\n<i>{detalle}</i>\n\nToca una idea o <b>escríbeme la tuya</b> y lo hago de este tipo.",
        parse_mode=ParseMode.HTML, reply_markup=Botones(filas))


async def dar_ideas(update: Update, ctx: ContextTypes.DEFAULT_TYPE, extra=""):
    """Ideas siempre: la IA sin el historial de la plática (más barato y no se confunde), un reintento,
    y si aun así no llegan, las del banco curado. Nunca contesta "no te entendí"."""
    chat = update.effective_chat.id
    await ctx.bot.send_chat_action(chat, ChatAction.TYPING)
    usados = set(ajustes.ideas_dadas()) | set(ajustes.temas_hechos())
    ideas = []
    for _ in range(2):
        clave = f"ideas-{time.time()}"
        try:
            _, _, ideas = await asyncio.to_thread(charla.responder, clave, pedido_ideas(extra))
        except Exception:
            logging.exception("ideas")
            ideas = []
        finally:
            charla.historial.pop(clave, None)
        ideas = [i for i in ideas if i not in usados and not generos.apagado(modo_de(i))]
        if len(ideas) >= 3:
            break
    if len(ideas) < 3:
        import random
        from . import banco_temas
        libres = [t for t in banco_temas.CURIOSIDADES + banco_temas.MAPAS + banco_temas.TERROR + banco_temas.AMOR
                  if t not in usados and t not in ideas and not generos.apagado(modo_de(t))]
        ideas += random.sample(libres, min(8 - len(ideas), len(libres)))
    if not ideas:
        await update.effective_message.reply_text("Ya usé todas las ideas que tenía. Escríbeme un tema y lo hago.")
        return
    ajustes.anotar_ideas(ideas)
    await update.effective_message.reply_text("💡 <b>Aquí van unas que funcionan muy bien</b>\n<i>Toca una para producirla</i>",
                                              parse_mode=ParseMode.HTML, reply_markup=botones_ideas(ideas))


# ---------------- plática ----------------
async def platicar(update: Update, ctx: ContextTypes.DEFAULT_TYPE, texto: str):
    if not autorizado(update):
        return
    chat = update.effective_chat.id
    try:
        await ctx.bot.send_chat_action(chat, ChatAction.TYPING)
        respuesta, pedido, ideas = await asyncio.to_thread(charla.responder, chat, texto)
        if ideas:
            ajustes.anotar_ideas(ideas)
            await update.effective_message.reply_text(
                f"💡 <b>{e(respuesta)}</b>\n<i>Toca una para producirla</i>", parse_mode=ParseMode.HTML,
                reply_markup=botones_ideas(ideas))
        else:
            await update.effective_message.reply_text(respuesta)
        pedido = charla._pedido(pedido)
        if pedido:
            horizontal = bool(pedido.get("horizontal")) or es_horizontal(chat)
            forzar = dict(ajustes.estilo(chat), **({"modo": pedido["modo"]} if pedido.get("modo") in ("curiosidades", "mapas", "terror", "amor") else {}))
            _en_fondo(producir(update, ctx, pedido["tema"], horizontal, forzar=forzar))
    except Exception as err:
        logging.exception("charla")
        await update.effective_message.reply_text(explica(err), parse_mode=ParseMode.HTML)


async def texto_libre(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not autorizado(update):
        return
    t = update.message.text.strip()
    if t in TIPOS:
        await menu_tipo(update, ctx, TIPOS[t])
        return
    if t in ("🎨 Estilo y narrador",):  # botón del teclado anterior
        await menu_estilo(update, ctx)
        return
    pendiente = _olvidar_pendiente(ctx)
    if t != B_PILOTO and await pide_secciones(update, t):
        return
    if pendiente and t not in (B_IDEAS, B_NUEVO, B_FORMATO, B_ESTILO, B_PILOTO, B_ESTADO, B_AYUDA) and len(t) > 3 \
            and not tiktok.parece_respuesta(t) and not youtube.parece_respuesta(t) and pendiente in NOMBRE_TIPO:
        # no se paga un video por cualquier texto: se pide confirmar con un botón
        tema = t if pendiente not in ("terror", "amor") else f"Corto de {pendiente}: {t}"
        dato = _nueva_idea(tema, pendiente)
        await update.message.reply_text(
            f"¿Hago un {NOMBRE_TIPO[pendiente]} sobre <b>{e(t)}</b>?\n<i>Si no, escríbeme lo que quieras y seguimos platicando.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=Botones([[Boton(f"🎬 Hacer video sobre {t[:40]}", callback_data=dato)]]))
        return
    if t == B_IDEAS:
        await dar_ideas(update, ctx)
    elif t == B_NUEVO:
        await pedir_tema(update)
    elif t == B_FORMATO:
        await elegir_formato(update, ctx)
    elif t == B_ESTILO or (len(t) < 30 and any(k in t.lower() for k in ("estilo", "look", "narrador", "voces", "la voz"))):
        await menu_estilo(update, ctx)
    elif t == B_PILOTO or (len(t) < 60 and "piloto" in t.lower()):
        await menu_piloto(update, ctx)
    elif t == B_ESTADO:
        await ver_estado(update, ctx)
    elif t.lower().strip("¿?¡!. ") in ("salud", "diagnóstico", "diagnostico", "autodiagnóstico", "autodiagnostico", "revisa todo", "revisar salud"):
        await revisar_salud(update)
    elif t == B_AYUDA:
        await ayuda(update, ctx)
    elif tiktok.parece_respuesta(t):
        try:
            nombre = await asyncio.to_thread(tiktok.conectar, t)
            await update.message.reply_text(f"✅ TikTok conectado con <b>{e(nombre)}</b>. Desde ahora cada video trae el botón 🎵 Subir a TikTok.",
                                            parse_mode=ParseMode.HTML)
        except Exception as err:
            logging.exception("tiktok")
            await update.message.reply_text(f"❌ No pude conectar TikTok\n<code>{e(limpio(err)[:300])}</code>", parse_mode=ParseMode.HTML)
    elif youtube.parece_respuesta(t):
        try:
            nombre = await asyncio.to_thread(youtube.conectar, t)
            await update.message.reply_text(f"✅ YouTube conectado con <b>{e(nombre)}</b>. Desde ahora cada video trae el botón ▶️ Subir a YouTube.",
                                            parse_mode=ParseMode.HTML)
        except Exception as err:
            logging.exception("youtube")
            await update.message.reply_text(f"❌ No pude conectar YouTube\n<code>{e(limpio(err)[:300])}</code>", parse_mode=ParseMode.HTML)
    else:
        await platicar(update, ctx, t)


async def voz(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not autorizado(update):
        return
    try:
        await ctx.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        archivo = await (update.message.voice or update.message.audio).get_file()
        datos = bytes(await archivo.download_as_bytearray())
        texto = await asyncio.to_thread(charla.transcribir, datos)
        if not texto:
            await update.message.reply_text("🎙️ No alcancé a oír nada, ¿me lo repites?")
            return
        await update.message.reply_text(f"🎙️ <i>{e(texto)}</i>", parse_mode=ParseMode.HTML)
        if not await pide_secciones(update, texto):
            await platicar(update, ctx, texto)
    except Exception as err:
        logging.exception("voz")
        await update.message.reply_text(explica(err), parse_mode=ParseMode.HTML)


# ---------------- producción ----------------
ESPERA_SUBIDA = 8  # segundos entre intentos de mandar un video ya hecho


class _MensajeSuelto:
    """Hace de mensaje para los pedidos que se retoman tras un reinicio: ahí ya no hay un mensaje tuyo que contestar."""

    def __init__(self, bot, chat):
        self._bot, self.chat_id = bot, chat

    async def reply_text(self, texto, **k):
        return await self._bot.send_message(self.chat_id, texto, **k)

    async def reply_video(self, video, **k):
        return await self._bot.send_video(self.chat_id, video, **k)


async def retomar_fila(app):
    """Tras un reinicio sigue con lo que habías pedido. Un video que ya tumbó al bot dos veces no se intenta más."""
    pedidos = _leer_fila()
    try:
        guardar_json(_ruta_fila(), [])
    except Exception:  # sin poder borrar la nota se repetiría en cada arranque
        logging.exception("vaciar la fila")
        return
    seguir, rendidos = [], []
    for p in pedidos:
        cortado = p.get("fase") == "haciendo"
        (rendidos if cortado and p.get("intentos", 0) >= 1 else seguir).append(dict(p, intentos=p.get("intentos", 0) + cortado,
                                                                                    nuevo=bool(p.get("nuevo")) and not cortado))
    for p in rendidos:
        try:
            await app.bot.send_message(p["chat"], f"⚠️ Me reinicié dos veces haciendo <b>{e(p['tema'])}</b>. Lo dejo para no trabarme.",
                                       parse_mode=ParseMode.HTML, reply_markup=Botones(
                                           [[Boton("🔁 Intentar de nuevo", callback_data=_nueva_idea(p["tema"], (p.get("forzar") or {}).get("modo")))],
                                            [Boton("🩺 Revisar salud", callback_data="sal:ver")]]))
        except Exception:
            logging.exception("aviso de pedido abandonado")
    for chat in {p["chat"] for p in seguir}:
        try:
            await app.bot.send_message(chat, "🔄 Me reinicié. Sigo solo con lo que me habías pedido:\n\n" +
                                       "\n".join(f"• <b>{e(p['tema'])}</b>" for p in seguir if p["chat"] == chat), parse_mode=ParseMode.HTML)
        except Exception:
            logging.exception("aviso de fila retomada")
    for p in seguir:
        u = SimpleNamespace(effective_message=_MensajeSuelto(app.bot, p["chat"]), effective_chat=SimpleNamespace(id=p["chat"]))
        _en_fondo(producir(u, SimpleNamespace(bot=app.bot), p["tema"], p.get("horizontal", False), p["nuevo"], p.get("forzar"), p["intentos"]))


async def producir(update: Update, ctx: ContextTypes.DEFAULT_TYPE, tema: str, horizontal=False, nuevo=False, forzar=None, intentos=0):
    msg = update.effective_message
    tema = (tema or "").strip()
    if not tema:
        await pedir_tema(update)
        return
    if generos.apagado(modo_de(tema)):
        await msg.reply_text(generos.aviso(modo_de(tema)))
        return
    if forzar and generos.apagado(forzar.get("modo")):
        await msg.reply_text(generos.aviso(forzar["modo"]))
        return
    pedido = {"id": time.time_ns(), "chat": update.effective_chat.id, "tema": tema, "horizontal": horizontal, "nuevo": nuevo,
              "forzar": forzar, "intentos": intentos, "fase": "fila"}
    _anotar_fila(pedido)
    try:
        await _producir(update, ctx, msg, tema, horizontal, nuevo, forzar, pedido)
    finally:
        if not asyncio.current_task().cancelling():  # al apagarse el bot se conserva la nota
            _anotar_fila(pedido, quitar=True)


async def _producir(update, ctx, msg, tema, horizontal, nuevo, forzar, pedido):
    if cola.locked():
        estado["en_fila"] += 1
        await msg.reply_text(f"🕒 <b>{e(tema)}</b> quedó en fila. Empiezo en cuanto termine el video actual.",
                             parse_mode=ParseMode.HTML)
    async with cola:
        if estado["en_fila"]:
            estado["en_fila"] -= 1
        estado["ahora"], estado["inicio"] = tema, time.time()
        monitor.estado_bot["ahora"] = tema
        _anotar_fila(dict(pedido, fase="haciendo"))
        tarjeta = None
        loop = asyncio.get_running_loop()
        ultimo = {"t": 0.0, "texto": ""}

        def aviso(paso, _texto="", sub=0.0):
            nuevo = tarjeta_progreso(tema, paso, sub, horizontal)
            if nuevo == ultimo["texto"] or time.time() - ultimo["t"] < 2.5:
                return
            ultimo.update(t=time.time(), texto=nuevo)
            asyncio.run_coroutine_threadsafe(tarjeta.edit_text(nuevo, parse_mode=ParseMode.HTML), loop)

        try:
            if forzar is None:
                forzar = ajustes.estilo(update.effective_chat.id)
            tarjeta = await msg.reply_text(tarjeta_progreso(tema, 1, 0, horizontal), parse_mode=ParseMode.HTML)
            video, texto = await hacer_con_limite(tema, horizontal, aviso, nuevo, forzar)
            ajustes.anotar_tema(tema)
            contador["video"] += 1
            n = contador["video"]
            hechos[n] = (video, texto, tema, horizontal)
            _guardar_hechos()
            seg = int(time.time() - estado["inicio"])
            try:
                await tarjeta.edit_text(f"🎬 <b>{e(tema)}</b>\n\n" + "\n".join(f"✅ {p}" for p in PASOS) +
                                        f"\n\n<code>{barra(1)}</code>\n⏱️ Listo en {seg // 60}:{seg % 60:02d}",
                                        parse_mode=ParseMode.HTML)
            except Exception:  # el video ya está hecho: que no se pueda editar la tarjeta no impide mandarlo
                logging.exception("tarjeta final")
            titulo, _, resto = texto.partition("\n")
            caption = f"<b>{e(titulo)}</b>\n\n{e(resto.strip()[:850])}"
            graves = fallas_graves(video)
            if graves:  # el piloto no lo publicaría: aquí se avisa para que lo revises antes de tocar Publicar
                caption = f"⚠️ <b>Revísalo antes de publicar:</b> {e('; '.join(graves))}\n\n" + caption
            envio = await asyncio.to_thread(copia_telegram, video)
            for vuelta in range(3):  # subir a Telegram falla a ratos: no se tira un video ya pagado por eso
                try:
                    with open(envio, "rb") as f:
                        await msg.reply_video(f, caption=caption, parse_mode=ParseMode.HTML, supports_streaming=True,
                                              reply_markup=botones_video(n), read_timeout=600, write_timeout=600)
                    break
                except NetworkError as err:  # incluye TimedOut
                    if vuelta == 2 or isinstance(err, BadRequest):
                        raise
                    logging.warning("no pude subir el video a Telegram, lo intento otra vez: %s", err)
                    await asyncio.sleep(ESPERA_SUBIDA)
        except Exception as err:
            logging.exception("video")
            otra_vez = Botones([[Boton("🔁 Intentar de nuevo", callback_data=_nueva_idea(tema, (forzar or {}).get("modo")))],
                                [Boton("🩺 Revisar salud", callback_data="sal:ver")]])
            responder = tarjeta.edit_text if tarjeta is not None else msg.reply_text
            try:
                await responder(f"🎬 <b>{e(tema)}</b>\n\n{explica(err)}", parse_mode=ParseMode.HTML, reply_markup=otra_vez)
            except Exception:
                logging.exception("avisar el fallo")
        finally:
            estado["ahora"] = None
            monitor.estado_bot["ahora"] = None


def copia_telegram(video, limite=48 * 1024 * 1024):
    """Telegram no deja mandar videos de más de 50 MB. Si el original pesa más, se manda una copia más ligera;
    el original de alta calidad se queda para YouTube, Facebook e Instagram."""
    if os.path.getsize(video) <= limite:
        return video
    import subprocess
    copia = video[:-4] + "_tg.mp4"
    if os.path.exists(copia) and os.path.getsize(copia) <= limite:
        return copia
    try:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                                   capture_output=True, text=True).stdout.strip())
    except ValueError:  # vacío o "N/A"
        dur = 0.0
    dur = dur if dur > 1 else 90.0
    kbps = int(limite * 8 / 1024 * 0.92 / dur) - 160
    for k in (kbps, int(kbps * 0.75)):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video, "-c:v", "libx264", "-preset", "veryfast",
                        "-b:v", f"{k}k", "-maxrate", f"{int(k * 1.3)}k", "-bufsize", f"{k * 2}k", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", copia], check=True)
        if os.path.getsize(copia) <= limite:
            break
    return copia


async def cmd_video(update, ctx):
    _olvidar_pendiente(ctx)
    if autorizado(update):
        await producir(update, ctx, " ".join(ctx.args), es_horizontal(update.effective_chat.id))


async def cmd_horizontal(update, ctx):
    _olvidar_pendiente(ctx)
    if autorizado(update):
        await producir(update, ctx, " ".join(ctx.args), True)


async def cmd_ideas(update, ctx):
    _olvidar_pendiente(ctx)
    if autorizado(update):
        await dar_ideas(update, ctx)


async def cmd_formato(update, ctx):
    _olvidar_pendiente(ctx)
    if autorizado(update):
        await elegir_formato(update, ctx)


# ---------------- botones ----------------
async def botones(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not autorizado(update):
        await q.answer()
        return
    accion, _, valor = q.data.partition(":")
    chat = update.effective_chat.id
    _olvidar_pendiente(ctx)  # tocar cualquier botón cierra el "escríbeme tu idea" del menú de tipo

    if accion in ("idea", "otra"):  # botones que gastan: un segundo toque no paga otro video
        if q.data in _tocados:
            await q.answer("Ya lo pedí, va en camino 👌")
            return
        if accion == "otra" or ideas_guardadas.get(int(valor)):
            _tocados.add(q.data)

    if accion == "idea":
        tema = ideas_guardadas.get(int(valor))
        if not tema:
            await q.answer()
            await q.message.reply_text("🔄 Ese botón es de antes de una actualización y ya no funciona. Toca Más ideas o escríbeme el tema.",
                                       reply_markup=Botones([[Boton("💡 Más ideas", callback_data="mas"),
                                                              Boton("✍️ Mi propio tema", callback_data="propio")]]))
            return
        await q.answer("🎬 ¡Va!")
        modo = ideas_modo.pop(int(valor), None)
        await q.message.reply_text(f"👌 Elegiste <b>{e(tema)}</b>", parse_mode=ParseMode.HTML)
        if modo:
            forzar = dict(ajustes.estilo(chat), modo=modo)
            _en_fondo(producir(update, ctx, tema, es_horizontal(chat) and modo in ("curiosidades", "mapas"), forzar=forzar))
        else:
            _en_fondo(producir(update, ctx, tema, es_horizontal(chat)))
    elif accion == "tipo":
        await q.answer()
        if valor in NOMBRE_TIPO:
            await menu_tipo(update, ctx, valor)
    elif accion == "mas":
        await q.answer("💡 Buscando…")
        await dar_ideas(update, ctx, "distintas a las anteriores")
    elif accion == "propio":
        await q.answer()
        await pedir_tema(update)
    elif accion == "menu":
        await q.answer()
        await q.message.reply_text("<b>🏠 Menú</b>", parse_mode=ParseMode.HTML, reply_markup=botones_inicio())
    elif accion == "estado":
        await q.answer()
        await ver_estado(update, ctx)
    elif accion == "formato":
        await q.answer()
        await elegir_formato(update, ctx)
    elif accion == "vid":
        vista, _, n = valor.partition(":")
        await q.answer()
        filas = botones_video(int(n), vista)
        try:
            await q.edit_message_reply_markup(reply_markup=filas)
        except BadRequest:
            pass
    elif accion == "fmt":
        formato[chat] = valor
        await q.answer("Listo")
        nombre = "📱 Vertical 9:16" if valor == "vertical" else "🖥️ Horizontal 16:9"
        await q.edit_message_text(f"📐 Los siguientes videos salen en <b>{nombre}</b>", parse_mode=ParseMode.HTML, reply_markup=Botones([fila_menu(Boton("📐 Cambiar", callback_data="formato"))]))
    elif accion == "aud":
        await q.answer()
        n = int(valor)
        if n not in hechos:
            await q.message.reply_text("🔄 Ese video es de antes de una actualización.")
            return
        ruta = os.path.join(os.path.dirname(hechos[n][0]), "spec.json")
        try:
            spec = json.load(open(ruta))
        except Exception:
            await q.message.reply_text("No encontré el guion de ese video.")
            return
        await q.message.reply_text(texto_auditoria(spec), parse_mode=ParseMode.HTML)
    elif accion == "est":
        clave, _, val = valor.partition(":")
        if clave == "modo" and generos.apagado(val):
            await q.answer("Ese tipo está apagado")
            return
        ajustes.fijar_estilo(chat, clave, val)
        await q.answer("Listo")
        seccion = {"look": "look", "cerebro": "narrador", "voz": "voz", "modo": "tipo"}.get(clave, "look")
        await q.edit_message_text(texto_estilo(chat), parse_mode=ParseMode.HTML, reply_markup=botones_estilo(chat, seccion))
    elif accion == "estsec":
        await q.answer()
        if "Estilo y narrador" in (q.message.text or ""):
            await q.edit_message_reply_markup(reply_markup=botones_estilo(chat, valor))
        else:
            await menu_estilo(update, ctx)
    elif accion == "pilmenu":
        await q.answer()
        await menu_piloto(update, ctx)
    elif accion == "muestras":
        await q.answer("👀")
        ruta = f"{RAIZ}/assets/bot/looks.jpg"
        if os.path.exists(ruta):
            with open(ruta, "rb") as f:
                await q.message.reply_photo(f, caption="Así se ve cada look con la misma escena, en el orden de los botones.")
    elif accion == "look":
        await q.answer()
        n = int(valor)
        if n not in hechos:
            await q.message.reply_text("🔄 Ese video es de antes de una actualización. Pídelo de nuevo.")
            return
        await q.message.reply_text("🎨 <b>¿Con qué look lo rehago?</b>\n<i>Uso el mismo guion y la misma voz, así que no gasta créditos.</i>",
                                   parse_mode=ParseMode.HTML, reply_markup=botones_estilo(chat, video=n))
    elif accion == "rlook":
        n, _, k = valor.partition(":")
        n = int(n)
        await q.answer("🎨 Va")
        if n in hechos and k in looks.LOOKS:
            _, _, tema, horizontal = hechos[n]
            forzar = dict(ajustes.estilo(chat), look=k)
            _en_fondo(producir(update, ctx, tema, horizontal, nuevo=False, forzar=forzar))
    elif accion == "pil":
        p = ajustes.piloto()
        partes = valor.split(":")
        vista = "red" if partes[0] in ("d", "ytpub") else ""  # al marcar redes no te saca del submenú
        if partes[0] == "onoff":
            p = ajustes.fijar_piloto(activo=not p["activo"], chat=chat)
            await q.answer("🟢 Piloto encendido" if p["activo"] else "⚪ Piloto apagado")
        elif partes[0] == "n":
            ajustes.fijar_piloto(por_dia=int(partes[1]), chat=chat)
            await q.answer("Listo")
        elif partes[0] == "d":
            ajustes.fijar_piloto(destinos=dict(p["destinos"], **{partes[1]: not p["destinos"].get(partes[1])}), chat=chat)
            await q.answer("Listo")
        elif partes[0] == "v":
            vista = partes[1]
            await q.answer()
        elif partes[0] == "s":
            van = list(NOMBRE_TIPO) if partes[1] == "todas" else secciones_piloto(p)
            if partes[1] in NOMBRE_TIPO:
                van = [m for m in NOMBRE_TIPO if (m in van) != (m == partes[1])]
            if not van:
                await q.answer("Deja al menos una sección, o apaga el piloto")
                return
            ajustes.fijar_piloto(secciones=van, chat=chat)
            await q.answer("Listo")
        elif partes[0] == "ytpub":
            ajustes.fijar_piloto(yt_publico=not p["yt_publico"], chat=chat)
            await q.answer("Listo")
        elif partes[0] == "vb":
            ajustes.fijar_piloto(visto_bueno=not p["visto_bueno"], chat=chat)
            await q.answer("Listo")
        elif partes[0] == "ya":
            if estado.get("piloto_ya"):
                await q.answer("🎬 Ya hay uno en camino")
                return
            ajustes.fijar_piloto(chat=chat)
            await q.answer("🎬 Empiezo uno")
            estado["piloto_ya"] = True

            async def uno():
                try:
                    await piloto_uno(ctx.application, chat)
                finally:
                    estado["piloto_ya"] = False
            _en_fondo(uno())
            return
        try:
            await q.edit_message_text(texto_piloto(), parse_mode=ParseMode.HTML, reply_markup=botones_piloto(vista))
        except Exception:
            pass
    elif accion == "sal":
        partes = valor.split(":")
        if partes[0] == "rep":
            await q.answer("🔧 Voy")
            try:
                dicho = await asyncio.to_thread(salud.reparar, partes[1])
            except Exception as err:
                logging.exception("reparar")
                dicho = f"No pude: {limpio(err)[:200]}"
            await q.message.reply_text(f"🔧 {dicho}")
        else:
            await q.answer("🩺 Reviso")
            await revisar_salud(update, completa=partes[0] == "todo")
    elif accion == "txt":
        await q.answer()
        n = int(valor)
        if n not in hechos:
            await q.message.reply_text("🔄 Ese video es de antes de una actualización. Pídelo de nuevo.")
        else:
            titulo, _, resto = hechos[n][1].partition("\n")
            await q.message.reply_text(f"📋 <b>Título</b>  toca para copiar\n<code>{e(titulo)}</code>\n\n"
                                       f"<b>Descripción</b>  toca para copiar\n<pre>{e(resto.strip())}</pre>",
                                       parse_mode=ParseMode.HTML)
    elif accion == "otra":
        await q.answer("🔁 Hago otra versión")
        n = int(valor)
        if n in hechos:
            _, _, tema, horizontal = hechos[n]
            _en_fondo(producir(update, ctx, tema, horizontal, nuevo=True))
    elif accion == "yt":
        await q.answer("▶️ Subiendo…")
        n = int(valor)
        if n not in hechos:
            await q.message.reply_text("🔄 Ese video es de antes de una actualización. Pídelo de nuevo.")
            return
        video, texto, _, horizontal = hechos[n]
        ya = publicados.get(video, {}).get("yt")
        if ya:
            await q.message.reply_text(f'✅ ▶️ Ese video ya está en YouTube\n<a href="{e(ya)}">{e(ya)}</a>',
                                       parse_mode=ParseMode.HTML, disable_web_page_preview=True)
            return
        if (video, "yt") in _subiendo:
            await q.message.reply_text("⏳ Ya lo estoy subiendo a YouTube, te aviso al terminar.")
            return
        _subiendo.add((video, "yt"))
        aviso = await q.message.reply_text("▶️ Subiendo a YouTube…")
        try:
            liga = await asyncio.to_thread(youtube.subir, video, texto, **({"horizontal": True} if horizontal else {}))
            _anotar_publicado(video, "yt", liga)
            ajustes.contar_hoy("yt", dia_youtube())  # la subida manual también gasta la cuota diaria
            privado = os.environ.get("YOUTUBE_PRIVACIDAD", "private") != "public"
            nota = "\n<i>Quedó en privado. Revísalo en YouTube Studio y hazlo público cuando quieras.</i>" if privado else ""
            await aviso.edit_text(f'📍 <b>Dónde quedó publicado</b>\n\n✅ ▶️ YouTube\n<a href="{e(liga)}">{e(liga)}</a>{nota}',
                                  parse_mode=ParseMode.HTML, disable_web_page_preview=True,
                                  reply_markup=Botones([[Boton("Ver en ▶️ YouTube", url=liga)]]))
        except Exception as err:
            logging.exception("yt")
            await aviso.edit_text(f"❌ ▶️ YouTube\n<code>{e(limpio(err)[:300])}</code>", parse_mode=ParseMode.HTML)
        finally:
            _subiendo.discard((video, "yt"))
    elif accion in ("fb", "ig", "meta", "tt", "apr", "todas"):  # apr: el visto bueno del piloto, a todas tus redes
        await q.answer("🚀 Publicando…")
        n = int(valor)
        if n not in hechos:
            await q.message.reply_text("🔄 Ese video es de antes de una actualización. Pídelo de nuevo.")
            return
        video, texto, _, horizontal = hechos[n]
        p = ajustes.piloto()
        destinos = destinos_piloto(p) if accion == "apr" else {"fb": ["fb"], "ig": ["ig"], "meta": ["fb", "ig"], "tt": ["tt"]}.get(accion, [])
        if accion == "todas":  # las conectadas donde este video todavía no está
            destinos = [d for d in ("fb", "ig", "yt", "tt") if destino_listo(d) and not publicados.get(video, {}).get(d)
                        and not (d == "yt" and ajustes.visto_hoy("yt", dia_youtube()) >= YT_MAX_DIA)]
        if not destinos:
            await q.message.reply_text("No hay ninguna red encendida y conectada. Revísalo en 🤖 Piloto automático.")
            return
        aviso = await q.message.reply_text("🚀 Publicando…" + ("\n<i>Instagram puede tardar unos minutos.</i>" if "ig" in destinos else ""),
                                           parse_mode=ParseMode.HTML)
        lineas, ligas = await publicar_en(destinos, video, texto, p["yt_publico"], chat=chat, app=ctx.application, horizontal=horizontal)
        await aviso.edit_text("📍 <b>Dónde quedó publicado</b>\n\n" + "\n\n".join(lineas), parse_mode=ParseMode.HTML,
                              disable_web_page_preview=True,
                              reply_markup=Botones([[Boton(t, url=u)] for t, u in ligas]) if ligas else None)
    else:
        await q.answer()


async def cmd_youtube(update, ctx):
    _olvidar_pendiente(ctx)
    if not autorizado(update):
        return
    if not youtube.tiene_cliente():
        await update.message.reply_text("Falta poner YOUTUBE_CLIENT_ID y YOUTUBE_CLIENT_SECRET en Railway.")
        return
    await update.message.reply_text(
        "▶️ <b>Conectar YouTube</b>\n\n"
        "1. Abre el enlace y entra con la cuenta dueña del canal de STORY\n"
        "2. Si Google dice que la app no está verificada, toca <b>Continuar</b>\n"
        "3. Acepta los permisos\n"
        "4. Vas a llegar a una página que no carga. Copia la dirección completa de esa página y pégamela aquí\n\n"
        f'<a href="{e(youtube.enlace_conexion())}">👉 Conectar mi canal</a>',
        parse_mode=ParseMode.HTML, disable_web_page_preview=True)


async def avisar_actualizacion(app: Application):
    """Tras cada actualización manda el teclado nuevo (Telegram no lo cambia solo) y enciende el piloto la primera vez."""
    version = os.environ.get("RAILWAY_GIT_COMMIT_SHA", "")[:7] or "local"
    previo = ajustes._leer()
    if not PERMITIDOS:
        return
    dueno = sorted(PERMITIDOS)[0]
    from . import datos
    if datos.falta_volumen():  # sin disco permanente cada actualización parece "la primera vez": no se enciende solo
        logging.error("Sin volumen en /data: se pierden ajustes, temas y tokens en cada actualización")
        try:
            await app.bot.send_message(dueno, "⚠️ <b>Falta el disco permanente</b>\n\nEn Railway no hay un volumen montado en "
                                              "<code>/data</code>. Cada actualización borra los temas hechos, el piloto y la conexión "
                                              "con YouTube y TikTok. Mientras tanto no enciendo el piloto solo.", parse_mode=ParseMode.HTML)
        except Exception:
            logging.exception("aviso de volumen")
    elif "piloto" not in previo:  # primera vez de verdad: el dueño pidió que los videos se suban solos
        ajustes.fijar_piloto(activo=True, chat=dueno)
    cortado = ajustes.piloto().get("en_curso")
    if cortado:  # el bot se reinició mientras el piloto hacía un video
        ajustes.fijar_piloto(en_curso=None)
        tema = cortado.get("tema", "") if isinstance(cortado, dict) else ""
        solo = tema and cortado.get("fase") == "haciendo" and cortado.get("intentos", 0) < 1 and ajustes.piloto()["activo"]
        if solo:  # no había empezado a publicar: se retoma sin preguntar, una sola vez, con lo que ya se pagó
            ajustes.fijar_piloto(reintento={"tema": tema, "desde": int(time.time()) + 60, "intentos": 1})
        dice = ("Lo retomo solo en un par de minutos, sin volver a pagar lo que ya estaba escrito y grabado." if solo else
                "Revisa si alcanzó a publicarse; si no, tócalo para terminarlo. Lo que ya estaba escrito y grabado no se vuelve a pagar.")
        try:
            await app.bot.send_message(ajustes.piloto().get("chat") or dueno, f"🤖 Me reinicié mientras hacía <b>{e(tema)}</b>. {dice}",
                                       parse_mode=ParseMode.HTML, reply_markup=Botones(
                                           [[Boton("🔁 Terminar ese video", callback_data=_nueva_idea(tema))]]) if tema and not solo else None)
        except Exception:
            logging.exception("aviso de video cortado")
    if not ajustes.anotar_version(version):
        return
    p = ajustes.piloto()
    estado_piloto = "🟢 encendido" if p["activo"] else "⚪ apagado"
    for chat in PERMITIDOS:
        try:
            await app.bot.send_message(
                chat, "✅ <b>Bot actualizado</b>\n\n"
                      "🩺 <b>/salud</b>  reviso todos los servicios, arreglo lo que puedo y te digo cómo arreglar lo demás\n"
                      "🌆 <b>Lugares nuevos</b>  calles, mar, jardín, faro y un monitor que escribe solo, dentro de los videos\n"
                      f"🤖 <b>Piloto automático</b>  {estado_piloto}, publica solo {p['por_dia']} al día\n\n"
                      "Si no ves los botones, toca el cuadrito de cuatro puntos junto al micrófono.",
                parse_mode=ParseMode.HTML, reply_markup=TECLADO)
        except Exception:
            logging.exception("aviso de actualización")


async def al_arrancar(app: Application):
    try:
        ajustes.solo_mapas_una_vez()  # antes de que el piloto elija tema
    except OSError:
        logging.exception("piloto solo de mapas")
    _en_fondo(piloto_ciclo(app))
    _en_fondo(salud_ciclo(app))
    try:
        await avisar_actualizacion(app)
    except Exception:
        logging.exception("arranque")
    try:
        await retomar_fila(app)
    except Exception:
        logging.exception("retomar la fila")
    await app.bot.set_my_commands([
        BotCommand("start", "Menú principal"),
        BotCommand("ideas", "Ideas de temas"),
        BotCommand("video", "Hacer un video sobre un tema"),
        BotCommand("horizontal", "Video 16:9 para YouTube"),
        BotCommand("formato", "Vertical u horizontal"),
        BotCommand("estilo", "Elegir look, narrador y voz"),
        BotCommand("piloto", "Piloto automático"),
        BotCommand("estado", "Qué estoy haciendo"),
        BotCommand("salud", "Revisar y reparar todo"),
        BotCommand("youtube", "Conectar el canal de YouTube"),
        BotCommand("tiktok", "Conectar TikTok"),
        BotCommand("esqueleto", "Escaleta y guion de un tema, sin hacer video"),
        BotCommand("auditar", "Auditar un guion que pegues"),
        BotCommand("ayuda", "Cómo usarme"),
    ])
    try:
        await app.bot.set_my_short_description("Shorts de curiosidades, cultura e historia en 3D y con mapas. naked · agencia creativa")
        await app.bot.set_my_description(f"{marca.NOMBRE}. {marca.LEMA}.\n\nPídeme un tema por texto o nota de voz "
                                         "y te regreso un short animado en 3D o con mapas, con voz y música, listo para publicar.")
    except Exception:
        logging.exception("descripción")


def texto_auditoria(spec):
    es = spec.get("esqueleto") or {}
    au = spec.get("auditoria") or {}
    partes = ["<b>📝 Esqueleto del guion</b>"]
    for k, nombre in (("premisa", "Premisa"), ("gancho", "Gancho"), ("promesa", "Promesa"), ("giro", "Giro"),
                      ("remate", "Remate"), ("siembra", "Siembra y cosecha"), ("cierre", "Cierre en bucle")):
        if es.get(k):
            partes.append(f"<b>{nombre}</b>  {e(str(es[k]))}")
    if es.get("pasos"):
        partes.append("<b>Pasos</b>  " + e(" → ".join(map(str, es["pasos"]))))
    if au.get("calificacion") is not None:
        partes.append(f"\n<b>🩺 Auditoría</b>  borrador {e(str(au.get('calificacion')))}/10")
        for p_ in (au.get("problemas") or [])[:6]:
            partes.append(f"❌ {e(str(p_))}")
        for p_ in (au.get("funciona") or [])[:3]:
            partes.append(f"✅ {e(str(p_))}")
    if spec.get("premisa"):
        partes.append(f"<b>Premisa</b>  {e(str(spec['premisa']))}")
    if spec.get("escaleta"):
        partes.append("<b>Escaleta</b>  " + e(" → ".join(map(str, spec["escaleta"]))))
    for pc in (spec.get("plantar_cosechar") or [])[:4]:
        if isinstance(pc, (list, tuple)) and len(pc) == 2:
            partes.append(f"🌱 {e(str(pc[0]))} → {e(str(pc[1]))}")
    if spec.get("lineas"):
        nombres = {p.get("id"): p.get("nombre", p.get("id")) for p in spec.get("personajes") or []}
        partes.append("\n<b>Guion final</b>")
        for ln in spec["lineas"]:
            quien = "Narrador" if ln.get("quien") == "narrador" else nombres.get(ln.get("quien"), ln.get("quien"))
            partes.append(f"<b>{e(str(quien))}</b>  <i>{e(str(ln.get('texto', '')))}</i>")
    elif spec.get("guion"):
        partes.append(f"\n<b>Guion final</b>\n<i>{e(spec['guion'])}</i>")
    if len(partes) == 1:
        partes.append("Este video es de antes de que el bot armara esqueleto y auditoría.")
    texto = ""
    for p in partes:  # se corta entre renglones: a media etiqueta Telegram rechaza el mensaje completo
        if len(texto) + len(p) > 3950:
            texto += "\n…"
            break
        texto += ("\n" if texto else "") + p
    return texto


async def cmd_esqueleto(update, ctx):
    """/esqueleto tema: investiga y arma escaleta y guion con el Método Eslabón, sin hacer video ni gastar en voz."""
    if not autorizado(update):
        return
    tema = " ".join(ctx.args)
    if not tema:
        await update.message.reply_text("Escríbeme el tema después del comando. Ejemplo\n/esqueleto Por qué las teclas F y J tienen una rayita")
        return
    aviso = await update.message.reply_text("📝 Armando el esqueleto y auditándolo…")
    try:
        base = await asyncio.to_thread(guionista.esqueleto, tema)
        # el esqueleto ya trae la revisión en código del Método Eslabón: no se paga otra llamada para auditarlo
        aud = base.get("auditoria") or await asyncio.to_thread(guionista.auditar_texto, base.get("guion", ""))
        spec = dict(base, guion=aud.get("guion") or base.get("guion"), auditoria=aud)
        await aviso.edit_text(texto_auditoria(spec), parse_mode=ParseMode.HTML)
    except Exception as err:
        logging.exception("esqueleto")
        await aviso.edit_text(explica(err), parse_mode=ParseMode.HTML)


async def cmd_auditar(update, ctx):
    """/auditar + guion pegado: revisión del Método Eslabón y versión reescrita."""
    if not autorizado(update):
        return
    texto = update.message.text.partition(" ")[2].strip()
    if len(texto.split()) < 15:
        await update.message.reply_text("Pégame el guion después del comando. Ejemplo\n/auditar Esa tapita de tu guitarra no está de adorno…")
        return
    aviso = await update.message.reply_text("🩺 Auditando con el Método Eslabón…")
    try:
        aud = await asyncio.to_thread(guionista.auditar_texto, texto)
        await aviso.edit_text(texto_auditoria({"auditoria": aud, "guion": aud.get("guion")}), parse_mode=ParseMode.HTML)
    except Exception as err:
        logging.exception("auditar")
        await aviso.edit_text(explica(err), parse_mode=ParseMode.HTML)


async def cmd_tiktok(update, ctx):
    _olvidar_pendiente(ctx)
    if not autorizado(update):
        return
    if not tiktok.tiene_cliente():
        await update.message.reply_text("Falta poner TIKTOK_CLIENT_KEY y TIKTOK_CLIENT_SECRET en Railway.")
        return
    await update.message.reply_text(
        "🎵 <b>Conectar TikTok</b>\n\n1. Abre el enlace y entra con la cuenta de TikTok del canal\n2. Acepta los permisos\n"
        "3. Vas a llegar a una página de STORY. Toca Copiar y pégame aquí lo que copiaste\n\n"
        f'<a href="{e(tiktok.enlace_conexion())}">👉 Conectar mi TikTok</a>',
        parse_mode=ParseMode.HTML, disable_web_page_preview=True)


async def cmd_estilo(update, ctx):
    _olvidar_pendiente(ctx)
    if autorizado(update):
        await menu_estilo(update, ctx)


async def cmd_piloto(update, ctx):
    _olvidar_pendiente(ctx)
    if autorizado(update):
        await menu_piloto(update, ctx)


async def al_fallar(update, ctx: ContextTypes.DEFAULT_TYPE):
    """Errores que nadie atrapó. Los cortes de red con Telegram se arreglan solos: no ensucian la lista de errores."""
    if isinstance(ctx.error, NetworkError) and not isinstance(ctx.error, BadRequest):
        logging.warning(f"corte con Telegram: {limpio(ctx.error)}")
        return
    logging.error("error del bot", exc_info=ctx.error)


def main():
    monitor.arrancar()
    try:
        from . import catalogo
        catalogo.preparar_en_segundo_plano()  # índice de modelos 3D reales; la primera vez tarda unos minutos
    except Exception as err:
        print("catálogo 3D:", err)
    # tiempos largos: subir un video de 30 MB o bajar un audio tarda más que los 5 s de fábrica
    app = (Application.builder().token(os.environ["TELEGRAM_TOKEN"]).post_init(al_arrancar)
           .connect_timeout(30).read_timeout(120).write_timeout(300).pool_timeout(60)
           .media_write_timeout(300).get_updates_read_timeout(60)
           .concurrent_updates(True).build())
    app.add_handler(CommandHandler("start", inicio))
    app.add_handler(CommandHandler("ayuda", ayuda))
    app.add_handler(CommandHandler("ideas", cmd_ideas))
    app.add_handler(CommandHandler("video", cmd_video))
    app.add_handler(CommandHandler("horizontal", cmd_horizontal))
    app.add_handler(CommandHandler("formato", cmd_formato))
    app.add_handler(CommandHandler("estado", ver_estado))
    app.add_handler(CommandHandler("salud", cmd_salud))
    app.add_handler(CommandHandler("youtube", cmd_youtube))
    app.add_handler(CommandHandler("estilo", cmd_estilo))
    app.add_handler(CommandHandler("tiktok", cmd_tiktok))
    app.add_handler(CommandHandler("esqueleto", cmd_esqueleto))
    app.add_handler(CommandHandler("auditar", cmd_auditar))
    app.add_handler(CommandHandler("piloto", cmd_piloto))
    app.add_handler(CallbackQueryHandler(botones))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, voz))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, texto_libre))
    app.add_error_handler(al_fallar)
    app.run_polling()


if __name__ == "__main__":
    main()
