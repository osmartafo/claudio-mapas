"""Taller: la Mac del dueño ayuda a Railway en dos cosas: dibuja en Blender las tomas de objetos reales y escribe los guiones de los
cortos con su propia sesión de Claude.

Cómo se hablan. La Mac es la que llama (mac/taller_mac.py): pregunta cada pocos segundos si hay trabajo, baja la receta y los
modelos, dibuja y sube el video de esa escena. Railway nunca entra a la Mac, así que no hay que abrir puertos ni dar permisos.
Todo va por https con la clave STORY_TALLER_CLAVE en un encabezado. Sin esa variable, nada de esto existe.

Si la Mac está apagada, se duerme a la mitad o algo falla, el video sale igual: Railway dibuja esas tomas y escribe con la API.
Los lugares con gente (story/mundos.py) siempre los dibuja Railway; las tomas de objetos van todas del mismo lado, para que se vean iguales.
"""
import copy, hmac, os, re, secrets, shutil, subprocess, threading, time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANCHO, ALTO = 720, 1280
VIVA = 75            # segundos sin saber de la Mac para darla por apagada
CALLADA = 240        # segundos sin avance de una escena para darla por perdida
PRONOSTICO = 420     # a los 7 minutos se calcula si la Mac va a terminar a tiempo (puede estar ocupada en otra cosa)
MAX_SUBIDA = 80 << 20
FORMAS = {"cuarto", "foco", "bokeh", "celular", "cilindro", "caja", "esfera", "cono", "toro", "anillo", "plano"}

_cond = threading.Condition()
_trabajos = {}       # id -> trabajo
_textos = {}         # id -> guion por escribir
RECOGE, ESCRIBE = 40, 300  # segundos para que la Mac tome un guion, y para que lo termine
MAX_TEXTO = 400_000
_visto = {"t": 0.0, "equipo": "", "dibuja": True}


def clave():
    c = os.environ.get("STORY_TALLER_CLAVE", "").strip()
    return c if len(c) >= 24 else ""


def permitido(dada):
    c = clave()
    return bool(c) and hmac.compare_digest(c.encode(), str(dada or "").encode())


def conectada():
    return bool(clave()) and time.time() - _visto["t"] < VIVA


def dibuja():
    """¿La Mac conectada tiene Blender? Si no, solo escribe."""
    return conectada() and _visto["dibuja"]


def soportado(modelo):
    """¿Blender sabe dibujar esta escena? Por ahora los lugares de amor: sin personajes, letreros ni flechas."""
    m = modelo or {}
    return (m.get("ambiente") in ("recuerdo", "ausencia") and bool(m.get("camara")) and not m.get("plano") and not m.get("animar")
            and not m.get("etiquetas") and not m.get("flechas") and all(o.get("archivo") or o.get("forma") in FORMAS for o in m.get("objetos") or []))


# ---------------------------------------------------------------- lado del video
def dibujar(tomas, fps, aviso=None):
    """tomas: lista de (modelo, segundos, carpeta). True si la Mac dibujó todas; si no, no deja nada a medias."""
    from . import tres
    tomas = [t for t in tomas if soportado(t[0])]
    if not tomas or not conectada():
        return False
    inicio, plazo = time.time(), float(os.environ.get("STORY_TALLER_LIMITE") or 3600)
    limite = inicio + plazo
    mios = []
    with _cond:
        for modelo, seg, carpeta in tomas:
            t = {"id": secrets.token_hex(12), "escena": dict(copy.deepcopy(modelo), _dur=round(seg, 3)), "carpeta": carpeta, "fps": fps,
                 "cuadros": tres.cuadros_de(seg, fps), "estado": "espera", "hechos": 0, "intentos": 0, "t": time.time()}
            _trabajos[t["id"]] = t
            mios.append(t)
        _cond.notify_all()
    total, bien = sum(t["cuadros"] for t in mios), False
    try:
        with _cond:
            while True:
                ahora = time.time()
                for t in mios:
                    if t["estado"] == "dibujando" and ahora - t["t"] > CALLADA:
                        _fallo(t, "la Mac dejó de avisar")
                if any(t["estado"] == "falló" for t in mios):
                    break
                if all(t["estado"] == "listo" for t in mios):
                    bien = True
                    break
                if ahora > limite or not conectada() and not any(t["estado"] in ("dibujando", "recibiendo") for t in mios):
                    print("Taller: la Mac dejó de contestar; se dibuja en Railway")
                    break
                hechos = sum(t["hechos"] for t in mios)
                if ahora - inicio > PRONOSTICO and hechos < total * (ahora - inicio) / plazo * 0.8:
                    print("Taller: a este paso la Mac no alcanza a terminar; se dibuja en Railway")
                    break
                if aviso:
                    aviso(min(1.0, hechos / total))
                _cond.wait(3)
        return bien
    finally:
        with _cond:
            for t in mios:
                _trabajos.pop(t["id"], None)
        if not bien:
            for _, _, c in tomas:
                shutil.rmtree(c, ignore_errors=True)


def _fallo(t, por):
    """Una falla suelta se repite una vez; la segunda manda el video completo a Railway. Se llama con el candado puesto."""
    t["intentos"] += 1
    t["estado"], t["hechos"], t["t"] = "espera" if t["intentos"] < 2 else "falló", 0, time.time()
    print(f"Taller: una escena falló ({str(por)[:200]})")
    _cond.notify_all()


def escribir(sistema, pedido):
    """El texto que contesta el Claude de la Mac, o None si no está, está ocupada o falla: quien llama usa la API."""
    if not conectada() or len(sistema) + len(pedido) > MAX_TEXTO:
        return None
    t = {"id": secrets.token_hex(12), "sistema": sistema, "pedido": pedido, "estado": "espera", "texto": None}
    inicio = time.time()
    with _cond:
        _textos[t["id"]] = t
        _cond.notify_all()
        try:
            while t["estado"] in ("espera", "escribiendo"):
                if time.time() - inicio > (RECOGE if t["estado"] == "espera" else RECOGE + ESCRIBE):
                    print("Taller: la Mac no contestó el guion a tiempo; se usa la API")
                    break
                _cond.wait(1)
            return t["texto"]
        finally:
            _textos.pop(t["id"], None)


def recibir_texto(ident, texto):
    """Lo que escribió la Mac. Vacío quiere decir que no pudo."""
    with _cond:
        _visto["t"] = time.time()
        t = _textos.get(ident)
        if not t or t["estado"] != "escribiendo":
            return False
        t["texto"] = texto if isinstance(texto, str) and texto.strip() else None
        t["estado"] = "listo"
        _cond.notify_all()
        return True


# ---------------------------------------------------------------- lado de la Mac (lo llama story/monitor.py)
def tomar(equipo="", espera=20, dibuja=True):
    """El siguiente trabajo, o None si no hay. Espera un poco para no preguntar a cada rato."""
    fin = time.time() + espera
    with _cond:
        while True:
            _visto.update(t=time.time(), equipo=re.sub(r"[^\w .-]", "", str(equipo))[:40], dibuja=dibuja)
            g = next((x for x in _textos.values() if x["estado"] == "espera"), None)  # primero lo que se escribe: el video espera por eso
            if g:
                g["estado"] = "escribiendo"
                return {"id": g["id"], "que": "texto", "sistema": g["sistema"], "pedido": g["pedido"]}
            t = next((x for x in _trabajos.values() if x["estado"] == "espera"), None) if dibuja else None
            if t:
                t["estado"], t["t"] = "dibujando", time.time()
                return {"id": t["id"], "escena": t["escena"], "fps": t["fps"], "cuadros": t["cuadros"], "ancho": ANCHO, "alto": ALTO}
            falta = fin - time.time()
            if falta <= 0:
                return None
            _cond.wait(falta)


def avance(ident, hechos):
    """False si ese trabajo ya no se necesita (el video se canceló): la Mac lo suelta."""
    with _cond:
        _visto["t"] = time.time()
        t = _trabajos.get(ident)
        if not t or t["estado"] != "dibujando":
            return False
        t["hechos"], t["t"] = max(0, min(t["cuadros"], int(hechos))), time.time()
        return True


def falla(ident, por):
    from . import monitor
    with _cond:
        _visto["t"] = time.time()
        t = _trabajos.get(ident)
        if t and t["estado"] == "dibujando":
            _fallo(t, monitor.limpiar(por))


def modelo(nombre):
    """Ruta de un modelo 3D, solo si alguna escena pendiente lo usa."""
    if not re.fullmatch(r"[0-9a-f]{32}\.glb", nombre or ""):
        return None
    with _cond:
        _visto["t"] = time.time()
        usado = any(o.get("archivo") == "modelos/" + nombre for t in _trabajos.values() for o in t["escena"].get("objetos") or [])
    ruta = os.path.join(RAIZ, "assets", "tres", "modelos", nombre)
    return ruta if usado and os.path.exists(ruta) else None


def recibir(ident, flujo, largo):
    """Guarda el video de una escena, comprueba que esté completo y lo separa en los cuadros que espera el motor."""
    with _cond:
        _visto["t"] = time.time()
        t = _trabajos.get(ident)
        if not t or t["estado"] != "dibujando" or not 0 < largo <= MAX_SUBIDA:
            return False
        t["estado"], t["t"] = "recibiendo", time.time()
    carpeta, tmp = t["carpeta"], t["carpeta"] + ".mp4"
    try:
        with open(tmp, "wb") as f:
            while largo > 0:
                b = flujo.read(min(1 << 20, largo))
                if not b:
                    raise ValueError("la subida se cortó")
                f.write(b)
                largo -= len(b)
        shutil.rmtree(carpeta, ignore_errors=True)
        os.makedirs(carpeta)
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-f", "mp4", "-i", tmp, "-frames:v", str(t["cuadros"] + 1), "-vf",
                        f"scale={ANCHO}:{ALTO}", "-fps_mode", "passthrough", "-start_number", "0", "-q:v", "2", f"{carpeta}/c%05d.jpg"], check=True, timeout=240, capture_output=True)
        n = len(os.listdir(carpeta))
        if n != t["cuadros"]:
            raise ValueError(f"llegaron {n} cuadros de {t['cuadros']}")
    except Exception as err:
        shutil.rmtree(carpeta, ignore_errors=True)
        with _cond:
            _fallo(t, err)
        return False
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    with _cond:
        t["estado"], t["hechos"], t["t"] = "listo", t["cuadros"], time.time()
        vigente = ident in _trabajos
        _cond.notify_all()
    if not vigente:  # el video se canceló mientras llegaba
        shutil.rmtree(carpeta, ignore_errors=True)
    return vigente
