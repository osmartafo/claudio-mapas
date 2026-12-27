"""Ajustes que el dueño elige con botones y que sobreviven a las actualizaciones (se guardan en /data).

  estilo     look, narrador (cerebro) y voz fijos, o automático
  piloto     modo piloto automático: cuántos videos al día, a qué horas y dónde se publican
  temas      temas ya producidos, para que el piloto no repita
"""
import json, logging, os, threading, time

from . import datos

CARPETA = "/data" if os.path.isdir("/data") else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "datos_locales")
ARCHIVO = os.path.join(CARPETA, "ajustes.json")
_candado = threading.Lock()

PILOTO_BASE = {
    "activo": False,
    "chat": None,                 # a dónde manda los reportes
    "por_dia": 1,                 # videos al día
    "destinos": {"fb": True, "ig": True, "yt": True, "tt": True},
    "secciones": None,            # qué tipos de video hace: lista de "curiosidades", "mapas", "terror", "amor"; None es todos
    "visto_bueno": False,         # True: no publica solo, manda cada video para que lo apruebes con un botón
    "en_curso": None,             # {"tema", "desde"} mientras produce: si el bot se reinicia a la mitad, avisa
    "reintento": None,            # {"tema", "desde", "intentos"}: un video pendiente de volver a intentar
    "espera": None,               # qué problema tiene detenido al piloto (para avisarlo una sola vez)
    "yt_publico": False,          # YouTube deja en privado lo que sube una app no auditada; esto pide público
    "ultimo": {},                 # "2026-11-07 11:00" -> "hecho", para no publicar dos veces en el mismo turno
}


def _rescatar(ruta):
    """Lo que se pueda leer de un ajustes.json dañado: el primer objeto JSON completo del archivo."""
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            d, _ = json.JSONDecoder().raw_decode(f.read().lstrip())
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _leer():
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, ValueError):
        pass
    # El archivo existe pero no se entiende. Antes se seguía con {} y el siguiente guardado borraba temas, piloto y estilos.
    # Se guarda el dañado aparte y se sigue con lo rescatable, o con el respaldo del último guardado bueno.
    d = _rescatar(ARCHIVO)
    if d is None:
        d = _rescatar(ARCHIVO + ".respaldo")
    aparte = f"{ARCHIVO}.danado-{time.strftime('%Y%m%d-%H%M%S')}"
    try:
        os.replace(ARCHIVO, aparte)
        if d is not None:
            datos.guardar_json(ARCHIVO, d, indent=1)
    except OSError:
        pass
    logging.error("ajustes.json estaba dañado; quedó en %s y %s", os.path.basename(aparte),
                  "recuperé los ajustes" if d is not None else "no se pudo recuperar nada")
    return d or {}


def _escribir(d):
    datos.guardar_json(ARCHIVO, d, indent=1)
    try:
        datos.guardar_json(ARCHIVO + ".respaldo", d, indent=1)
    except OSError:
        pass


def anotar_version(version):
    """Guarda la versión que ya se avisó. True si es nueva."""
    with _candado:
        d = _leer()
        if d.get("version_avisada") == version:
            return False
        d["version_avisada"] = version
        _escribir(d)
        return True


def estilo(chat):
    return dict(_leer().get("estilo", {}).get(str(chat), {}))


def fijar_estilo(chat, clave, valor):
    with _candado:
        d = _leer()
        e = d.setdefault("estilo", {}).setdefault(str(chat), {})
        if valor in (None, "", "auto"):
            e.pop(clave, None)
        else:
            e[clave] = valor
        _escribir(d)


def piloto():
    p = dict(PILOTO_BASE)
    p.update(_leer().get("piloto", {}))
    p["destinos"] = dict(PILOTO_BASE["destinos"], **p.get("destinos", {}))
    return p


def fijar_piloto(**cambios):
    with _candado:
        d = _leer()
        p = dict(PILOTO_BASE)
        p.update(d.get("piloto", {}))
        p.update(cambios)
        d["piloto"] = p
        _escribir(d)
        return p


def solo_mapas_una_vez():
    """Pedido del dueño (27 dic 2026): el piloto hace puros mapas hasta que las otras secciones estén rehechas. Se aplica una sola vez;
    después manda lo que marque en los botones."""
    with _candado:
        d = _leer()
        if "solo_mapas" in d.get("una_vez", []):
            return False
        d["una_vez"] = d.get("una_vez", []) + ["solo_mapas"]
        d["piloto"] = dict(PILOTO_BASE, **dict(d.get("piloto", {}), secciones=["mapas"]))
        _escribir(d)
        return True


def temas_hechos():
    return list(_leer().get("temas", []))


def anotar_tema(tema):
    with _candado:
        d = _leer()
        t = d.setdefault("temas", [])
        if tema not in t:
            t.append(tema)
        d["temas"] = t[-300:]
        _escribir(d)


OPCIONES_POR_DIA = (1, 2, 3, 5, 8, 10, 12)


def horario(n):
    """Horas del día (en minutos desde medianoche, hora de México) en que el piloto publica n videos.
    De 1 a 3 se usan las horas fuertes; con más se reparten parejo entre las 8:00 y las 22:00."""
    fijos = {1: [11 * 60], 2: [11 * 60, 19 * 60], 3: [11 * 60, 15 * 60, 19 * 60]}
    if n in fijos:
        return fijos[n]
    ini, fin = 8 * 60, 22 * 60
    paso = (fin - ini) / (n - 1)
    return [int(ini + round(i * paso / 5) * 5) for i in range(n)]


def contar_hoy(clave, fecha):
    """Suma uno al contador del día (por ejemplo subidas a YouTube) y regresa el total."""
    with _candado:
        d = _leer()
        c = d.setdefault("contadores", {})
        llave = f"{fecha} {clave}"
        c[llave] = c.get(llave, 0) + 1
        d["contadores"] = dict(list(c.items())[-60:])
        _escribir(d)
        return c[llave]


def visto_hoy(clave, fecha):
    return _leer().get("contadores", {}).get(f"{fecha} {clave}", 0)


def ideas_dadas():
    return list(_leer().get("ideas_dadas", []))


def anotar_ideas(ideas):
    with _candado:
        d = _leer()
        lista = d.get("ideas_dadas", [])
        lista += [i for i in ideas if i not in lista]
        d["ideas_dadas"] = lista[-200:]
        _escribir(d)


def guardar_ideas_piloto(ideas):
    """Ideas que la IA propuso de más: el piloto las usa los siguientes días sin volver a pagar."""
    with _candado:
        d = _leer()
        cola = d.get("cola_piloto", [])
        cola += [i for i in ideas if i not in cola]
        d["cola_piloto"] = cola[-40:]
        _escribir(d)


def sacar_idea_piloto(usados, sirve=None):
    """La primera idea guardada que sirve hoy. Las de secciones apagadas se quedan guardadas por si las vuelves a prender."""
    with _candado:
        d = _leer()
        cola = [i for i in d.get("cola_piloto", []) if i not in usados]
        tema = next((i for i in cola if sirve is None or sirve(i)), None)
        if tema:
            cola.remove(tema)
        d["cola_piloto"] = cola
        _escribir(d)
        return tema
