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

_PIEL = ("#C98F6B", "#B87B57", "#DBA684", "#A06A48", "#8C5A3C")
_PELO = ("#24130D", "#1A1210", "#3A2016", "#15100F", "#4A2A1A")
_TIBIA, _FRIA = ("#C96F58", "#C98A3E", "#B8586E", "#D08A6A"), ("#3F6B74", "#4A5F8A", "#5A7A5E", "#6A5A8A")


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


def _persona(rng, hombre, tonos, usado=None):
    p = {"hombre": hombre, "piel": rng.choice(_PIEL), "pelo": rng.choice([c for c in _PELO if c != (usado or {}).get("pelo")]),
         "corte": rng.choice(("corto", "corto", "rizado") if hombre else ("largo", "largo", "chongo", "rizado")),
         "arriba": rng.choice(tonos), "abajo": rng.choice(("#2A3350", "#2B2A30", "#3A3440")), "alto": round(rng.uniform(1.0, 1.05) if hombre else rng.uniform(0.95, 0.99), 3),
         "zapato": rng.choice(("#E8E2D8", "#5A3A28", "#2A2A30"))}
    if hombre:
        p["barba"] = rng.random() < 0.45
    if usado and p["corte"] == usado["corte"]:  # que no se confundan
        p["corte"] = "rizado" if usado["corte"] != "rizado" else "corto" if hombre else "largo"
    return p


def pareja(tipo, semilla):
    """Las dos personas del video, iguales en todas sus escenas. Quien cuenta va de color tibio y la otra persona de frío."""
    rng = random.Random(str(semilla))
    yo_h, ex_h = {"mujer_y_hombre": (False, True), "hombre_y_mujer": (True, False), "dos_hombres": (True, True), "dos_mujeres": (False, False)}[tipo]
    yo = _persona(rng, yo_h, _TIBIA)
    return {"yo": yo, "ex": _persona(rng, ex_h, _FRIA, yo)}


def vestir(gente, momento):
    """Hoy quien cuenta trae otra ropa: abrigada y apagada. Así se nota que pasó el tiempo."""
    if momento == "antes":
        return gente
    return dict(gente, yo=dict(gente["yo"], arriba="#7A5A62", bufanda="#B5533C"))
