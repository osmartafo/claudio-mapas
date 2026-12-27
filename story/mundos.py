"""Lugares vivos y gente que actúa: lo que se ve en las historias de amor (assets/tres/mundo.html).

Aquí está el menú del que escoge la IA: cinco lugares propios en dos tiempos ("antes" tibio, con los dos; "ahora" frío, con uno solo)
y las acciones de la pareja. Los movimientos, la luz y la cámara están en assets/tres/mundo/. La IA nunca inventa una escena.
"""
import random

LUGARES = {
    "azotea": "la azotea del edificio: ropa tendida que se mueve con el viento, focos colgados, tinaco y la ciudad con ventanas que se prenden",
    "calle": "la calle de su barrio: casas de colores con balcón, bugambilia, faroles, piso mojado que refleja y una combi que pasa. Aquí no se sientan",
    "parque": "la banca bajo una jacaranda que suelta flor morada, con luciérnagas y farol",
    "malecon": "el malecón: el sol que se mete en el mar, lanchas con luz, gaviotas y palmeras",
    "depa": "la sala del departamento: sillón, mesa, lámpara y un ventanal con la ciudad; ahora con cajas de mudanza y lluvia",
}
SENTADOS = {"azotea", "parque", "malecon", "depa"}

# acción: (cuándo, qué se ve, encuadres en orden de preferencia, ¿necesita dónde sentarse?)
ACCIONES = {
    "platican": (("antes",), "los dos platican y se ríen, viéndose", ("medio", "cerca", "general", "espalda"), False),
    "recargados": (("antes",), "uno recarga la cabeza en el hombro del otro", ("medio", "general", "cerca"), True),
    "abrazo": (("antes",), "se acercan y se abrazan", ("medio", "cerca", "general"), False),
    "caminan": (("antes",), "caminan juntos, platicando", ("general", "medio"), False),
    "bailan": (("antes",), "bailan despacio, abrazados", ("general", "medio", "cerca"), False),
    "discuten": (("antes", "ahora"), "uno reclama con las manos y el otro cruza los brazos y voltea la cara", ("medio", "general", "cerca"), False),
    "distantes": (("antes", "ahora"), "sentados juntos sin hablarse: uno ve su celular y el otro el piso", ("medio", "general"), True),
    "confiesa": (("antes", "ahora"), "uno dice algo con la cabeza baja y el otro se tapa la cara", ("medio", "cerca", "general"), False),
    "se_va": (("antes", "ahora"), "la otra persona se da la vuelta y se va; quien cuenta estira la mano y se queda", ("general", "medio"), False),
    "recuerda": (("ahora",), "quien cuenta está con la otra persona, que se desvanece poco a poco del lugar que ocupaba", ("medio", "general"), False),
    "solo_sentado": (("ahora",), "quien cuenta, sin nadie, voltea a ver el lugar vacío a su lado", ("general", "medio", "cerca"), True),
    "solo_camina": (("ahora",), "quien cuenta camina con las manos juntas y la cabeza baja", ("general", "medio"), False),
    "mira_celular": (("antes", "ahora"), "quien cuenta mira su celular a solas", ("medio", "cerca", "general"), False),
    "llega_mensaje": (("antes", "ahora"), 'el celular en la mano, de cerca, con un mensaje que se lee (llena "mensaje" y "de")', ("mensaje",), False),
    "llora": (("ahora",), "quien cuenta se tapa la cara", ("medio", "cerca", "general"), False),
    "espera": (("antes", "ahora"), "quien cuenta espera de pie y voltea a ver si viene alguien", ("general", "medio"), False),
    "mira_lejos": (("ahora",), "quien cuenta, de espaldas, mira a lo lejos", ("espalda", "general"), False),
    "lugar": (("antes", "ahora"), "el lugar sin nadie, con todo lo que se mueve en él", ("lugar",), False),
}
VECES = 2  # la misma acción en el mismo video

# La gente no sale siempre igual: edad, piel, cuerpo, estatura, pelo, lentes y ropa cambian de un video a otro.
EDADES = {"joven": "de veintitantos o treinta y pocos años", "maduro": "de entre cuarenta y cincuenta y cinco años", "mayor": "de más de sesenta años"}
_PIEL = ("#EBC2A2", "#DBA684", "#C98F6B", "#B87B57", "#A06A48", "#85553A", "#68402B", "#573626")
_OSCURO, _CLARO = ("#15100F", "#24130D", "#3A2016", "#4A2A1A"), ("#6B4226", "#8A4A24", "#B58A52")
_TENIDO, _CANAS = ("#6E2436", "#2E5563", "#8E4A6A"), ("#8D8984", "#B9B5AF", "#DAD6D0")
_TIBIA = ("#C96F58", "#C98A3E", "#B8586E", "#D08A6A", "#A8442F", "#D9B27A", "#8F3B4A")
_FRIA = ("#3F6B74", "#4A5F8A", "#5A7A5E", "#6A5A8A", "#2F4A66", "#8FA3B0", "#37554A")
_ABAJO = ("#2A3350", "#2B2A30", "#3A3440", "#5B7391", "#6B5D4A", "#4A5240")


def acciones_de(lugar, momento):
    """Las acciones que se pueden ver en ese lugar y momento."""
    return [k for k, (cuando, _, _, sentados) in ACCIONES.items() if momento in cuando and (not sentados or lugar in SENTADOS)]


def menu():
    lineas = [f'"{k}": {v}' for k, v in LUGARES.items()]
    lineas.append('ACCIONES ("yo" es quien cuenta, "ex" la otra persona)')
    for k, (cuando, que, _, sentados) in ACCIONES.items():
        lineas.append(f'  * {k} (solo {cuando[0]}): {que}' if len(cuando) == 1 else f"  * {k}: {que}")
        lineas[-1] += ". No en calle" if sentados else ""
    return "\n".join(lineas)


def _pelo(rng, piel, edad):
    if edad == "mayor":
        return rng.choice(_CANAS)
    if edad == "maduro" and rng.random() < 0.35:
        return _CANAS[0]
    if edad == "joven" and rng.random() < 0.15:
        return rng.choice(_TENIDO)
    return rng.choice(_OSCURO + _CLARO if _PIEL.index(piel) < 3 else _OSCURO)


def _persona(rng, hombre, tonos, edad, usado=None):
    piel = rng.choice(_PIEL)
    cortes = ["corto", "corto", "rizado", "largo"] if hombre else ["largo", "largo", "chongo", "rizado", "corto"]
    if hombre and edad != "joven":
        cortes += ["calvo"]
    p = {"hombre": hombre, "edad": edad, "piel": piel, "pelo": _pelo(rng, piel, edad),
         "corte": rng.choice([c for c in cortes if c != (usado or {}).get("corte")]),  # que no se confundan
         "cuerpo": rng.choice((0.93, 1.0, 1.0, 1.12, 1.22)), "arriba": rng.choice(tonos), "abajo": rng.choice(_ABAJO),
         "alto": round(rng.uniform(0.98, 1.06) if hombre else rng.uniform(0.93, 1.01), 3), "zapato": rng.choice(("#E8E2D8", "#5A3A28", "#2A2A30")),
         "lentes": rng.random() < {"joven": 0.2, "maduro": 0.35, "mayor": 0.6}[edad], "falda": rng.random() < 0.3,
         "capucha": edad == "joven" and rng.random() < 0.35}
    if hombre:
        p["barba"] = rng.random() < 0.45
    return p


_RASGOS = {"piel": 3, "cuerpo": 2, "corte": 2, "pelo": 1, "edad": 1, "lentes": 1, "arriba": 1, "barba": 1}


def distancia(a, b):
    """Qué tan distintas se ven dos parejas, sin importar quién cuenta en cada una."""
    dif = lambda p, q: sum(v for r, v in _RASGOS.items() if p.get(r) != q.get(r))
    return min(dif(a["yo"], b["yo"]) + dif(a["ex"], b["ex"]), dif(a["yo"], b["ex"]) + dif(a["ex"], b["yo"]))


def pareja(tipo, semilla, edad="joven", previas=()):
    """Las dos personas del video, iguales en todas sus escenas. Quien cuenta va de color tibio y la otra persona de frío.
    De varias opciones se queda la que menos se parece a las parejas de los últimos videos."""
    yo_h, ex_h = {"mujer_y_hombre": (False, True), "hombre_y_mujer": (True, False), "dos_hombres": (True, True), "dos_mujeres": (False, False)}[tipo]
    opciones = []
    for i in range(24 if previas else 1):
        rng = random.Random(f"{semilla}|{i}")
        yo = _persona(rng, yo_h, _TIBIA, edad)
        opciones.append({"yo": yo, "ex": _persona(rng, ex_h, _FRIA, edad, yo)})
    return max(opciones, key=lambda g: min((distancia(g, p) for p in previas), default=0))


def vestir(gente, momento):
    """Hoy quien cuenta trae otra ropa: abrigada y apagada. Así se nota que pasó el tiempo."""
    if momento == "antes":
        return gente
    return dict(gente, yo=dict(gente["yo"], arriba="#7A5A62", bufanda="#B5533C"))
