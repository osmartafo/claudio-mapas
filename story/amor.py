"""Historias de amor que duelen: la voz de alguien que ya terminó, y la pareja que se ve antes y ahora.

Lo que se ve son lugares vivos con dos personas que actúan (story/mundos.py): en "antes" hay luz tibia y están los dos; en "ahora" hace
frío y queda uno. La IA escribe la historia y escoge lugar, momento y acción de una lista cerrada.
Si la Mac está conectada, además puede meter hasta dos detalles de objetos reales (LUGARES, abajo) que dibuja Blender: la taza que se
enfría, el anillo que cae, la puerta que se cierra.
"""
import copy, json, os, re, unicodedata

from . import mundos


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
            _m("almohada", "almohada_b", 0.6, [-0.40, -0.02, -1.36], 0, sobre="cama", tinte="#A08F84", inclina=[14, 6, 0], solo="antes"),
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
        ] + _lampara("lampara", "lampara_c", 0.40, [-0.42, 0, -0.98], 0.5, sobre="mesa", fuerza=1.5),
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
            "anillo": _t([0.3, 0.88, -0.06], [0.27, 0.84, -0.12], [0.15, 0.69, -0.45], lente=36, foco=0.006),
        },
    },
}

# ---------------------------------------------------------------- lo que pasa en cada lugar
# No basta con mover la cámara: en cada toma algo actúa. Cada acción es movimiento con peso, material que cede o luz que
# cambia (assets/tres/vida.js), puesta sobre las cosas de ESTE lugar. La IA elige el nombre; los números están probados a ojo.
def _va(que, toma, actos=(), momentos=("antes", "ahora"), **extra):
    return dict({"que": que, "toma": toma, "actos": list(actos), "momentos": momentos}, **extra)


_SE_ACABA = lambda que, toma: _va(que, toma, momentos=("antes",), se_acaba=True)
ACCIONES = {
    "cama": {
        "se_levanta": _va("alguien que no se ve se levanta: el hueco de su lado del colchón se borra despacio", "su_lado",
                          [{"verbo": "hunde", "id": "cama", "punto": [-0.36, -0.95], "radio": 0.42, "hondo": 0.17, "sale": True, "t": 0.5}], luna=34.0),
        "se_acuesta": _va("alguien que no se ve se acuesta: su lado del colchón se hunde", "su_lado",
                          [{"verbo": "hunde", "id": "cama", "punto": [-0.36, -0.95], "radio": 0.42, "hondo": 0.17, "t": 0.6}], luna=34.0),
        "suena_alarma": _va("el despertador de las 4:32 vibra sobre el buró", "reloj", [{"verbo": "suena", "id": "reloj", "t": 0.25}]),
        "prende_lampara": _va("alguien prende la lámpara del buró y el cuarto oscuro se calienta", "lampara",
                              [{"verbo": "prende", "id": "lampara_luz", "lampara": "lampara", "t": 0.7}], ("ahora",), lampara=True, luna=26.0),
        "llega_mensaje": _va('un celular se ilumina solo en la cama a oscuras; pon el texto en "mensaje" (máximo 12 palabras, frase completa) y el nombre en "de"', "celular",
                             [{"verbo": "avisa", "id": "celular", "t": 0.5}], ("ahora",),
                             con=[{"id": "celular", "forma": "celular", "pos": [0.16, 0.004, -0.72], "rot": [-90, 0, 14], "sobre": "cama"}], luna=9.0),
        "pasa_coche": _va("un coche pasa afuera y su luz recorre la cama vacía", "general",
                          [{"verbo": "faros", "de": [-2.15, 1.75, -0.4], "hacia": [2.4, -0.9, -0.5], "barre": [0.6, 0, -3.4], "t": 0.3, "dura": 2.6}], ("ahora",)),
        "se_va_la_luz": _SE_ACABA("el recuerdo se apaga en la misma toma y su almohada ya no está", "general"),
    },
    "mesa": {
        "humea": _va("sale vapor de la taza recién servida", "tazas", [{"verbo": "vapor", "id": "taza"}]),
        "acerca_taza": _va("alguien que no se ve te acerca su taza, humeando", "tazas",
                           [{"verbo": "desliza", "id": "taza_b", "hacia": [-0.13, 0, 0.13], "t": 0.6}, {"verbo": "vapor", "id": "taza"}], ("antes",)),
        "se_enfria": _va("la taza deja de humear", "tazas", [{"verbo": "vapor", "id": "taza", "acaba": 2.6, "t": 0.2}], ("ahora",)),
        "arrima_silla": _va("la silla de enfrente se recorre, como si alguien se parara", "silla_vacia",
                            [{"verbo": "desliza", "id": "silla_c", "hacia": [0.3, 0, -0.12], "llega": True, "cabeceo": 4, "t": 0.5}], ("ahora",)),
        "prende_lampara": _va("alguien prende la lámpara de la mesa a oscuras", "general",
                              [{"verbo": "prende", "id": "lampara_luz", "lampara": "lampara", "t": 0.7}], ("ahora",), lampara=True, luna=26.0),
        "se_va_la_luz": _SE_ACABA("el recuerdo se apaga y la segunda taza ya no está", "tazas"),
    },
    "bano": {
        "sale_vapor": _va("el baño se llena de vapor de agua caliente", "espejo",
                          [{"verbo": "vapor", "id": "mueble", "escala": 4.2, "fuerza": 0.24, "n": 44}]),
        "sin_vapor": _va("el vapor se acaba: el agua se enfrió", "espejo",
                         [{"verbo": "vapor", "id": "mueble", "escala": 4.2, "fuerza": 0.24, "n": 44, "acaba": 1.8, "t": 0.3}]),
        "se_va_la_luz": _SE_ACABA("el recuerdo se apaga y en el vaso queda un solo cepillo", "cepillos"),
    },
    "sala": {
        "gira_disco": _va("el disco gira", "tocadiscos", [{"verbo": "gira", "id": "tocadiscos", "parte": "polySurface88_plate"}]),
        "se_para_disco": _va("el disco se va frenando hasta quedarse quieto", "tocadiscos",
                             [{"verbo": "gira", "id": "tocadiscos", "parte": "polySurface88_plate", "para": True, "t": 0.5}]),
        "se_sienta": _va("alguien que no se ve se sienta: el cojín del sillón se hunde", "sillon",
                         [{"verbo": "hunde", "id": "sillon", "punto": [-0.4, -0.95], "radio": 0.3, "hondo": 0.17, "t": 0.6}]),
        "se_para": _va("alguien se para del sillón y el cojín se recupera despacio", "sillon",
                       [{"verbo": "hunde", "id": "sillon", "punto": [-0.4, -0.95], "radio": 0.3, "hondo": 0.17, "sale": True, "t": 0.5}]),
        "pasa_coche": _va("un coche pasa afuera y su luz recorre la sala vacía", "general",
                          [{"verbo": "faros", "de": [-2.35, 1.8, 0.2], "hacia": [2.6, -0.9, -0.9], "barre": [0.6, 0, -3.4], "t": 0.3, "dura": 2.6}], ("ahora",)),
        "se_va_la_luz": _SE_ACABA("el recuerdo se apaga y la guitarra ya no está", "general"),
    },
    "puerta": {
        "se_abre": _va("la puerta se abre y entra la luz del pasillo", "general", [{"verbo": "abre", "id": "puerta", "t": 0.5}]),
        "se_cierra": _va("la puerta se cierra y se va la luz del pasillo", "general", [{"verbo": "abre", "id": "puerta", "cierra": True, "t": 0.5}]),
        "caen_llaves": _va("unas llaves caen al piso y rebotan", "llaves", [{"verbo": "cae", "id": "llaves", "alto": 0.55, "de": [0.1, 0.05], "t": 0.35}], ("ahora",)),
        "jalan_maleta": _va("la maleta se recorre sola hacia la puerta", "maleta",
                            [{"verbo": "desliza", "id": "maleta", "hacia": [0.42, 0, -0.32], "t": 0.6, "dura": 1.5, "cabeceo": 3}], ("ahora",)),
    },
    "closet": {
        "se_mecen": _va("las camisas se quedan meciéndose, como si alguien acabara de pasar la mano", "ganchos",
                        [{"verbo": "mece", "id": f"camisa_{c}", "t": 0.3 + i * 0.12, "eje": [0.5, 0, 0.87], "grados": 9 - i} for i, c in enumerate("abcde")]),
        "se_las_lleva": _va("alguien que no se ve descuelga sus camisas una por una", "general",
                            [{"verbo": "seva", "id": f"camisa_{c}", "t": 0.4 + i * 0.55, "hacia": [0.5, -0.1, 1.5]} for i, c in enumerate("edc")], ("antes",)),
    },
    "banca": {
        "llueve": _va("llueve sobre la banca vacía", "general", [{"verbo": "lluvia"}], ("ahora",)),
        "parpadea_farol": _va("el farol parpadea y se apaga", "farol", [{"verbo": "parpadea", "id": "farol_luz", "lampara": "farol", "muere": True, "t": 0.6}], ("antes",)),
        "se_va_la_luz": _SE_ACABA("el farol se apaga y la banca queda en neblina", "banca"),
    },
    "pastel": {
        "cae_anillo": _va("el anillo cae sobre la mesa, rebota y se queda quieto", "anillo",
                          [{"verbo": "cae", "id": "anillo", "alto": 0.09, "rebote": 0.45, "t": 0.4, "de": [0.02, 0.02]}]),
        "acerca_copa": _va("alguien que no se ve te acerca su copa", "general", [{"verbo": "desliza", "id": "copa_b", "hacia": [-0.2, 0, 0.1], "t": 0.6}], ("antes",)),
        "se_va_la_luz": _SE_ACABA("el recuerdo se apaga y la segunda copa ya no está", "general"),
    },
}
LUGARES["cama"]["tomas"]["lampara"] = _t([0.55, 1.35, 1.25], [0.5, 1.28, 0.95], [0.62, 0.72, -1.6], lente=42)
LUGARES["cama"]["tomas"]["celular"] = _t([0.3, 0.86, -0.4], [0.27, 0.81, -0.46], [0.15, 0.56, -0.73], lente=34, foco=0.005)


def _limpio(o):
    return {k: v for k, v in o.items() if k != "solo"}


def _aire(lugar, momento, objetos):
    """Lo que se mueve siempre, aunque no pase nada: polvo en la luz, la lámpara que respira y la cortina."""
    if lugar == "banca":
        return []
    actos = [{"verbo": "polvo", "color": "#FFD9A6" if momento == "antes" else "#A9C0F0", "fuerza": 0.34 if momento == "antes" else 0.22}]
    if momento == "antes":
        actos.append({"verbo": "respira", "id": "lampara_luz"})
    c = next((o for o in objetos if o.get("forma") == "cuarto"), None)
    if c and c.get("ventana"):
        actos.append({"verbo": "cortina", "ventana": {"pos": [-c["tam"][0] / 2 + 0.03, 1.0, c["ventana"].get("x", -0.6)], "giro": 1.5708}})
    return actos


def escenario(lugar, momento, lampara=False, luna=95.0):
    """El set 3D de un lugar en "antes" o "ahora". lampara=True: de noche, pero con la lámpara lista para prenderse."""
    es_luz = lambda o: str(o.get("id", "")).startswith(("lampara", "farol"))
    cuando = lambda o: "antes" if lampara and es_luz(o) else momento
    objs = [_limpio(copy.deepcopy(o)) for o in LUGARES[lugar]["objetos"] if o.get("solo", cuando(o)) == cuando(o)]
    for o in objs:
        if o.get("forma") == "cuarto" and o.get("ventana"):  # de recuerdo casi no entra luna; ahora es lo único que alumbra
            o["ventana"].update({"fuerza": 3.0, "brillo": 0.12} if momento == "antes" else {"fuerza": luna, "brillo": 0.9 if luna > 50 else 0.35})
    return {"ambiente": "recuerdo" if momento == "antes" else "ausencia", "personajes": "ninguno", "vaiven": 0.12, "_reexpuesta": True, **LUGARES[lugar].get("extra", {}),
            "desenfoque_max": 0.012, "objetos": objs, "actos": _aire(lugar, momento, objs)}


def acciones_de(lugar, momento):
    return {k: v for k, v in ACCIONES.get(lugar, {}).items() if momento in v["momentos"]}


def actuar(lugar, momento, accion, mensaje="", de=""):
    """Lo que agrega una acción a su escena: actos, cosas extra y, si el recuerdo se apaga, qué se quita y qué aparece."""
    v = ACCIONES[lugar][accion]
    extra = copy.deepcopy(v.get("con") or [])
    hay = {o["id"] for o in LUGARES[lugar]["objetos"] if o.get("solo", momento) == momento or v.get("lampara")} | {o["id"] for o in extra}
    actos = [a for a in copy.deepcopy(v["actos"]) if not a.get("id") or a["id"] in hay]  # solo sobre lo que está en ese momento
    for a in actos:
        if a["verbo"] == "avisa":
            a.update(texto=mensaje, nombre=de or "Mensaje")
    if v.get("se_acaba"):
        es_luz = lambda o: str(o.get("id", "")).startswith(("lampara", "farol"))
        suyas = [o for o in LUGARES[lugar]["objetos"] if o.get("solo") and not es_luz(o)]
        luz = next(o["id"] for o in LUGARES[lugar]["objetos"] if o.get("forma") == "foco")
        quedan = [_limpio(copy.deepcopy(o)) for o in suyas if o["solo"] == "ahora"]
        actos.append({"verbo": "se_acaba", "luz": luz, "lampara": luz[:-4], "t": 1.1,
                      "quita": [o["id"] for o in suyas if o["solo"] == "antes"], "pone": [o["id"] for o in quedan]})
        extra += quedan
    return actos, extra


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
                 'Cada uno cree que el otro le debe algo, y los dos tienen algo de razón. Que cueste decidir de qué lado estar.',
    "ultima_linea": 'Todo lo cuenta "yo". Solo la ÚLTIMA línea es de "ex": un audio viejo de cuando todavía estaban juntos, que deja ver lo que "yo" hizo.',
}
_PISTAS = (  # la idea ya dice qué pareja es
    ("dos_mujeres", r"\bdos (?:mujeres|chavas|amigas|muchachas|novias|chicas)\b|\bsafic|\blesbian|\bella y su (?:ex ?)?novia\b|\blas dos\b"),
    ("dos_hombres", r"\bdos (?:hombres|chavos|amigos|muchachos|novios|chicos)\b|\bgays?\b|\bel y su (?:ex ?)?novio\b"),
)
_PISTAS_EDAD = (  # y a veces también la edad
    ("mayor", r"\babuel[oa]s?\b|\bancian[oa]s?\b|\bviejit[oa]s?\b|\bjubilad[oa]s?\b|\b(?:sesenta|setenta|ochenta|[6-8]\d) anos de edad\b|\btercera edad\b"),
    ("maduro", r"\bcuarenton|\bcincuenton|\bdivorciad[oa]s?\b|\b(?:veinte|veinticinco|2\d) anos de casad"),
    ("joven", r"\bprepa\b|\buniversidad\b|\buniversitari|\bjovenes\b|\badolescen"),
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


def _elenco():
    """Las parejas de los cortos ya hechos, del más viejo al más nuevo: (tipo, edad, cómo se veían)."""
    from . import anticopia
    salida = []
    for ruta in anticopia._specs_publicados():
        try:
            with open(ruta, encoding="utf-8") as f:
                s = json.load(f)
            if s.get("modo") != "amor" or not s.get("pareja"):
                continue
            g = s.get("gente") or next((x["gente"] for x in s.get("sets", {}).values() if x.get("gente") and x.get("momento") == "antes"), None)
            salida.append((os.path.getmtime(ruta), s["pareja"], s.get("edad") or "joven", g if g and g.get("yo") and g.get("ex") else None))
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return [x[1:] for x in sorted(salida, key=lambda x: x[0])]


def elegir_edad(tema, pareja, elenco):
    """La edad que diga la idea, o la que lleva más tiempo sin salir en ese tipo de pareja. Cada tipo empieza en una distinta."""
    limpio = _plano(tema)
    pedida = next((e for e, patron in _PISTAS_EDAD if re.search(patron, limpio)), None)
    if pedida:
        return pedida
    edades, vistas = list(mundos.EDADES), [e for p, e, _ in elenco if p == pareja]
    k = list(PAREJAS).index(pareja) % len(edades)
    return min(edades[k:] + edades[:k], key=lambda e: max((i for i, v in enumerate(vistas) if v == e), default=-1))


def _voz(voz, edad):
    """La voz va con la edad de quien se ve."""
    return voz if edad == "joven" else voz.replace("mujer_joven", "mujer_madura").replace("hombre_joven", "hombre_maduro")


def elegir(tema):
    """Qué pareja y qué forma toca: lo que pida la idea, o lo que lleve más tiempo sin salir."""
    hist, limpio = _historial(), _plano(tema)
    pareja = next((p for p, patron in _PISTAS if re.search(patron, limpio)), None)
    parejas, formas = [h[1] for h in hist], [h[2] for h in hist]
    ultima = lambda lista, x: max((i for i, y in enumerate(lista) if y == x), default=-1)
    pareja = pareja or min(PAREJAS, key=lambda p: ultima(parejas, p))
    return pareja, min(FORMAS, key=lambda f: ultima(formas, f))


# ---------------------------------------------------------------- guion
_JUNTOS = {"platican", "recargados", "abrazo", "caminan", "bailan", "discuten", "distantes", "confiesa", "se_va", "recuerda"}
DETALLES = 2  # tomas de puros objetos en un video, y solo si hay una Mac que las dibuje en Blender


def _menu_lugares(detalles=False):
    salida = mundos.menu()
    if detalles:
        salida += f'\nDETALLES de objetos reales, para {DETALLES} líneas como mucho, nunca la primera ni la última (van en "lugar" y "accion"):'
        for k, acc in ACCIONES.items():
            salida += f'\n"{k}": ' + "; ".join(f'{n}{"" if len(x["momentos"]) == 2 else " (solo " + x["momentos"][0] + ")"}: {x["que"]}'
                                               for n, x in acc.items() if n != "llega_mensaje")
    return salida


# lo que delata un texto escrito por máquina o copiado de una imagen de internet
PROHIBIDAS = ("alma", "infinito", "destino", "eternidad", "eterno", "eterna", "mariposas", "corazon roto", "te amare por siempre", "para siempre jamas",
              "universo", "cicatriz", "cicatrices", "abismo", "vacio en mi pecho", "pedazos", "te extrano", "me duele", "alma gemela", "sanar", "el tiempo lo cura",
              "a veces el amor", "el silencio", "el eco", "aprendi que", "entendi que", "me di cuenta de que", "hay personas que", "hay amores que")

SISTEMA = """AMOR STORY. Escribes cortos de 55 a 70 segundos para un canal mexicano. Alguien que ya terminó con su pareja confiesa UNA cosa
que hizo. Se oye su voz y se ve a los dos, animados, en los lugares donde pasó.

QUÉ SE CUENTA
Una confesión. Alguien QUERÍA algo, hizo algo que NO DEBÍA por conseguirlo o por no perderlo, y le costó algo que ya no se recupera.
El contenido ya viene decidido: tu trabajo es contarlo sin suavizarlo. Quien habla no es la víctima ni pide perdón, y la otra persona
tampoco es un santo. No lo conviertas en una sorpresa bonita ni en un objeto con significado.
Los hechos se encadenan con "pero", "por eso", "entonces", "hasta que". Si entre dos líneas cabe "y luego", la segunda sobra.
Lo que se calla sale al final y es un HECHO, no una conclusión. Revisa que sea lógico: horas, dinero, quién sabía qué y cómo se enteró.

CÓMO SUENA
- Como un audio de WhatsApp a tu mejor amiga: español de México, con hilo. Frases completas, unas largas y otras cortas.
  Mal: "Él se fue. Ya es agosto. Mi mano no se entera." Eso es telégrafo.
  Bien: "Se fue en marzo y yo seguí haciendo lo mismo de siempre, como mensa."
- Diálogos de verdad, con las palabras que esa persona usaría: "Le dije que...", "Y me contestó: ...". Mínimo dos.
- Nada de frases para enmarcar, comparaciones bonitas ni moralejas. No expliques qué sentiste: di qué hiciste.
- Cosas con nombre y número: el boiler, la renta, la combi, tres meses, cuatro treinta y dos.
- La pareja es la que se te indica, y se nota en las primeras tres líneas. Si son dos hombres o dos mujeres, el conflicto es entre ellos
  como en cualquier pareja, nunca su orientación.

SEGUNDO A SEGUNDO
- Línea 1: la confesión, tal cual, sin contexto ni saludo. Obliga a preguntar por qué.
- Líneas 2 a 4: qué quería, con quién, y cómo se justificaba.
- Mitad: lo repite o lo hace más grande. La otra persona se da cuenta o pregunta, y quien habla se zafa. Cada línea lo mete más hondo.
- A tres cuartos: lo que le costó.
- Final: lo que todavía no había admitido, dicho por un mensaje, por otra persona o por lo que hace hoy. No lo comentes. Corto.

EL CIERRE ESCRITO ("reflexion", sale en pantalla, no se lee)
Una o dos frases, de 6 a 18 palabras. Pone en palabras lo que se va a discutir, sin consejo ni consuelo.

LO QUE SE VE
Cada línea lleva "lugar", "momento" ("antes" tibio, cuando estaban juntos; "ahora" frío, después) y "accion". La acción la hacen las dos personas
y cuenta lo que la frase calla: si dice que todo estaba bien, se ven sin hablarse. Todas las líneas llevan acción, ninguna se repite más de
dos veces y nunca dos seguidas iguales. La historia tiene que poder contarse en estos lugares:
{lugares}
De 3 a 4 lugares, y quédate de 2 a 4 líneas en cada uno. Abre con las dos personas haciendo algo, no con el lugar vacío. La última es "ahora".

EJEMPLO DE NIVEL (no lo copies ni uses su idea)
Le dijo a su novio que su mamá seguía enferma para que no aceptara un trabajo lejos. La señora se había curado en marzo. Él vendió su coche para
las medicinas. Final: la mamá, sana, le pregunta por qué ese muchacho ya no viene. Y ella le contesta: no sé.

LARGO: de 11 a 18 líneas, de 115 a 165 palabras. Números con letra. Sin acotaciones.

Responde SOLO con JSON
{{"titulo": "máx 55 caracteres, la confesión", "descripcion": "1 o 2 frases y 3 hashtags", "objeto": "la cosa de la que se habla al principio y vuelve al final (celular, anillo, dinero)",
 "lineas": [{{"quien": "yo", "texto": "", "lugar": "", "momento": "ahora", "accion": "", "mensaje": "", "de": ""}}], "reflexion": ""}}"""

LECTOR = """Ahora eres otra persona: alguien que va deslizando videos, cansado, y oye este corto una sola vez. Contesta con honestidad y corrige.
1. ¿Quien habla confiesa algo que de verdad da pena admitir? Si queda como bueno o como víctima, cambia los hechos, no las palabras.
2. ¿Hay alguna línea que no se entiende a la primera, o que no pega con la anterior? Reescríbela como se lo dirías a alguien.
3. ¿Cuadran las horas, los meses, el dinero y quién sabía qué? Arregla lo que no.
4. ¿Se adivina el final antes de tiempo? Esconde mejor la pista. ¿No se entiende al llegar? Siémbrala más clara.
5. ¿Alguna frase suena a poema, a consejo o a telégrafo? Dila hablando.
6. ¿La última línea explica? Córtala una antes.
Devuelve el mismo JSON completo con el corto ya corregido."""


def _mensaje(texto):
    """El mensaje del celular, entero. Si no cabe en la pantalla se corta entre palabras y se nota que sigue."""
    m = " ".join(str(texto or "").split())
    return m if len(m) <= 96 else m[:95].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def _remitente(de):
    """Quién manda el mensaje, sin cortarlo a la mitad: "Karla, hermana de Ernesto" no cabe y queda "Karla"."""
    d = " ".join(str(de or "").split())
    if len(d) > 18:
        d = re.split(r"[,(]", d)[0].strip()
    return d if len(d) <= 18 else d[:19].rsplit(" ", 1)[0][:18]


def _sin_marco(t):
    """Quita las comillas que envuelven toda la línea, no las de una frase dicha por alguien."""
    return t[1:-1].strip() if len(t) > 1 and t[0] == t[-1] == '"' and '"' not in t[1:-1] else t


def _frases(texto):
    return [f for f in re.split(r"(?<=[.!?…])\s+", str(texto).strip()) if re.search(r"\w", f)]


def _palabras(texto):
    return re.findall(r"[\wáéíóúüñ]+", str(texto).lower())


def _otra_accion(lugar, momento, veces, previa):
    """Una acción que sí se puede ver ahí: la menos usada, sin repetir la anterior. El lugar vacío y el celular solo si se piden."""
    libres = [a for a in mundos.acciones_de(lugar, momento) if a not in ("llega_mensaje", "lugar", previa)]
    return min(libres, key=lambda a: veces.get(a, 0))


def normalizar(datos):
    """Líneas limpias: solo "yo" y "ex", y siempre un lugar, un momento y una acción que existen."""
    salida, lugar, veces, detalles, previa = [], next(iter(mundos.LUGARES)), {}, 0, None
    lineas = [x for x in datos.get("lineas") or [] if isinstance(x, dict)]
    lineas = [(x, t) for x in lineas if (t := re.sub(r"\[[^\]]*\]", "", str(x.get("texto") or "")).strip()) and (t := _sin_marco(t))]
    for i, (x, texto) in enumerate(lineas):
        ultima = i == len(lineas) - 1
        momento = "antes" if x.get("momento") == "antes" and not ultima else "ahora"  # el final siempre es hoy
        accion, mensaje = x.get("accion"), _mensaje(x.get("mensaje"))
        l = {"quien": "ex" if str(x.get("quien")).lower().startswith("ex") else "yo", "texto": texto, "momento": momento}
        pide = x.get("lugar")
        if pide in LUGARES and accion in acciones_de(pide, momento) and accion != "llega_mensaje" and 0 < i and not ultima and detalles < DETALLES:
            detalles, previa = detalles + 1, None
            salida.append(dict(l, lugar=pide, accion=accion))
            continue
        lugar = pide if pide in mundos.LUGARES else lugar
        if accion not in mundos.acciones_de(lugar, momento) or accion == previa or veces.get(accion, 0) >= mundos.VECES or accion == "llega_mensaje" and not mensaje:
            accion = _otra_accion(lugar, momento, veces, previa)
        veces[accion], previa = veces.get(accion, 0) + 1, accion
        l.update(lugar=lugar, accion=accion)
        if accion == "llega_mensaje":
            l.update(mensaje=mensaje, de=_remitente(x.get("de")))
        salida.append(l)
    return salida


ENLACES = r"\b(pero|porque|por eso|entonces|cuando|hasta que|aunque|como si|resulta que|asi que|para que|si|mientras|ya que|que)\b"


def revisar(lineas, reflexion, objeto, pareja, forma):
    """Lo que el guion no cumple, dicho como instrucciones para corregirlo. Se revisa aquí, sin gastar otra llamada."""
    malo, todo = [], " ".join(l["texto"] for l in lineas)
    n = len(_palabras(todo))
    if len(lineas) < 9 or n < 100:
        malo.append(f"Está corto: {len(lineas)} líneas y {n} palabras. Deben ser de 11 a 18 líneas y de 115 a 165 palabras.")
    elif n > 185:
        malo.append(f"Está largo: {n} palabras. Máximo 165.")
    frases = [len(_palabras(f)) for l in lineas for f in _frases(l["texto"])]
    if frases and sum(x <= 4 for x in frases) > len(frases) * 0.45:
        malo.append("Suena a telégrafo: casi la mitad de las frases tienen cuatro palabras o menos. Únelas con pero, porque, cuando, hasta que.")
    if frases and max(frases) > 26:
        malo.append("Hay una frase de más de 26 palabras; no se puede decir de un jalón.")
    if len(re.findall(ENLACES, _plano(todo))) < 5:
        malo.append("Los hechos no se encadenan. Cada línea debe pasar por culpa de la anterior.")
    limpio = _plano(todo + " " + str(reflexion))
    usadas = [p for p in PROHIBIDAS if re.search(rf"\b{p}\b", limpio)]
    if usadas:
        malo.append("Quita estas frases gastadas y di un hecho: " + ", ".join(usadas))
    if not re.search(r"\b(dij|dec|dig|contest|pregunt|escrib|avis|pidi|cont[oó])", limpio):
        malo.append("Nadie habla. Pon al menos dos frases dichas por alguien.")
    pronombre = PAREJAS[pareja][2]
    inicio = " ".join(l["texto"] for l in lineas[:5] if l["quien"] == "yo").lower()
    if not re.search(r"\b(él|novio|esposo)\b" if pronombre == "él" else r"\b(ella|novia|esposa)\b", inicio):
        malo.append(f'No se entiende quién era su ex: di "{pronombre}" en las primeras tres líneas de "yo".')
    r = len(_palabras(reflexion))
    if not 4 <= r <= 24:
        malo.append(f"El cierre escrito tiene {r} palabras. Deben ser de 6 a 18.")
    raiz = _plano((_palabras(objeto) or [""])[-1])[:5]
    mitad = max(1, len(lineas) // 2)
    if len(raiz) > 2 and not (raiz in _plano(" ".join(l["texto"] for l in lineas[:mitad])) and raiz in _plano(" ".join(l["texto"] for l in lineas[mitad:]))):
        malo.append(f'La pista ("{objeto}") debe decirse en la primera mitad y volver en la segunda.')
    if any(len(_palabras(l.get("mensaje") or "")) > 14 or str(l.get("mensaje") or "").endswith("…") for l in lineas):
        malo.append("El mensaje del celular no se alcanza a leer: déjalo en máximo 12 palabras, completo.")
    juntos = sum(l["accion"] in _JUNTOS for l in lineas)
    if juntos < len(lineas) / 3:
        malo.append("Casi no se ve a la pareja: pon a los dos haciendo algo en al menos una de cada tres líneas.")
    from . import humano
    malo += humano.huellas("\n".join(l["texto"] for l in lineas), reflexion)
    voces = {l["quien"] for l in lineas}
    if forma == "una_voz" and "ex" in voces:
        malo.append('Todas las líneas son de "yo".')
    if forma == "dos_lados" and "ex" not in voces:
        malo.append('Faltan las líneas de "ex": los dos cuentan su lado.')
    if forma == "ultima_linea" and (not lineas or lineas[-1]["quien"] != "ex" or any(l["quien"] == "ex" for l in lineas[:-1])):
        malo.append('Solo la última línea es de "ex".')
    if not any(l["momento"] == "antes" for l in lineas):
        malo.append('Pon en momento "antes" lo que pasó cuando estaban juntos.')
    return malo


# ---------------------------------------------------------------- escenas
def _set(l):
    """Nombre del set de una línea: el lugar, el momento y, si es un detalle cuya acción pide otra luz, la acción."""
    v = ACCIONES.get(l["lugar"], {}).get(l.get("accion")) or {}
    return f'{l["lugar"]}_{l["momento"]}' + (f'_{l["accion"]}' if v.get("lampara") or v.get("luna") else "")


def sets_de(lineas, gente):
    salida = {}
    for l in lineas:
        if l["lugar"] in mundos.LUGARES:
            salida[_set(l)] = {"mundo": l["lugar"], "momento": l["momento"], "gente": mundos.vestir(gente, l["momento"]), "objetos": [], "_reexpuesta": True}
        else:
            v = ACCIONES[l["lugar"]][l["accion"]]
            salida[_set(l)] = escenario(l["lugar"], l["momento"], bool(v.get("lampara")), v.get("luna", 95.0))
    return salida


def escenas(lineas):
    """Una escena por línea. El encuadre cambia siempre de una toma a la siguiente, y se alterna el lado de la cámara."""
    salida, previo, usados = [], None, {}
    for i, l in enumerate(lineas):
        e = {"linea": i + 1, "set": _set(l)}
        if l["lugar"] in mundos.LUGARES:
            tomas = mundos.ACCIONES[l["accion"]][2]
            toma = min((t for t in tomas if t != previo or len(tomas) == 1), key=lambda t: usados.get((l["accion"], t), 0) * 2 + usados.get((l["lugar"], t), 0))
            for k in ((l["accion"], toma), (l["lugar"], toma)):
                usados[k] = usados.get(k, 0) + 1
            previo = toma
            e["mundo"] = {"accion": l["accion"], "toma": toma, "espejo": i % 2 == 1}
            if l["accion"] == "llega_mensaje":
                e["mundo"].update(mensaje=l["mensaje"], de=l["de"])
            if len(tomas) > 1:
                e["otra_toma"] = {"toma": tomas[(tomas.index(toma) + 1) % len(tomas)], "espejo": i % 2 == 0}
        else:
            t, previo = LUGARES[l["lugar"]]["tomas"][ACCIONES[l["lugar"]][l["accion"]]["toma"]], None
            e.update(toma=t["toma"], lente=t["lente"], desenfoque=t["desenfoque"])
            e["actos"], extra = actuar(l["lugar"], l["momento"], l["accion"])
            if extra:
                e["extra"] = extra
        salida.append(e)
    return salida


def armar(datos, pareja, forma, tema="", edad="joven", previas=()):
    """El spec completo del corto a partir de lo que escribió la IA. No gasta llamadas."""
    lineas = normalizar(datos)
    if len(lineas) < 8:
        raise ValueError("El guionista no devolvió el corto completo. Intenta de nuevo.")
    yo, ex = (_voz(v, edad) for v in PAREJAS[pareja][:2])
    for i, l in enumerate(lineas):  # aire entre frases, y un silencio más largo antes de la que rompe
        l["emocion"] = True
        l["pausa"] = 1.0 if i == len(lineas) - 2 else 0.6 if l["texto"].endswith("?") else 0.32
    gente = mundos.pareja(pareja, datos.get("titulo") or tema, edad, previas)
    sets = sets_de(lineas, gente)
    personajes = [{"id": "yo", "nombre": "Yo", "voz": yo}]
    if any(l["quien"] == "ex" for l in lineas):
        personajes.append({"id": "ex", "nombre": "Ex", "voz": ex})
    return {"titulo": str(datos.get("titulo") or tema or "Lo que quedó")[:90], "descripcion": str(datos.get("descripcion") or ""),
            "genero": "amor", "modo": "amor", "formato": "vertical", "pareja": pareja, "edad": edad, "gente": gente, "forma": forma, "objeto": datos.get("objeto"),
            "personajes": personajes, "voces": {p["id"]: p["voz"] for p in personajes}, "lineas": lineas,
            "guion": " ".join(l["texto"] for l in lineas), "sets": sets, "escenas": escenas(lineas),
            "cierre": {"tipo": "reflexion", "texto": str(datos.get("reflexion") or "").strip()}}


def escribir(tema, cliente, llamar, aviso=lambda *a: None):
    """Los dos cerebros escogen qué contar, se escribe, lo auditan sin saber nada y se corrige una vez con lo que dijeron ellos y
    la revisión en código (cuatro llamadas). Hay una quinta solo si aún queda algo grave."""
    from . import cerebros, humano, taller
    pareja, forma = elegir(tema)
    elenco = _elenco()
    edad, previas = elegir_edad(tema, pareja, elenco), [g for _, _, g in elenco if g][-6:]
    sistema = SISTEMA.format(lugares=_menu_lugares(taller.conectada()))
    pedido = f"IDEA: {tema}\nPAREJA: {PAREJAS[pareja][3]}\nEDAD: los dos son {mundos.EDADES[edad]}. Que se note en su vida, su trabajo y cómo hablan, sin burla ni clichés.\nFORMA: {FORMAS[forma]}"
    if forma == "dos_lados":
        pedido += ' Cuando habla "ex" se refiere a "yo" con el género que le toca.'
    aviso("Buscando qué vale la pena contar")
    contenido = cerebros.preparar(tema, "amor", cliente, llamar, pedido.split("\n", 1)[1])
    pedido += cerebros.ficha(contenido) + "\n\n" + humano.VOZ
    datos = llamar(cliente, sistema, pedido, 7000)

    def problemas(d):
        l = normalizar(d)
        malo = revisar(l, str(d.get("reflexion") or ""), d.get("objeto") or "", pareja, forma)
        try:
            from . import anticopia
            c = anticopia.comparar(" ".join(x["texto"] for x in l), anticopia.todas())
            if c["copia"]:
                malo.append("Se parece demasiado a otro guion. Cambia por completo estas partes: " + "; ".join(map(str, (c["frases"] or c["ngramas"])[:3])))
        except Exception as err:
            print("Anti copia del corto no disponible:", err)
        return malo

    def leido(d):
        return "\n".join(f'{l["quien"]}: {l["texto"]}' + (f' (mensaje: {l["mensaje"]})' if l.get("mensaje") else "") for l in normalizar(d))

    aviso("Los dos auditores leen el guion")
    juicio = cerebros.auditar(leido(datos), cliente, llamar)
    malo, ordenes = problemas(datos), juicio["ordenes"]
    base, faltan = datos, malo  # sobre qué se corrige; no siempre es la versión que se queda
    tolera = 0 if juicio.get("aprobado") else 1  # si los auditores no aprobaron el borrador, un detalle menor no tira la versión corregida
    for vuelta in range(2):
        if vuelta and not faltan:
            break
        aviso("Puliendo el guion")
        if faltan:
            print("Corto de amor, por corregir:", faltan)
        try:
            nuevo = llamar(cliente, sistema, pedido + "\n\nTU BORRADOR\n" + json.dumps(base, ensure_ascii=False) + "\n\n" + LECTOR +
                           ("\nLos auditores de contenido piden, y esto va primero:\n- " + "\n- ".join(ordenes) if ordenes else "") +
                           ("\nAdemás corrige esto:\n- " + "\n- ".join(faltan) if faltan else ""), 7000)
            quedan = problemas(nuevo)
            if len(normalizar(nuevo)) < 8:
                continue
            base, faltan = nuevo, quedan
            if not any("Se parece demasiado" in q for q in quedan) and len(quedan) <= max(len(malo), tolera):
                datos, malo = nuevo, quedan
            ordenes = []
        except Exception as err:  # el borrador sirve: no se tira lo ya pagado
            print("No se pudo pulir el corto de amor:", err)
            break
    spec = armar(datos, pareja, forma, tema, edad, previas)
    spec["revision"], spec["contenido"], spec["cerebros"] = malo, contenido, juicio
    return spec
