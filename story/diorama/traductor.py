"""Traductor: spec de mapas de STORY + tiempos de la voz  ->  plan del diorama (tema + línea de tiempo).

El plan es un dict que se puede guardar como JSON (los procesos de render lo leen de disco). Contiene
  caja, centro, res, exag            lo que prepara el relieve (equivale al tema.json de la skill)
  canales                            una máscara por zona del spec (hasta 16)
  cam_keys, cam_inicio               cámara (equivale a CAM_KEYS)
  zonas                              tramos por canal con estilo y pulsos (equivale a TERR)
  flechas, textos, etiquetas, pines  lo que se dibuja encima (equivale a TEXTS)
  escenas, eventos, duracion, t_fin  lo que necesita la fábrica (sfx, revisión final)
"""
import math
import os

from . import geo
from .camara import Camara, Marco, huella
from .tiempos import _n

FPS = 30
MAX_CANALES = 16
K_DIST = 2.0          # distancia de cámara por grado de ancho del spec (ajustada viendo cuadros)
DIST_MIN, DIST_MAX = 10.0, 62.0  # más cerca de 10 el satélite (30 px por grado) y el relieve se ven borrosos
PX_RELIEVE = int(os.environ.get("STORY_DIORAMA_PX", 3200))   # pixeles del lado largo del relieve
LADO_MAX_LON, LADO_MAX_LAT = 112.0, 74.0

# paleta STORY (sRGB 0-255)
CREMA = (240, 238, 229)
BLANCO = (255, 255, 255)
ORO = (201, 164, 92)
ORO_CLARO = (232, 204, 138)
CARMIN = (210, 58, 64)

# estilo de zona -> color en el shader (lineal aproximado) y fuerzas
ESTILOS = {
    "oro":      dict(color=(0.95, 0.60, 0.20), fill=0.70, edge=0.85, lift=0.30, foco=0.0),
    "rojo":     dict(color=(0.86, 0.10, 0.12), fill=0.72, edge=1.25, lift=0.30, foco=0.0),
    "crema":    dict(color=(0.86, 0.80, 0.66), fill=0.40, edge=0.55, lift=0.14, foco=0.0),
    "contorno": dict(color=(0.98, 0.66, 0.26), fill=0.0, edge=1.0, lift=0.0, foco=0.0),
    "foco":     dict(color=(0.92, 0.80, 0.58), fill=0.12, edge=0.55, lift=0.18, foco=1.0),
}
ALIAS_ESTILO = {"carmin": "rojo", "carmín": "rojo", "rojo": "rojo", "dorado": "oro", "marfil": "crema", "borde": "contorno"}

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FUENTES = os.path.join(os.environ.get("REPO", RAIZ), "assets", "fuentes")

# maquetación a 1080x1920 (las barras de cine ocupan 150 px arriba y abajo)
W_FINAL, H_FINAL = 1080, 1920
X_TEXTO = 84
ANCHO_TEXTO = 860           # deja libre la marca de agua de arriba a la derecha
Y_ARRIBA = 226
Y_CIFRA = 1150
TRACK = -0.045


def _estilo(nombre):
    n = str(nombre or "oro").lower()
    n = ALIAS_ESTILO.get(n, n)
    return n if n in ESTILOS else "oro"


def _suave(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


# ---------------- tipografía ----------------
_fuentes = {}


def fuente(peso, tam):
    from PIL import ImageFont
    k = (peso, int(tam))
    if k not in _fuentes:
        _fuentes[k] = ImageFont.truetype(os.path.join(FUENTES, f"HelveticaNowDisplay-{peso}.ttf"), int(tam))
    return _fuentes[k]


def ancho_texto(s, peso, tam, track=TRACK):
    f = fuente(peso, tam)
    return sum(f.getlength(ch) for ch in s) + track * tam * max(0, len(s) - 1)


def partir(s, peso, tam, ancho, max_lineas, tam_min):
    """Parte el texto en líneas que caben y baja el tamaño hasta que cabe completo. Nunca baja de tam_min."""
    s = " ".join(str(s).split())
    while True:
        lineas, act = [], ""
        for p in s.split():
            prueba = (act + " " + p).strip()
            if not act or ancho_texto(prueba, peso, tam) <= ancho:
                act = prueba
            else:
                lineas.append(act)
                act = p
        if act:
            lineas.append(act)
        cabe = len(lineas) <= max_lineas and all(ancho_texto(l, peso, tam) <= ancho for l in lineas)
        if cabe or tam <= tam_min:
            return lineas[:max_lineas] if len(lineas) > max_lineas else lineas, tam
        tam = max(tam_min, tam - 4)


# ---------------- escenas y tiempos ----------------
def _sin_relampagos(escenas, minimo=1.1):
    buenas = []
    for i, e in enumerate(escenas):
        sig = escenas[i + 1]["_t0"] if i + 1 < len(escenas) else None
        if buenas and sig is not None and sig - e["_t0"] < minimo:
            continue
        buenas.append(e)
    return buenas


def resolver_escenas(spec, voz, avisos=None):
    """Tiempos de cada escena (como el motor clásico). Una escena cuyo 'desde' no dice la voz se quita con aviso,
    y un elemento cuyo 'desde' no se encuentra entra al inicio de su escena. Nunca truena."""
    avisos = avisos if avisos is not None else []
    escenas, t_prev, cam = [], 0.0, None
    for i, e in enumerate(spec.get("escenas") or []):
        if not isinstance(e, dict):
            continue
        e = dict(e)
        if not escenas:  # la primera escena empieza en el segundo cero
            t0 = e["_tw"] = 0.0
        else:
            try:
                t0 = voz.corte(e.get("desde") or "", t_prev)
                e["_tw"] = voz.en(e.get("desde") or "", t_prev)
            except ValueError:
                avisos.append(f"escena sin su frase en la voz, se quita: «{e.get('desde')}»")
                continue
        cam_ok = isinstance(e.get("camara"), (list, tuple)) and len(e["camara"]) == 3 and all(isinstance(x, (int, float)) for x in e["camara"])
        e["_broll"] = (not cam_ok and bool(escenas)) or e.get("tipo") == "ilustracion" or bool(e.get("broll"))
        if cam_ok:
            cam = [float(x) for x in e["camara"]]
        e["camara"] = list(cam) if cam else None
        t_prev = t0
        e["_t0"] = t0
        escenas.append(e)
    if not escenas:
        raise ValueError("El spec no trae escenas")
    if escenas[0]["camara"] is None:  # sin ninguna cámara: se toma la primera que aparezca o una vista amplia
        primera = next((e["camara"] for e in escenas if e["camara"]), [-40.0, 20.0, 40.0])
        for e in escenas:
            if e["camara"] is None:
                e["camara"] = list(primera)
            else:
                break
    escenas = _sin_relampagos(escenas)
    for i, e in enumerate(escenas):
        e["_t1"] = escenas[i + 1]["_t0"] if i + 1 < len(escenas) else voz.duracion + 0.6
        for grupo in ("zonas", "etiquetas", "pines", "flechas"):
            buenos = []
            for el in e.get(grupo) or []:
                if not isinstance(el, dict):
                    continue
                el = dict(el)
                t = None
                if el.get("desde"):
                    try:
                        t = voz.en(el["desde"], e["_t0"])
                    except ValueError:
                        avisos.append(f"{grupo}: «{el['desde']}» no está en la voz, entra con la escena")
                if t is None or t > e["_t1"] + 0.5:
                    t = e["_t0"] + 0.15
                el["_t"] = t
                buenos.append(el)
            e[grupo] = buenos
    return escenas


# ---------------- cámara ----------------
YAWS = [-14, 12, -6, 18, -18, 7, -10, 15, -3, 20, -16, 9]


def _pitch(ancho, i):
    base = 60 if ancho >= 30 else 53 if ancho >= 15 else 46 if ancho >= 7 else 39
    return base + (2.5 if i % 2 else -2.0)


def _dist(ancho, cosm):
    return min(DIST_MAX, max(DIST_MIN, K_DIST * ancho * cosm))


def camara_keys(escenas, t_fin, cosm):
    keys = []
    prev = None
    for i, e in enumerate(escenas):
        lon, lat, ancho = e["camara"]
        if e["_broll"] and prev is not None:
            # escena de dibujo: la cámara baja y rodea el último lugar, como un plano de detalle
            k = dict(lon=prev["lon"], lat=prev["lat"], dist=max(DIST_MIN, prev["dist"] * 0.58), pitch=35.0,
                     yaw=prev["yaw"] + (24 if prev["yaw"] < 8 else -24))
        else:
            k = dict(lon=lon, lat=lat, dist=_dist(ancho, cosm), pitch=_pitch(ancho, i), yaw=float(YAWS[i % len(YAWS)]))
        k["giro"] = 0.9 if k["yaw"] < 0 else -0.9
        k["empuje"] = 0.035
        if prev is None:
            k.update(t=0.0, om_pos=2.0, om_dist=1.9, om_ang=1.8)
        else:
            dpos = math.hypot((k["lon"] - prev["lon"]) * cosm, k["lat"] - prev["lat"])
            viaje = abs(math.log(k["dist"] / prev["dist"])) + dpos / min(k["dist"], prev["dist"])
            x = min(max((viaje - 0.4) / 2.6, 0.0), 1.0)
            om = 3.3 - 1.3 * x
            lead = 0.13 + 0.67 * x
            acerca = k["dist"] < prev["dist"]
            k.update(t=max(prev["t"] + 0.3, e["_tw"] - lead), om_pos=om * (1.3 if acerca else 1.0),
                     om_dist=om * (1.0 if acerca else 1.3), om_ang=om * 0.85)
            k["_lead"] = round(e["_tw"] - k["t"], 3)
        keys.append(k)
        prev = k
    # cierre: se aleja despacio mientras entra la tarjeta final
    u = keys[-1]
    keys.append(dict(t=max(u["t"] + 0.5, t_fin - 0.3), lon=u["lon"], lat=u["lat"], dist=min(DIST_MAX * 1.1, u["dist"] * 1.55),
                     pitch=min(66, u["pitch"] + 8), yaw=u["yaw"] + 10, giro=1.1, empuje=0.0, om_pos=1.2, om_dist=1.2, om_ang=1.2))
    k0 = keys[0]
    inicio = dict(k0, dist=min(DIST_MAX * 1.1, k0["dist"] * 2.0), pitch=68.0, yaw=k0["yaw"] - 22)
    return keys, inicio


def calcular_caja(keys, inicio, duracion):
    """Caja que cubre todo lo que llega a ver la cámara (esquinas de pantalla proyectadas cada 0.2 s), redondeada a
    2 grados para que videos parecidos reusen el relieve ya preparado."""
    lats = [k["lat"] for k in keys]
    lons = [k["lon"] for k in keys]
    lonc, latc = (min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2
    cam = Camara(keys, duracion, inicio)
    estados = [cam.en(i * 0.2) for i in range(int(duracion / 0.2) + 1)]
    # dos pasadas: la proyección depende del centro del marco, que a su vez sale de la caja
    centro, caja0 = [lonc, latc], [min(lons), max(lons), min(lats), max(lats)]
    for _ in range(3):
        marco = Marco(caja0, centro)
        xs, ys = [], []
        for e in estados:
            for lo, la in huella(marco, e):
                xs.append(lo)
                ys.append(la)
        centro = [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]
        caja0 = [min(xs), max(xs), min(ys), max(ys)]
    lon0, lon1, lat0, lat1 = min(xs), max(xs), min(ys), max(ys)
    m = 0.04 * max(lon1 - lon0, lat1 - lat0) + 0.5
    lon0, lon1, lat0, lat1 = lon0 - m, lon1 + m, lat0 - m, lat1 + m
    # nunca más grande que lo razonable: se recorta alrededor de los lugares que cuenta la historia
    if lon1 - lon0 > LADO_MAX_LON:
        lon0, lon1 = max(lon0, lonc - LADO_MAX_LON / 2), min(lon1, lonc + LADO_MAX_LON / 2)
    if lat1 - lat0 > LADO_MAX_LAT:
        lat0, lat1 = max(lat0, latc - LADO_MAX_LAT / 2), min(lat1, latc + LADO_MAX_LAT / 2)
    lat0, lat1 = max(-82.0, lat0), min(82.0, lat1)
    lon0, lon1 = max(-180.0, lon0), min(180.0, lon1)
    r = lambda x, f: float(f(x / 2.0) * 2)
    return [r(lon0, math.floor), r(lon1, math.ceil), r(lat0, math.floor), r(lat1, math.ceil)]


# ---------------- plan completo ----------------
def traducir(spec, voz, avisos=None):
    avisos = avisos if avisos is not None else []
    escenas = resolver_escenas(spec, voz, avisos)
    t_fin = voz.duracion + 0.4
    duracion = voz.duracion + 4.4
    lat_media = sum(e["camara"][1] for e in escenas) / len(escenas)
    cosm = math.cos(math.radians(lat_media))
    keys, inicio = camara_keys(escenas, t_fin, cosm)
    caja = calcular_caja(keys, inicio, duracion)
    lon0, lon1, lat0, lat1 = caja
    # los lugares mirados nunca salen de la caja
    for k in keys + [inicio]:
        mx, my = min(2.0, (lon1 - lon0) * 0.1), min(2.0, (lat1 - lat0) * 0.1)
        k["lon"] = min(max(k["lon"], lon0 + mx), lon1 - mx)
        k["lat"] = min(max(k["lat"], lat0 + my), lat1 - my)
    centro = [(lon0 + lon1) / 2, (lat0 + lat1) / 2]
    lado = max(lon1 - lon0, lat1 - lat0)
    res = round(lado / PX_RELIEVE, 4)
    exag = 22.0 if lado > 25 else 10.0 if lado > 10 else 7.0

    # ---- canales: una máscara por zona distinta, en orden de aparición
    canales, idx = [], {}
    territorios = spec.get("territorios") or {}
    for e in escenas:
        buenas = []
        for z in e.get("zonas") or []:
            clave = str(z.get("zona", ""))
            if clave not in idx:
                if len(canales) >= MAX_CANALES:
                    avisos.append(f"más de {MAX_CANALES} zonas, se omite «{clave}»")
                    continue
                try:
                    polys = geo.zona(clave, territorios)
                except (ValueError, KeyError, TypeError) as err:
                    avisos.append(str(err))
                    continue
                idx[clave] = len(canales)
                canales.append(dict(clave=clave, poligonos=polys))
            buenas.append(dict(z, _canal=idx[clave]))
        e["zonas"] = buenas

    # ---- años: el contador corre desde el año anterior y suena un golpe
    golpes = [e["_t0"] + 0.05 for i, e in enumerate(escenas) if i > 0 and e.get("año")]
    zonas = []
    for e in escenas:
        for z in e["zonas"]:
            est = _estilo(z.get("estilo"))
            p = dict(ESTILOS[est])
            if est in ("oro", "rojo") and e["camara"][2] >= 25:
                p["fill"] = min(0.85, p["fill"] * 1.3)  # en tomas abiertas el relleno sube para que se lea el tamaño
            t_in = z["_t"]
            t_out = t_fin + 2.0 if z.get("mantener") else e["_t1"] + 0.3
            pulsos = [t_in + 0.05] + [g for g in golpes if t_in + 0.5 < g < t_out]
            zonas.append(dict(canal=z["_canal"], estilo=est, entra=round(t_in, 3), sale=round(t_out, 3), pulsos=pulsos, **p))

    # ---- flechas
    flechas = []
    for e in escenas:
        for f in e.get("flechas") or []:
            pts = [p for p in f.get("puntos") or [] if isinstance(p, (list, tuple)) and len(p) >= 2]
            if len(pts) < 2 or len(flechas) >= 16:
                continue
            kd = _dist(e["camara"][2], cosm)
            largo = sum(math.hypot((b[0] - a[0]) * cosm, b[1] - a[1]) for a, b in zip(pts, pts[1:]))
            dur = min(2.4, max(1.3, 1.3 + largo / kd * 0.8))
            flechas.append(dict(id=len(flechas) + 1, puntos=[[float(p[0]), float(p[1])] for p in pts], entra=round(f["_t"], 3),
                                dura=round(dur, 2), sale=round(e["_t1"] + 0.3, 3), ancho=round(0.0075 * kd, 4)))

    # ---- textos grandes que suben desde su máscara
    textos = []
    i_ano_prev = None
    for i, e in enumerate(escenas):
        sale = escenas[i + 1]["_t0"] if i + 1 < len(escenas) else t_fin
        y = Y_ARRIBA
        if e.get("año"):
            s = str(e["año"]).strip()
            prev = next((str(x.get("año")).strip() for x in reversed(escenas[:i]) if x.get("año")), None)
            if textos and i_ano_prev is not None and prev == s and textos[i_ano_prev]["sale"] >= e["_t0"] - 0.01:
                textos[i_ano_prev]["sale"] = sale  # mismo año en escenas seguidas: no se vuelve a animar
            else:
                lineas, tam = partir(s, "ExtraBold", 210, 900, 1, 120)
                textos.append(dict(tipo="año", lineas=lineas, peso="ExtraBold", tam=tam, color=ORO, x=X_TEXTO - 6, y=y,
                                   entra=round(e["_t0"] + 0.04, 3), sale=round(sale, 3),
                                   cuenta_desde=prev if (prev and prev[:4].isdigit() and s[:4].isdigit() and len(s) == 4) else None))
                i_ano_prev = len(textos) - 1
            y += int(textos[i_ano_prev]["tam"] * 0.92) + 14
        if e.get("titulo"):
            s = str(e["titulo"])
            peso = "ExtraBold" if len(s) <= 16 else "Bold"
            lineas, tam = partir(s, peso, 112 if peso == "ExtraBold" else 106, ANCHO_TEXTO, 3, 92)
            textos.append(dict(tipo="titulo", lineas=lineas, peso=peso, tam=tam, color=CREMA, x=X_TEXTO, y=y,
                               entra=round(e["_t0"] + 0.12, 3), sale=round(sale, 3)))
        if e.get("cifra"):
            s = str(e["cifra"])
            lineas, tam = partir(s, "ExtraBold", 124, 912, 2, 96)
            yc = Y_CIFRA - (len(lineas) - 1) * int(tam * 0.98)
            textos.append(dict(tipo="cifra", lineas=lineas, peso="ExtraBold", tam=tam, color=BLANCO, x=X_TEXTO, y=yc,
                               entra=round(e["_t0"] + 0.45, 3), sale=round(sale, 3)))

    etiquetas, pines = [], []
    for e in escenas:
        for l in e.get("etiquetas") or []:
            if isinstance(l.get("lugar"), (list, tuple)) and len(l["lugar"]) >= 2 and l.get("texto"):
                etiquetas.append(dict(texto=str(l["texto"]), lugar=[float(l["lugar"][0]), float(l["lugar"][1])],
                                      entra=round(l["_t"], 3), sale=round(e["_t1"] + 0.2, 3)))
        for p in e.get("pines") or []:
            if isinstance(p.get("lugar"), (list, tuple)) and len(p["lugar"]) >= 2:
                pines.append(dict(texto=str(p.get("texto") or ""), lugar=[float(p["lugar"][0]), float(p["lugar"][1])],
                                  entra=round(p["_t"], 3), sale=round(e["_t1"] + 0.2, 3)))

    plan = dict(version=1, fps=FPS, duracion=round(duracion, 3), t_fin=round(t_fin, 3), caja=caja, centro=centro, res=res,
                exag=exag, canales=[dict(clave=c["clave"]) for c in canales], cam_keys=keys, cam_inicio=inicio,
                zonas=zonas, flechas=flechas, textos=textos, etiquetas=etiquetas, pines=pines,
                palabras=[dict(p=w["p"], t0=w["t0"], t1=w["t1"]) for w in voz.palabras],
                escenas=[dict(t0=e["_t0"], t1=e["_t1"], tw=e["_tw"], broll=bool(e["_broll"]), camara=e["camara"]) for e in escenas],
                titulo=spec.get("titulo"), cierre=spec.get("cierre"), avisos=list(avisos))
    plan["_poligonos"] = [c["poligonos"] for c in canales]  # solo para preparar las máscaras; no viaja al JSON
    return plan, escenas


def eventos(escenas, spec, voz, t_fin):
    """Momentos con efecto de sonido, con la misma lógica que el motor clásico."""
    ev = []
    for i, e in enumerate(escenas):
        if i > 0:
            ev.append((e["_t0"], "whoosh"))
        if e.get("año") and i > 0:
            ev.append((e["_t0"] + 0.05, "golpe"))
            for k in range(6):
                ev.append((e["_t0"] + k * 0.13, "tic"))
        if e.get("_broll") and i > 0:
            ev.append((e["_t0"] + 0.1, "golpe"))
        for el in e.get("pines") or []:
            ev.append((el["_t"], "pop"))
    if spec.get("revelacion"):
        try:
            t_rev = voz.en(spec["revelacion"])
            if t_rev > 2:
                ev.append((t_rev, "riser"))
                ev.append((t_rev, "golpe"))
        except (ValueError, KeyError):
            pass
    ev.append((t_fin, "golpe"))
    return sorted(ev)
