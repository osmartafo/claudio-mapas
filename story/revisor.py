"""Revisor de STORY: valida y repara en código el guion y las escenas, antes de gastar otra llamada.

revisar_guion(...)    -> guion reparado + reporte {"duros", "avisos", "reparado", "anticopia"}
revisar_escenas(...)  -> escenas reparadas + reporte
Un problema "duro" es algo que el código no puede arreglar solo (largo del guion, muletillas, copia, gancho repetido,
escenas insuficientes). Solo esos justifican una llamada de reparación.
"""
import difflib
import re
import unicodedata

from . import actos, anticopia
from .cifras import cifras_a_letras, letras_a_numeros, numeros_en, tiene_digitos

PALABRAS = {"mapas": (125, 150), "curiosidades": (125, 150)}
ESCENAS_MIN = {"mapas": 6, "curiosidades": 4}        # menos que esto no hay video
ESCENAS_BUENAS = {"mapas": 10, "curiosidades": 8}    # menos que esto amerita pedir otra dirección, si hay presupuesto
MOTIVOS = ("muralla", "barco", "tratado", "ejercito", "ciudad", "tren", "avion", "montanas", "rio", "corona", "bandera",
           "batalla", "multitud", "reloj", "puente", "brujula", "frontera", "libro", "fuego", "dinero")
ESTILOS = ("oro", "rojo", "crema", "contorno", "foco")
LIMITES = {"titulo": 5, "cifra": 4, "etiqueta": 3, "pin": 3}

# muletillas de influencer y fórmulas sacadas de videos de otros: el canal no las usa
MULETILLAS = [
    "sabias que", "en este video", "hoy te voy a contar", "hoy te cuento", "no vas a creer", "no lo vas a creer",
    "quedate hasta el final", "espera al final", "dale like", "suscribete", "comenta", "comparte este", "sigueme",
    "spoiler", "plot twist", "literal", "no manches", "increible pero cierto", "dato curioso", "fascinante", "increible",
    "sin duda", "en el mundo de", "la razon es mas", "mas de lo que crees", "lo que nadie esperaba", "y eso no fue lo peor",
    "pero aqui viene lo bueno", "no esta de adorno", "te vuela la cabeza", "volara tu mente", "atencion a esto",
    "nadie te lo dijo", "nadie te cuenta", "lo que no sabias", "historia real", "esto te va a sorprender",
]


def _n(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if c.isalnum())


def contar_palabras(texto):
    return len([w for w in re.sub(r"\[[^\]]*\]", " ", texto or "").split() if _n(w)])


def limpiar(texto):
    """Lo que se arregla sin pensar: cifras con letra, sin rayas ni comillas angulares, espacios."""
    t = cifras_a_letras(texto or "")
    t = t.replace("«", "").replace("»", "").replace("“", "").replace("”", "")
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    return t


def muletillas(texto):
    plano = " " + " ".join(_n(w) for w in (texto or "").split() if _n(w)) + " "
    return [m for m in MULETILLAS if f" {m} " in plano]


def _raices(texto):
    return {t[:5] for t in anticopia.tokens(texto) if t not in anticopia.PARADAS and t not in anticopia.NUMEROS and len(t) > 3}


def revisar_guion(guion, modo="mapas", hechos=None, revelacion=None, pregunta=None, referencias=None, ganchos=None):
    """Devuelve (guion, revelacion, reporte). referencias y ganchos vienen de anticopia (se pueden pasar vacíos)."""
    rep = {"duros": [], "avisos": [], "reparado": []}
    original = guion or ""
    guion = limpiar(original)
    if guion != re.sub(r"\s+", " ", original).strip():
        rep["reparado"].append("cifras, rayas o comillas corregidas en código")
    lo, hi = PALABRAS.get(modo, PALABRAS["mapas"])
    n = contar_palabras(guion)
    rep["palabras"] = n
    if not guion:
        rep["duros"].append("no hay guion")
        return guion, revelacion, rep
    if not lo <= n <= hi:
        rep["duros"].append(f"el guion tiene {n} palabras y debe tener de {lo} a {hi}")
    if tiene_digitos(guion) or "$" in guion:
        rep["duros"].append("quedan cifras con número o símbolos de moneda, escríbelas con letra")
    m = muletillas(guion)
    if m:
        rep["duros"].append("muletillas prohibidas: " + ", ".join(m))
    frs = anticopia.frases(guion)
    largas = [f for f in frs if contar_palabras(f) > 18]
    if largas:
        rep["avisos"].append(f"{len(largas)} frases de más de 18 palabras")
    # anti copia y gancho
    if referencias:
        ac = anticopia.comparar(guion, referencias)
        rep["anticopia"] = ac
        if ac["copia"]:
            ejemplos = [x["frase"] for x in ac["ngramas"][:3]] + [x["frase"] for x in ac["frases"][:2]]
            rep["duros"].append("comparte frases con otros textos, reescríbelas con palabras propias: " + " | ".join(ejemplos))
            rep["bloqueante"] = True
    gancho = frs[0] if frs else ""
    if ganchos and gancho:
        rep_g = anticopia.gancho_repetido(gancho, ganchos)
        if rep_g:
            rep["duros"].append(f"el gancho repite {rep_g['motivo']} de un video anterior ({rep_g['nombre']}): {rep_g['gancho']}")
            rep["bloqueante"] = True
    # el cierre regresa a la pregunta de arranque
    if len(frs) >= 2:
        base = _raices(pregunta or "") | _raices(gancho)
        if base and not (base & _raices(frs[-1])):
            rep["avisos"].append("la última frase no regresa a la pregunta de arranque")
    # cada cifra grande del guion tiene que salir de un hecho
    if hechos:
        respaldo = set()
        for h in hechos:
            for x in numeros_en(" ".join(str(h.get(k, "")) for k in ("dato", "cita"))):
                respaldo.add(x)
        sueltas = sorted({x for x in letras_a_numeros(guion) if x > 10 and x not in respaldo})
        if sueltas:
            rep["cifras_sin_fuente"] = sueltas
            rep["avisos"].append("cifras sin hecho que las respalde: " + ", ".join(map(str, sueltas)))
    # la revelación tiene que estar dicha tal cual
    toks = [_n(w) for w in guion.split() if _n(w)]
    if not revelacion or _buscar(toks, [_n(w) for w in revelacion.split() if _n(w)], 0) is None:
        palabras = [w for w in (frs[-2] if len(frs) >= 2 else frs[-1]).split() if _n(w)]
        revelacion = " ".join(w.strip("¿¡,.;:!?") for w in palabras[:3])
        rep["reparado"].append("revelación anclada a palabras del guion")
    return guion, revelacion, rep


# ---------------- escenas ----------------
def _buscar(toks, obj, desde):
    if not obj:
        return None
    for i in range(max(0, desde), len(toks) - len(obj) + 1):
        if toks[i:i + len(obj)] == obj:
            return i
    return None


class _Texto:
    """El guion en dos listas paralelas: palabras como se escriben y como las compara la voz."""
    def __init__(self, guion):
        self.orig = [w for w in (guion or "").split() if _n(w)]
        self.norm = [_n(w) for w in self.orig]

    def frase(self, i, largo):
        return " ".join(w.strip("¿¡\"'()[],.;:!?") for w in self.orig[i:i + largo])

    def anclar(self, i, previo):
        """La frase más corta (2 a 5 palabras) que, buscada desde la escena anterior, cae justo en i (como lo hace el motor)."""
        for largo in (3, 2, 4, 5):
            if i + largo <= len(self.norm) and _buscar(self.norm, self.norm[i:i + largo], previo) == i:
                return self.frase(i, largo)
        return None


def _ubicar(texto, desde, previo):
    """Posición donde empieza "desde" a partir de previo; si no está tal cual, la ventana más parecida."""
    obj = [_n(w) for w in str(desde if isinstance(desde, (str, int, float)) else "").split() if _n(w)]
    if not obj:
        return None, False
    i = _buscar(texto.norm, obj, previo)
    if i is not None:
        return i, True
    k = min(max(len(obj), 2), 4)
    mejor, pos = 0.0, None
    for j in range(max(0, previo), len(texto.norm) - k + 1):
        r = difflib.SequenceMatcher(None, texto.norm[j:j + k], obj[:k]).ratio()
        if r > mejor:
            mejor, pos = r, j
    return (pos, False) if mejor >= 0.6 else (None, False)


def _punto(p):
    try:
        lon, lat = float(p[0]), float(p[1])
    except (TypeError, ValueError, IndexError):
        return None
    if not -85 <= lat <= 85 and -85 <= lon <= 85 and abs(lat) <= 180:  # lat y lon volteadas
        lon, lat = lat, lon
    if not (-180 <= lon <= 180 and -85 <= lat <= 85):
        return None
    return [round(lon, 2), round(lat, 2)]


def _corto(texto, maximo):
    palabras = str(texto or "").split()
    if len(palabras) <= maximo:
        return str(texto or "").strip(), False
    corto = palabras[:maximo]
    while len(corto) > 1 and _n(corto[-1]) in anticopia.PARADAS:
        corto.pop()
    return " ".join(corto).rstrip(",;:"), True


_ZONA = re.compile(r"^(pais:[A-Z]{3}|pais:[a-z0-9]+|estado:[A-Z]{3}:[a-z0-9]+|estado:[a-z0-9]+|territorio:[\w\-]+)$")


def _zona(clave, territorios, claves_geo):
    """Normaliza el formato de una zona; None si no se puede usar."""
    if not isinstance(clave, str) or ":" not in clave:
        return None
    tipo, _, nombre = clave.strip().partition(":")
    tipo = _n(tipo)
    if tipo == "territorio":
        return f"territorio:{nombre}" if nombre in (territorios or {}) else None
    if tipo == "pais":
        z = f"pais:{nombre.upper()}" if len(nombre) == 3 and nombre.isalpha() else f"pais:{_n(nombre)}"
    elif tipo == "estado":
        iso, _, resto = nombre.partition(":")
        z = f"estado:{iso.upper()}:{_n(resto)}" if resto and len(iso) == 3 else f"estado:{_n(nombre)}"
    else:
        return None
    if not _ZONA.match(z):
        return None
    if claves_geo is not None and z not in claves_geo:
        return None
    return z


def _es_broll(e):
    return bool(e.get("broll")) or e.get("tipo") == "ilustracion"


def _es_mapa(e):
    return e.get("tipo") not in ("3d", "ilustracion") and not e.get("broll")


def _tiene_algo(e, modo):
    claves = ("titulo", "cifra", "año", "zonas", "etiquetas", "pines", "flechas", "broll", "camara", "modelo", "motivo")
    return any(e.get(k) for k in claves)


def revisar_escenas(escenas, guion, modo="mapas", territorios=None, claves_geo=None):
    """Repara en código lo que se pueda y devuelve (escenas, territorios, reporte)."""
    rep = {"duros": [], "avisos": [], "reparado": []}
    texto = _Texto(guion)
    territorios = dict(territorios or {})
    # territorios con puntos válidos (o GeoJSON, que el motor también acepta)
    for k in list(territorios):
        v = territorios[k]
        if isinstance(v, dict):
            continue
        pts = [p for p in (_punto(x) for x in (v or [])) if p]
        if len(pts) < 3:
            territorios.pop(k)
            rep["reparado"].append(f"territorio {k} sin puntos válidos, se quitó")
        else:
            territorios[k] = pts
    entrada = [e for e in (escenas or []) if isinstance(e, dict)]
    quitadas = 0
    salida, posiciones = [], []
    previo = 0
    for idx, e in enumerate(entrada):
        e = dict(e)
        # 1. dónde empieza la escena
        if not salida:
            e.pop("desde", None)
            pos = 0
        else:
            pos, exacta = _ubicar(texto, e.get("desde"), previo)
            if pos is None or pos <= previo:
                if pos is not None and pos <= previo:
                    pos, exacta = _ubicar(texto, e.get("desde"), previo + 1)
                if pos is None or pos <= previo:
                    quitadas += 1
                    rep["reparado"].append(f"escena {idx + 1} quitada, su desde no aparece en el guion: {e.get('desde')!r}")
                    continue
            if pos - previo < 3:  # menos de un segundo: el motor la juntaría con la anterior, mejor sumar sus cosas
                anterior = salida[-1]
                for g in ("zonas", "etiquetas", "pines", "flechas"):
                    if e.get(g):
                        anterior[g] = (anterior.get(g) or []) + [dict(x, desde=None) for x in e[g]]
                rep["reparado"].append(f"escena {idx + 1} juntada con la anterior (corte de menos de un segundo)")
                continue
            ancla = texto.anclar(pos, previo)
            if not ancla:
                quitadas += 1
                rep["reparado"].append(f"escena {idx + 1} quitada, no hay frase única para su corte")
                continue
            if not exacta or _n(ancla) != _n(str(e.get("desde") or "")):
                rep["reparado"].append(f"desde de la escena {idx + 1} ajustado a {ancla!r}")
            e["desde"] = ancla
        salida.append(e)
        posiciones.append(pos)
        previo = pos
    fin = len(texto.norm)
    for i, e in enumerate(salida):
        ini, sig = posiciones[i], (posiciones[i + 1] if i + 1 < len(posiciones) else fin)
        # 2. elementos que aparecen dentro de la escena
        for g in ("zonas", "etiquetas", "pines", "flechas"):
            buenos = []
            for x in e.get(g) or []:
                if not isinstance(x, dict):
                    continue
                x = {k: v for k, v in x.items() if v is not None}
                if x.get("desde"):
                    obj = [_n(w) for w in str(x["desde"]).split() if _n(w)]
                    j = _buscar(texto.norm, obj, ini)
                    if j is None or j >= sig:
                        x.pop("desde")
                        rep["reparado"].append(f"escena {i + 1}: {g} sin desde válido, aparece al inicio de la escena")
                if g == "zonas":
                    z = _zona(x.get("zona"), territorios, claves_geo)
                    if not z:
                        rep["reparado"].append(f"escena {i + 1}: zona inválida quitada {x.get('zona')!r}")
                        continue
                    if z != x.get("zona"):
                        rep["reparado"].append(f"zona {x.get('zona')!r} corregida a {z!r}")
                    x["zona"] = z
                    if x.get("estilo") not in ESTILOS:
                        x["estilo"] = "crema"
                elif g in ("etiquetas", "pines"):
                    p = _punto(x.get("lugar"))
                    if not p or not x.get("texto"):
                        rep["reparado"].append(f"escena {i + 1}: {g[:-1]} con coordenadas inválidas quitado")
                        continue
                    x["lugar"] = p
                    x["texto"], cortado = _corto(x["texto"], LIMITES["etiqueta"])
                    if cortado:
                        rep["reparado"].append(f"escena {i + 1}: texto de {g[:-1]} recortado")
                elif g == "flechas":
                    pts = [q for q in (_punto(y) for y in (x.get("puntos") or [])) if q]
                    if len(pts) < 2:
                        rep["reparado"].append(f"escena {i + 1}: flecha inválida quitada")
                        continue
                    x["puntos"] = pts
                buenos.append(x)
            if buenos:
                e[g] = buenos
            else:
                e.pop(g, None)
        b = e.get("broll")
        if isinstance(b, str):
            b = e["broll"] = {"motivo": b}
        if isinstance(b, dict):
            if b.get("desde"):
                j = _buscar(texto.norm, [_n(w) for w in str(b["desde"]).split() if _n(w)], ini)
                if j is None or j >= sig:
                    b.pop("desde")
            if _n(b.get("motivo")) not in MOTIVOS:
                rep["avisos"].append(f"escena {i + 1}: motivo de dibujo {b.get('motivo')!r} desconocido (se usa un sinónimo o libro)")
        # 3. cámara y textos
        cam = e.get("camara")
        if cam is not None and e.get("tipo") not in ("3d", "ilustracion"):
            ok = isinstance(cam, list) and len(cam) == 3 and _punto(cam[:2])
            if not ok:
                e.pop("camara", None)
                rep["reparado"].append(f"escena {i + 1}: cámara inválida, usa la anterior")
            else:
                lon, lat = _punto(cam[:2])
                try:
                    ancho = float(cam[2])
                except (TypeError, ValueError):
                    ancho = 20.0
                ancho_ok = min(max(ancho, 3.0), 60.0)
                if ancho_ok != ancho or [lon, lat] != [round(float(cam[0]), 2), round(float(cam[1]), 2)]:
                    rep["reparado"].append(f"escena {i + 1}: cámara ajustada al rango")
                e["camara"] = [lon, lat, round(ancho_ok, 1)]
        for campo, maximo in (("titulo", LIMITES["titulo"]), ("cifra", LIMITES["cifra"])):
            if e.get(campo):
                valor, cortado = _corto(e[campo], maximo)
                if cortado:
                    rep["reparado"].append(f"escena {i + 1}: {campo} recortado a {maximo} palabras")
                e[campo] = valor
        if e.get("tipo") == "3d" and isinstance(e.get("modelo"), dict) and e["modelo"].get("actos"):
            e["modelo"]["actos"] = actos.limpiar(e["modelo"]["actos"], e["modelo"].get("objetos"))
        if e.get("tipo") == "3d" and not (isinstance(e.get("modelo"), dict) and e["modelo"].get("objetos")):
            e["tipo"] = "ilustracion"
            e.setdefault("motivo", "libro")
            rep["reparado"].append(f"escena {i + 1}: 3D sin objetos, pasa a ilustración")
    # 4. ritmo: nunca dos dibujos seguidos; en mapas la primera y la última son de mapa
    for i in range(1, len(salida)):
        if _es_broll(salida[i]) and _es_broll(salida[i - 1]):
            e = salida[i]
            if e.get("tipo") == "ilustracion" and modo == "curiosidades":
                e["_quitar"] = True
            else:
                e.pop("broll", None)
                if e.get("tipo") == "ilustracion":
                    e.pop("tipo")
            rep["reparado"].append(f"escena {i + 1}: dos dibujos seguidos, el segundo se quitó")
    salida = [e for e in salida if not e.pop("_quitar", False)]
    if modo == "mapas" and salida:
        for e in (salida[0], salida[-1]):
            if not _es_mapa(e):
                e.pop("broll", None)
                if e.get("tipo") == "ilustracion":
                    e.pop("tipo")
                rep["reparado"].append("primera o última escena convertida a mapa")
        if not salida[0].get("camara"):
            rep["avisos"].append("la primera escena no trae cámara (el motor usa una vista general)")
        n_broll = sum(1 for e in salida if e.get("broll"))
        if not 3 <= n_broll <= 8:
            rep["avisos"].append(f"{n_broll} dibujos en el video (lo ideal son de cinco a siete)")
    if modo == "curiosidades" and salida and salida[0].get("tipo") != "3d":
        rep["avisos"].append("la primera escena no es 3D")
    salida = [e for e in salida if _tiene_algo(e, modo) or e is salida[0]]
    rep["escenas"] = len(salida)
    rep["quitadas"] = quitadas
    if len(salida) < ESCENAS_MIN.get(modo, 4):
        rep["duros"].append(f"solo quedaron {len(salida)} escenas útiles")
    elif len(salida) < ESCENAS_BUENAS.get(modo, 8):
        rep["duros"].append(f"pocas escenas ({len(salida)}), el ritmo pide más cortes")
    if entrada and quitadas > len(entrada) * 0.3:
        rep["duros"].append(f"{quitadas} de {len(entrada)} escenas no coinciden con el guion")
    return salida, territorios, rep


def calificar(rep_guion, rep_escenas=None):
    """Calificación de 1 a 10 a partir de lo que encontró el revisor (para el resumen del bot)."""
    nota = 10 - 2 * len(rep_guion.get("duros", [])) - 0.5 * len(rep_guion.get("avisos", []))
    if rep_escenas:
        nota -= len(rep_escenas.get("duros", [])) + 0.1 * len(rep_escenas.get("reparado", []))
    return max(1, min(10, round(nota)))
