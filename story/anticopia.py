"""Filtro anti copia de STORY. Todo en código, sin llamadas.

Compara un guion contra
  1. textos de referencia de otros canales (carpeta STORY_REFERENCIAS, por defecto assets/referencias/ si existe)
  2. los guiones que el canal ya produjo (spec.json de cada carpeta de videos y los videos anotados en hechos.json)
con dos medidas
  n-gramas de 5 palabras normalizadas (sin acentos, sin signos, cifras con letra) que llevan al menos dos palabras
  con contenido (no cuentan artículos, números ni nombres propios como Estados Unidos o Guadalupe Hidalgo)
  similitud de frase completa (difflib) para atrapar frases copiadas con una o dos palabras cambiadas
y revisa que el gancho no repita el gancho ni el molde de un video anterior del canal.
"""
import difflib
import glob
import json
import os
import re
import time
import unicodedata

from .cifras import cifras_a_letras

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PARADAS = set("""a al algo ante antes asi aun bajo cada casi como con contra cual cuando de del desde donde dos durante e el ella
ellas ellos en entre era eran es esa esas ese eso esos esta estaba estas este esto estos fue fueron ha habia han hasta hay la las le
les lo los mas me mi mientras muy mucho mucha muchos muchas nada ni no nos o otra otro otros otras para pero poco por porque que quien
se sea ser si sin sobre solo son su sus tambien tan tanto te ti todo toda todos todas tu tus un una uno unos unas y ya yo""".split())
NUMEROS = set("""cero uno un una dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete
dieciocho diecinueve veinte veintiuno veintiun veintidos veintitres veinticuatro veinticinco veintiseis veintisiete veintiocho
veintinueve treinta cuarenta cincuenta sesenta setenta ochenta noventa cien ciento doscientos trescientos cuatrocientos quinientos
seiscientos setecientos ochocientos novecientos mil millon millones""".split())


def _n(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if c.isalnum())


def tokens(texto):
    return [t for t in (_n(w) for w in cifras_a_letras(texto or "").split()) if t]


def frases(texto):
    partes = re.split(r"(?<=[.!?…])\s+|\n+", (texto or "").strip())
    return [p.strip() for p in partes if p.strip()]


def nombres_propios(texto):
    """Palabras con mayúscula que no abren frase: nombres de lugares, personas y tratados."""
    salida = set()
    for f in frases(texto):
        palabras = f.split()
        for i, w in enumerate(palabras):
            limpia = w.strip("¿¡\"'()[],.;:!?")
            if i > 0 and limpia[:1].isupper():
                salida.add(_n(limpia))
    return salida


def _contenido(gramo, nombres):
    return sum(1 for t in gramo if t not in PARADAS and t not in NUMEROS and t not in nombres)


def ngramas(toks, n=5):
    return {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def comparar(guion, referencias, n=5, umbral_frase=0.8, umbral_ngramas=None):
    """referencias: lista de dicts {"nombre", "texto", "tipo": "externa" | "propia"}.
    Copia si comparte con una referencia externa al menos un n-grama con contenido, o dos con un guion propio,
    o si una frase de 6 palabras o más se parece en 80 por ciento o más a una frase de referencia."""
    umbral_ngramas = umbral_ngramas or {"externa": int(os.environ.get("STORY_ANTICOPIA_EXTERNA", "1")),
                                        "propia": int(os.environ.get("STORY_ANTICOPIA_PROPIA", "2"))}
    toks = tokens(guion)
    mios = ngramas(toks, n)
    nombres = nombres_propios(guion)
    compartidos, parecidas = [], []
    frases_guion = [(f, tokens(f)) for f in frases(guion)]
    frases_guion = [(f, t) for f, t in frases_guion if len(t) >= 6]
    copia = False
    for ref in referencias:
        texto = ref.get("texto") or ""
        nom = nombres | nombres_propios(texto)
        comunes = [g for g in mios & ngramas(tokens(texto), n) if _contenido(g, nom) >= 2]
        if comunes:
            for g in sorted(comunes):
                compartidos.append({"frase": " ".join(g), "fuente": ref.get("nombre", "?"), "tipo": ref.get("tipo", "externa")})
            if len(comunes) >= umbral_ngramas.get(ref.get("tipo", "externa"), 1):
                copia = True
        refs = [tokens(f) for f in frases(texto)]
        for f, t in frases_guion:
            for rt in refs:
                if len(rt) < 6:
                    continue
                m = difflib.SequenceMatcher(None, t, rt, autojunk=False)
                if m.real_quick_ratio() < umbral_frase or m.quick_ratio() < umbral_frase:
                    continue
                r = m.ratio()
                if r >= umbral_frase:
                    parecidas.append({"frase": f, "parecida": " ".join(rt), "fuente": ref.get("nombre", "?"), "similitud": round(r, 2)})
                    copia = True
                    break
    return {"copia": copia, "ngramas": compartidos[:12], "frases": parecidas[:6]}


# ---------------- ganchos ----------------
def molde(texto):
    """La forma de una frase sin su contenido: "esa _ en la _ de tu _ no esta de _"."""
    salida = []
    for t in tokens(texto):
        x = t if t in PARADAS else "_"
        if not (x == "_" and salida and salida[-1] == "_"):
            salida.append(x)
    return salida


def gancho_repetido(gancho, previos, umbral=0.6, umbral_molde=0.9):
    """previos: lista de dicts {"nombre", "gancho"}. Devuelve el primero que se parece, o None."""
    t = tokens(gancho)
    mo = molde(gancho)
    if len(t) < 3:
        return None
    for p in previos:
        pt = tokens(p.get("gancho", ""))
        if not pt:
            continue
        r = difflib.SequenceMatcher(None, t, pt, autojunk=False).ratio()
        if r >= umbral:
            return dict(p, similitud=round(r, 2), motivo="mismo gancho")
        pm = molde(p.get("gancho", ""))
        if len(mo) >= 6 and sum(1 for x in mo if x != "_") >= 3:
            rm = difflib.SequenceMatcher(None, mo, pm, autojunk=False).ratio()
            if rm >= umbral_molde:
                return dict(p, similitud=round(rm, 2), motivo="mismo molde de gancho")
    return None


# ---------------- de dónde salen las referencias ----------------
def carpeta_referencias():
    c = os.environ.get("STORY_REFERENCIAS")
    if c:
        return c
    defecto = os.path.join(RAIZ, "assets", "referencias")
    return defecto if os.path.isdir(defecto) else None


def carpeta_salida():
    return os.environ.get("STORY_SALIDA") or ("/data/videos" if os.path.isdir("/data") else os.path.join(RAIZ, "videos"))


def archivo_hechos():
    """El mismo archivo donde bot.py guarda los videos hechos."""
    if os.environ.get("STORY_HECHOS"):
        return os.environ["STORY_HECHOS"]
    return "/data/hechos.json" if os.path.isdir("/data") else os.path.join(RAIZ, "hechos.json")


def _textos_json(d):
    if isinstance(d, dict):
        if isinstance(d.get("guion"), str):
            return [d["guion"]]
        if isinstance(d.get("lineas"), list):
            return [" ".join(str(x.get("texto", "")) if isinstance(x, dict) else str(x) for x in d["lineas"])]
        salida = []
        for v in d.values():
            salida += _textos_json(v)
        return salida
    if isinstance(d, list):
        salida = []
        for v in d:
            salida += _textos_json(v)
        return salida
    if isinstance(d, str) and len(d.split()) >= 8:
        return [d]
    return []


def _leer_referencia(ruta):
    try:
        with open(ruta, encoding="utf-8", errors="ignore") as f:
            crudo = f.read()
    except OSError:
        return ""
    if ruta.endswith(".json"):
        try:
            return "\n".join(_textos_json(json.loads(crudo)))
        except ValueError:
            return crudo
    if ruta.endswith((".srt", ".vtt")):
        lineas = [l for l in crudo.splitlines() if l.strip() and not l.strip().isdigit() and "-->" not in l and l.strip() != "WEBVTT"]
        return " ".join(lineas)
    return crudo


_CACHE = {}


def _con_cache(clave, firma, funcion):
    if clave in _CACHE and _CACHE[clave][0] == firma:
        return _CACHE[clave][1]
    valor = funcion()
    _CACHE[clave] = (firma, valor)
    return valor


def referencias_externas(carpeta=None):
    carpeta = carpeta or carpeta_referencias()
    if not carpeta or not os.path.isdir(carpeta):
        return []
    rutas = sorted(r for r in glob.glob(os.path.join(carpeta, "**", "*"), recursive=True)
                   if os.path.isfile(r) and r.lower().endswith((".txt", ".md", ".json", ".srt", ".vtt"))
                   and not os.path.basename(r).upper().startswith(("LEEME", "README")))
    firma = tuple((r, os.path.getmtime(r)) for r in rutas)
    return _con_cache(("ext", carpeta), firma, lambda: [
        {"nombre": os.path.relpath(r, carpeta), "texto": t, "tipo": "externa"} for r in rutas for t in [_leer_referencia(r)] if t.strip()])


def _specs_publicados(salida=None):
    salida = salida or carpeta_salida()
    rutas = set(glob.glob(os.path.join(salida, "*", "spec.json"))) if os.path.isdir(salida) else set()
    try:  # los videos del bot también se anotan en hechos.json: su spec.json vive junto al video
        with open(archivo_hechos(), encoding="utf-8") as f:
            anotados = json.load(f)
        for valor in anotados.values():
            if isinstance(valor, (list, tuple)) and valor and isinstance(valor[0], str):
                r = os.path.join(os.path.dirname(valor[0]), "spec.json")
                if os.path.exists(r):
                    rutas.add(r)
    except (OSError, ValueError, AttributeError):
        pass
    return sorted(rutas)


def _guion_de(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return ""
    if isinstance(d.get("guion"), str):
        return d["guion"]
    if isinstance(d.get("lineas"), list):
        return " ".join(str(x.get("texto", "")) for x in d["lineas"] if isinstance(x, dict))
    return ""


def guiones_propios(excluir_slug=None, salida=None):
    rutas = _specs_publicados(salida)
    if excluir_slug:  # rehacer el mismo tema no cuenta como copiarse a sí mismo
        rutas = [r for r in rutas if not os.path.basename(os.path.dirname(r)).endswith("-" + excluir_slug)]
    firma = tuple((r, os.path.getmtime(r)) for r in rutas)
    return _con_cache(("propios", salida, excluir_slug), firma, lambda: [
        {"nombre": os.path.basename(os.path.dirname(r)), "texto": g, "tipo": "propia", "_t": os.path.getmtime(r)}
        for r in rutas for g in [_guion_de(r)] if g.strip()])


def ganchos_propios(excluir_slug=None, salida=None, cuantos=40):
    propios = sorted(guiones_propios(excluir_slug, salida), key=lambda x: x.get("_t", 0))[-cuantos:]
    return [{"nombre": p["nombre"], "gancho": (frases(p["texto"]) or [""])[0]} for p in propios]


def todas(excluir_slug=None):
    t = time.time()
    refs = referencias_externas() + guiones_propios(excluir_slug)
    if time.time() - t > 5:
        print(f"Anti copia: leer {len(refs)} referencias tardó {time.time() - t:.1f} s")
    return refs
