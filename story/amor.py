"""Historias de amor que duelen: la voz de alguien que ya terminó, sobre los lugares y las cosas que quedaron.

No hay muñecos. Lo que se ve son lugares armados con modelos 3D reales, elegidos uno por uno (assets/amor/modelos.json):
la cama, las dos tazas, la puerta, la banca. Cada lugar existe en dos momentos:
  antes  luz cálida de lámpara, y están las dos cosas (dos tazas, dos almohadas, dos cepillos)
  ahora  luz fría de luna, la lámpara apagada, y falta una
La IA solo escribe las frases y elige lugar, toma y momento de una lista cerrada; la cámara, la luz y dónde va cada
objeto están aquí, probados a ojo. Así ninguna historia puede salir con formas raras, y cuesta una sola llamada
(dos si la primera no pasa la revisión en código).
"""
import copy, json, os, re, unicodedata

from . import motores

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def modelos():
    with open(os.path.join(RAIZ, "assets", "amor", "modelos.json"), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- lugares
def _m(ident, modelo, tamano, pos, giro=0, **extra):
    """Un modelo real. solo="antes" o "ahora" lo muestra nada más en ese momento."""
    rot = extra.pop("inclina", None) or [0, giro, 0]
    return dict({"id": ident, "fijo": modelo, "tamano": tamano, "pos": list(pos), "rot": rot}, **extra)


def _cuarto(tam, pared, piso, ventana=None, **extra):
    return dict({"id": "cuarto", "forma": "cuarto", "tam": tam, "color": pared, "piso": piso, "superficies": True, "ventana": ventana}, **extra)


def _lampara(ident, modelo, tamano, pos, desde, sobre=None, fuerza=2.6, giro=0, alto_luz=0.78):
    """Una lámpara real que de verdad alumbra en "antes" y está apagada en "ahora"."""
    base = _m(ident, modelo, tamano, pos, giro)
    if sobre:
        base["sobre"] = sobre
    luz = {"id": ident + "_luz", "forma": "foco", "pos": [0, tamano * alto_luz, 0], "padre": ident, "color": "#FFB066", "intensidad": fuerza,
           "alcance": 7, "libre": True, "sin_bulbo": True, "sombra": True, "solo": "antes"}
    return [dict(base, brilla={"color": "#FFA550", "desde": desde, "fuerza": 0.9}, solo="antes"), dict(base, solo="ahora", apagada=True), luz]


def _t(de, a, mira, mira2=None, lente=32, foco=0.0025):
    """Una toma: la cámara va de un punto a otro, despacio."""
    return {"toma": [{"t": 0, "pos": de, "mira": mira}, {"t": 1, "pos": a, "mira": mira2 or mira}], "lente": lente, "desenfoque": foco}


VENTANA = {"pared": "izq", "x": -0.2, "color": "#8FA9E8"}
SABANA = "#8E8A88"  # las telas blancas del modelo, a un tono que no se quema

LUGARES = {
    "cama": {
        "que_hay": "cama (antes con dos almohadas, ahora con una), buró con lámpara y un reloj que marca las 4:32",
        "objetos": [
            _cuarto([4.6, 2.7, 4.4], "#7A716A", "#5A4030", VENTANA),
            _m("cama", "cama", 2.1, [-0.1, 0, -1.05], 90, tinte=SABANA),
            _m("almohada", "almohada_b", 0.66, [-0.36, 0, -1.62], 4, sobre="cama", tinte="#B9A99A", solo="antes"),
            _m("buro", "buro", 0.66, [1.0, 0, -1.75], 0),
            _m("reloj", "reloj", 0.14, [0.93, 0, -1.66], 8, sobre="buro"),
        ] + _lampara("lampara", "lampara", 0.42, [1.08, 0, -1.78], 0.56, sobre="buro"),
        "tomas": {
            "general": _t([1.5, 1.75, 2.4], [1.25, 1.6, 1.9], [0.1, 0.62, -1.3], lente=44),
            "su_lado": _t([-1.5, 1.45, 0.6], [-1.35, 1.35, 0.35], [-0.1, 0.62, -1.6], lente=42),
            "reloj": _t([0.72, 1.0, -0.72], [0.8, 0.96, -0.9], [0.98, 0.66, -1.7], lente=32, foco=0.004),
        },
    },
    "mesa": {
        "que_hay": "mesa de cocina con dos sillas, tetera y dos tazas (ahora queda una taza y la otra silla está vacía)",
        "objetos": [
            _cuarto([4.6, 2.7, 4.4], "#7C7566", "#4E3626", dict(VENTANA, x=-0.6)),
            _m("mesa", "mesa", 1.35, [0, 0, -0.7], 0, tinte="#A89888"),
            _m("silla_a", "silla", 0.95, [-0.98, 0, -0.75], 90),
            _m("silla_b", "silla", 0.95, [0.98, 0, -0.7], -90, solo="antes"),
            _m("silla_c", "silla", 0.95, [1.25, 0, -1.0], -128, solo="ahora"),
            _m("taza", "taza", 0.17, [-0.16, 0, -0.52], 200, sobre="mesa"),
            _m("taza_b", "taza_b", 0.12, [0.13, 0, -0.5], 20, sobre="mesa", solo="antes"),
            _m("tetera", "tetera", 0.26, [0.22, 0, -0.86], 40, sobre="mesa"),
            _m("refri", "refri", 1.75, [1.75, 0, -1.8], -10, tinte="#9A968C"),
        ] + _lampara("lampara", "lampara_c", 0.40, [-0.42, 0, -0.98], 0.5, sobre="mesa"),
        "tomas": {
            "general": _t([0.35, 1.7, 2.6], [0.25, 1.55, 2.1], [0, 0.78, -0.8], lente=44),
            "tazas": _t([0.12, 1.24, 0.55], [0.06, 1.18, 0.38], [0.0, 0.70, -0.55], lente=42, foco=0.004),
            "silla_vacia": _t([-0.9, 1.35, 1.1], [-0.75, 1.25, 0.85], [0.85, 0.68, -0.85], lente=42),
        },
    },
    "bano": {
        "que_hay": "mueble con espejo y un vaso con dos cepillos de dientes (ahora queda uno)",
        "objetos": [
            _cuarto([3.2, 2.7, 3.0], "#6E7A78", "#3C3A38", dict(VENTANA, x=0.2)),
            _m("mueble", "mueble", 0.95, [0, 0, -1.2], 0),
            _m("espejo", "espejo", 0.85, [0, 1.12, -1.44], 0),
            _m("vaso", "taza_blanca", 0.115, [-0.12, 0, -1.08], 60, sobre="mueble", tinte="#A9A49A"),
            _m("cepillo", "cepillo", 0.19, [-0.135, 0.965, -1.08], 20, inclina=[4, 20, 14]),
            _m("cepillo_b", "cepillo", 0.19, [-0.108, 0.965, -1.075], 0, inclina=[2, 0, -11], tinte="#C8A8A0", voltear_color=True, solo="antes"),
        ] + _lampara("lampara", "lampara_b", 0.44, [0.17, 0, -1.22], 0.58, sobre="mueble"),
        "tomas": {
            "general": _t([0.35, 1.6, 1.3], [0.25, 1.5, 0.95], [0, 1.25, -1.3], lente=38),
            "espejo": _t([0.6, 1.62, 0.3], [0.5, 1.58, 0.1], [-0.02, 1.4, -1.4], lente=42),
            "cepillos": _t([-0.28, 1.24, -0.42], [-0.24, 1.2, -0.5], [-0.1, 1.05, -1.08], lente=32, foco=0.006),
        },
    },
    "sala": {
        "que_hay": "sillón de piel gastada, tele vieja, tocadiscos sobre un mueble y una guitarra (ahora la guitarra ya no está)",
        "objetos": [
            _cuarto([5.0, 2.7, 4.6], "#75695E", "#54392A", VENTANA),
            _m("sillon", "sillon", 1.05, [-0.45, 0, -1.05], 24),
            _m("mueble", "buro", 0.72, [0.42, 0, -1.85], 0),
            _m("mueble_b", "buro", 0.72, [0.77, 0, -1.85], 0),
            _m("tocadiscos", "tocadiscos", 0.46, [0.52, 0, -1.82], 0, sobre="mueble"),
            _m("guitarra", "guitarra", 1.05, [0.98, 0, -1.5], -14, solo="antes", inclina=[-10, -12, 0]),
            _m("libros", "libros", 0.32, [-1.3, 0, -0.55], 30),
        ] + _lampara("lampara", "lampara_b", 0.55, [0.86, 0.0, -1.88], 0.58, sobre="mueble_b", fuerza=3.0),
        "tomas": {
            "general": _t([0.45, 1.55, 2.7], [0.35, 1.45, 2.2], [0.05, 0.7, -1.4], lente=44),
            "sillon": _t([0.75, 1.15, 0.85], [0.6, 1.08, 0.55], [-0.5, 0.5, -1.2]),
            "tocadiscos": _t([0.2, 1.4, -0.7], [0.26, 1.34, -0.85], [0.54, 0.86, -1.8], lente=40, foco=0.004),
        },
    },
    "puerta": {
        "que_hay": "la puerta de la casa, maleta, cajas de mudanza, tenis y llaves (antes solo los dos pares de tenis; ahora las cajas y las llaves en el piso)",
        "objetos": [
            _cuarto([3.8, 3.5, 4.2], "#776E66", "#50382A", dict(VENTANA, x=0.4)),
            _m("puerta", "puerta", 2.15, [0.15, 0, -2.02], 0),
            _m("maleta", "maleta", 0.78, [-0.62, 0, -1.35], 24, solo="ahora"),
            _m("caja", "caja", 0.62, [0.78, 0, -1.4], -18, solo="ahora"),
            _m("tenis_a", "tenis", 0.29, [-0.62, 0, -1.55], 70, solo="antes"),
            _m("tenis_b", "tenis", 0.29, [-0.60, 0, -1.42], 74, solo="antes"),
            _m("tenis_c", "tenis", 0.29, [0.62, 0, -0.85], 60),
            _m("tenis_d", "tenis", 0.29, [0.6, 0, -0.71], 72),
            _m("llaves", "llaves", 0.17, [0.12, 0.02, -0.85], 0, inclina=[-84, 0, 35], solo="ahora"),
        ] + _lampara("lampara", "lampara_c", 0.5, [1.42, 0.0, -1.75], 0.5, fuerza=4.0),
        "tomas": {
            "general": _t([0.3, 1.4, 2.7], [0.2, 1.3, 2.2], [0.08, 0.95, -1.7], lente=48),
            "llaves": _t([0.32, 0.52, -0.05], [0.28, 0.46, -0.18], [0.12, 0.05, -0.92], lente=42),
            "maleta": _t([0.5, 1.0, 0.55], [0.38, 0.92, 0.32], [-0.5, 0.45, -1.4], lente=40),
        },
    },
    "closet": {
        "que_hay": "un tubo de clóset con camisas colgadas (antes de los dos; ahora la mitad está vacía)",
        "objetos": [
            _cuarto([3.2, 2.7, 3.2], "#6E655E", "#553B2C", dict(VENTANA, x=0.3)),
            {"id": "tubo", "forma": "cilindro", "material": "metal", "color": "#8C867C", "tam": [0.014, 0.014, 3.1], "radio": 0.014, "alto": 3.1, "pos": [0, 1.93, -1.2], "rot": [0, 0, 90]},
            _m("camisa_a", "camisa", 0.88, [-0.52, 1.075, -1.2], 62, tinte="#8E96A6"),
            _m("camisa_b", "camisa", 0.88, [-0.33, 1.075, -1.2], 58, tinte="#6E5A4C"),
            _m("camisa_c", "camisa", 0.88, [0.12, 1.075, -1.2], 60, tinte="#A08C78", solo="antes"),
            _m("camisa_d", "camisa", 0.88, [0.34, 1.075, -1.2], 64, tinte="#7C8A7A", solo="antes"),
            _m("camisa_e", "camisa", 0.88, [0.55, 1.075, -1.2], 58, tinte="#A9A29A", solo="antes"),
            _m("buro", "mueble", 0.62, [0.95, 0, -1.3], 0),
            _m("caja", "caja", 0.55, [0.1, 0, -1.0], 14, solo="ahora"),
        ] + _lampara("lampara", "lampara", 0.40, [0.95, 0, -1.3], 0.56, sobre="buro"),
        "tomas": {
            "general": _t([0.35, 1.5, 1.45], [0.25, 1.45, 1.15], [0.05, 1.3, -1.2], lente=44),
            "lejos": _t([-0.75, 1.35, 1.5], [-0.55, 1.35, 1.2], [0.15, 1.2, -1.2], lente=40),
            "ganchos": _t([0.75, 1.75, 0.15], [0.62, 1.7, 0.0], [-0.12, 1.55, -1.2], lente=42, foco=0.003),
        },
    },
    "banca": {
        "que_hay": "banca de parque con un farol, de noche (antes con el farol prendido; ahora apagado y con neblina)",
        "extra": {"suelo_superficie": "#23262B"},
        "objetos": [
            _m("banca", "banca", 1.75, [-0.1, 0, -0.6], 8),
            {"id": "ciudad", "forma": "bokeh", "n": 26, "colores": ["#6A5238", "#3E4A66", "#5A3A34"], "pos": [0, 0, -4]},
        ] + _lampara("farol", "farol", 3.3, [0.98, 0, -1.25], 0.86, fuerza=22, alto_luz=0.93),
        "tomas": {
            "general": _t([-0.5, 1.4, 4.6], [-0.4, 1.35, 3.9], [0.15, 1.5, -0.8], lente=46),
            "farol": _t([0.1, 1.0, 1.6], [0.15, 1.05, 1.3], [0.85, 2.35, -1.25], lente=40),
            "banca": _t([-1.3, 1.2, 1.9], [-1.1, 1.12, 1.6], [0.0, 0.62, -0.6], lente=44),
        },
    },
    "pastel": {
        "que_hay": "una rebanada de pastel y dos copas en la mesa, un anillo a un lado (ahora una sola copa)",
        "objetos": [
            _cuarto([4.6, 2.7, 4.4], "#73655E", "#4E3626", VENTANA),
            _m("mesa", "mesa", 1.35, [0, 0, -0.7], 0, tinte="#A89888"),
            _m("silla", "silla", 0.95, [0.1, 0, -1.4], 0),
            _m("pastel", "pastel", 0.24, [0.03, 0, -0.62], 35, sobre="mesa", tinte="#B5A89C"),
            _m("copa", "copa", 0.22, [-0.27, 0, -0.68], 0, sobre="mesa"),
            _m("copa_b", "copa", 0.22, [0.26, 0, -0.76], 0, sobre="mesa", solo="antes"),
            _m("anillo", "anillo", 0.024, [0.17, 0, -0.4], 30, sobre="mesa"),
        ] + _lampara("lampara", "lampara_c", 0.40, [-0.45, 0, -0.95], 0.5, sobre="mesa"),
        "tomas": {
            "general": _t([0.35, 1.55, 1.6], [0.28, 1.42, 1.2], [0, 0.84, -0.8], lente=40),
            "pastel": _t([0.2, 1.12, 0.2], [0.15, 1.06, 0.06], [0.03, 0.84, -0.66], lente=40, foco=0.004),
            "anillo": _t([0.27, 0.93, -0.06], [0.25, 0.9, -0.12], [0.15, 0.79, -0.44], lente=36, foco=0.008),
        },
    },
}

# lugares que dibujan los otros motores (story/motores.py): sin objetos propios, cada toma es un recorrido completo.
# "momentos" dice cuándo se pueden usar: la bahía y el jardín son hermosos, así que solo existen en el recuerdo.
LUGARES.update({
    "mar": {"que_hay": "la playa a la que iban: el sol metiéndose en el mar, un velero, un faro", "momentos": ("antes",),
            "mundos": {"horizonte": "horizonte", "velero": "velero", "faro": "faro"}},
    "jardin": {"que_hay": "un jardín de noche con un cerezo en flor y un puente de madera", "momentos": ("antes",),
               "mundos": {"cerezo": "cerezo", "puente": "puente"}},
    "calle": {"que_hay": "la calle donde vivían, de noche, mojada, con papel picado", "momentos": ("antes", "ahora"),
              "mundos": {"calle": "calle"}},
    "mensaje": {"que_hay": "un monitor en un cuarto oscuro donde alguien escribe un mensaje que no va a mandar; pon la frase en \"mensaje\", "
                           "máximo 8 palabras", "momentos": ("ahora",), "mundos": {"monitor": None}},
})
for _l in LUGARES.values():
    _l.setdefault("tomas", _l.get("mundos"))


# tomas que en "antes" no enseñan nada: ahí todavía no hay llaves en el piso ni maleta
SOLO_AHORA = {("puerta", "llaves"), ("puerta", "maleta")}


def _limpio(o):
    return {k: v for k, v in o.items() if k != "solo"}


def escenario(lugar, momento):
    """El set 3D de un lugar en "antes" o "ahora"."""
    objs = [_limpio(copy.deepcopy(o)) for o in LUGARES[lugar]["objetos"] if o.get("solo", momento) == momento]
    for o in objs:
        if o.get("forma") == "cuarto" and o.get("ventana"):  # de recuerdo casi no entra luna; ahora es lo único que alumbra
            o["ventana"].update({"fuerza": 3.0, "brillo": 0.12} if momento == "antes" else {"fuerza": 95.0, "brillo": 0.9})
    return {"ambiente": "recuerdo" if momento == "antes" else "ausencia", "personajes": "ninguno", "vaiven": 0.12, "_reexpuesta": True, **LUGARES[lugar].get("extra", {}),
            "desenfoque_max": 0.012, "objetos": objs}


# ---------------------------------------------------------------- parejas y formas de contarlo
PAREJAS = {  # quien: (voz de "yo", voz de "ex", palabra que dice quién era el otro, cómo se le explica a la IA)
    "mujer_y_hombre": ("mujer_joven", "hombre_joven", "él", "Habla una MUJER. Su ex es un HOMBRE."),
    "dos_hombres": ("hombre_joven", "hombre_joven_b", "él", "Habla un HOMBRE. Su ex es otro HOMBRE."),
    "hombre_y_mujer": ("hombre_joven", "mujer_joven", "ella", "Habla un HOMBRE. Su ex es una MUJER."),
    "dos_mujeres": ("mujer_joven", "mujer_joven_b", "ella", "Habla una MUJER. Su ex es otra MUJER."),
}
FORMAS = {
    "una_voz": 'Una sola voz ("yo") que ya aceptó que se acabó. Todas las líneas son de "yo".',
    "dos_lados": 'Los dos cuentan la misma ruptura por separado, sin oírse. Se alternan "yo" y "ex", de 1 a 3 líneas seguidas cada uno. '
                 'Lo que uno cree del otro resulta no ser cierto, y solo el espectador se entera.',
    "ultima_linea": 'Todo lo cuenta "yo". Solo la ÚLTIMA línea es de "ex": un audio viejo, cotidiano y tierno, de cuando todavía estaban juntos.',
}
_PISTAS = (  # la idea ya dice qué pareja es
    ("dos_mujeres", r"\bdos (?:mujeres|chavas|amigas|muchachas|novias|chicas)\b|\bsafic|\blesbian|\bella y su (?:ex ?)?novia\b|\blas dos\b"),
    ("dos_hombres", r"\bdos (?:hombres|chavos|amigos|muchachos|novios|chicos)\b|\bgays?\b|\bel y su (?:ex ?)?novio\b"),
)


def _plano(texto):
    return "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")


def _historial():
    """Parejas y formas de los cortos de amor ya hechos, del más viejo al más nuevo."""
    from . import anticopia
    salida = []
    for ruta in anticopia._specs_publicados():
        try:
            with open(ruta, encoding="utf-8") as f:
                s = json.load(f)
            if s.get("modo") == "amor" and s.get("pareja"):
                salida.append((os.path.getmtime(ruta), s["pareja"], s.get("forma")))
        except (OSError, ValueError, AttributeError):
            continue
    return sorted(salida, key=lambda x: x[0])


def elegir(tema):
    """Qué pareja y qué forma toca: lo que pida la idea, o lo que lleve más tiempo sin salir."""
    hist, limpio = _historial(), _plano(tema)
    pareja = next((p for p, patron in _PISTAS if re.search(patron, limpio)), None)
    parejas, formas = [h[1] for h in hist], [h[2] for h in hist]
    ultima = lambda lista, x: max((i for i, y in enumerate(lista) if y == x), default=-1)
    pareja = pareja or min(PAREJAS, key=lambda p: ultima(parejas, p))
    return pareja, min(FORMAS, key=lambda f: ultima(formas, f))


# ---------------------------------------------------------------- guion
def _menu_lugares():
    solo = lambda v: f' (solo "{v["momentos"][0]}")' if len(v.get("momentos") or "12") == 1 else ""
    return "\n".join(f'- "{k}"{solo(v)}: {v["que_hay"]}. Tomas: {", ".join(t + (" (solo ahora)" if (k, t) in SOLO_AHORA else "") for t in v["tomas"])}'
                     for k, v in LUGARES.items())


PROHIBIDAS = ("alma", "infinito", "destino", "eternidad", "eterno", "eterna", "mariposas", "corazon roto", "te amare por siempre", "para siempre jamas",
              "universo", "cicatriz", "cicatrices", "abismo", "vacio en mi pecho", "pedazos", "te extrano", "me duele", "alma gemela", "sanar", "el tiempo lo cura")

SISTEMA = """AMOR STORY. Escribes cortos verticales de amor que duele para un canal mexicano. Los cuenta alguien que YA TERMINÓ con su
pareja. No salen personas: se oye la voz y se ven los lugares y las cosas que quedaron. Tienen que doler mucho y sentirse verdad.

CÓMO SE ESCRIBE
- Frases simples, chiquitas, fáciles de entender. De 2 a 9 palabras cada una. Una idea por frase.
- Como habla la gente en México. Cero poesía. Prohibido: alma, destino, infinito, eterno, universo, mariposas, cicatriz, pedazos, sanar,
  "te extraño", "me duele", "el tiempo lo cura".
- Nunca digas la emoción. Di el detalle chiquito que la prueba: qué hacía, qué dejó, qué sigues haciendo sin querer.
- Cada detalle es de ESTA pareja y sorprende. Evita lo que ya dijo todo el mundo.
- Antes y ahora pegados: la misma frase con una sola cosa distinta.
- Nadie es el malo. Duele más si los dos se querían y aun así se acabó.
- La pareja es la que se te indica. Si son dos hombres o dos mujeres es una pareja como cualquiera: el dolor es el del amor,
  nunca su orientación ni la familia que no acepta. En las primeras cuatro líneas se nota si era "él" o "ella".
- Todo original: ni letras de canciones, ni frases famosas, ni nada que suene a imagen de internet.

CÓMO ENGANCHA, SEGUNDO A SEGUNDO
- Línea 1, hasta 9 palabras: algo raro y concreto que obliga a preguntar por qué. Ahí se planta EL OBJETO. Sin saludo ni contexto.
- Cada 2 o 3 líneas, un dato nuevo que cambia lo que uno creía. Si se adivina, cámbialo.
- A la mitad, un recuerdo bonito. Que dé gusto, para que lo que sigue pegue más.
- Antes del golpe, una línea de una a tres palabras.
- Última línea, de 3 a 9 palabras: regresa EL OBJETO y ahora significa otra cosa. Es la que rompe.

LA REFLEXIÓN (sale escrita al final, no se lee en voz alta)
2 o 3 frases cortitas, de 14 a 32 palabras en total. Es lo que esa persona entendió. No aconseja ni consuela; dan ganas de mandársela a alguien.

LO QUE SE VE
Cada línea lleva lugar, toma y momento. "antes" es cálido y están las dos cosas. "ahora" es frío y falta una.
{lugares}
- De 3 a 4 lugares por corto y máximo 4 líneas seguidas en el mismo. Que la imagen enseñe lo que la frase dice o su ausencia. Cambia de toma cada una o dos líneas.
- Usa "antes" en los recuerdos y "ahora" en todo lo demás. Mínimo dos líneas de "antes". La última siempre es "ahora".
- El objeto de la historia tiene que ser algo que sí está en esos lugares.
- "mar", "jardin", "calle" y "mensaje" son especiales: máximo dos líneas en total entre los cuatro, donde más peguen.
  El recuerdo bonito de la mitad, o el mensaje que no se manda justo antes del golpe. No son obligatorios.
- No describas la imagen en el texto.

LARGO: de 16 a 24 líneas, de 95 a 150 palabras en total. Números con letra. Sin acotaciones.

Responde SOLO con JSON
{{"titulo": "máx 55 caracteres, que intrigue", "descripcion": "1 o 2 frases y 3 hashtags", "objeto": "una palabra",
 "lineas": [{{"quien": "yo", "texto": "", "lugar": "", "toma": "", "momento": "ahora", "mensaje": "solo si el lugar es mensaje"}}], "reflexion": ""}}"""


def _frases(texto):
    return [f for f in re.split(r"(?<=[.!?…])\s+", str(texto).strip()) if re.search(r"\w", f)]


def _palabras(texto):
    return re.findall(r"[\wáéíóúüñ]+", str(texto).lower())


def normalizar(datos):
    """Líneas limpias: solo "yo" y "ex", y siempre un lugar, una toma y un momento que existen."""
    salida, lugar, especiales = [], next(iter(LUGARES)), 0
    for x in datos.get("lineas") or []:
        texto = re.sub(r"\[[^\]]*\]", "", str((x or {}).get("texto") or "")).strip().strip('"') if isinstance(x, dict) else ""
        if not texto:
            continue
        momento = "antes" if x.get("momento") == "antes" else "ahora"
        pedido = x.get("lugar")
        mensaje = " ".join(str(x.get("mensaje") or "").split())[:60]
        if pedido in LUGARES and momento in LUGARES[pedido].get("momentos", (momento,)) and (pedido != "mensaje" or mensaje):
            if not LUGARES[pedido].get("mundos"):
                lugar, especial = pedido, None
            elif especiales < motores.tope():
                especiales, especial = especiales + 1, pedido
            else:
                especial = None
        else:
            especial = None
        aqui = especial or lugar  # un lugar especial dura una línea; la siguiente vuelve al último lugar normal
        tomas = tomas_de(aqui, momento)
        salida.append({"quien": "ex" if str(x.get("quien")).lower().startswith("ex") else "yo", "texto": texto, "lugar": aqui,
                       "toma": x.get("toma") if x.get("toma") in tomas else tomas[0], "momento": momento})
        if especial == "mensaje":
            salida[-1]["mensaje"] = mensaje
    if salida:
        ult = salida[-1]
        if ult["momento"] != "ahora" or LUGARES[ult["lugar"]].get("mundos"):  # el golpe final siempre cae en la casa, y ahora
            ult.pop("mensaje", None)
            ult.update(momento="ahora", lugar=lugar)
            if ult["toma"] not in tomas_de(lugar, "ahora"):
                ult["toma"] = tomas_de(lugar, "ahora")[0]
    return salida


def tomas_de(lugar, momento):
    return [t for t in LUGARES[lugar]["tomas"] if momento == "ahora" or (lugar, t) not in SOLO_AHORA]


def revisar(lineas, reflexion, objeto, pareja, forma):
    """Lo que el guion no cumple, dicho como instrucciones para corregirlo. Se revisa aquí, sin gastar otra llamada."""
    malo, todo = [], " ".join(l["texto"] for l in lineas)
    n = len(_palabras(todo))
    if len(lineas) < 14 or n < 85:
        malo.append(f"Está corto: {len(lineas)} líneas y {n} palabras. Deben ser de 16 a 24 líneas y de 95 a 150 palabras.")
    elif n > 165:
        malo.append(f"Está largo: {n} palabras. Máximo 150.")
    largas = [f for l in lineas for f in _frases(l["texto"]) if len(_palabras(f)) > 11]
    if largas:
        malo.append("Frases demasiado largas, pártelas o recórtalas: " + " | ".join(largas[:5]))
    if lineas and len(_palabras(lineas[0]["texto"])) > 11:
        malo.append("La primera línea debe tener hasta 9 palabras.")
    limpio = _plano(todo + " " + str(reflexion))
    usadas = [p for p in PROHIBIDAS if re.search(rf"\b{p}\b", limpio)]
    if usadas:
        malo.append("Quita estas palabras o frases gastadas y pon un detalle concreto: " + ", ".join(usadas))
    pronombre = PAREJAS[pareja][2]
    inicio = " ".join(l["texto"] for l in lineas[:6] if l["quien"] == "yo").lower()
    if not re.search(r"\b(él|novio|esposo)\b" if pronombre == "él" else r"\b(ella|novia|esposa)\b", inicio):
        malo.append(f'No se entiende quién era su ex: di "{pronombre}" en las primeras cuatro líneas de "yo".')
    r = len(_palabras(reflexion))
    if not 8 <= r <= 40:
        malo.append(f"La reflexión tiene {r} palabras. Deben ser de 14 a 32, en 2 o 3 frases.")
    raiz = _plano((_palabras(objeto) or [""])[-1])[:5]
    if raiz and len(raiz) > 2 and not (raiz in _plano(" ".join(l["texto"] for l in lineas[:4])) and raiz in _plano(" ".join(l["texto"] for l in lineas[-4:]))):
        malo.append(f'El objeto ("{objeto}") debe nombrarse en las primeras líneas y regresar en las últimas.')
    voces = {l["quien"] for l in lineas}
    if forma == "una_voz" and "ex" in voces:
        malo.append('Todas las líneas son de "yo".')
    if forma == "dos_lados" and "ex" not in voces:
        malo.append('Faltan las líneas de "ex": los dos cuentan su lado.')
    if forma == "ultima_linea" and (not lineas or lineas[-1]["quien"] != "ex" or any(l["quien"] == "ex" for l in lineas[:-1])):
        malo.append('Solo la última línea es de "ex".')
    if sum(l["momento"] == "antes" for l in lineas) < 2:
        malo.append('Pon al menos dos líneas en momento "antes".')
    return malo


# ---------------------------------------------------------------- escenas
def escenas(lineas):
    """Una escena por línea; si dos seguidas piden la misma toma, se cambia el encuadre para que nada se sienta detenido."""
    salida, previa, repes, usadas = [], None, 0, {}
    for i, l in enumerate(lineas):
        toma, opciones = l["toma"], tomas_de(l["lugar"], l["momento"])
        if LUGARES[l["lugar"]].get("mundos"):
            previa, repes = None, 0
            salida.append({"linea": i + 1, "mensaje": l["mensaje"]} if l["lugar"] == "mensaje" else {"linea": i + 1, "mundo": LUGARES[l["lugar"]]["mundos"][toma]})
            continue
        clave = (l["lugar"], l["momento"], toma)
        if clave == previa or usadas.get(clave, -9) > len(salida) - 3:
            corta = len(_palabras(l["texto"])) <= 3
            if clave == previa and corta and not repes:  # una línea de dos palabras se queda en la misma toma: el silencio pesa más
                repes += 1
                continue
            # la toma de ese lugar que lleve más tiempo sin verse
            toma = min((o for o in opciones if (l["lugar"], l["momento"], o) != previa), key=lambda o: usadas.get((l["lugar"], l["momento"], o), -9))
        repes, previa = 0, (l["lugar"], l["momento"], toma)
        usadas[previa] = len(salida)
        t = LUGARES[l["lugar"]]["tomas"][toma]
        otra = LUGARES[l["lugar"]]["tomas"][opciones[(opciones.index(toma) + 1) % len(opciones)]]
        salida.append({"linea": i + 1, "set": f'{l["lugar"]}_{l["momento"]}', "toma": t["toma"], "lente": t["lente"], "desenfoque": t["desenfoque"],
                       "otra_toma": otra})
    return salida


def armar(datos, pareja, forma, tema=""):
    """El spec completo del corto a partir de lo que escribió la IA. No gasta llamadas."""
    lineas = normalizar(datos)
    if len(lineas) < 8:
        raise ValueError("El guionista no devolvió el corto completo. Intenta de nuevo.")
    yo, ex, _, _ = PAREJAS[pareja]
    for i, l in enumerate(lineas):  # aire entre frases, y un silencio más largo antes de la que rompe
        l["emocion"] = True
        l["pausa"] = 1.15 if i == len(lineas) - 2 else 0.8 if len(_palabras(l["texto"])) <= 3 or l["texto"].endswith("?") else 0.5
    sets = {f'{l["lugar"]}_{l["momento"]}': escenario(l["lugar"], l["momento"]) for l in lineas if not LUGARES[l["lugar"]].get("mundos")}
    personajes = [{"id": "yo", "nombre": "Yo", "voz": yo}]
    if any(l["quien"] == "ex" for l in lineas):
        personajes.append({"id": "ex", "nombre": "Ex", "voz": ex})
    return {"titulo": str(datos.get("titulo") or tema or "Lo que quedó")[:90], "descripcion": str(datos.get("descripcion") or ""),
            "genero": "amor", "modo": "amor", "formato": "vertical", "pareja": pareja, "forma": forma, "objeto": datos.get("objeto"),
            "personajes": personajes, "voces": {p["id"]: p["voz"] for p in personajes}, "lineas": lineas,
            "guion": " ".join(l["texto"] for l in lineas), "sets": sets, "escenas": escenas(lineas),
            "cierre": {"tipo": "reflexion", "texto": str(datos.get("reflexion") or "").strip()}}


def escribir(tema, cliente, llamar, aviso=lambda *a: None):
    """Una llamada para escribir y, solo si la revisión en código encuentra algo, una más para corregir."""
    pareja, forma = elegir(tema)
    sistema = SISTEMA.format(lugares=_menu_lugares())
    pedido = f"IDEA: {tema}\nPAREJA: {PAREJAS[pareja][3]}\nFORMA: {FORMAS[forma]}"
    if forma == "dos_lados":
        pedido += ' Cuando habla "ex" se refiere a "yo" con el género que le toca.'
    datos = llamar(cliente, sistema, pedido, 6000)
    mirar = lambda d: (normalizar(d), str(d.get("reflexion") or ""), d.get("objeto") or "")
    def problemas(d):
        l, r, o = mirar(d)
        malo = revisar(l, r, o, pareja, forma)
        try:
            from . import anticopia
            c = anticopia.comparar(" ".join(x["texto"] for x in l), anticopia.todas())
            if c["copia"]:
                malo.append("Se parece demasiado a otro guion. Cambia por completo estas partes: " + "; ".join(map(str, (c["frases"] or c["ngramas"])[:3])))
        except Exception as err:
            print("Anti copia del corto no disponible:", err)
        return malo
    malo = problemas(datos)
    if malo:
        aviso("Puliendo el guion")
        print("Corto de amor, por corregir:", malo)
        try:
            nuevo = llamar(cliente, sistema, pedido + "\n\nTU BORRADOR\n" + json.dumps(datos, ensure_ascii=False) +
                           "\n\nCORRIGE ESTO y devuelve el JSON completo, sin perder lo que ya duele:\n- " + "\n- ".join(malo), 6000)
            quedan = problemas(nuevo)
            if len(normalizar(nuevo)) >= 8 and len(quedan) <= len(malo):
                datos, malo = nuevo, quedan
        except Exception as err:  # el borrador sirve: no se tira lo ya pagado
            print("No se pudo pulir el corto de amor:", err)
    spec = armar(datos, pareja, forma, tema)
    spec["revision"] = malo
    return spec
