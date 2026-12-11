"""Cifras con letra para la voz de STORY, sin llamadas ni paquetes.

numero_a_letras(1848)            -> "mil ochocientos cuarenta y ocho"
cifras_a_letras("En 1848, 15 millones")  -> "En mil ochocientos cuarenta y ocho, quince millones"
letras_a_numeros("quince millones")      -> [15000000]
"""
import re
import unicodedata

_UNIDADES = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce",
             "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve", "veinte", "veintiuno",
             "veintidós", "veintitrés", "veinticuatro", "veinticinco", "veintiséis", "veintisiete", "veintiocho", "veintinueve"]
_DECENAS = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta", 9: "noventa"}
_CENTENAS = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos", 6: "seiscientos",
             7: "setecientos", 8: "ochocientos", 9: "novecientos"}
_ORDINALES = {1: "primero", 2: "segundo", 3: "tercero", 4: "cuarto", 5: "quinto", 6: "sexto", 7: "séptimo", 8: "octavo",
              9: "noveno", 10: "décimo"}
# sustantivos que terminan en a pero son masculinos (un mapa, veintiún días)
_MASC_EN_A = {"dia", "dias", "mapa", "mapas", "problema", "problemas", "idioma", "idiomas", "planeta", "planetas",
              "sistema", "sistemas", "clima", "climas", "tema", "temas", "programa", "programas", "poema", "poemas"}


def _menor_mil(n):
    if n == 0:
        return ""
    if n == 100:
        return "cien"
    c, r = divmod(n, 100)
    partes = [_CENTENAS[c]] if c else []
    if r:
        if r < 30:
            partes.append(_UNIDADES[r])
        else:
            d, u = divmod(r, 10)
            partes.append(_DECENAS[d] + (f" y {_UNIDADES[u]}" if u else ""))
    return " ".join(partes)


def _apocope(texto):
    """uno -> un, veintiuno -> veintiún (antes de mil, millones o un sustantivo masculino)."""
    if texto.endswith("veintiuno"):
        return texto[:-len("veintiuno")] + "veintiún"
    if texto.endswith("uno"):
        return texto[:-3] + "un"
    return texto


def numero_a_letras(n, apocope=False, femenino=False):
    """Entero a palabras en español de México. apocope: un/veintiún; femenino: una/doscientas."""
    n = int(n)
    if n < 0:
        return "menos " + numero_a_letras(-n, apocope, femenino)
    if n == 0:
        return "cero"
    partes = []
    millones, resto = divmod(n, 10 ** 6)
    if millones:
        partes.append("un millón" if millones == 1 else _apocope(numero_a_letras(millones)) + " millones")
    miles, unidades = divmod(resto, 1000)
    if miles:
        partes.append("mil" if miles == 1 else _apocope(_menor_mil(miles)) + " mil")
    if unidades:
        partes.append(_menor_mil(unidades))
    texto = " ".join(partes)
    if femenino:
        palabras = texto.split()
        for i, p in enumerate(palabras):
            sig = palabras[i + 1] if i + 1 < len(palabras) else ""
            if p.endswith("ientos") and sig not in ("millones", "millón"):
                palabras[i] = p[:-2] + "as"
        texto = " ".join(palabras)
        if texto.endswith("uno") and not texto.endswith("millones"):
            texto = texto[:-3] + "una"
    elif apocope:
        texto = _apocope(texto)
    return texto


def _norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if c.isalnum())


def _forma(n, siguiente, es_anio):
    if es_anio:
        return numero_a_letras(n)
    sig = _norm(siguiente or "")
    if not sig or not siguiente[:1].isalpha():
        return numero_a_letras(n)
    if sig in ("mil", "millones", "millon", "billones"):
        return numero_a_letras(n, apocope=True)
    if sig.endswith(("a", "as")) and sig not in _MASC_EN_A:
        return numero_a_letras(n, femenino=True)
    return numero_a_letras(n, apocope=True)


_ROMANOS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _romano(s):
    if not s or any(ch not in _ROMANOS for ch in s):
        return None
    total = 0
    for i, ch in enumerate(s):
        v = _ROMANOS[ch]
        total += -v if i + 1 < len(s) and _ROMANOS[s[i + 1]] > v else v
    return total if 0 < total < 4000 else None


_NUM = r"\d{1,3}(?:[,\s]\d{3})+(?!\d)|\d+(?:\.\d+)?"


def cifras_a_letras(texto):
    """Cambia los números escritos con dígitos por palabras, con las unidades más comunes. Lo que no entiende lo deja."""
    t = texto
    t = re.sub(r"\s*[—–]\s*", ", ", t)  # sin rayas: la voz las lee raro y el canal no las usa
    t = re.sub(r"\ba\.\s?C\.", "antes de Cristo", t)
    t = re.sub(r"\bd\.\s?C\.", "después de Cristo", t)

    def siglo(m):
        v = _romano(m.group(2))
        return f"{m.group(1)} {numero_a_letras(v)}" if v else m.group(0)
    t = re.sub(r"\b([Ss]iglos?)\s+([IVXLCDM]+)\b", siglo, t)

    def rey(m):  # Felipe II -> Felipe segundo, Luis XIV -> Luis catorce
        v = _romano(m.group(2))
        if not v:
            return m.group(0)
        return f"{m.group(1)} {_ORDINALES[v] if v <= 10 else numero_a_letras(v)}"
    t = re.sub(r"\b([A-ZÁÉÍÓÚ][a-záéíóúñ]+)\s+([IVX]{1,4})\b(?![a-záéíóúñ])", rey, t)

    def ordinal(m):
        v = int(m.group(1))
        return {1: "primer", 3: "tercer"}.get(v) or _ORDINALES.get(v, m.group(0))
    t = re.sub(r"\b(\d{1,2})(?:°|º|er|ero|ro|do|to|vo|no|mo)(?=\s+[a-záéíóúñ])", ordinal, t)

    def numero(m):
        crudo, unidad = m.group(1), (m.group(2) or "")
        resto = t_actual[m.end():]
        siguiente = (re.match(r"\s*([^\s.,;:!?]+)", resto) or [None, ""])[1] if not unidad else ""
        if re.fullmatch(r"\d{1,3}(?:[,\s]\d{3})+", crudo):
            valor, decimales = int(re.sub(r"[,\s]", "", crudo)), None
        elif "." in crudo:
            entero, decimales = crudo.split(".")
            valor = int(entero)
        else:
            valor, decimales = int(crudo), None
        es_anio = decimales is None and 1000 <= valor <= 2100 and not unidad and len(crudo) == 4
        if decimales is not None:
            palabras = numero_a_letras(valor) + " punto " + " ".join(_UNIDADES[int(d)] for d in decimales)
        else:
            palabras = _forma(valor, siguiente if not unidad else "x", es_anio)
        unidades = {"%": " por ciento", "km²": " kilómetros cuadrados", "km2": " kilómetros cuadrados",
                    "km": " kilómetros", "kg": " kilos", "°C": " grados", "°": " grados", "m²": " metros cuadrados"}
        return palabras + unidades.get(unidad, "")

    patron = re.compile(r"(?<![\w.])(" + _NUM + r")\s?(%|km²|km2|km|kg|°C|°|m²)?(?![\w])")
    while True:
        t_actual = t
        m = patron.search(t)
        if not m:
            break
        t = t[:m.start()] + numero(m) + t[m.end():]
    return t


def tiene_digitos(texto):
    return bool(re.search(r"\d", texto or ""))


# ------- de palabras a números, para comprobar que cada cifra del guion viene de un hecho -------
_VALOR = {_norm(p): i for i, p in enumerate(_UNIDADES)}
_VALOR.update({"un": 1, "una": 1, "veintiun": 21, "veintiuna": 21})
_VALOR.update({_norm(v): k * 10 for k, v in _DECENAS.items()})
_VALOR.update({_norm(v): k * 100 for k, v in _CENTENAS.items()})
_VALOR.update({_norm(v.replace("ientos", "ientas")): k * 100 for k, v in _CENTENAS.items() if k > 1})
_VALOR.update({"cien": 100, "quinientas": 500})


def letras_a_numeros(texto):
    """Encuentra las cifras escritas con letra y las devuelve como enteros (quince millones -> 15000000)."""
    palabras = [_norm(w) or "," for w in re.findall(r"[\wáéíóúñü]+|[.,;:!?()]", texto.lower())]
    numeros, total, actual, dentro, previa = [], 0, 0, False, ""

    def cerrar():
        nonlocal total, actual, dentro
        if dentro:
            numeros.append(total + actual)
        total, actual, dentro = 0, 0, False

    for i, w in enumerate(palabras):
        sig = palabras[i + 1] if i + 1 < len(palabras) else ""
        if w == "ciento" and previa == "por":
            cerrar()
        elif w in _VALOR:
            if w in ("un", "una", "uno") and not dentro and sig not in ("mil", "millon", "millones"):
                cerrar()  # "un mapa": artículo, no cifra
                previa = w
                continue
            actual += _VALOR[w]
            dentro = True
        elif w == "y" and dentro and previa in {_norm(v) for v in _DECENAS.values()} and sig in _VALOR:
            pass
        elif w == "mil":
            actual = (actual or 1) * 1000
            dentro = True
        elif w in ("millon", "millones"):
            total += (actual or 1) * 10 ** 6
            actual = 0
            dentro = True
        else:
            cerrar()
        previa = w
    cerrar()
    return numeros


def numeros_en(texto):
    """Cifras de un texto con dígitos o con letra (para leer los hechos de la investigación)."""
    vistos = []
    for m in re.finditer(r"(\d{1,3}(?:[,\s]\d{3})+|\d+(?:\.\d+)?)\s*(millones|millón|mil)?", texto or ""):
        crudo = re.sub(r"[,\s]", "", m.group(1)) if re.fullmatch(r"\d{1,3}(?:[,\s]\d{3})+", m.group(1)) else m.group(1)
        valor = float(crudo)
        if m.group(2) in ("millones", "millón"):
            valor *= 10 ** 6
        elif m.group(2) == "mil":
            valor *= 1000
        vistos.append(int(valor) if valor == int(valor) else valor)
        if m.group(2):
            vistos.append(int(float(crudo)) if float(crudo) == int(float(crudo)) else float(crudo))
    return vistos + letras_a_numeros(texto or "")
